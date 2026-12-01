---
name: oep-plugin-developer
description: Design, build, validate, pack and hand off OEP plugins from the OEP-plugin repository with the @oep/plugin-sdk. Use when an author wants to start a plugin from the hello or knowledge template, asks what an OEP plugin can do, or needs to test, package, upgrade or submit one. 可用於在 OEP-plugin 專案規劃、開發、測試、打包和交付 OEP 外掛。
---

# Develop an OEP plugin in the OEP-plugin repository

Plugins are written in the OEP-plugin repository, not in the OEP source tree. The repository has the SDK (`sdk/`), two templates (`templates/hello`, `templates/knowledge`), this Skill and the docs. OEP itself is only needed to install and try a packed plugin. Answer in the author's language. In OEP, open a reference with `oep_file_read` and this Skill name plus a `references/` path. In a coding workspace, read the files directly.

Check the contract first: `npm run oep-plugin -- info` prints the SDK version, the host contract version and the OEP releases it matches. If the author's OEP release is outside that range, say so and use the matching SDK version. See [compatibility](references/compatibility.md).

## Pick supported components

- A small tool: a host-rendered bilingual page plus a controlled Python 3.12 worker (start from `templates/hello`). Page actions start jobs and show progress, cancellation and review links. There is no custom HTML, JS, CSS, form, route or host code.
- Knowledge from a file: a page action with a review type, a data schema and a worker that proposes evidence-backed cards to OEP's review flow (start from `templates/knowledge`). The owner approves and publishes in OEP.
- Assistant Skills and Workflows are separate Capabilities imports. Keep the manifest `skills` and `workflows` arrays empty. Collections are metadata only. `bi.*`, `intake.*` page methods and the `bi` pipeline are reserved for OEP's bundled BI plugin.
- Declare worker events in the manifest before calling `oep_plugin.post_event`. The owner reviews event types, handlers and importance at install. See [event mailbox](references/events.md).
- OEP installs local development packages with explicit owner consent and the archive SHA-256. There is no official signing. Never call an unsigned pack signed.

## Build and verify

1. Copy a template to `plugins/<name>/`. Choose a stable publisher namespace, put every component ID, worker ID and event type under the plugin ID, and give the package and each component a SemVer. Use the SDK's host compatibility range unless you tested a narrower one. Request the smallest permissions a visible action needs. Use [manifest](references/manifest.md) and [permissions and RPC](references/permissions.md).
2. Implement the smallest useful path with synthetic data only. Keep worker I/O bounded and use selected sources and documented brokers only. Provide `zh-TW` and `en` strings. Use [worker](references/worker.md) and [pages](references/pages.md).
3. Unit test the worker with `sdk/python/oep_plugin_testing.py` (`python -B -m unittest discover -s plugins/<name>/tests`). Keep tests and samples outside `payload/`. Use [testing](references/testing.md).
4. Run `npm run oep-plugin -- validate plugins/<name>` until it passes, then `npm run oep-plugin -- pack plugins/<name>`. Read the printed permissions, events and SHA-256. Install the package in a disposable OEP profile and walk through the page. Use [packaging and installing](references/packaging.md).
5. Complete the [pre-submission checklist](references/review.md). Hand the source revision, the `.oepplugin`, its SHA-256, the SDK version and the test evidence to the OEP maintainers. Keep secrets, real data and internal names out of the repository: it is public.
