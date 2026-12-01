# Controlled Python worker

Ship Python source under `payload/`. Expose `run(request)` and return one JSON value with finite numbers. OEP runs the verified package in Windows AppContainer isolation under a supervised Job, through its own bootstrap. You write the function; the host owns the transport. Prefer the standard library. For a dependency, declare its distribution and import module; OEP stages it from its own Python 3.12 environment. Packages cannot run pip or ship wheels, compiled files or executables.

```python
def run(request):
    from oep_plugin import progress
    progress(50)
    return {"message": "Hello from a synthetic OEP plugin."}
```

Import `oep_plugin` inside `run`. OEP injects `call(rpc_method, /, **params)`, `BrokerError`, `progress(percent)`, `read_source(id)`, `read_data(path)`, `write_data(path, data)` and `post_event(event_type, payload)`. The method contract is in [permissions and RPC](permissions.md) and `sdk/src/rpc.ts`.

What a page action sends: `jobs.start` with `{"worker": ..., "sources": [...], "input": {...}}`. A plain action sends empty input and no sources. An action with a `reviewType` first creates a draft and sends `{"draft": "<id>"}`. An intake rule sends `{"format": "oep.plugin.intake/v1"...}` with `kind`, `source` and `settings` (see `docs/manifest-reference.md`).

Knowledge handoff (`templates/knowledge`): read the selected source, build cards as `{"title": ..., "fields": {"<field>": {"value": ..., "quote": ...}}}` with the fields of your data schema, and call `reviews.propose` once with one card or `{"cards": [...]}` (up to 24, for a new draft). Each `quote` must appear verbatim in the source. OEP stages the review after the job succeeds and returns its ID in the job update.

For edition-backed review, call `drafts.create` when needed and pass `editionId` and `cardIds` to `reviews.propose`. For outbound HTTPS, pass the RPC name positionally, for example `call("network.request", url=url, method="POST", bodyBase64=body)`. OEP checks the manifest's `outboundHosts`. Declared credentials are available as `OEP_CREDENTIAL_<UPPER_SNAKE_NAME>` in the worker environment.

Limits: job input 32,000 bytes, standard transport frame 256 KiB, 512 calls per job, progress 0–99 (OEP sets 100). The bootstrap discards stdout and tracebacks; failures surface as a fixed error code. Use the broker for HTTPS and keep credential values out of job results, events and stored data. Do not change the bootstrap or isolation to make a plugin run. A unit test of a pure function does not prove the sandbox; finish with an install test in a disposable OEP profile.
