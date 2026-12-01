# Getting started / 入門

## 繁體中文

1. 準備：Node.js 24、Python 3.12、Git。在專案資料夾執行 `npm ci`。
2. 確認版本：`npm run oep-plugin -- info` 會顯示 SDK 版本和適用的 OEP 版本範圍。你的 OEP 版本要在這個範圍內。
3. 選範本：只要一個按鈕執行工作，用 `templates/hello`；要把檔案內容整理成知識卡片送審，用 `templates/knowledge`。
4. 複製到 `plugins/<名稱>/`，在 `manifest.json` 改掉 `example.` 開頭的識別碼。外掛識別碼、元件、工作程序和事件都要用同一個開頭，例如 `myteam.tool`、`myteam.tool.page`。
5. 修改 `payload/` 裡的頁面文字（`en.json`、`zh-TW.json`）和 Python 程式。測試和範例資料放在 `tests/`、`samples/`，不要放進 `payload/`。
6. 測試 Python：`python -B -m unittest discover -s plugins/<名稱>/tests`。
7. 驗證與打包：`npm run oep-plugin -- validate plugins/<名稱>`、`npm run oep-plugin -- pack plugins/<名稱>`。
8. 到 OEP 安裝測試，見 [在 OEP 安裝測試](install-in-oep.md)。

## English

1. Prerequisites: Node.js 24, Python 3.12 and Git. Run `npm ci` in the repository root.
2. `npm run oep-plugin -- info` prints the SDK version and the OEP releases it matches. Your OEP release must be in that range.
3. Pick a template. `templates/hello` runs a worker from a button. `templates/knowledge` turns a selected file into knowledge cards for owner review.
4. Copy it to `plugins/<name>/` and replace every `example.` ID in `manifest.json`. The plugin ID prefixes all component IDs, worker IDs and event types (`myteam.tool`, `myteam.tool.page`, ...).
5. Edit the page strings (`payload/en.json`, `payload/zh-TW.json`) and the Python worker. Keep tests and samples in `tests/` and `samples/`, outside `payload/`.
6. Test the worker: `python -B -m unittest discover -s plugins/<name>/tests`. The tests use `sdk/python/oep_plugin_testing.py`, which applies your manifest's permissions and declared events.
7. `npm run oep-plugin -- validate plugins/<name>` and `npm run oep-plugin -- pack plugins/<name>`.
8. Install the package in a disposable OEP profile: [installing in OEP](install-in-oep.md).

### Using the SDK from another project

The SDK is not published to a registry yet. Use it from this repository through npm workspaces (`npm run oep-plugin -- ...`), or build a tarball and install it elsewhere:

```powershell
npm pack -w @oep/plugin-sdk          # builds sdk/dist and writes oep-plugin-sdk-0.2.0.tgz
npm install ..\OEP-plugin\oep-plugin-sdk-0.2.0.tgz
npx oep-plugin validate my-plugin
```

```ts
import { hostCompatibility, packPlugin, type HostParams, type PluginManifestSource } from '@oep/plugin-sdk';
```

### Asking an AI coding tool

Open this repository in Claude Code or Codex and say, for example:

> Read `skills/oep-plugin-developer/SKILL.md`. Copy `templates/hello` to `plugins/word-count` and make a bilingual OEP plugin with one button that counts the words of a selected text file and notifies me in the event mailbox. Use synthetic data, run the Python tests, validate and pack it, and list the permissions, events and the SHA-256.
