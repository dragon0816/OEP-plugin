"""The only module that knows the OEP host contract this plugin expects.

Two contracts are involved:

- Current host (oep.plugin/v1, contract 1.0.x): the owner runs the page action with an edition export file
  selected. The worker reads it with the source broker, keeps compiled files in the plugin workspace and
  hands mapping proposals to the knowledge review flow. No network access, no credentials.
- Next host (requires OEP host contract >= 1.1.0, not released yet; see host-contract.next.json):
  * event `knowledge.edition.activated` with {knowledgeBaseId, name, type, editionId, kind, createdAt, cardCount}
    starts the worker with {"event": {"type": ..., "payload": {...}}};
  * RPC `knowledge.editions.list` lists editions this plugin may read and `knowledge.cards.list` pages through
    an edition's cards (operation `knowledge.read`);
  * credentials referenced by name are injected into the worker environment (operation `credentials.use`);
  * outbound HTTPS only to the hosts the manifest declares.

The method names, parameters and environment variable naming below are this plugin's proposal. If the host
change lands with other names, adjust the constants and the three readers here; nothing else imports the
host directly.
"""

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
REQUIRED_HOST_CONTRACT = ">=1.1.0"


class HostContractError(RuntimeError):
    """The running OEP host does not offer a capability from the next host contract."""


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


def _forbidden(error):
    return str(error) in ("runtime-forbidden", "operation-failed") or "forbidden" in str(error)


def list_editions(call):
    """Editions this plugin may read (next host contract)."""
    try:
        result = call(RPC_LIST_EDITIONS)
    except Exception as error:  # noqa: BLE001 - BrokerError comes from the injected module
        if _forbidden(error):
            raise HostContractError(f"{RPC_LIST_EDITIONS} needs OEP host contract {REQUIRED_HOST_CONTRACT}") from error
        raise
    editions = result.get("editions") if isinstance(result, dict) else result
    return [item for item in editions or [] if isinstance(item, dict)]


def read_edition_cards(call, edition_id, page_size=CARD_PAGE_SIZE):
    """Page through an edition's cards (next host contract)."""
    cards, cursor = [], None
    for _ in range(MAX_CARD_PAGES):
        params = {"editionId": edition_id, "limit": page_size}
        if cursor:
            params["cursor"] = cursor
        try:
            page = call(RPC_LIST_CARDS, **params)
        except Exception as error:  # noqa: BLE001
            if _forbidden(error):
                raise HostContractError(f"{RPC_LIST_CARDS} needs OEP host contract {REQUIRED_HOST_CONTRACT}") from error
            raise
        if not isinstance(page, dict) or not isinstance(page.get("cards"), list):
            raise HostContractError(f"{RPC_LIST_CARDS} returned an unexpected shape")
        cards.extend(page["cards"])
        cursor = page.get("nextCursor")
        if not cursor:
            return cards
    raise HostContractError(f"the edition has more than {MAX_CARD_PAGES * page_size} cards")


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
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", name):
        raise ValueError("a credential name is lowercase letters, digits and hyphens")
    return CREDENTIAL_ENV_PREFIX + name.upper().replace("-", "_")


def credential(name, environ=None):
    """Return a credential value that the host injected into the worker environment (next host contract).

    The value never comes from the repository, the manifest, the job input or the plugin workspace.
    """
    environ = os.environ if environ is None else environ
    value = environ.get(credential_env_name(name), "")
    if not value.strip():
        raise HostContractError(f"credential {name!r} is not available; it needs OEP host contract "
                                f"{REQUIRED_HOST_CONTRACT} and the owner must grant it")
    return value.strip()


def has_credential(name, environ=None):
    environ = os.environ if environ is None else environ
    return bool(environ.get(credential_env_name(name), "").strip())
