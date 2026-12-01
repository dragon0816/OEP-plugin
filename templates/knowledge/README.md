# Knowledge plugin template

最小的知識外掛：擁有者在外掛頁選一個文字檔並輸入草稿名稱，Python 工作程序把每行「詞彙: 說明」整理成知識卡片，附上原文引用作為證據，交給 OEP 既有的「審核」流程。擁有者核准前不會發布任何內容。範例資料全部是虛構的。

A minimal knowledge plugin. The owner chooses a text file on the plugin page and enters a draft title. The Python worker turns each `Term: definition` line into a knowledge card with verbatim quotes as evidence and hands it to OEP's existing review flow. Nothing is published until the owner approves it. All sample data is synthetic.

## How the handoff works

1. The page action names `reviewType: example.glossary.review`, so OEP shows a draft-title field and a file selector (the plugin requests `sourceBroker: approved-sources`).
2. When the owner runs the action, OEP calls `drafts.create` and starts the worker with `{"draft": "<draft id>"}` and the selected file.
3. The worker reads the file with `read_source`, builds cards whose `fields` match `payload/schema.json`, and calls `reviews.propose` once.
4. After the job succeeds, OEP stages the proposal. Every field `quote` must appear verbatim in the file, or the review is rejected (`proposal-evidence`).
5. The owner opens the review link, approves and publishes through OEP. The plugin cannot publish by itself; `publish.request` only returns the review status and route.

| File | Purpose |
| --- | --- |
| `manifest.json` | `example.glossary`: worker, data schema, review type, page and one owner event. |
| `payload/schema.json` | `{"fields": [...]}` installed in the knowledge review store for each draft. |
| `payload/extract.py` | The worker. `extract_cards` and `fit` are pure functions for unit tests. |
| `samples/glossary.txt` | Synthetic input for a manual test. Not part of the package. |
| `tests/test_extract.py` | Unit tests with the SDK's fake host. |

```powershell
npm run oep-plugin -- validate templates/knowledge
npm run oep-plugin -- pack templates/knowledge
python -B -m unittest discover -s templates/knowledge/tests
```

Keep the data schema's ID, version and bytes unchanged across upgrades. OEP refuses an upgrade that changes a declared data contract (`migration-unsupported`). See [manifest reference](../../docs/manifest-reference.md#data-schemas-and-review-types).
