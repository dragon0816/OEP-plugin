# Knowledge dashboard plugin / 知識庫儀表板外掛

`community.knowledge-dashboard` 0.2.0 · OEP 1.0.37+ (1.x) · [繁體中文](#繁體中文) · [English](#english)

## 繁體中文

把 OEP 知識庫審核過的卡片編譯成可分享的儀表板：應用 → 架構層級逐層點開，每層列出關鍵技術、量測需求、能滿足需求的產品與方案（附規格比對），以及該層的公司。設計依據是 [提案第 3 版](../../docs/proposals/knowledge-dashboard-plugin.md)。範例資料（800 VDC 供電）全部是虛構的。

### 手動匯入檔案

1. 在 OEP「主功能 → 外掛 → 知識庫儀表板」選擇一個知識庫版本匯出檔（`kd.edition-export/v1` JSON），輸入草稿名稱，按「編譯儀表板」。
2. 外掛檢查卡片、依產品線的比對 Skill 先用程式比對規格，資料不足或只「部分符合」時請模型依 Skill 說明判斷（可關閉），再產生儀表板資料。
3. 新增或改變的產品對應送到草稿，在 OEP「審核」改成「已確認／改判／退回」後發佈。下次編譯以審核結果為準。
4. 編譯結果存在外掛工作區，部署預設採演練模式。

### 知識庫版本啟用時自動編譯

外掛會讀取啟用版本的卡片，並使用原卡片作為對應送審的證據。在外掛頁的「設定」可選擇要編譯的知識庫、是否使用模型，以及 Cloudflare Pages 的部署模式。實際部署會使用 OEP 憑證與 HTTPS 代理。詳見 [部署設定](docs/deploy-cloudflare.md)。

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

### Compile a file manually

1. Under **Main features → Plugins → Knowledge Dashboard**, choose an edition export file (`kd.edition-export/v1` JSON), enter a draft title and run **Compile dashboard**.
2. The worker validates the cards, prechecks requirement-to-product matches with each product line's matching Skill, optionally asks the model (through the host model broker) about partial or missing-data cases, and compiles the dashboard data.
3. New or changed mappings are proposed to the draft. In OEP **Review**, set each to confirmed, overridden (with a reason) or rejected, then publish. Reviewed mappings win in the next compile.
4. Compiled files stay in the plugin workspace. Deployment defaults to a dry run.

### Compile on edition activation

OEP starts the worker when a knowledge edition becomes active. The worker reads the edition and uses the compared cards as evidence for a new mapping review draft. In the plugin page's **Settings**, choose the knowledge bases, model options and deployment mode. Live Cloudflare Pages uploads use credentials provisioned in OEP and the host's network broker. See [deployment settings](docs/deploy-cloudflare.md).

### Try the sample locally

From the repository root:

```powershell
python -B plugins/knowledge-dashboard/tools/kd.py build --edition plugins/knowledge-dashboard/samples/edition-2026-12.json --previous plugins/knowledge-dashboard/samples/edition-2026-11.json --out .tmp/kd-site
start .tmp/kd-site/index.html
python -B plugins/knowledge-dashboard/tools/kd.py deploy --site .tmp/kd-site --project kd-demo
```

`build` prints counts, the validation report, the change count and the number of mappings it would propose. The site opens offline. `deploy` prints the request plan.

### Files

| Path | Purpose |
| --- | --- |
| `manifest.json` | Worker, page, review type, activation event and permissions for host contract 1.1.0. |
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
