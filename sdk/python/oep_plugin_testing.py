"""Test double for the `oep_plugin` module that OEP injects into a plugin worker.

Use it in unit tests of a worker's `run(request)` with synthetic data. It follows the
host's permission checks for the generic RPC surface (oep.plugin/v1) closely enough to
catch a missing permission or an undeclared event early. It does not prove isolation:
always finish with an install test in a disposable OEP profile.

    from oep_plugin_testing import FakeHost

    host = FakeHost.from_manifest("templates/hello/manifest.json")
    with host.installed():
        result = worker.run({})
    assert host.events[0]["type"] == "example.hello.greeting"
"""

import base64
import binascii
import contextlib
import hashlib
import json
import os
import re
import sys
import types
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch


ACTIVATION = "knowledge.edition.activated"
DATA_LIMIT = 128 * 1024
EVIDENCE_LIMIT = 1024 * 1024
NETWORK_REQUEST_LIMIT = 8 * 1024 * 1024
NETWORK_RESPONSE_LIMIT = 512 * 1024
SENSITIVE_KEY = re.compile(r"password|passphrase|secret|client[_-]?secret|api[_-]?key|authorization|"
                           r"credentials?|(?:(?:access|refresh|session|bot)[_-]?)?token", re.I)
SENSITIVE_TEXT = re.compile(r"\b(?:bearer|basic)\s+(?!\[redacted\])\S+|"
                            r"\b(?:password|api[_ -]?key|secret[_ -]?value|(?:access|refresh|bot)[_ -]?token)"
                            r"\s*[:=]\s*(?!\[redacted\])\S+", re.I)
RESTRICTED_HEADER = re.compile(r"host|connection|content-length|transfer-encoding|upgrade|expect|trailer|te|"
                               r"via|forwarded|accept-encoding|keep-alive|proxy-.*|x-forwarded-.*", re.I)


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _decode(value):
    try:
        if isinstance(value, str):
            decoded = base64.b64decode(value, validate=True)
            if base64.b64encode(decoded).decode("ascii") == value:
                return decoded
    except (ValueError, binascii.Error):
        pass
    raise BrokerError("runtime-input")


class BrokerError(Exception):
    """A safe OEP broker error code, as the host raises it."""


