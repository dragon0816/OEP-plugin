import unittest

import support
from support import compile_sample, find


def issues(result, code):
    report = result["compiled"]["report"]
    return [item for item in report["errors"] + report["warnings"] if item["code"] == code]


class CompileSampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = compile_sample(previous="edition-2026-11.json")
        cls.files = cls.result["compiled"]["files"]

    def test_meta(self):
        meta = self.files["meta.json"]
        self.assertEqual(meta["edition"]["editionId"], "ed-2026-12-01")
        self.assertEqual(meta["edition"]["knowledgeBaseId"], "kb-800vdc-demo")
        self.assertEqual(meta["dataDate"], "2026-11-28")
        self.assertEqual(meta["compiledAt"], support.AS_OF)
        counts = meta["counts"]
        self.assertEqual((counts["nodes"], counts["companies"], counts["technologies"], counts["requirements"], counts["products"]),
                         (14, 7, 4, 8, 10))
        self.assertEqual(counts["relations"], {"inferred": 4, "confirmed": 5, "excluded": 1})
        self.assertEqual(counts["gaps"], 2)
        self.assertEqual(meta["levels"], ["application", "rack", "module", "component", "ic", "power-semiconductor"])
        self.assertEqual(meta["productLines"], ["probe-like", "scope-like"])
        self.assertEqual(self.files["report.json"]["ignoredCards"], 1)

    def test_tree(self):
        tree = self.files["tree.json"]
        self.assertEqual(tree["roots"], ["app-800vdc"])
        nodes = tree["nodes"]
        self.assertEqual(nodes["app-800vdc"]["children"], ["rack-power-sidecar", "rack-it"])
        self.assertEqual(nodes["comp-llc"]["children"], ["ic-gate-driver", "ps-sic-1200"])
        llc = nodes["comp-llc"]
        self.assertEqual(llc["technologies"], ["tech-hv-isolation", "tech-wbg-switching"])
        self.assertIn("req-sic-dpt", llc["requirements"])
        mapped = {(row["requirement"], row["product"]): row for row in llc["products"]}
        self.assertEqual(mapped[("req-sic-dpt", "sx-2500")]["verdict"], "full")
        self.assertNotIn(("req-sic-dpt", "ipr-1000"), mapped, "a rejected mapping is hidden")
        ibc = nodes["mod-ibc"]
        self.assertEqual([row["company"] for row in ibc["companies"]], ["co-voltaris"])
        self.assertEqual(ibc["excluded"], 1)
        self.assertEqual(nodes["app-800vdc"]["subtree"], {"companies": 7, "requirements": 8, "gaps": 2})

    def test_reviewed_mappings_win_unless_stale(self):
        mappings = self.files["products.json"]["mappings"]
        confirmed = mappings["req-sic-vds::hvd-1500"]
        self.assertEqual((confirmed["verdict"], confirmed["status"], confirmed["reviewed"]), ("partial", "confirmed", True))
        self.assertTrue(confirmed["params"], "the spec comparison is still shown for reviewed mappings")
        overridden = mappings["req-ctrl-decode::sx-2500"]
        self.assertEqual((overridden["verdict"], overridden["status"]), ("none", "overridden"))
        self.assertIn("req-sic-dpt::ipr-1000", self.files["products.json"]["rejected"])
        stale = mappings["req-sic-dpt::sx-1000"]
        self.assertEqual((stale["status"], stale["reviewed"], stale["stale"]), ("precheck", False, True))
        proposals = {match["key"] for match in self.result["compiled"]["proposals"]}
        self.assertIn("req-sic-dpt::sx-1000", proposals)
        self.assertNotIn("req-sic-vds::hvd-1500", proposals)
        self.assertNotIn("req-ctrl-decode::sx-2500", proposals)
        self.assertTrue(all(match["verdict"] in ("full", "partial") for match in self.result["compiled"]["proposals"]))
        self.assertFalse(any(record["verdict"] == "none" and not record["reviewed"] for record in mappings.values()))

    def test_gaps(self):
        gaps = {gap["requirement"]: gap for gap in self.files["gaps.json"]["gaps"]}
        self.assertEqual(sorted(gaps), ["req-ibc-ripple", "req-ssb-fault"])
        self.assertEqual(gaps["req-ssb-fault"]["reason"], "partial-only")
        self.assertEqual(gaps["req-ibc-ripple"]["best"][0]["product"], "sx-500", "fewest missing product lines first")
        requirements = self.files["tree.json"]["requirements"]
        self.assertTrue(requirements["req-ssb-fault"]["gap"])
        self.assertEqual(requirements["req-sic-vds"]["best"], "full")

    def test_changes(self):
        changes = self.files["changes.json"]
        self.assertEqual((changes["from"], changes["to"], changes["baseline"]), ("ed-2026-11-03", "ed-2026-12-01", False))
        kinds = {(change["kind"], change.get("id") or change.get("key") or change.get("company")) for change in changes["changes"]}
        for expected in (("company-added", "co-quillon"), ("relation-status", "co-nimbus"), ("relation-added", "co-quillon"),
                         ("product-added", "hvd-2000"), ("product-updated", "sx-1000"), ("gap-closed", "req-sic-vds"),
                         ("mapping-added", "req-sic-vds::hvd-2000")):
            self.assertIn(expected, kinds)
        status = next(change for change in changes["changes"] if change["kind"] == "relation-status")
        self.assertEqual((status["before"], status["after"]), ("inferred", "confirmed"))

    def test_first_compile_is_a_baseline(self):
        changes = compile_sample()["compiled"]["files"]["changes.json"]
        self.assertTrue(changes["baseline"])
        self.assertEqual(changes["changes"], [])

    def test_companies(self):
        companies = self.files["companies.json"]
        voltaris = companies["companies"]["co-voltaris"]
        self.assertEqual(voltaris["levels"], ["module"])
        self.assertIn("req-sic-dpt", voltaris["requirements"], "requirements of lower levels count for an integrator")
        suggested = {slot["product"] for slot in voltaris["suggested"]}
        self.assertIn("hvd-2000", suggested)
        self.assertEqual(companies["order"][0], "co-arcwell")
        ferrolite = companies["companies"]["co-ferrolite"]
        self.assertEqual(ferrolite["uncovered"], [])

    def test_text_fields_are_decoded(self):
        products = self.files["products.json"]["products"]
        self.assertIsInstance(products["sx-500"]["specs"], list)
        self.assertEqual(self.files["tree.json"]["nodes"]["rack-it"]["parent"], "app-800vdc")


