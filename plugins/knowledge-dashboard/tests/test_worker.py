import json
import unittest

import support
from oep_plugin_testing import BrokerError, FakeHost, load_worker

MANIFEST = support.ROOT / "manifest.json"
EVENT = {"type": "knowledge.edition.activated", "payload": {
    "knowledgeBaseId": "kb-800vdc-demo", "name": "800 VDC market map (synthetic)", "type": "wiki",
    "editionId": "ed-2026-12-01", "kind": "publication", "createdAt": "2026-12-01T09:00:00Z", "cardCount": 79}}


class NextHost(FakeHost):
    """The SDK fake host plus the proposed next-contract knowledge RPC (knowledge.read)."""

    def __init__(self, *args, editions=None, page_size=25, **kwargs):
        super().__init__(*args, **kwargs)
        self.editions = editions or {}
        self.page_size = page_size

    def call(self, method, **params):
        if method == "knowledge.editions.list":
            self.calls.append((method, params))
            return {"editions": [document["edition"] for document in self.editions.values()]}
        if method == "knowledge.cards.list":
            self.calls.append((method, params))
            cards = self.editions[params["editionId"]]["cards"]
            start = int(params.get("cursor") or 0)
            end = start + min(self.page_size, params["limit"])
            return {"cards": cards[start:end], "nextCursor": str(end) if end < len(cards) else None}
        return super().call(method, **params)


