"""Hand mapping proposals to OEP's existing knowledge draft and review flow.

Each proposal becomes a mapping card (fields listed in review-schema.json, cardType "mapping",
reviewStatus "proposed"). The reviewer sets reviewStatus to confirmed, overridden (with a reason) or rejected
before publishing. The next compile reads the published mapping cards and they win over computed matches.

The current host stages a proposal only when every field value has a verbatim quote from the source the
job read. For mapping cards the evidence is the compared cards themselves, so each quote is the value when
it appears in the edition export, otherwise the requirement or product ID it was computed from.
"""

import datetime
import hashlib
import json
import re

MAX_PROPOSAL_BYTES = 24_000
MAX_BASIS_CHARS = 600
FIELDS = ("cardType", "id", "requirement", "product", "verdict", "basis", "reviewStatus", "judgedBy", "date", "reason")


def mapping_id(requirement, product):
    candidate = f"map-{requirement}-{product}"
    if len(candidate) <= 80 and re.fullmatch(r"[a-z0-9][a-z0-9-]*", candidate):
        return candidate
    digest = hashlib.sha256(f"{requirement}::{product}".encode("utf-8")).hexdigest()[:12]
    return f"map-{digest}"


def _quote(value, fallbacks, source_text):
    if value and value in source_text:
        return value
    for fallback in fallbacks:
        if fallback and fallback in source_text:
            return fallback
    return None


def proposal_card(match, source_text, today):
    evidence = (match["requirement"], match["product"])
    basis = match["basis"]
    if match.get("modelReason"):
        basis = f"{basis}. Model: {match['modelReason']}"
    if len(basis) > MAX_BASIS_CHARS:
        basis = basis[:MAX_BASIS_CHARS - 1] + "…"
    values = {
        "cardType": "mapping",
        "id": mapping_id(match["requirement"], match["product"]),
        "requirement": match["requirement"],
        "product": match["product"],
        "verdict": match["verdict"],
        "basis": basis,
        "reviewStatus": "proposed",
        "judgedBy": match["judgedBy"],
        "date": today,
    }
    fields = {}
    for key, value in values.items():
        quote = _quote(value, evidence if key != "product" else (match["product"],), source_text)
        if quote is None:
            return None
        fields[key] = {"value": value, "quote": quote}
    return {"title": f"{match['requirement']} × {match['product']}: {match['verdict']}", "fields": fields}


def _size(cards):
    return len(json.dumps({"cards": cards}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def build_proposal(matches, source_text, today=None):
    """Return (proposal or None, {"cards", "skipped", "deferred"})."""
    today = today or datetime.date.today().isoformat()
    ordered = sorted(matches, key=lambda match: (match["verdict"] != "full", match["key"]))
    cards, skipped = [], 0
    for match in ordered:
        card = proposal_card(match, source_text, today)
        if card is None:
            skipped += 1
            continue
        cards.append(card)
    total = len(cards)
    while cards and _size(cards) > MAX_PROPOSAL_BYTES:
        cards.pop()
    stats = {"cards": len(cards), "skipped": skipped, "deferred": total - len(cards)}
    if not cards:
        return None, stats
    return (cards[0] if len(cards) == 1 else {"cards": cards}), stats
