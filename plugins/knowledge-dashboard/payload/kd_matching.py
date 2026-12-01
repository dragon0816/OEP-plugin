"""Match measurement requirements to products with the per-product-line matching Skills.

1. Precheck (deterministic): for every requirement parameter that the product line's Skill maps, convert
   both values to the Skill's unit and apply the rule with its margin. Per parameter the result is full,
   partial (meets without headroom, or above the partial floor), none, or missing (no spec value).
2. Verdict: any none -> none; every parameter full -> full; otherwise partial. Parameters the Skill does not
   map cap the verdict at partial (another product line is needed for them).
3. Model judgment (optional): cases with partial or missing parameters go to the host model broker with the
   Skill body as guidance. The model may only set full, partial or none for those cases, never for others.
Every result is a proposal. OEP review decides.
"""

import json
import math

from kd_cards import text
from kd_units import UnitError

VERDICTS = ("full", "partial", "none")
SYMBOL = {">=": "≥", "<=": "≤"}
MODEL_INPUT_BYTES = 20_000
MODEL_PROMPT_CHARS = 4_000
DEFAULT_MODEL_CALLS = 6


def mapping_key(requirement_id, product_id):
    return f"{requirement_id}::{product_id}"


def _fmt(number):
    if number is None:
        return "?"
    if isinstance(number, float) and number.is_integer():
        number = int(number)
    if isinstance(number, float):
        return f"{number:.4g}"
    return str(number)


def _spec(product, field):
    for entry in product.get("specs", []):
        if entry.get("parameter") == field:
            return entry
    return None


def _number(entry, keys):
    for key in keys:
        value = entry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            return float(value)
    return None


def _convert(dictionary, parameter, value, unit, target):
    if value is None:
        return None
    return dictionary.convert(value, unit, target, parameter)