class FakeHost:
    def __init__(self, manifest, sources=None, model_reply=None, *, editions=(), network_reply=None,
                 credentials=None, settings_pages=()):
        self.manifest = manifest
        self.permissions = manifest["permissions"]
        self.sources = {}
        self.data = {}
        self.events = []
        self.progress_values = []
        self.drafts = {}
        self.review_fields = {}
        self.proposals = []
        self.model_calls = []
        self.calls = []
        self.model_reply = model_reply
        self.editions = {entry["edition"]["editionId"]: entry for entry in editions}
        self.network_reply = network_reply
        self.credentials = credentials or {}
        self.settings_pages = set(settings_pages)
        self._writes = 0
        for name, content in (sources or {}).items():
            self.add_source(name, content)

    @classmethod
    def from_manifest(cls, path, **options):
        path = Path(path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if "settings_pages" not in options:
            options["settings_pages"] = [
                page["id"] for page in manifest["components"]["pages"]
                if json.loads((path.parent / "payload" / page["entry"]).read_text(encoding="utf-8")).get("settings") is True
            ]
        host = cls(manifest, **options)
        schemas = {item["id"]: item["entry"] for item in manifest["components"]["dataSchemas"]}
        host.review_fields = {
            item["id"]: json.loads((path.parent / "payload" / schemas[item["schema"]]).read_text(encoding="utf-8"))["fields"]
            for item in manifest["components"]["reviewTypes"]
        }
        return host

    def add_source(self, name, content, confidential=False):
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        source_id = str(uuid.uuid4())
        self.sources[source_id] = {"id": source_id, "name": name, "sha256": hashlib.sha256(data).hexdigest(),
                                   "confidential": confidential, "bytes": data}
        return source_id

    def _allow(self, operation):
        if operation not in self.permissions["operations"]:
            raise BrokerError("runtime-forbidden")

    def _describe(self, source):
        return {key: value for key, value in source.items() if key != "bytes"} | {"size": len(source["bytes"])}

    def _in_scope(self, edition):
        patterns = self.permissions.get("knowledgeBases")
        base = edition["knowledgeBaseId"]
        return patterns is None or any(base.startswith(pattern[:-1]) if pattern.endswith("*") else base == pattern
                                       for pattern in patterns)

    def _edition(self, edition_id):
        if not isinstance(edition_id, str) or not re.fullmatch(r"[a-f0-9]{64}", edition_id):
            raise BrokerError("runtime-input")
        entry = self.editions.get(edition_id)
        if entry is None or not self._in_scope(entry["edition"]):
            raise BrokerError("runtime-forbidden")
        return entry

    def _knowledge_call(self, method, params):
        self._allow("knowledge.read")
        if method == "knowledge.editions.list":
            if params:
                raise BrokerError("runtime-input")
            return {"editions": [entry["edition"] for entry in self.editions.values() if self._in_scope(entry["edition"])]}
        if method != "knowledge.cards.list":
            raise BrokerError("runtime-forbidden")
        limit = params.get("limit", 50)
        if set(params) - {"editionId", "limit", "cursor"} or type(limit) is not int or not 1 <= limit <= 500:
            raise BrokerError("runtime-input")
        edition_id = params.get("editionId")
        entry = self._edition(edition_id)
        offset = 0
        if "cursor" in params:
            cursor = params["cursor"]
            if not isinstance(cursor, str) or not re.fullmatch(re.escape(edition_id) + r"\.[1-9][0-9]{0,5}", cursor):
                raise BrokerError("runtime-input")
            offset = int(cursor.split(".")[1])
        cards, size = [], 0
        for card in entry["cards"][offset:offset + limit]:
            card_size = len(_json(card).encode("utf-8"))
            if cards and size + card_size > 4 * 1024 * 1024:
                break
            if card_size > 16 * 1024 * 1024:
                raise BrokerError("runtime-input")
            cards.append(card)
            size += card_size
        next_offset = offset + len(cards)
        return {"cards": cards, "nextCursor": f"{edition_id}.{next_offset}" if next_offset < len(entry["cards"]) else None}

    def _edition_evidence(self, params):
        self._allow("knowledge.read")
        ids = params.get("cardIds")
        if ("source" in params or not isinstance(ids, list) or not 1 <= len(ids) <= 48 or
                not all(isinstance(card_id, str) and card_id for card_id in ids) or len(set(ids)) != len(ids)):
            raise BrokerError("runtime-input")
        entry = self._edition(params.get("editionId"))
        cards = {card["id"]: card for card in entry["cards"]}
        if any(card_id not in cards for card_id in ids):
            raise BrokerError("runtime-forbidden")
        metadata = {key: entry["edition"][key] for key in ("editionId", "knowledgeBaseId")}
        metadata["revision"] = entry.get("revision", "synthetic")
        evidence = "\n".join([_json(metadata), *(_json(cards[card_id]) for card_id in ids)])
        if len(evidence.encode("utf-8")) > EVIDENCE_LIMIT:
            raise BrokerError("runtime-input")
        return evidence

    def _network_request(self, params):
        hosts = self.permissions.get("outboundHosts")
        if not hosts:
            raise BrokerError("runtime-forbidden")
        url, method, headers = params.get("url"), params.get("method", "GET"), params.get("headers", {})
        if (set(params) - {"url", "method", "headers", "bodyBase64"} or
                not isinstance(url, str) or len(url) > 4096 or not url.startswith("https://") or
                re.search(r"[\x00-\x20\x7f\\]", url) or method not in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE")):
            raise BrokerError("runtime-input")
        try:
            target = urlsplit(url)
            allowed = (target.hostname in hosts and target.port in (None, 443) and "#" not in url and
                       target.username is None and target.password is None)
        except ValueError:
            allowed = False
        if not allowed:
            raise BrokerError("runtime-forbidden")
        if (not isinstance(headers, dict) or len(headers) > 32 or len(_json(headers).encode("utf-8")) > 16 * 1024 or
                len({name.lower() for name in headers}) != len(headers) or
                any(not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]+", name, re.I) or RESTRICTED_HEADER.fullmatch(name) or
                    not isinstance(value, str) or re.search(r"[^\t\x20-\x7e\x80-\xff]", value)
                    for name, value in headers.items())):
            raise BrokerError("runtime-input")
        if "bodyBase64" in params and (method in ("GET", "HEAD") or len(_decode(params["bodyBase64"])) > NETWORK_REQUEST_LIMIT):
            raise BrokerError("runtime-input")
        if self.network_reply is None:
            raise BrokerError("network-failed")
        reply = self.network_reply(params)
        if 300 <= reply["status"] < 400 or len(_decode(reply["bodyBase64"])) > NETWORK_RESPONSE_LIMIT:
            raise BrokerError("network-failed")
        return reply

    def _safe_settings(self, value, depth=0):
        if depth > 16:
            return False
        if isinstance(value, str):
            return not SENSITIVE_TEXT.search(value) and not any(item and item in value for item in self.credentials.values())
        if isinstance(value, list):
            return all(self._safe_settings(item, depth + 1) for item in value)
        if isinstance(value, dict):
            return all(not SENSITIVE_KEY.fullmatch(key) and self._safe_settings(key, depth + 1) and
                       self._safe_settings(item, depth + 1) for key, item in value.items())
        return True

    def page_call(self, page, method, /, **params):
        """Call a page RPC with a grant for the supplied page ID."""
        self.calls.append((method, params))
        if method.startswith("knowledge."):
            if not any(item["id"] == page for item in self.manifest["components"]["pages"]):
                raise BrokerError("runtime-forbidden")
            return self._knowledge_call(method, params)
        if method not in ("settings.read", "settings.write") or page not in self.settings_pages:
            raise BrokerError("runtime-forbidden")
        self._allow("data.read")
        self._allow("data.write")
        reading = method == "settings.read"
        if set(params) != (set() if reading else {"settings"}):
            raise BrokerError("runtime-input")
        value = json.loads(self.data.get("settings.json", b"{}")) if reading else params["settings"]
        if not isinstance(value, dict) or not self._safe_settings(value):
            raise BrokerError("runtime-input")
        if not reading:
            data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if len(data) > DATA_LIMIT:
                raise BrokerError("runtime-input")
            self.data["settings.json"] = data
        return {"settings": value}

    def activation_input(self, edition_id):
        """Create the worker input for a subscribed host activation."""
        for event in self.manifest.get("events", []):
            if event["type"] == ACTIVATION and event["handler"]["kind"] == "worker":
                entry = self.editions.get(edition_id)
                if entry is not None:
                    return {"event": {"type": ACTIVATION, "payload": dict(entry["edition"])}}
        raise BrokerError("event-undeclared")

    def call(self, rpc_method=None, /, **params):
        method = params.pop("method") if rpc_method is None else rpc_method
        self.calls.append((method, params))
        if method.startswith("knowledge."):
            return self._knowledge_call(method, params)
        if method == "network.request":
            return self._network_request(params)
        if method in ("sources.list", "sources.read"):
            if self.permissions["sourceBroker"] != "approved-sources":
                raise BrokerError("runtime-forbidden")
            if method == "sources.list":
                return [self._describe(source) for source in self.sources.values()]
            source = self.sources.get(params.get("id"))
            if source is None:
                raise BrokerError("runtime-forbidden")
            return self._describe(source) | {"base64": base64.b64encode(source["bytes"]).decode("ascii")}
        if method == "data.read":
            self._allow("data.read")
            if params.get("path") not in self.data:
                raise BrokerError("operation-failed")
            return {"base64": base64.b64encode(self.data[params["path"]]).decode("ascii")}
        if method == "data.write":
            self._allow("data.write")
            self._writes += 1
            data = base64.b64decode(params["base64"], validate=True)
            if self._writes > 32 or len(data) > 128 * 1024:
                raise BrokerError("runtime-busy" if self._writes > 32 else "runtime-input")
            self.data[params["path"]] = data
            return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if method == "progress.emit":
            self._allow("progress.emit")
            percent = params.get("percent")
            last = self.progress_values[-1] if self.progress_values else 0
            if not isinstance(percent, int) or isinstance(percent, bool) or percent < last or percent > 99:
                raise BrokerError("runtime-input")
            self.progress_values.append(percent)
            return None
        if method == "event.post":
            declared = {event["type"] for event in self.manifest.get("events", [])}
            if set(params) != {"type", "payload"} or not isinstance(params["payload"], dict):
                raise BrokerError("event-input")
            if params["type"] == ACTIVATION or params["type"] not in declared:
                raise BrokerError("event-undeclared")
            if len(json.dumps(params["payload"], ensure_ascii=False).encode("utf-8")) > 8 * 1024:
                raise BrokerError("event-input")
            self.events.append({"type": params["type"], "payload": params["payload"]})
            return {"id": str(uuid.uuid4()), "state": "pending"}
        if method == "models.complete":
            if self.permissions["modelBroker"] != "approved-gateway" or len(self.model_calls) >= 8:
                raise BrokerError("runtime-forbidden")
            self.model_calls.append(params)
            if self.model_reply is None:
                raise BrokerError("model-unavailable")
            return {"content": self.model_reply(params) if callable(self.model_reply) else self.model_reply}
        if method == "drafts.create":
            self._allow("review.submit")
            types_ = {item["id"] for item in self.manifest["components"]["reviewTypes"]}
            if params.get("reviewType") not in types_:
                raise BrokerError("runtime-forbidden")
            draft = {"id": str(uuid.uuid4()), "title": params["title"], "reviewType": params["reviewType"]}
            self.drafts[draft["id"]] = draft
            return draft
        if method == "reviews.propose":
            self._allow("review.submit")
            if self.proposals or params.get("draft") not in self.drafts:
                raise BrokerError("runtime-forbidden")
            proposal = params.get("proposal")
            if len(_json(proposal).encode("utf-8")) > 24_000:
                raise BrokerError("runtime-input")
            if "editionId" in params or "cardIds" in params:
                evidence = self._edition_evidence(params)
            else:
                source = self.sources.get(params.get("source"))
                if source is None:
                    raise BrokerError("runtime-forbidden")
                evidence = source["bytes"].decode("utf-8")
            review_type = self.drafts[params["draft"]]["reviewType"]
            self._check_evidence(proposal, evidence, self.review_fields.get(review_type))
            self.proposals.append(params)
            return {"queued": True}
        raise BrokerError("runtime-forbidden")

    @staticmethod
    def _check_evidence(proposal, text, required=None):
        """Mirror the host's review staging: each field value needs a verbatim quote from the source."""
        cards = proposal.get("cards") if isinstance(proposal, dict) and "cards" in proposal else [proposal]
        if not 1 <= len(cards) <= 24:
            raise BrokerError("proposal-evidence")
        for card in cards:
            if not isinstance(card, dict) or not str(card.get("title", "")).strip():
                raise BrokerError("proposal-evidence")
            fields = card.get("fields", {})
            for key in (fields if required is None else required):
                entry = fields.get(key, {})
                quote, value = entry.get("quote"), entry.get("value")
                if (not isinstance(value, str) or not value.strip() or not isinstance(quote, str) or
                        not quote.strip() or len(quote) > 4000 or quote not in text):
                    raise BrokerError("proposal-evidence")

    def module(self):
        api = types.ModuleType("oep_plugin")
        api.call = self.call
        api.BrokerError = BrokerError
        api.progress = lambda percent: self.call("progress.emit", percent=percent)
        api.post_event = lambda event_type, payload: self.call("event.post", type=event_type, payload=payload)
        api.read_source = lambda id: base64.b64decode(self.call("sources.read", id=id)["base64"])
        api.read_data = lambda path: base64.b64decode(self.call("data.read", path=path)["base64"])
        api.write_data = lambda path, data: self.call(
            "data.write", path=path, base64=base64.b64encode(data).decode("ascii"))
        return api

    @contextlib.contextmanager
    def installed(self):
        """Install this host as `oep_plugin` for the duration of a test."""
        previous = sys.modules.get("oep_plugin")
        sys.modules["oep_plugin"] = self.module()
        try:
            with patch.dict(os.environ):
                for name in self.permissions.get("credentialNames", []):
                    key = "OEP_CREDENTIAL_" + name.upper().replace("-", "_")
                    os.environ.pop(key, None)
                    if name in self.credentials:
                        os.environ[key] = self.credentials[name]
                yield self
        finally:
            if previous is None:
                sys.modules.pop("oep_plugin", None)
            else:
                sys.modules["oep_plugin"] = previous


def load_worker(path):
    """Load a worker file the way the host does (run_path) and return its namespace."""
    import runpy
    return runpy.run_path(str(path), run_name="oep_plugin_worker")
