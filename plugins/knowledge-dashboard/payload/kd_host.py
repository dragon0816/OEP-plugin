"""OEP 1.1 host adapters for the dashboard worker and manual export reader."""

import base64
import json
import os
import re

EVENT_EDITION_ACTIVATED = "knowledge.edition.activated"
EVENT_FIELDS = ("knowledgeBaseId", "name", "type", "editionId", "kind", "createdAt", "cardCount")
RPC_LIST_EDITIONS = "knowledge.editions.list"
RPC_LIST_CARDS = "knowledge.cards.list"
CREDENTIAL_ENV_PREFIX = "OEP_CREDENTIAL_"
CARD_PAGE_SIZE = 200
MAX_CARD_PAGES = 100
EXPORT_FORMAT = "kd.edition-export/v1"


class HostContractError(RuntimeError):
    """A required host response or provisioned credential is unavailable."""


class TriggerError(ValueError):
    """The job input is not a known trigger."""


def parse_trigger(request):
    """Return {"mode": "event" | "manual", "edition": {...} | None, "draft": id | None, "options": {...}}."""
    request = request if isinstance(request, dict) else {}
    options = request.get("options") if isinstance(request.get("options"), dict) else {}
    draft = request.get("draft") if isinstance(request.get("draft"), str) else None
    event = request.get("event")
    if event is not None:
        if not isinstance(event, dict) or event.get("type") != EVENT_EDITION_ACTIVATED:
            raise TriggerError("only knowledge.edition.activated events are handled")
        payload = event.get("payload")
        if not isinstance(payload, dict):
            raise TriggerError("the event has no payload")
        missing = [field for field in EVENT_FIELDS if field not in payload]
        if missing:
            raise TriggerError("the event payload is missing " + ", ".join(missing))
        if not isinstance(payload["editionId"], str) or not payload["editionId"]:
            raise TriggerError("editionId must be text")
        if not isinstance(payload["cardCount"], int) or isinstance(payload["cardCount"], bool) or payload["cardCount"] < 0:
            raise TriggerError("cardCount must be a whole number")
        return {"mode": "event", "edition": {field: payload[field] for field in EVENT_FIELDS}, "draft": draft,
                "options": options}
    return {"mode": "manual", "edition": None, "draft": draft, "options": options}


def list_editions(call):
    """Return the active editions readable by this plugin."""
    return call(RPC_LIST_EDITIONS)["editions"]


def read_edition_cards(call, edition_id, page_size=CARD_PAGE_SIZE):
    """Page through an active edition's cards."""
    cards, cursor = [], None
    for _ in range(MAX_CARD_PAGES):
        params = {"editionId": edition_id, "limit": page_size}
        if cursor:
            params["cursor"] = cursor
        page = call(RPC_LIST_CARDS, **params)
        if not isinstance(page, dict) or not isinstance(page.get("cards"), list):
            raise HostContractError(f"{RPC_LIST_CARDS} returned an unexpected shape")
        cards.extend(page["cards"])
        cursor = page.get("nextCursor")
        if cursor is None:
            return cards
    raise HostContractError(f"the edition exceeded {MAX_CARD_PAGES} card pages")


def read_export(data):
    """Read an edition export file (the manual path). Returns (edition, cards)."""
    try:
        document = json.loads(data.decode("utf-8-sig") if isinstance(data, bytes) else data)
    except (UnicodeDecodeError, ValueError) as error:
        raise TriggerError("the selected file is not UTF-8 JSON") from error
    if isinstance(document, list):
        return {}, document
    if not isinstance(document, dict) or not isinstance(document.get("cards"), list):
        raise TriggerError(f"the selected file must be a {EXPORT_FORMAT} document with a cards list")
    edition = document.get("edition") if isinstance(document.get("edition"), dict) else {}
    return {field: edition.get(field) for field in EVENT_FIELDS if field in edition}, document["cards"]


def credential_env_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"(?!oep-)[a-z][a-z0-9-]{0,62}", name):
        raise ValueError("a credential name is lowercase letters, digits and hyphens")
    return CREDENTIAL_ENV_PREFIX + name.upper().replace("-", "_")


def credential(name, environ=None):
    """Return a credential value that the host injected into the worker environment.

    The value never comes from the repository, the manifest, the job input or the plugin workspace.
    """
    environ = os.environ if environ is None else environ
    value = environ.get(credential_env_name(name), "")
    if not value.strip():
        raise HostContractError(f"credential {name!r} is unavailable in the OEP worker environment")
    return value.strip()


def has_credential(name, environ=None):
    environ = os.environ if environ is None else environ
    return bool(environ.get(credential_env_name(name), "").strip())


def network_request(call, method, url, headers, body=None):
    """Send an HTTPS request through the worker broker and decode the response body."""
    params = {"url": url, "method": method, "headers": headers}
    if body is not None:
        params["bodyBase64"] = base64.b64encode(body).decode("ascii")
    result = call("network.request", **params)
    return result["status"], base64.b64decode(result["bodyBase64"], validate=True)