class ValidationReportTest(unittest.TestCase):
    def test_reports_reference_tree_unit_schema_and_stale_problems(self):
        def mutate(cards):
            find(cards, "rel-voltaris-ibc")["fields"]["company"] = "co-missing"
            find(cards, "comp-ibc-stage")["fields"]["parent"] = "ic-controller"
            find(cards, "req-sic-vds")["fields"]["parameters"][0]["unit"] = "kA"
            find(cards, "req-gate-cmti")["fields"]["parameters"].append({"parameter": "torque", "min": 1, "unit": "Nm"})
            find(cards, "hvd-3000")["fields"]["specs"][2]["unit"] = "GS/s"
            find(cards, "cp-500")["fields"]["versionDate"] = "2024-01-01"
            find(cards, "co-brightfold")["fields"]["website"] = "ftp://example.invalid/x"
            duplicate = dict(find(cards, "co-ferrolite"))
            duplicate["id"] = "card-9998"
            cards.append(duplicate)
            cards.append({"id": "card-9999", "type": "relation", "title": "no key", "fields": {}})
            cards.append({"id": "card-9997", "type": "technology", "key": "tech-x", "title": "x", "fields": {"name": "x", "nodes": ["nowhere"]}})

        result = compile_sample(mutate=mutate)
        report = result["compiled"]["report"]
        self.assertFalse(report["ok"])
        codes = report["counts"]
        for code in ("missing-reference", "orphan-node", "unmatched-unit", "unknown-parameter", "stale-data", "schema",
                     "duplicate-id"):
            self.assertIn(code, codes)
        self.assertTrue(any("co-missing" in item["message"] for item in issues(result, "missing-reference")))
        orphans = {item["card"] for item in issues(result, "orphan-node")}
        self.assertEqual(orphans, {"comp-ibc-stage", "ic-controller", "ps-gan-650"})
        units = {item["card"] for item in issues(result, "unmatched-unit")}
        self.assertEqual(units, {"req-sic-vds", "hvd-3000"})
        tree = result["compiled"]["files"]["tree.json"]
        self.assertTrue(tree["nodes"]["ic-controller"]["orphan"])
        self.assertEqual(tree["technologies"]["tech-x"]["nodes"], [])

    def test_skill_problems_are_errors(self):
        import kd_pipeline

        document = support.edition()
        folder = support.ROOT / "tests"  # no SKILL.md folders here, so every subfolder is a problem
        result = kd_pipeline.build(document["cards"], document["edition"], as_of=support.AS_OF, skills_dir=folder / "missing")
        self.assertIn("skill", result["compiled"]["report"]["counts"])
        self.assertIn("unknown-product-line", result["compiled"]["report"]["counts"])


if __name__ == "__main__":
    unittest.main()