def compare(rule, requirement_entry, spec_entry, dictionary):
    """Compare one requirement parameter with one product spec under a Skill rule."""
    parameter = requirement_entry["parameter"]
    unit = rule["unit"]
    kind = rule["rule"]
    margin, floor = rule["margin"], rule["partialFloor"]
    row = {"parameter": parameter, "spec": rule["spec"], "rule": kind, "unit": unit or "", "margin": margin,
           "required": "", "offered": "", "result": "missing", "note": ""}
    if kind in ("includes", "equals") and dictionary.is_categorical(parameter):
        needed = requirement_entry.get("values") or ([requirement_entry["value"]] if "value" in requirement_entry else [])
        row["required"] = ", ".join(map(str, needed))
        if spec_entry is None:
            row["note"] = "no spec value"
            return row
        offered = spec_entry.get("values") or ([spec_entry["value"]] if "value" in spec_entry else [])
        row["offered"] = ", ".join(map(str, offered))
        have = {str(item).strip().lower() for item in offered}
        hits = [item for item in needed if str(item).strip().lower() in have]
        if not needed:
            row["note"] = "requirement lists no values"
        elif len(hits) == len(needed):
            row["result"] = "full"
        elif hits:
            row["result"] = "partial"
            row["note"] = f"covers {len(hits)} of {len(needed)}"
        else:
            row["result"] = "none"
        return row
    try:
        req_unit = requirement_entry.get("unit")
        if kind == ">=":
            need = _convert(dictionary, parameter, _number(requirement_entry, ("min", "value")), req_unit, unit)
            row["required"] = f"≥ {_fmt(need)} {unit}"
            if need is None:
                row["note"] = "requirement has no minimum"
                return row
            if spec_entry is None:
                row["note"] = "no spec value"
                return row
            have = _convert(dictionary, parameter, _number(spec_entry, ("value", "max")), spec_entry.get("unit"), unit)
            row["offered"] = f"{_fmt(have)} {unit}"
            if have is None:
                row["note"] = "spec has no number"
                return row
            target = need * margin
            row["result"] = "full" if have >= target else "partial" if have >= need * floor else "none"
            if margin != 1:
                row["note"] = f"full at ≥ {_fmt(target)} {unit} ({_fmt(margin)} × {_fmt(need)})"
            return row
        if kind == "<=":
            need = _convert(dictionary, parameter, _number(requirement_entry, ("max", "value")), req_unit, unit)
            row["required"] = f"≤ {_fmt(need)} {unit}"
            if need is None:
                row["note"] = "requirement has no maximum"
                return row
            if spec_entry is None:
                row["note"] = "no spec value"
                return row
            have = _convert(dictionary, parameter, _number(spec_entry, ("value", "min")), spec_entry.get("unit"), unit)
            row["offered"] = f"{_fmt(have)} {unit}"
            if have is None:
                row["note"] = "spec has no number"
                return row
            target = need / margin
            row["result"] = "full" if have <= target else "partial" if have <= need / floor else "none"
            if margin != 1:
                row["note"] = f"full at ≤ {_fmt(target)} {unit} ({_fmt(need)} ÷ {_fmt(margin)})"
            return row
        if kind == "range-contains":
            low = _convert(dictionary, parameter, _number(requirement_entry, ("min",)), req_unit, unit)
            high = _convert(dictionary, parameter, _number(requirement_entry, ("max",)), req_unit, unit)
            if low is None and high is None:
                value = _convert(dictionary, parameter, _number(requirement_entry, ("value",)), req_unit, unit)
                low = high = value
            row["required"] = f"{_fmt(low) if low is not None else '…'} to {_fmt(high) if high is not None else '…'} {unit}"
            if low is None and high is None:
                row["note"] = "requirement has no range"
                return row
            if spec_entry is None:
                row["note"] = "no spec value"
                return row
            s_unit = spec_entry.get("unit")
            s_low = _convert(dictionary, parameter, _number(spec_entry, ("min",)), s_unit, unit)
            s_high = _convert(dictionary, parameter, _number(spec_entry, ("max",)), s_unit, unit)
            row["offered"] = f"{_fmt(s_low)} to {_fmt(s_high)} {unit}"
            if (low is not None and s_low is None) or (high is not None and s_high is None):
                row["note"] = "spec range is incomplete"
                return row

            def covers(lo, hi):
                return (lo is None or s_low <= lo) and (hi is None or s_high >= hi)

            grow = margin - 1
            wide = (None if low is None else low - grow * abs(low), None if high is None else high + grow * abs(high))
            narrow = (None if low is None else low * floor, None if high is None else high * floor)
            if covers(*wide):
                row["result"] = "full"
            elif covers(*narrow):
                row["result"] = "partial"
                row["note"] = "covers the range without headroom"
            else:
                span_low = low if low is not None else s_low
                span_high = high if high is not None else s_high
                overlap = max(0.0, min(span_high, s_high) - max(span_low, s_low))
                share = overlap / (span_high - span_low) if span_high > span_low else 0.0
                row["result"] = "partial" if share >= 0.5 else "none"
                row["note"] = f"covers {round(share * 100)} % of the range"
            if margin != 1 and row["result"] == "full":
                row["note"] = f"covers the range with {_fmt(round(grow * 100, 2))} % headroom"
            return row
        if kind == "equals":
            need = requirement_entry.get("value")
            row["required"] = f"= {need} {unit}"
            if spec_entry is None or "value" not in spec_entry:
                row["note"] = "no spec value"
                return row
            have = spec_entry["value"]
            if isinstance(need, (int, float)) and isinstance(have, (int, float)):
                need = _convert(dictionary, parameter, float(need), req_unit, unit)
                have = _convert(dictionary, parameter, float(have), spec_entry.get("unit"), unit)
                row["result"] = "full" if math.isclose(need, have, rel_tol=1e-9) else "none"
            else:
                row["result"] = "full" if str(need).strip().lower() == str(have).strip().lower() else "none"
            row["offered"] = f"{_fmt(have)} {unit}"
            return row
    except UnitError as error:
        row["result"] = "missing"
        row["note"] = f"unit problem: {error}"
        return row
    row["note"] = f"unsupported rule {kind}"
    return row


def precheck(requirement, product, skill, dictionary):
    """Return a match result, or None when the Skill maps none of the requirement's parameters."""
    if product.get("productLine") != skill.product_line or product.get("type") not in skill.product_types:
        return None
    rows, outside = [], []
    for entry in requirement.get("parameters", []):
        rule = skill.rule_for(entry["parameter"])
        if rule is None:
            outside.append(entry["parameter"])
            continue
        rows.append(compare(rule, entry, _spec(product, rule["spec"]), dictionary))
    if not rows or all(row["note"] == "no spec value" for row in rows):
        # The product has none of the compared specs: this product line does not address the requirement.
        return None
    results = [row["result"] for row in rows]
    if all(result == "missing" for result in results):
        verdict, needs = "none", True
    elif "none" in results:
        verdict, needs = "none", False
    elif all(result == "full" for result in results) and not outside:
        verdict, needs = "full", False
    else:
        verdict = "partial"
        needs = any(result in ("partial", "missing") for result in results)
    return {
        "key": mapping_key(requirement["id"], product["id"]),
        "requirement": requirement["id"],
        "product": product["id"],
        "productLine": skill.product_line,
        "skill": f"{skill.name}@{skill.version}",
        "verdict": verdict,
        "precheck": verdict,
        "needsJudgment": needs,
        "judgedBy": "precheck",
        "complementary": outside,
        "params": rows,
        "basis": basis(rows, outside),
    }


