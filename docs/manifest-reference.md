# Manifest reference (oep.plugin/v1)

The machine-readable form is [`sdk/schema/manifest.schema.json`](../sdk/schema/manifest.schema.json) and the TypeScript form is `PluginManifestSource` in [`sdk/src/manifest.ts`](../sdk/src/manifest.ts). `oep-plugin validate` applies every rule below, the same rules as the OEP host parser. 簡短中文說明見各節第一句。

## Files in a plugin folder

```text
my-plugin/
  manifest.json        no "files" field; the packer adds it
  payload/             everything that ships: pages, catalogs, schemas, Python
  tests/  samples/     not packed
```

The `.oepplugin` archive is a ZIP with `manifest.json` (the source manifest plus `files`) and `payload/<path>` entries, stored without compression and with a fixed timestamp, so the same folder always gives the same SHA-256. `manifest.sig` is reserved and has no effect.

`files` lists every payload file as `{ "path", "size", "sha256" }`. OEP checks each file's size and SHA-256 and that the archive holds nothing else.

## Top level / 最外層欄位

| Field | Required | Rule |
| --- | --- | --- |
| `format` | yes | `oep.plugin/v1` |
| `id` | yes | 2–4 dot-separated lowercase segments, each starting with a letter, ≤ 30 characters: `example.hello` |
| `version` | yes | SemVer 2.0 such as `1.0.0`. A changed archive needs a new version. |
| `publisher` | yes | Self-declared label, ≤ 160 characters |
| `oepCompatibility` | yes | SemVer range of OEP releases you tested, such as `>=1.0.37 <2.0.0` |
| `permissions` | yes | See below |
| `components` | yes | All eight arrays, `[]` when unused; optional `intake` |
| `name` | no | `{ "zh-TW": "...", "en": "..." }`, each ≤ 160 characters. Default: the ID |
| `category` | no | `knowledge-building`, `workflow-automation`, `channels`, `dashboard`, `tools` |
| `events` | no | Up to 16 event declarations |

Text values are non-blank, without control or invisible format characters. JSON is UTF-8 without a byte order mark, and no object repeats a key. Unknown fields are rejected (including `$schema`).

Component IDs, worker IDs and custom event types start with the plugin ID and a dot, then lowercase words joined by `.` or `-`: `example.hello.greet`. Component IDs are unique across all arrays.

## Permissions / 權限

| Field | Values |
| --- | --- |
| `operations` | Unique subset of `data.read`, `data.write`, `worker.run`, `review.submit`, `publish.request`, `progress.emit`, `knowledge.read`, `credentials.use` |
| `dataScope` | `none` or `plugin-workspace` (needed by `data.*`) |
| `workers` | Every Python worker ID exactly once. `worker.run` is requested exactly when this list is not empty. |
| `modelBroker` | `none` or `approved-gateway` |
| `sourceBroker` | `none` or `approved-sources` |
| `intakeSources` | Optional subset of `telegram`, `web`, `schedule`, `delegation` |
| `knowledgeBases` | With `knowledge.read`, up to 32 exact IDs or prefixes ending in `*`. Omit to read every active base. |
| `credentialNames` | 1–16 unique lowercase names using letters, digits and hyphens, up to 63 characters. Requires `credentials.use` and `worker.run`. The prefix `oep-` is reserved. |
| `outboundHosts` | 1–32 unique, exact lowercase HTTPS hostnames. Requires `worker.run`. |

What each permission unlocks at run time is in [`sdk/src/rpc.ts`](../sdk/src/rpc.ts) (`hostMethods`) and the Skill's [permissions reference](../skills/oep-plugin-developer/references/permissions.md).

## Components / 元件

| Array | Entry fields | Notes |
| --- | --- | --- |
| `skills`, `workflows` | `id`, `version`, `entry` (`.json` object) | Validated only. Keep empty and import Skills and Workflows through OEP Capabilities. |
| `pythonWorkers` | `id`, `version`, `entry` (`.py`), optional `dependencies` `[{distribution, module}]` (≤ 16), `timeoutMs` 1000–600000 | Default timeout 120000 ms. Dependencies come from the OEP host's Python. |
| `dataSchemas` | `id`, `version`, `entry` (`.json` object) | For review types: `{"fields": ["term", "definition"]}` |
| `pages`, `panels` | `id`, `version`, `entry` (`.json`), `titleKey`, `strings: {"zh-TW", "en"}` (`.json`) | See pages below |
| `reviewTypes` | `id`, `version`, `schema` | `schema` names a declared data schema; needs `review.submit` |
| `collections` | `id`, `version`, `schema`, `uniqueKey`, `readScope`, `writeScope` (`plugin-workspace`), `requiresReview` | Metadata only; needs `data.read` and `data.write` |
| `intake` | intake rules (≤ 16) | See intake below |

