import json
import unittest

import support  # noqa: F401 - sets sys.path
from kd_matching import compare, judge, parse_judgments, precheck
from kd_skills import load_skills
from kd_units import Dictionary


def rule(kind, unit, margin=1.0, floor=1.0, spec="x"):
    return {"requirement": "x", "spec": spec, "unit": unit, "rule": kind, "margin": margin, "partialFloor": floor}


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.d = Dictionary.load()

    def result(self, kind, req, spec, unit, **options):
        return compare(rule(kind, unit, **options), req, spec, self.d)

    def test_greater_or_equal_with_margin_and_unit_conversion(self):
        need = {"parameter": "bandwidth", "min": 500, "unit": "MHz"}
        self.assertEqual(self.result(">=", need, {"value": 1, "unit": "GHz"}, "MHz", margin=1.25)["result"], "full")
        self.assertEqual(self.result(">=", need, {"value": 600, "unit": "MHz"}, "MHz", margin=1.25)["result"], "partial")
        self.assertEqual(self.result(">=", need, {"value": 0.4, "unit": "GHz"}, "MHz", margin=1.25)["result"], "none")
        floor = self.result(">=", need, {"value": 450, "unit": "MHz"}, "MHz", margin=1.25, floor=0.8)
        self.assertEqual(floor["result"], "partial")
        self.assertIn("625", floor["note"])

    def test_less_or_equal(self):
        need = {"parameter": "rise_time", "max": 1, "unit": "ns"}
        self.assertEqual(self.result("<=", need, {"value": 350, "unit": "ps"}, "ns", margin=1.2)["result"], "full")
        self.assertEqual(self.result("<=", need, {"value": 0.9, "unit": "ns"}, "ns", margin=1.2)["result"], "partial")
        self.assertEqual(self.result("<=", need, {"value": 1.5, "unit": "ns"}, "ns", margin=1.2)["result"], "none")

    def test_range_contains(self):
        need = {"parameter": "differential_voltage", "min": 0, "max": 1500, "unit": "V"}
        self.assertEqual(self.result("range-contains", need, {"min": -2, "max": 2, "unit": "kV"}, "V", margin=1.2)["result"], "full")
        self.assertEqual(self.result("range-contains", need, {"min": -1500, "max": 1500, "unit": "V"}, "V", margin=1.2)["result"],
                         "partial")
        half = self.result("range-contains", need, {"min": 0, "max": 900, "unit": "V"}, "V", margin=1.2)
        self.assertEqual((half["result"], half["note"]), ("partial", "covers 60 % of the range"))
        low = self.result("range-contains", need, {"min": -50, "max": 50, "unit": "V"}, "V", margin=1.2)
        self.assertEqual(low["result"], "none")
        self.assertEqual(self.result("range-contains", need, {"max": 2000, "unit": "V"}, "V")["result"], "missing")

    def test_includes_and_equals(self):
        need = {"parameter": "protocol_decode", "values": ["I2C", "SPI"]}
        self.assertEqual(self.result("includes", need, {"values": ["spi", "i2c", "uart"]}, None)["result"], "full")
        self.assertEqual(self.result("includes", need, {"values": ["I2C"]}, None)["result"], "partial")
        self.assertEqual(self.result("includes", need, {"values": ["CAN"]}, None)["result"], "none")
        channels = {"parameter": "channels", "value": 4, "unit": "ch"}
        self.assertEqual(self.result("equals", channels, {"value": 4, "unit": "ch"}, "ch")["result"], "full")

    def test_missing_and_unit_problems(self):
        need = {"parameter": "bandwidth", "min": 500, "unit": "MHz"}
        self.assertEqual(self.result(">=", need, None, "MHz")["note"], "no spec value")
        wrong = self.result(">=", need, {"value": 1, "unit": "V"}, "MHz")
        self.assertEqual(wrong["result"], "missing")
        self.assertIn("unit problem", wrong["note"])


