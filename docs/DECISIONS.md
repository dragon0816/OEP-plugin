# Decisions

Append new entries; do not rewrite old ones.

## 2026-12-02 · Knowledge dashboard plugin v0.1

**Context.** Proposal version 3 (`docs/proposals/knowledge-dashboard-plugin.md`) asks for a plugin that compiles reviewed knowledge cards into a shareable architecture / company / product dashboard. The OEP host change that adds the edition event, the knowledge read RPC and named credentials is being built in parallel.

**Decisions.**

1. **Keep `manifest.json` valid for today's host; put next-contract needs in `host-contract.next.json`.** The SDK and host reject unknown operations and fields, so declaring `knowledge.read`, `credentials.use` or outbound hosts in the manifest would break `validate` and installation. Rejected: adding them to the manifest now (unpackable), or extending the SDK ahead of the host (SDK and host would disagree).
2. **One host adapter module (`payload/kd_host.py`).** All proposed names (event, RPC methods, credential environment variables) live there so the plugin follows whatever the host change ships. Rejected: calling the host from each module.
3. **Manual path works today.** The page action reads an owner-selected edition export file, so the whole chain (compile, review handoff, dry-run deploy) can be installed and tried before the host change.
4. **Matching Skills are payload files, not assistant Skills.** `payload/matching-skills/<line>/SKILL.md` with a YAML-subset frontmatter parsed by the worker (no third-party parser). The manifest `skills` array stays empty, as the SDK requires. Rejected: a JSON rules file (less readable for product owners) and PyYAML (a worker dependency for one file).
5. **Deterministic precheck first, model only for partial or missing cases, review always last.** The model cannot upgrade a case that needs another product line, and every result is a proposal until OEP review confirms it.
6. **Static, offline dashboard with data embedded in `data.js`.** It opens from a local file and from Cloudflare Pages with a strict CSP and no CDN. Rejected: fetching JSON at runtime (fails on `file://`) and a framework build step.
7. **Cloudflare Pages Direct Upload from Python with credentials by name.** Dry run is the default and the only tested path; live upload is unverified until it runs against a test project.

## Host contract 1.1.0 and Knowledge Dashboard 0.2.0

The SDK mirrors the host rules in OEP 1.0.37 and later 1.x releases. The dashboard declares activation, edition reads and named credentials in its manifest. It submits mapping reviews against the active edition or an owner-selected file. The plugin page saves settings, and the worker uses the OEP network broker for live uploads.
