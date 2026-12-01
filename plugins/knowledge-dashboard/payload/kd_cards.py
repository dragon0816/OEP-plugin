"""Turn OEP knowledge cards into typed dashboard cards and check them against the card schemas.

OEP stores a card as {id, type, key, title, version, fields}. Dashboard cards are recognized by
`type` (for example "company", or "dashboard.company") or by fields.cardType. The stable dashboard ID
is fields.id, else the card key, else the OEP card ID. Field values that arrive as text from the
review store (for example a JSON list of specs) are decoded to the type the schema expects.
"""

import json

from kd_schema import CARD_KINDS

PREFIXES = ("dashboard.", "kd.", "dashboard/", "kd/")


def issue(level, code, card, message):
    return {"level": level, "code": code, "card": card, "message": message}


def card_kind(raw):
    fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
    kind = fields.get("cardType") or raw.get("type") or ""
    if not isinstance(kind, str):
        return None
    for prefix in PREFIXES:
        if kind.startswith(prefix):
            kind = kind[len(prefix):]
    return kind if kind in CARD_KINDS else None


def _unwrap(value):
    if isinstance(value, dict) and "value" in value and set(value) <= {"value", "quote", "state", "provenance"}:
        return value["value"]
    return value


def _coerce(value, types):
    if not isinstance(value, str) or "string" in types:
        return value
    text = value.strip()
    if ("array" in types or "object" in types) and text[:1] in "[{":
        try:
            return json.loads(text)
        except ValueError:
            return value
    if "integer" in types or "number" in types:
        try:
            number = float(text)
        except ValueError:
            return value
        return int(number) if "integer" in types and number.is_integer() else number
    if "null" in types and text in ("", "null"):
        return None
    return value


class CardSet:
    """Validated cards grouped by kind: cards[kind][id] = fields."""

    def __init__(self):
        self.cards = {kind: {} for kind in CARD_KINDS}
        self.raw = {kind: {} for kind in CARD_KINDS}
        self.issues = []
        self.ignored = 0

    def __getitem__(self, kind):
        return self.cards[kind]

    def count(self):
        return sum(len(group) for group in self.cards.values())


def normalize(raw, validator):
    """Return (kind, fields) for a dashboard card, or (None, None) for other cards."""
    kind = card_kind(raw)
    if kind is None:
        return None, None
    source = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
    types = validator.property_types(kind)
    fields = {}
    for key, value in source.items():
        if key == "cardType":
            continue
        value = _unwrap(value)
        fields[key] = _coerce(value, types.get(key, {"string"}))
    if "id" not in fields:
        stable = raw.get("key") or raw.get("id")
        if stable is not None:
            fields["id"] = str(stable)
    if "name" in types and "name" not in fields and raw.get("title"):
        fields["name"] = raw["title"]
    return kind, fields


def load_cards(raw_cards, validator):
    result = CardSet()
    for index, raw in enumerate(raw_cards):
        if not isinstance(raw, dict):
            result.ignored += 1
            continue
        kind, fields = normalize(raw, validator)
        if kind is None:
            result.ignored += 1
            continue
        card_id = fields.get("id")
        label = card_id if isinstance(card_id, str) else f"{kind}#{index + 1}"
        if not isinstance(card_id, str) or not card_id:
            result.issues.append(issue("error", "missing-id", label, f"a {kind} card has no id"))
            continue
        errors = validator.validate_card(kind, fields)
        if errors:
            for message in errors[:8]:
                result.issues.append(issue("error", "schema", card_id, f"{kind}: {message}"))
            continue
        if card_id in result.cards[kind]:
            result.issues.append(issue("error", "duplicate-id", card_id, f"two {kind} cards use the id {card_id}"))
            continue
        result.cards[kind][card_id] = fields
        result.raw[kind][card_id] = raw
    return result


def text(value, language="en"):
    """Pick a language from a text field ({"en", "zh-TW"} or plain text)."""
    if isinstance(value, dict):
        return value.get(language) or value.get("en") or next(iter(value.values()), "")
    return "" if value is None else str(value)
