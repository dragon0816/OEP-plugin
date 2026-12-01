import json
import unittest

import support  # noqa: F401 - sets sys.path
import kd_host
from oep_plugin_testing import BrokerError, FakeHost

PAYLOAD = {"knowledgeBaseId": "kb-1", "name": "Demo", "type": "bi", "editionId": "ed-1", "kind": "published",
           "createdAt": "2026-12-01T09:00:00Z", "cardCount": 3}


class TriggerTest(unittest.TestCase):
    def test_manual_and_event(self):
        self.assertEqual(kd_host.parse_trigger({"draft": "d1"})["mode"], "manual")
        trigger = kd_host.parse_trigger({"event": {"type": kd_host.EVENT_EDITION_ACTIVATED, "payload": dict(PAYLOAD, extra=1)}})
        self.assertEqual(trigger["mode"], "event")
        self.assertEqual(trigger["edition"], PAYLOAD)

    def test_rejects_bad_events(self):
        for event in ({"type": "other"}, {"type": kd_host.EVENT_EDITION_ACTIVATED},
                      {"type": kd_host.EVENT_EDITION_ACTIVATED, "payload": {"editionId": "x"}},
                      {"type": kd_host.EVENT_EDITION_ACTIVATED, "payload": dict(PAYLOAD, cardCount=-1)},
                      {"type": kd_host.EVENT_EDITION_ACTIVATED, "payload": dict(PAYLOAD, editionId="")}):
            with self.subTest(event=event), self.assertRaises(kd_host.TriggerError):
                kd_host.parse_trigger({"event": event})


class CardsTest(unittest.TestCase):
    def test_pages_until_no_cursor(self):
        pages = {None: {"cards": [1, 2], "nextCursor": "a"}, "a": {"cards": [3], "nextCursor": None}}
        seen = []

        def call(method, **params):
            seen.append((method, params))
            return pages[params.get("cursor")]

        self.assertEqual(kd_host.read_edition_cards(call, "ed-1", page_size=2), [1, 2, 3])
        self.assertEqual(seen[0], ("knowledge.cards.list", {"editionId": "ed-1", "limit": 2}))

    def test_scope_and_cursor_revalidated_by_fake_host(self):
        edition_id = "a" * 64
        other_id = "b" * 64
        host = FakeHost.from_manifest(support.ROOT / "manifest.json", editions=[
            {"edition": dict(PAYLOAD, knowledgeBaseId="demo-1", editionId=edition_id),
             "cards": [{"id": "card-a"}, {"id": "card-b"}]},
            {"edition": dict(PAYLOAD, knowledgeBaseId="other-1", editionId=other_id), "cards": []},
        ])
        host.permissions["knowledgeBases"] = ["demo-*"]
        self.assertEqual([entry["editionId"] for entry in kd_host.list_editions(host.call)], [edition_id])
        self.assertEqual(kd_host.read_edition_cards(host.call, edition_id, page_size=1), [{"id": "card-a"}, {"id": "card-b"}])
        self.assertEqual(host.calls[-1][1]["cursor"], edition_id + ".1")
        with self.assertRaisesRegex(BrokerError, "^runtime-forbidden$"):
            kd_host.read_edition_cards(host.call, other_id)
        with self.assertRaisesRegex(BrokerError, "^runtime-input$"):
            host.call("knowledge.cards.list", editionId=edition_id, cursor=other_id + ".1")
        host.permissions["operations"].remove("knowledge.read")
        with self.assertRaisesRegex(BrokerError, "^runtime-forbidden$"):
            kd_host.list_editions(host.call)

    def test_settings_are_page_only_and_reject_secrets(self):
        host = FakeHost.from_manifest(support.ROOT / "manifest.json")
        page = "community.knowledge-dashboard.page"
        with self.assertRaisesRegex(BrokerError, "^runtime-forbidden$"):
            host.call("settings.read")
        with self.assertRaisesRegex(BrokerError, "^runtime-forbidden$"):
            host.page_call("unknown", "settings.read")
        with self.assertRaisesRegex(BrokerError, "^runtime-input$"):
            host.page_call(page, "settings.write", settings={"deploy": {"password": "synthetic"}})
        with self.assertRaisesRegex(BrokerError, "^runtime-input$"):
            host.page_call(page, "settings.write", settings={"description": "Bearer synthetic"})
        self.assertEqual(host.call(method="knowledge.editions.list"), {"editions": []})

    def test_worker_cannot_post_host_activation(self):
        host = FakeHost.from_manifest(support.ROOT / "manifest.json")
        with self.assertRaisesRegex(BrokerError, "^event-undeclared$"):
            host.call("event.post", type=kd_host.EVENT_EDITION_ACTIVATED, payload=PAYLOAD)

    def test_export_files(self):
        edition, cards = kd_host.read_export(json.dumps({"edition": PAYLOAD, "cards": [{"id": "c"}]}).encode("utf-8"))
        self.assertEqual((edition["editionId"], cards), ("ed-1", [{"id": "c"}]))
        self.assertEqual(kd_host.read_export(b"[]"), ({}, []))
        for data in (b"\xff", b"{}", b"not json"):
            with self.subTest(data=data), self.assertRaises(kd_host.TriggerError):
                kd_host.read_export(data)


class CredentialTest(unittest.TestCase):
    def test_names_map_to_environment_variables(self):
        self.assertEqual(kd_host.credential_env_name("cloudflare-pages-token"), "OEP_CREDENTIAL_CLOUDFLARE_PAGES_TOKEN")
        self.assertEqual(kd_host.credential("cloudflare-pages-token", {"OEP_CREDENTIAL_CLOUDFLARE_PAGES_TOKEN": " v "}), "v")
        with self.assertRaises(kd_host.HostContractError):
            kd_host.credential("cloudflare-pages-token", {})
        for name in ("Upper", "has space", "", "../x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                kd_host.credential_env_name(name)


if __name__ == "__main__":
    unittest.main()
