# plugins

正式外掛放在這裡，每個外掛一個資料夾（例如 `plugins/word-count/`），結構與 `templates/` 相同：`manifest.json`、`payload/`、`tests/`。目前有 [`knowledge-dashboard`](knowledge-dashboard/README.md)（知識庫儀表板）。OEP 內建的 BI 知識庫外掛（`oep.bi-knowledge`）暫時留在 OEP 專案的 `plugins/bi-knowledge`，作為官方參考範例。

Real plugins go here, one folder per plugin (for example `plugins/word-count/`), laid out like the templates: `manifest.json`, `payload/`, `tests/`. Current plugins: [`knowledge-dashboard`](knowledge-dashboard/README.md). OEP's bundled BI knowledge plugin (`oep.bi-knowledge`) stays in the OEP repository under `plugins/bi-knowledge` as the official reference.

Before adding a plugin:

- Use your own publisher namespace, never `example.` or `oep.`.
- Synthetic data only. This repository is public.
- `npm run oep-plugin -- validate plugins/<name>` and the plugin's Python tests pass. `tests/plugins.test.ts` packs every plugin here and runs its `tests/` with the SDK fake host; Node tests in `plugins/<name>/tests/*.test.ts` run with `npm test`.