def basis(rows, outside=()):
    parts = []
    for row in rows:
        detail = f"{row['parameter']}: {row['offered'] or 'no data'} vs {row['required']} -> {row['result']}"
        if row["note"]:
            detail += f" ({row['note']})"
        parts.append(detail)
    if outside:
        parts.append("needs another product line for " + ", ".join(outside))
    return "; ".join(parts)


def match_all(cards, skills, dictionary):
    """Precheck every requirement against every product that has a matching Skill."""
    results = []
    for requirement in sorted(cards["requirement"].values(), key=lambda card: card["id"]):
        for product in sorted(cards["product"].values(), key=lambda card: card["id"]):
            skill = skills.get(product.get("productLine"))
            if skill is None:
                continue
            result = precheck(requirement, product, skill, dictionary)
            if result:
                results.append(result)
    return results


# ---- Model judgment -------------------------------------------------------------------------

def _prompt(skill):
    head = (f"You review whether products of the product line \"{skill.product_line}\" meet measurement requirements. "
            "Each case in the input already has a program precheck. Follow the guidance below, decide full, partial or "
            "none for every case, and give one sentence naming the parameters you weighed. Reply with JSON only: "
            "{\"judgments\": [{\"key\": \"<case key>\", \"verdict\": \"full|partial|none\", \"reason\": \"...\"}]}.\n\n"
            "Guidance:\n")
    return (head + skill.body)[:MODEL_PROMPT_CHARS]


def _case(result, requirement, product):
    return {
        "key": result["key"],
        "requirement": {"id": requirement["id"], "name": text(requirement.get("name")),
                        "parameters": requirement.get("parameters", []), "standard": requirement.get("standard", "")},
        "product": {"id": product["id"], "name": text(product.get("name")), "type": product.get("type"),
                    "specs": product.get("specs", [])},
        "precheck": {"verdict": result["precheck"], "params": result["params"],
                     "needsAnotherProductLine": result["complementary"]},
    }


def _chunks(cases):
    chunk = []
    for case in cases:
        candidate = chunk + [case]
        if chunk and len(json.dumps({"cases": candidate}, ensure_ascii=False).encode("utf-8")) > MODEL_INPUT_BYTES:
            yield chunk
            chunk = [case]
        else:
            chunk = candidate
    if chunk:
        yield chunk


def parse_judgments(content, keys):
    """Read the model's JSON reply. Unknown keys and invalid verdicts are dropped."""
    body = content.strip()
    if body.startswith("```"):
        body = body.strip("`")
        body = body[body.find("{"):] if "{" in body else body
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        data = json.loads(body[start:end + 1])
    except ValueError:
        return {}
    found = {}
    for item in data.get("judgments", []) if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        key, verdict, reason = item.get("key"), item.get("verdict"), item.get("reason", "")
        if key in keys and verdict in VERDICTS and isinstance(reason, str):
            found[key] = {"verdict": verdict, "reason": reason.strip()[:500]}
    return found


def judge(results, cards, skills, complete, max_calls=DEFAULT_MODEL_CALLS):
    """Ask the model about partial or missing cases. `complete(prompt, input)` returns the reply text."""
    stats = {"calls": 0, "judged": 0, "pending": 0, "error": None}
    by_line = {}
    for result in results:
        if result["needsJudgment"]:
            by_line.setdefault(result["productLine"], []).append(result)
    for line, items in sorted(by_line.items()):
        skill = skills[line]
        if skill.model == "off":
            stats["pending"] += len(items)
            continue
        selected = items[:skill.max_cases]
        stats["pending"] += len(items) - len(selected)
        index = {item["key"]: item for item in selected}
        cases = [_case(item, cards["requirement"][item["requirement"]], cards["product"][item["product"]])
                 for item in selected]
        for chunk in _chunks(cases):
            if stats["error"] or stats["calls"] >= max_calls:
                stats["pending"] += len(chunk)
                continue
            stats["calls"] += 1
            try:
                content = complete(_prompt(skill), {"cases": chunk})
            except Exception as error:  # noqa: BLE001 - the broker raises its own error type
                stats["error"] = str(error) or type(error).__name__
                stats["pending"] += len(chunk)
                continue
            judgments = parse_judgments(content, {case["key"] for case in chunk})
            for case in chunk:
                item = index[case["key"]]
                judgment = judgments.get(case["key"])
                if judgment is None:
                    stats["pending"] += 1
                    continue
                verdict = judgment["verdict"]
                if verdict == "full" and item["complementary"]:
                    verdict = "partial"
                item["verdict"] = verdict
                item["judgedBy"] = "model"
                item["modelReason"] = judgment["reason"]
                stats["judged"] += 1
    return stats
