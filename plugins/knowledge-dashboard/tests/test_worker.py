import json
import unittest

import support
from oep_plugin_testing import BrokerError, FakeHost, load_worker
from test_deploy import FAKE_ACCOUNT, FAKE_CREDENTIAL, Recorder

MANIFEST = support.ROOT / "manifest.json"
PAGE = "community.knowledge-dashboard.page"
EDITION_ID = "a" * 64


def active_edition():
    document = support.edition()
    document["edition"].update(editionId=EDITION_ID, type="bi", kind="published", cardCount=len(document["cards"]))
    for card in document["cards"]:
        card.update(schema={"id": "synthetic", "version": "1"}, citations=[], sources=[],
                    reviewStatus="published", dates={"editionCreatedAt": document["edition"]["createdAt"]})
    return document


def model_reply(params):
    return json.dumps({"judgments": [{"key": case["key"], "verdict": "partial", "reason": "Kept partial: no headroom."}
                                     for case in params["input"]["cases"]]})


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.worker = load_worker(support.PAYLOAD / "worker.py")

    def host(self, **options):
        return FakeHost.from_manifest(MANIFEST, **options)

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
        self.assertEqual(host.page_call(PAGE, "settings.read"), {"settings": {}})
        settings = {"model": False, "deploy": {"mode": "off"}}
        self.assertEqual(host.page_call(PAGE, "settings.write", settings=settings), {"settings": settings})
        self.assertEqual(host.page_call(PAGE, "settings.read"), {"settings": settings})
        result = self.run_manual(host)
        self.assertEqual(host.model_calls, [])
        self.assertEqual(result["deploy"], {"mode": "off"})

    def test_reads_legacy_settings_until_page_settings_are_saved(self):
        host = self.host()
        host.data["config/dashboard.json"] = b'{"deploy":{"mode":"off"}}'
        self.assertEqual(self.worker["settings"]({}, host.module().read_data)["deploy"]["mode"], "off")
        host.page_call(PAGE, "settings.write", settings={})
        self.assertEqual(self.worker["settings"]({}, host.module().read_data)["deploy"]["mode"], "dry-run")

    def test_live_deploy_reports_missing_credentials(self):
        host = self.host()
        result = self.run_manual(host, options={"deploy": "live", "model": False})
        self.assertEqual(result["deploy"]["mode"], "live")
        self.assertIn("unavailable in the OEP worker environment", result["deploy"]["error"])

    def test_validation_errors_block_live_deploy_and_notify(self):
        document = support.edition()
        support.find(document["cards"], "rel-voltaris-ibc")["fields"]["company"] = "co-missing"
        host = self.host()
        result = self.run_manual(host, text=json.dumps(document, ensure_ascii=False), options={"deploy": "live", "model": False})
        self.assertEqual(result["validation"]["errors"], 1)
        self.assertEqual(result["deploy"]["error"], "validation errors block a live deploy")
        self.assertIn("community.knowledge-dashboard.validation-failed", [event["type"] for event in host.events])

    def test_activation_reads_the_edition_and_proposes_a_review(self):
        document = active_edition()
        host = self.host(editions=[document])
        host.page_call(PAGE, "settings.write", settings={"model": False})
        request = host.activation_input(EDITION_ID)
        with host.installed():
            result = self.worker["run"](request)
        self.assertEqual(result["edition"], EDITION_ID)
        [page] = [params for method, params in host.calls if method == "knowledge.cards.list"]
        self.assertEqual(page, {"editionId": EDITION_ID, "limit": 200})
        [review] = host.proposals
        self.assertGreater(result["review"]["proposed"], 0)
        self.assertNotIn("source", review)
        self.assertEqual(review["editionId"], EDITION_ID)
        self.assertEqual(host.drafts[review["draft"]]["reviewType"], "community.knowledge-dashboard.mapping-review")
        self.assertEqual(len(review["cardIds"]), len(set(review["cardIds"])))
        self.assertTrue(set(review["cardIds"]).issubset({card["id"] for card in document["cards"]}))
        self.assertEqual(json.loads(host.data["compiled/meta.json"])["edition"], document["edition"])
        self.assertEqual([event["type"] for event in host.events], ["community.knowledge-dashboard.compiled"])

    def test_activation_deploys_using_the_network_broker(self):
        recorder = Recorder()
        host = self.host(editions=[active_edition()], network_reply=recorder,
                         credentials={"cloudflare-pages-token": FAKE_CREDENTIAL, "cloudflare-account-id": FAKE_ACCOUNT})
        host.page_call(PAGE, "settings.write", settings={"model": False, "deploy": {"mode": "live", "project": "kd-demo"}})
        with host.installed():
            result = self.worker["run"](host.activation_input(EDITION_ID))
        self.assertEqual(result["deploy"]["url"], "https://example.invalid/deployment")
        self.assertEqual(result["deploy"]["deployment"], "dep-1")
        self.assertEqual([call["method"] for call in recorder.calls], ["GET", "POST", "POST", "POST", "POST"])
        self.assertNotIn(FAKE_CREDENTIAL, json.dumps(result))
        self.assertNotIn(FAKE_ACCOUNT, json.dumps(result))

    def test_event_for_another_knowledge_base_is_skipped(self):
        host = self.host(editions=[active_edition()])
        host.page_call(PAGE, "settings.write", settings={"knowledgeBaseIds": ["kb-other"]})
        with host.installed():
            result = self.worker["run"](host.activation_input(EDITION_ID))
        self.assertIn("skipped", result)
        self.assertIsNone(host.data.get("compiled/meta.json"))
        self.assertEqual(host.proposals, [])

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
