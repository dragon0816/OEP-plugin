# Knowledge dashboard plugin / 知識庫儀表板外掛

`community.knowledge-dashboard` 0.1.0 · [繁體中文](#繁體中文) · [English](#english)

## 繁體中文

把 OEP 知識庫審核過的卡片編譯成可分享的儀表板：應用 → 架構層級逐層點開，每層列出關鍵技術、量測需求、能滿足需求的產品與方案（附規格比對），以及該層的公司。設計依據是 [提案第 3 版](../../docs/proposals/knowledge-dashboard-plugin.md)。範例資料（800 VDC 供電）全部是虛構的。

### 現在就能做的（目前的 OEP 宿主）

1. 在 OEP「主功能 → 外掛 → 知識庫儀表板」選擇一個知識庫版本匯出檔（`kd.edition-export/v1` JSON），輸入草稿名稱，按「編譯儀表板」。
2. 外掛檢查卡片、依產品線的比對 Skill 先用程式比對規格，資料不足或只「部分符合」時請模型依 Skill 說明判斷（可關閉），再產生儀表板資料。
3. 新增或改變的產品對應送到草稿，在 OEP「審核」改成「已確認／改判／退回」後發佈。下次編譯以審核結果為準。
4. 編譯結果存在外掛工作區，並做一次部署演練（不連網）。

### 需要 OEP 宿主更新後才能做的

知識庫發佈新版本時自動編譯、直接讀取版本卡片、使用 OEP 憑證儲存的 Cloudflare 憑證實際部署。這些需要「OEP 宿主規則 ≥ 1.1.0（下一版，尚未發佈）」，需求列在 [`host-contract.next.json`](host-contract.next.json)，說明見 [設計說明](docs/design.md)。

### 在自己電腦試用範例

在 OEP-plugin 專案資料夾執行：

```powershell
python -B plugins/knowledge-dashboard/tools/kd.py build --edition plugins/knowledge-dashboard/samples/edition-2026-12.json --previous plugins/knowledge-dashboard/samples/edition-2026-11.json --out .tmp/kd-site
start .tmp/kd-site/index.html
python -B plugins/knowledge-dashboard/tools/kd.py deploy --site .tmp/kd-site --project kd-demo
```

第一行編譯範例並產生網站（離線也能開），第二行用瀏覽器打開，第三行顯示部署演練（不會連網、不需要憑證）。

### 新增產品線

在 `payload/matching-skills/` 新增一個資料夾，裡面放 `SKILL.md`（格式見 [比對 Skill 說明](docs/matching-skills.md)），執行 `python -B plugins/knowledge-dashboard/tools/kd.py validate-skills` 檢查，再重新打包。不需要改程式。

## English

Compiles reviewed OEP knowledge cards into a shareable dashboard: drill down from an application through its architecture levels; each level lists key technologies, measurement requirements, the products and solutions that meet them (with the spec comparison) and the companies working there. Design: [proposal version 3](../../docs/proposals/knowledge-dashboard-plugin.md). The 800 VDC sample data is fictional.

### What works on today's OEP host

1. Under **Main features → Plugins → Knowledge Dashboard**, choose an edition export file (`kd.edition-export/v1` JSON), enter a draft title and run **Compile dashboard**.
2. The worker validates the cards, prechecks requirement-to-product matches with each product line's matching Skill, optionally asks the model (through the host model broker) about partial or missing-data cases, and compiles the dashboard data.
3. New or changed mappings are proposed to the draft. In OEP **Review**, set each to confirmed, overridden (with a reason) or rejected, then publish. Reviewed mappings win in the next compile.
4. Compiled files stay in the plugin workspace and a deploy dry run is reported (no network access).

### What needs the next OEP host contract

Automatic compiles on `knowledge.edition.activated`, reading edition cards through the host, and live Cloudflare Pages deploys with credentials from OEP's credential store. These **require OEP host contract ≥ 1.1.0 (next, not released)**. The exact requirements are in [`host-contract.next.json`](host-contract.next.json); see [design](docs/design.md). All host calls live in `payload/kd_host.py`.

### Try the sample locally

From the repository root:

```powershell
python -B plugins/knowledge-dashboard/tools/kd.py build --edition plugins/knowledge-dashboard/samples/edition-2026-12.json --previous plugins/knowledge-dashboard/samples/edition-2026-11.json --out .tmp/kd-site
start .tmp/kd-site/index.html
python -B plugins/knowledge-dashboard/tools/kd.py deploy --site .tmp/kd-site --project kd-demo
```

`build` prints counts, the validation report, the change count and the number of mappings it would propose. The site opens offline. `deploy` without `--live` prints the request plan only.

### Files

| Path | Purpose |
| --- | --- |
| `manifest.json` | `oep.plugin/v1` manifest valid for today's host (worker, page, review type, events). |
| `host-contract.next.json` | Permissions, event subscription, RPC and credentials the next host contract must provide. Not packed. |
| `payload/schemas/` | JSON Schemas for the seven card types and shared definitions. |
| `payload/parameters.json` | Shared parameter dictionary: names, dimensions, canonical units, conversions, aliases. |
| `payload/matching-skills/<line>/SKILL.md` | One matching Skill per product line (`scope-like`, `probe-like` samples). |
| `payload/kd_*.py`, `payload/worker.py` | Worker modules: host adapter, cards, units, Skills, matching, compiler, site, deploy, review handoff. |
| `payload/dashboard/` | Static dashboard template (HTML, CSS, JS; zh-TW and en). |
| `samples/` | Two synthetic 800 VDC editions; `tools/make_samples.py` regenerates them. |
| `tools/kd.py` | Local build, deploy dry run and Skill check. |
| `tests/` | Python unit tests (SDK fake host) and a headless dashboard test (`dashboard.test.ts`). |
| `docs/` | [Cards](docs/cards.md), [matching Skills](docs/matching-skills.md), [deploy and Cloudflare Access](docs/deploy-cloudflare.md), [design and host contract](docs/design.md). |

### Checks

```powershell
npm run oep-plugin -- validate plugins/knowledge-dashboard
python -B -m unittest discover -s plugins/knowledge-dashboard/tests
node --test plugins/knowledge-dashboard/tests/dashboard.test.ts
npm run oep-plugin -- pack plugins/knowledge-dashboard
```

`npm test` at the repository root runs all of them except packing.
