"""Hand mapping proposals to OEP's existing knowledge draft and review flow.

Each proposal becomes a mapping card (fields listed in review-schema.json, cardType "mapping",
reviewStatus "proposed"). The reviewer sets reviewStatus to confirmed, overridden (with a reason) or rejected
before publishing. The next compile reads the published mapping cards and they win over computed matches.

The host verifies a verbatim quote for every field. Edition-backed proposals cite IDs in the
selected requirement and product cards. File-backed proposals quote the selected export.
"""

import datetime
import hashlib
import json
import re

MAX_PROPOSAL_BYTES = 24_000
MAX_PROPOSAL_CARDS = 24
# Leave room for the host's edition metadata line and JSON serialization differences.
MAX_EVIDENCE_BYTES = 1024 * 1024 - 4096
MAX_BASIS_CHARS = 600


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


def proposal_card(match, source_text, today, *, edition=False):
    evidence = (match["requirement"], match["product"])
    if edition:
        evidence = tuple(json.dumps(identifier) for identifier in evidence)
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
        "reason": "Pending owner review",
    }
    fields = {}
    for key, value in values.items():
        fallbacks = evidence if key != "product" else evidence[1:]
        quote = _quote(None if edition else value, fallbacks, source_text)
        if quote is None:
            return None
        fields[key] = {"value": value, "quote": quote}
    return {"title": f"{match['requirement']} × {match['product']}: {match['verdict']}", "fields": fields}


def _size(cards):
    return len(json.dumps({"cards": cards}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def build_proposal(matches, source_text, today=None, *, cards=None):
    """Return a proposal, its stats and the IDs to submit as edition evidence."""
    today = today or datetime.date.today().isoformat()
    ordered = sorted(matches, key=lambda match: (match["verdict"] != "full", match["key"]))
    proposals, evidence, size = [], {}, 0
    skipped = deferred = 0
    for match in ordered:
        needed = {}
        if cards is not None:
            requirement = cards.raw["requirement"][match["requirement"]]
            product = cards.raw["product"][match["product"]]
            if not requirement.get("id") or not product.get("id"):
                skipped += 1
                continue
            needed = {card["id"]: json.dumps(card, ensure_ascii=False, separators=(",", ":"))
                      for card in (requirement, product)}
            source_text = "\n".join(needed.values())
        card = proposal_card(match, source_text, today, edition=cards is not None)
        if card is None:
            skipped += 1
            continue
        new_evidence = {identifier: line for identifier, line in needed.items() if identifier not in evidence}
        added_bytes = sum(len(line.encode("utf-8")) + 1 for line in new_evidence.values())
        if (len(proposals) == MAX_PROPOSAL_CARDS or _size([*proposals, card]) > MAX_PROPOSAL_BYTES or
                size + added_bytes > MAX_EVIDENCE_BYTES):
            deferred += 1
            continue
        proposals.append(card)
        evidence.update(new_evidence)
        size += added_bytes
    stats = {"cards": len(proposals), "skipped": skipped, "deferred": deferred}
    proposal = proposals[0] if len(proposals) == 1 else {"cards": proposals} if proposals else None
    return proposal, stats, list(evidence)
