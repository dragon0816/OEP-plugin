import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from oep_plugin_testing import BrokerError, FakeHost, load_worker  # noqa: E402

SAMPLE = (ROOT / "samples" / "glossary.txt").read_text(encoding="utf-8")


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.host = FakeHost.from_manifest(ROOT / "manifest.json")
        self.worker = load_worker(ROOT / "payload" / "extract.py")

    def draft(self):
        return self.host.call("drafts.create", reviewType="example.glossary.review", title="Synthetic glossary")["id"]

    def test_proposes_cards_with_verbatim_evidence(self):
        source = self.host.add_source("glossary.txt", SAMPLE)
        with self.host.installed():
            result = self.worker["run"]({"draft": self.draft()})
        self.assertEqual(result, {"cards": 3, "source": "glossary.txt"})
        [proposal] = self.host.proposals
        self.assertEqual(proposal["source"], source)
        self.assertEqual([card["title"] for card in proposal["proposal"]["cards"]], ["Widget", "Gadget", "Sprocket"])
        self.assertEqual(self.host.progress_values, [10, 60, 90])
        self.assertEqual(self.host.events[0]["type"], "example.glossary.proposed")

    def test_crlf_and_duplicates(self):
        self.host.add_source("glossary.txt", "Widget: first\r\nwidget: again\r\nNo separator here\r\n")
        with self.host.installed():
            result = self.worker["run"]({"draft": self.draft()})
        self.assertEqual(result["cards"], 1)
        card = self.host.proposals[0]["proposal"]
        self.assertEqual(card["fields"]["definition"], {"value": "first", "quote": "first"})

    def test_no_terms_proposes_nothing(self):
        self.host.add_source("empty.txt", "nothing to see\n")
        with self.host.installed():
            self.assertEqual(self.worker["run"]({"draft": self.draft()})["cards"], 0)
        self.assertEqual(self.host.proposals, [])

    def test_needs_draft_and_source(self):
        with self.host.installed():
            with self.assertRaises(ValueError):
                self.worker["run"]({})
            with self.assertRaises(ValueError):
                self.worker["run"]({"draft": self.draft()})

    def test_proposal_fits_host_limit(self):
        lines = "".join(f"Term {index}: {'詞' * 390}\n" for index in range(40))
        cards = self.worker["fit"](self.worker["extract_cards"](lines))
        size = len(json.dumps({"cards": cards}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        self.assertTrue(0 < len(cards) < 24)
        self.assertLessEqual(size, 24_000)

    def test_model_broker_is_not_granted(self):
        with self.host.installed():
            from oep_plugin import call
            with self.assertRaises(BrokerError):
                call("models.complete", prompt="x")


if __name__ == "__main__":
    unittest.main()