def model_reply(params):
    return json.dumps({"judgments": [{"key": case["key"], "verdict": "partial", "reason": "Kept partial: no headroom."}
                                     for case in params["input"]["cases"]]})


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.worker = load_worker(support.PAYLOAD / "worker.py")

    def host(self, cls=FakeHost, **options):
        return cls.from_manifest(MANIFEST, **options) if cls is FakeHost else cls(json.loads(MANIFEST.read_text(encoding="utf-8")), **options)

    def draft(self, host):
        return host.call("drafts.create", reviewType="community.knowledge-dashboard.mapping-review", title="Synthetic mappings")["id"]

    def run_manual(self, host, name="edition-2026-12.json", draft=True, options=None, text=None):
        host.sources.clear()
        host.add_source(name, text if text is not None else support.sample_text(name))
        request = {"options": {"asOf": support.AS_OF, **(options or {})}}
        if draft:
            request["draft"] = self.draft(host)
        with host.installed():
            return self.worker["run"](request)

    def test_manual_run_compiles_stores_proposes_and_dry_runs(self):
        host = self.host()
        result = self.run_manual(host)
        self.assertEqual(result["edition"], "ed-2026-12-01")
        self.assertEqual(result["counts"], {"nodes": 14, "companies": 7, "requirements": 8, "products": 10, "gaps": 2})
        self.assertEqual(result["validation"], {"errors": 0, "warnings": 2})
        self.assertGreater(result["review"]["proposed"], 0)
        [proposal] = host.proposals  # the fake host checked every quote against the selected file
        cards = proposal["proposal"]["cards"]
        self.assertEqual(len(cards), result["review"]["proposed"])
        first = cards[0]["fields"]
        self.assertEqual(first["cardType"]["value"], "mapping")
        self.assertEqual(first["reviewStatus"]["value"], "proposed")
        self.assertIn(first["verdict"]["value"], ("full", "partial"))
        self.assertEqual(result["deploy"]["mode"], "dry-run")
        self.assertEqual(result["deploy"]["credentials"], {"cloudflare-pages-token": False, "cloudflare-account-id": False})
        for name in ("tree.json", "companies.json", "products.json", "gaps.json", "changes.json", "meta.json", "report.json"):
            self.assertIn(f"compiled/{name}", host.data)
        self.assertIn("compiled/state.json", host.data)
        self.assertEqual([event["type"] for event in host.events], ["community.knowledge-dashboard.compiled"])
        self.assertEqual(result["model"]["calls"], 1, "one model call is tried; the fake host has no model")
        self.assertEqual(host.progress_values, sorted(host.progress_values))

    def test_second_run_reports_changes(self):
        host = self.host()
        self.run_manual(host, "edition-2026-11.json", draft=False)
        host.proposals.clear()
        host.progress_values.clear()  # a new job on the same plugin workspace
        host._writes = 0
        self.run_manual(host, "edition-2026-12.json")
        changes = json.loads(host.data["compiled/changes.json"])
        self.assertEqual(changes["from"], "ed-2026-11-03")
        self.assertIn("gap-closed", {change["kind"] for change in changes["changes"]})

    def test_without_draft_the_proposals_wait(self):
        host = self.host()
        result = self.run_manual(host, draft=False)
        self.assertEqual(host.proposals, [])
        self.assertGreater(result["review"]["pending"], 0)
        pending = json.loads(host.data["proposals/pending.json"])
        self.assertEqual(len(pending["keys"]), result["review"]["pending"])
        self.assertIn("community.knowledge-dashboard.mappings-pending", [event["type"] for event in host.events])

    def test_model_judgment_through_the_broker(self):
        host = self.host(model_reply=model_reply)
        result = self.run_manual(host)
        self.assertGreater(result["model"]["judged"], 0)
        self.assertLessEqual(len(host.model_calls), 8)
        for call in host.model_calls:
            self.assertLessEqual(len(call["prompt"]), 4000)
        mappings = json.loads(host.data["compiled/products.json"])["mappings"]
        self.assertEqual(mappings["req-sic-dpt::sx-500"]["status"], "model")

    def test_settings_turn_model_and_deploy_off(self):
        host = self.host(model_reply=model_reply)
        host.data["config/dashboard.json"] = json.dumps({"model": False, "deploy": {"mode": "off"}}).encode("utf-8")
        result = self.run_manual(host)
        self.assertEqual(host.model_calls, [])
        self.assertEqual(result["deploy"], {"mode": "off"})

    def test_live_deploy_needs_the_next_host(self):
        host = self.host()
        result = self.run_manual(host, options={"deploy": "live", "model": False})
        self.assertEqual(result["deploy"]["mode"], "live")
        self.assertIn("needs OEP host contract", result["deploy"]["error"])

    def test_validation_errors_block_live_deploy_and_notify(self):
        document = support.edition()
        support.find(document["cards"], "rel-voltaris-ibc")["fields"]["company"] = "co-missing"
        host = self.host()
        result = self.run_manual(host, text=json.dumps(document, ensure_ascii=False), options={"deploy": "live", "model": False})
        self.assertEqual(result["validation"]["errors"], 1)
        self.assertEqual(result["deploy"]["error"], "validation errors block a live deploy")
        self.assertIn("community.knowledge-dashboard.validation-failed", [event["type"] for event in host.events])

    def test_event_on_the_current_host_explains_the_contract(self):
        host = self.host()
        with host.installed():
            with self.assertRaises(Exception) as caught:
                self.worker["run"]({"event": EVENT})
        self.assertIn("host contract", str(caught.exception))

    def test_event_on_the_next_host_reads_pages_of_cards(self):
        host = self.host(NextHost, editions={"ed-2026-12-01": support.edition()})
        with host.installed():
            result = self.worker["run"]({"event": EVENT, "options": {"asOf": support.AS_OF, "model": False}})
        self.assertEqual(result["edition"], "ed-2026-12-01")
        pages = [params for method, params in host.calls if method == "knowledge.cards.list"]
        total = len(support.edition()["cards"])
        self.assertEqual(len(pages), -(-total // 25))
        self.assertEqual(pages[1]["cursor"], "25")
        self.assertEqual(host.proposals, [], "event runs have no selected source for review evidence yet")
        meta = json.loads(host.data["compiled/meta.json"])
        self.assertEqual(meta["edition"], EVENT["payload"])

    def test_event_for_another_knowledge_base_is_skipped(self):
        host = self.host(NextHost, editions={"ed-2026-12-01": support.edition()})
        host.data["config/dashboard.json"] = json.dumps({"knowledgeBaseIds": ["kb-other"]}).encode("utf-8")
        with host.installed():
            result = self.worker["run"]({"event": EVENT})
        self.assertIn("skipped", result)
        self.assertEqual(host.data.get("compiled/meta.json"), None)

    def test_edition_without_dashboard_cards_is_skipped(self):
        host = self.host()
        text = json.dumps({"format": "kd.edition-export/v1", "edition": {"editionId": "ed-x"},
                           "cards": [{"id": "c1", "type": "note", "key": "n", "title": "x", "fields": {}}]})
        result = self.run_manual(host, text=text)
        self.assertEqual(result["skipped"], "no dashboard cards in this edition")

    def test_needs_a_source_in_manual_mode(self):
        host = self.host()
        with host.installed():
            with self.assertRaises(ValueError):
                self.worker["run"]({})
            with self.assertRaises(BrokerError):
                from oep_plugin import call
                call("knowledge.cards.list", editionId="x", limit=1)


if __name__ == "__main__":
    unittest.main()