Each array holds at most 32 entries. Entry paths must name a file under `payload/`.

### Pages and panels / 頁面與面板

```json
{ "format": "oep.plugin.page/v1", "paragraphs": ["page.instructions"],
  "actions": [{ "worker": "example.hello.greet", "labelKey": "action.run" }] }
```

Up to 16 paragraph keys and 8 actions. Only pages have actions. An action names a listed worker and optionally a declared `panel` and `reviewType`. Each locale catalog is a JSON object with exactly the view's title key, paragraph keys and action label keys (≤ 2000 characters each). Keys are lowercase words joined by `.` or `-`. A `sourceBroker: approved-sources` plugin gets a file selector; a `reviewType` action adds a draft-title field and passes `{"draft": "<id>"}` to the worker.

On OEP 1.0.37 and later 1.x releases, a page with `settings: true`, `data.read` and `data.write` displays the JSON settings editor. It uses `settings.read` and `settings.write`; workers read the resulting `settings.json` with `data.read`. Keep credentials in OEP's credential store.

### Data schemas and review types / 資料格式與審核類型

`drafts.create` installs the schema's `fields` (≤ 100 unique keys) for a new draft in OEP's knowledge review store. The worker proposes cards whose `fields` use those keys, with a verbatim `quote` for each value. Submit either an owner-selected `source` or `editionId` and 1–48 unique `cardIds` from an active edition. Edition evidence requires `knowledge.read`. Keep schema IDs, versions and bytes unchanged across upgrades: OEP refuses an upgrade that changes a declared data contract (`migration-unsupported`).

### Events / 事件

```json
{ "type": "example.hello.greeting", "description": { "en": "...", "zh-TW": "..." }, "importance": "normal",
  "handler": { "kind": "owner" } }
```

`importance` is `normal` or `important`. `handler` is one of `{"kind":"owner"}`, `{"kind":"assistant","assistantId":"main"}`, `{"kind":"skill","assistantId":"main","skill":"example-skill"}`, `{"kind":"workflow","assistantId":"main","workflow":"namespace/name@1.0.0"}`. Assistant, Skill and workflow handlers can declare up to 32 effects: `files`, `workbook`, `workflow:<sha256>`, `mcp:<sha256>`. Types are unique. A worker posts a JSON object ≤ 8 KiB with `post_event`.

To run on an active knowledge edition, declare the host event `knowledge.edition.activated` with `{"kind":"worker","worker":"example.hello.greet"}`. Name a worker in `permissions.workers`. The worker receives `{"event":{"type":"knowledge.edition.activated","payload":{...}}}`. Only OEP posts this event.

### Intake rules / 收件規則

```json
{ "format": "oep.plugin.intake/v1", "id": "example.glossary.inbox",
  "description": { "en": "Glossary file", "zh-TW": "詞彙檔" },
  "sources": [{ "type": "web", "page": "example.glossary.page" }],
  "match": { "kinds": ["file"], "extensions": [".txt"], "mimeTypes": ["text/plain"], "maxBytes": 65536 },
  "handler": { "worker": "example.glossary.extract" } }
```

Sources: `web` (a declared page), `telegram` (`assistant`, optional `account` `telegram-...`), `delegation` (`assistant`), `schedule`. Each type must be in `permissions.intakeSources`. The plugin needs `sourceBroker: approved-sources` and `worker.run`, and the handler worker must be listed. `match.kinds` is a subset of `url`, `file`, `text`; `schemes` (`http`/`https`) and `hosts` need `url`; `extensions` and `mimeTypes` need `file`; `maxBytes` ≤ 8 MiB. Optional `settings` (≤ 12, `{key, label, required, default}`), `priority` (−1000 to 1000) and `default` (Boolean). The `bi` assistant and pipeline are reserved for OEP's BI plugin. The worker receives `{"format":"oep.plugin.intake.work/v1","kind":...,"source":...,"settings":{...}}`.

## Payload rules and limits / 檔案規則與上限

- Paths: ASCII letters, digits, `.`, `_`, `-`, separated by `/`; ≤ 200 characters, ≤ 80 per segment; no segment ending with `.`, no reserved Windows names (`con`, `prn`, `aux`, `nul`, `com1`…, `lpt1`…), no `auth.json`; unique ignoring case. No links or junctions.
- Archive ≤ 16 MiB, expanded ≤ 32 MiB, ≤ 256 payload files, each ≤ 8 MiB, manifest and each view or catalog JSON ≤ 128 KiB.
- A package with Python workers ships no `.pyd .dll .exe .com .sys .ocx .so .dylib .whl .pyc .pth .zip` files or PE images. Run Python tests with `-B`.
