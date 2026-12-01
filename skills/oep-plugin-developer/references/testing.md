# Test a plugin with synthetic data

1. Unit test `run(request)` with Python 3.12 and the SDK fake host:

   ```python
   import sys
   sys.path.insert(0, "sdk/python")
   from oep_plugin_testing import FakeHost, load_worker

   host = FakeHost.from_manifest("plugins/my-plugin/manifest.json")
   host.add_source("sample.txt", "Widget: A synthetic component.")
   worker = load_worker("plugins/my-plugin/payload/worker.py")
   with host.installed():
       result = worker["run"]({})
   ```

   The fake host applies the manifest's permissions, declared events, progress rules and review evidence rule. Test invalid input, denied calls and repeat runs. Run with `python -B` so no `__pycache__` lands in `payload/`. Keep tests and samples outside `payload/`.
2. Run `npm run oep-plugin -- validate plugins/<name>`. It checks the manifest against the schema, applies every host package rule, reads the page catalogs and builds the archive in memory. It does not run Python, resolve dependencies or check grants.
3. Run `npm test` before a pull request. CI runs lint, typecheck, the SDK tests, the template tests and the Python worker tests on Windows.
4. Pack the plugin and install it in a disposable OEP test profile (see [packaging](packaging.md)). Preview the grants, open the page from **Main features**, switch languages, run the action and check status, cancellation, failure and the event mailbox. For a knowledge plugin, open the review link and approve or reject.
5. For an update, install the previous version with synthetic data first, then the new one. Check that added permissions are shown, prior data survives, rollback works and a changed archive triggers the integrity check.

Record the OEP release, the SDK version (`npm run oep-plugin -- info`), the commands, test counts and the exact archive SHA-256. Keep real data, signing material and credentials out of the repository.
