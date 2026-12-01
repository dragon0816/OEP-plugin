# Hello plugin template

最小的 OEP 外掛：一個雙語頁面、一個按鈕、一個 Python 工作程序，完成時送出一則事件到「事件信箱」。只申請 `worker.run`，使用固定的合成問候。

The smallest OEP plugin: one bilingual page, one button, one Python worker, and one normal event that notifies the owner. It requests only `worker.run` and returns a fixed synthetic greeting.

| File | Purpose |
| --- | --- |
| `manifest.json` | Plugin ID `example.hello`, permissions, the page, the worker and the event. No `files` field; the packer adds it. |
| `payload/page.json` | Declarative page (`oep.plugin.page/v1`) with one action that runs the worker. |
| `payload/en.json`, `payload/zh-tw.json` | Exactly the keys the page uses, in English and Traditional Chinese. |
| `payload/greet.py` | `run(request)` returns the greeting and posts `example.hello.greeting`. |
| `tests/test_greet.py` | Unit test with the SDK's fake host (`sdk/python/oep_plugin_testing.py`). |

```powershell
npm run oep-plugin -- validate templates/hello
npm run oep-plugin -- pack templates/hello
python -B -m unittest discover -s templates/hello/tests
```

Start your own plugin by copying this folder to `plugins/<your-plugin>/`, then change the plugin ID, every component ID and the event type together. See [getting started](../../docs/getting-started.md).