class PrecheckTest(unittest.TestCase):
    def setUp(self):
        self.d = Dictionary.load()
        self.skills, _ = load_skills(self.d)
        self.requirement = {"id": "req-a", "parameters": [
            {"parameter": "bandwidth", "min": 500, "unit": "MHz"}, {"parameter": "rise_time", "max": 1, "unit": "ns"}]}

    def product(self, specs, line="scope-like", kind="instrument"):
        return {"id": "prod-a", "type": kind, "productLine": line, "specs": specs}

    def test_full_partial_none(self):
        scope = self.skills["scope-like"]
        full = precheck(self.requirement, self.product([
            {"parameter": "analog_bandwidth", "value": 1000, "unit": "MHz"}, {"parameter": "rise_time", "value": 0.35, "unit": "ns"}]),
            scope, self.d)
        self.assertEqual((full["verdict"], full["needsJudgment"]), ("full", False))
        partial = precheck(self.requirement, self.product([
            {"parameter": "analog_bandwidth", "value": 550, "unit": "MHz"}, {"parameter": "rise_time", "value": 0.35, "unit": "ns"}]),
            scope, self.d)
        self.assertEqual((partial["verdict"], partial["needsJudgment"]), ("partial", True))
        none = precheck(self.requirement, self.product([
            {"parameter": "analog_bandwidth", "value": 100, "unit": "MHz"}, {"parameter": "rise_time", "value": 0.35, "unit": "ns"}]),
            scope, self.d)
        self.assertEqual((none["verdict"], none["needsJudgment"]), ("none", False))

    def test_other_product_line_parameters_cap_the_verdict(self):
        requirement = {"id": "req-b", "parameters": [
            {"parameter": "bandwidth", "min": 100, "unit": "MHz"}, {"parameter": "differential_voltage", "max": 1000, "unit": "V"}]}
        result = precheck(requirement, self.product([{"parameter": "analog_bandwidth", "value": 1, "unit": "GHz"}]),
                          self.skills["scope-like"], self.d)
        self.assertEqual((result["verdict"], result["needsJudgment"]), ("partial", False))
        self.assertEqual(result["complementary"], ["differential_voltage"])
        self.assertIn("needs another product line", result["basis"])

    def test_skips_unrelated_products(self):
        scope = self.skills["scope-like"]
        self.assertIsNone(precheck(self.requirement, self.product([{"parameter": "protocol_decode", "values": ["I2C"]}]), scope, self.d))
        self.assertIsNone(precheck(self.requirement, self.product([], line="probe-like"), scope, self.d))
        self.assertIsNone(precheck(self.requirement, self.product([{"parameter": "analog_bandwidth", "value": 1}], kind="software"),
                                   scope, self.d))


class JudgmentTest(unittest.TestCase):
    def setUp(self):
        self.result = support.compile_sample()

    def test_model_judges_only_open_cases_and_respects_caps(self):
        calls = []

        def complete(prompt, payload):
            calls.append((prompt, payload))
            self.assertLessEqual(len(prompt), 4000)
            self.assertLessEqual(len(json.dumps(payload, ensure_ascii=False).encode("utf-8")), 24000)
            return "```json\n" + json.dumps({"judgments": [
                {"key": case["key"], "verdict": "full", "reason": "Rise time headroom covers the bandwidth shortfall."}
                for case in payload["cases"]] + [{"key": "req-x::unknown", "verdict": "full", "reason": "ignored"}]}) + "\n```"

        result = support.compile_sample(complete=complete)
        model = result["model"]
        self.assertGreater(model["calls"], 0)
        self.assertLessEqual(model["calls"], 6)
        self.assertGreater(model["judged"], 0)
        for _, payload in calls:
            for case in payload["cases"]:
                self.assertIn(case["precheck"]["verdict"], ("partial", "none"))
        matches = {match["key"]: match for match in result["matches"]}
        judged = matches["req-sic-dpt::sx-500"]
        self.assertEqual((judged["verdict"], judged["judgedBy"]), ("full", "model"))
        self.assertEqual(matches["req-gate-timing::ipr-1000"]["verdict"], "partial", "another product line still needed")
        self.assertEqual(matches["req-sic-dpt::sx-2500"]["judgedBy"], "precheck")
        self.assertTrue(all(match["judgedBy"] == "precheck" for match in result["matches"] if not match["needsJudgment"]))
        mapping = result["compiled"]["files"]["products.json"]["mappings"]["req-sic-dpt::sx-500"]
        self.assertEqual((mapping["status"], mapping["reviewed"]), ("model", False))

    def test_model_failure_keeps_precheck(self):
        def complete(prompt, payload):
            raise RuntimeError("model-unavailable")

        result = support.compile_sample(complete=complete)
        self.assertEqual(result["model"]["calls"], 1)
        self.assertEqual(result["model"]["error"], "model-unavailable")
        self.assertTrue(all(match["judgedBy"] == "precheck" for match in result["matches"]))

    def test_call_budget(self):
        matches = [dict(match) for match in self.result["matches"]]
        stats = judge(matches, self.result["cards"], load_skills(Dictionary.load())[0], lambda prompt, payload: "{}", max_calls=1)
        self.assertEqual(stats["calls"], 1)
        self.assertEqual(stats["judged"], 0)
        self.assertEqual(stats["pending"], sum(1 for match in matches if match["needsJudgment"]))

    def test_parse_judgments(self):
        keys = {"a::b"}
        self.assertEqual(parse_judgments('{"judgments":[{"key":"a::b","verdict":"partial","reason":"x"}]}', keys),
                         {"a::b": {"verdict": "partial", "reason": "x"}})
        self.assertEqual(parse_judgments('{"judgments":[{"key":"a::b","verdict":"maybe"}]}', keys), {})
        self.assertEqual(parse_judgments("not json", keys), {})


if __name__ == "__main__":
    unittest.main()
