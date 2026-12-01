# Packaging, installing in OEP and handoff

From the OEP-plugin repository root (Node.js 24, `npm ci` done):

```powershell
npm run oep-plugin -- validate plugins/my-plugin
npm run oep-plugin -- pack plugins/my-plugin
npm run oep-plugin -- pack plugins/my-plugin .tmp/my-plugin-test.oepplugin
```

`pack` adds the `files` list, writes a deterministic ZIP (stored entries, fixed timestamp) and verifies it with the host-parity parser before writing. The default output is `dist/<id>-<version>-unsigned-dev.oepplugin`. An existing file is never overwritten: bump the version for a changed package. The archive bytes are identical to what OEP's own `npm run plugin:pack` produces for the same folder.

Install for testing (owner on a disposable OEP profile):

1. Open OEP → **Capabilities → Plugins** and choose the `.oepplugin` file.
2. Check the publisher, version, permissions, events and the SHA-256 the pack command printed. The preview expires after five minutes. A version outside `oepCompatibility` needs a separate confirmation; rebuild with a tested range instead of relying on it.
3. Confirm local trust. OEP stores the archive digest and disables the plugin if the installed bytes change.
4. Open the plugin page under **Main features → Plugins** and run the action.

There is no official signing or developer-key mode. `manifest.sig` is reserved and has no effect. Hand off the source revision, the exact `.oepplugin`, its SHA-256, the SDK version, tested OEP releases, the permission rationale and test evidence to the OEP maintainers.

The authoring Skill itself is a separate import. Build its ZIP with `npm run skill:pack` (writes `dist/skills/oep-plugin-developer.zip`), then in OEP choose **Capabilities → Skill → Install Skill from ZIP** and enable it for the intended assistant.
