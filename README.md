# OEP-plugin

[繁體中文](#繁體中文) · [English](#english)

## 繁體中文

這是 OEP（OpenCode Engineer Platform）外掛的開發專案。外掛在這裡撰寫、驗證和打包，不需要 OEP 的原始碼。打包好的 `.oepplugin` 檔案再到 OEP 的「能力 → 外掛」安裝測試。

### 內容

| 資料夾 | 用途 |
| --- | --- |
| `sdk/` | `@oep/plugin-sdk`：manifest 型別與 JSON Schema、`oep-plugin validate` 與 `oep-plugin pack` 命令、宿主 RPC 方法清單、Python 測試替身。規則與 OEP 宿主相同。 |
| `templates/hello/` | 最小外掛：一個雙語頁面、一個按鈕、一個 Python 工作程序和一則事件通知。 |
| `templates/knowledge/` | 最小知識外掛：從選定的文字檔提出附原文證據的知識卡片，交給 OEP 既有的審核流程。 |
| `skills/oep-plugin-developer/` | 給 AI 開發工具（Claude Code、Codex 或 OEP 智能體）讀的外掛開發 Skill。 |
| `docs/` | 入門、manifest 參考、版本相容規則、如何在 OEP 安裝測試。 |
| `plugins/` | 正式外掛放這裡。`plugins/knowledge-dashboard` 把審核過的知識卡片編譯成架構／公司／產品儀表板（v0.2，需 OEP 1.0.37 以上的 1.x 版本）。 |

OEP 內建的 BI 知識庫外掛（`plugins/bi-knowledge`）目前仍留在 OEP 專案，作為官方參考範例，暫不搬過來。

### 五個步驟做出第一個外掛

1. 安裝 Node.js 24 和 Python 3.12，下載這個專案後在專案資料夾執行 `npm ci`。
2. 複製範本：把 `templates/hello` 複製成 `plugins/我的外掛`，修改 `manifest.json` 裡的識別碼（例如 `myteam.tool`）及所有元件名稱。
3. 檢查：`npm run oep-plugin -- validate plugins/我的外掛`。有問題時會指出哪個欄位不符合規則。
4. 打包：`npm run oep-plugin -- pack plugins/我的外掛`，會產生 `dist/…-unsigned-dev.oepplugin` 並列出檔案指紋（SHA-256）。
5. 在測試用的 OEP 開啟「能力 → 外掛」，選擇剛才的檔案，確認權限後安裝，到「主功能 → 外掛」試用。詳見 [在 OEP 安裝測試](docs/install-in-oep.md)。

想請 AI 幫忙開發時，請它先讀 `skills/oep-plugin-developer/SKILL.md`。所有範例資料都是虛構的；這是公開專案，請勿放入公司資料、內部網址或密碼。

### 文件

- [入門](docs/getting-started.md)
- [Manifest 參考](docs/manifest-reference.md)
- [版本與相容規則](docs/host-compatibility.md)
- [在 OEP 安裝測試](docs/install-in-oep.md)
- [技術決策紀錄](docs/DECISIONS.md)

## English

This repository is the authoring home for OEP (OpenCode Engineer Platform) plugins. Build, validate and pack a plugin here without the OEP source tree, then install the `.oepplugin` file in OEP under **Capabilities → Plugins** to try it.

### Contents

| Folder | Purpose |
| --- | --- |
| `sdk/` | `@oep/plugin-sdk`: manifest types and JSON Schema, the `oep-plugin validate` and `oep-plugin pack` CLI, the host RPC method list with typed requests and responses, and a Python test double. Same rules and archive format as the OEP host. |
| `templates/hello/` | Smallest plugin: a bilingual page, a button, a Python worker and an event notification. |
| `templates/knowledge/` | Minimal knowledge plugin: proposes evidence-backed cards from a selected text file through OEP's existing review flow. |
| `skills/oep-plugin-developer/` | The developer Skill for AI coding tools (Claude Code, Codex or an OEP assistant). |
| `docs/` | Getting started, manifest reference, versioning rules, installing in OEP. |
| `plugins/` | Real plugins. `plugins/knowledge-dashboard` compiles reviewed knowledge cards into an architecture, company and product dashboard (v0.2, requires OEP 1.0.37 or a later 1.x release). |

OEP's bundled BI knowledge plugin (`plugins/bi-knowledge`) stays in the OEP repository for now as the official reference.

### Five steps

1. Install Node.js 24 and Python 3.12, clone this repository and run `npm ci`.
2. Copy `templates/hello` to `plugins/my-plugin` and change the plugin ID (for example `myteam.tool`) and every component ID in `manifest.json`.
3. `npm run oep-plugin -- validate plugins/my-plugin` — reports the exact field that breaks a rule.
4. `npm run oep-plugin -- pack plugins/my-plugin` — writes `dist/<id>-<version>-unsigned-dev.oepplugin` and prints its SHA-256.
5. In a test OEP profile open **Capabilities → Plugins**, choose the file, confirm the permissions, and try it under **Main features → Plugins**. See [installing in OEP](docs/install-in-oep.md).

`npm test` runs the SDK, template and plugin tests. `npm run lint` and `npm run typecheck` run the other checks. CI runs all three on Windows. All examples use synthetic data. This repository is public: never commit company data, internal addresses or credentials.

### Documentation

- [Getting started](docs/getting-started.md)
- [Manifest reference](docs/manifest-reference.md)
- [Host compatibility and versioning](docs/host-compatibility.md)
- [Installing a packed plugin in OEP](docs/install-in-oep.md)
- [Decisions](docs/DECISIONS.md)
