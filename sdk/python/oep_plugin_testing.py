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
import contextlib
import hashlib
import json
import sys
import types
import uuid
from pathlib import Path


class BrokerError(Exception):
    """A safe OEP broker error code, as the host raises it."""


class FakeHost:
    def __init__(self, manifest, sources=None, model_reply=None):
        self.manifest = manifest
        self.permissions = manifest["permissions"]
        self.sources = {}
        self.data = {}
        self.events = []
        self.progress_values = []
        self.drafts = {}
        self.proposals = []
        self.model_calls = []
        self.calls = []
        self.model_reply = model_reply
        self._writes = 0
        for name, content in (sources or {}).items():
            self.add_source(name, content)

    @classmethod
    def from_manifest(cls, path, **options):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), **options)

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

    def call(self, method, **params):
        self.calls.append((method, params))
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
            if params["type"] not in declared:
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
            if self.proposals or params.get("source") not in self.sources or params.get("draft") not in self.drafts:
                raise BrokerError("runtime-forbidden")
            proposal = params.get("proposal")
            if len(json.dumps(proposal).encode("utf-8")) > 24_000:
                raise BrokerError("runtime-input")
            self._check_evidence(proposal, self.sources[params["source"]]["bytes"].decode("utf-8"))
            self.proposals.append(params)
            return {"queued": True}
        raise BrokerError("runtime-forbidden")

    @staticmethod
    def _check_evidence(proposal, text):
        """Mirror the host's review staging: each field value needs a verbatim quote from the source."""
        cards = proposal.get("cards") if isinstance(proposal, dict) and "cards" in proposal else [proposal]
        for card in cards:
            if not isinstance(card, dict) or not str(card.get("title", "")).strip():
                raise BrokerError("proposal-evidence")
            for entry in card.get("fields", {}).values():
                if not str(entry.get("value", "")).strip() or not entry.get("quote") or entry["quote"] not in text:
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
