# Manifest (oep.plugin/v1)

Start from `templates/hello/manifest.json` or `templates/knowledge/manifest.json`. The source manifest has no `files` field. The packer adds it from `payload/` with each file's relative `path`, byte `size` and lowercase `sha256`. The archive holds `manifest.json` and the `payload/` files. `manifest.sig` is reserved and has no effect. Unknown fields are rejected, including `$schema` and `signingKeyId`. For editor completion, map `manifest.json` to `sdk/schema/manifest.schema.json` in the editor settings (the repository's `.vscode/settings.json` already does this).

Required top-level fields: `format` (`oep.plugin/v1`), `id`, `version`, `publisher`, `oepCompatibility`, `permissions`, `components`. Optional: `name` (both `zh-TW` and `en`), `category` (`knowledge-building`, `workflow-automation`, `channels`, `dashboard`, `tools`), `events` (up to 16, see [events](events.md)). `publisher` is a self-declared label. `oepCompatibility` is a SemVer range of OEP releases you tested.

IDs: the plugin ID has two to four dot-separated lowercase segments such as `example.hello`, each starting with a letter and at most 30 characters. Component IDs, worker IDs and event types start with the exact plugin ID and a dot, then lowercase words joined by dots or hyphens. Every component ID is unique in the package. Keep IDs across releases. Bump the package version for any changed archive and the component version for changed behavior.

`components` must contain all eight arrays (`[]` when unused) and can add `intake`.

| Array | Fields | What OEP does |
| --- | --- | --- |
| `skills`, `workflows` | `id`, `version`, JSON `entry` | Shape check only. Import Skills and Workflows separately. Keep empty. |
| `pythonWorkers` | `id`, `version`, `.py` `entry`, optional `dependencies` (`{distribution, module}`), `timeoutMs` 1,000–600,000 (default 120,000) | Runs from a page action or intake rule in Windows isolation. Dependencies must already exist in the host Python. |
| `pages`, `panels` | `id`, `version`, JSON `entry`, `titleKey`, `strings` with `zh-TW` and `en` paths | Fixed declarative view. See [pages](pages.md). |
| `dataSchemas` | `id`, `version`, JSON `entry` | `{"fields": [...]}` is installed in the knowledge review store by `drafts.create`. |
| `reviewTypes` | `id`, `version`, `schema` (a declared data schema) | Lets a page action create a draft and a worker propose cards for owner review. Needs `review.submit`. |
| `collections` | `id`, `version`, `schema`, `uniqueKey`, `readScope`/`writeScope` = `plugin-workspace`, Boolean `requiresReview` | Metadata only. Needs `data.read` and `data.write`. |
| `intake` | `oep.plugin.intake/v1` rules | Routes Telegram, web, schedule or delegation input to a worker. Needs `permissions.intakeSources`, `approved-sources` and `worker.run`. |

Payload paths use ASCII letters, digits, `.`, `_` and `-`, separated by `/`, at most 200 characters, 80 per segment. No segment ends with a dot, uses a reserved Windows device name or is `auth.json`. Paths are unique ignoring case. Limits: archive 16 MiB, expanded 32 MiB, manifest and view JSON 128 KiB each, payload file 8 MiB, 256 files. A package with a Python worker cannot ship `.pyd .dll .exe .com .sys .ocx .so .dylib .whl .pyc .pth .zip` files or PE images.

All JSON is UTF-8 without a byte order mark and with unique keys. The full list of rules is in `sdk/schema/manifest.schema.json` (`x-oep-rules`) and `docs/manifest-reference.md` in the OEP-plugin repository.

Treat IDs, data schema bytes and versions, and review and collection declarations as a stable data contract. OEP refuses an upgrade that changes them (`migration-unsupported`). Rollback selects the previous verified package and keeps stored data. There are no migration hooks or plugin SQL. Test upgrades with synthetic data from the previous version, and escalate incompatible changes to the OEP maintainers before release.
