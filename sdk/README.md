# @oep/plugin-sdk

Tools and types for OEP plugins (`oep.plugin/v1`). Not published to a registry yet: use it from the OEP-plugin repository through npm workspaces, or `npm pack -w @oep/plugin-sdk` and install the tarball.

```text
oep-plugin validate <plugin-folder>
oep-plugin pack <plugin-folder> [output.oepplugin]
oep-plugin info
```

| Export | Purpose |
| --- | --- |
| `PluginManifestSource`, `PluginManifest`, `PageSource`, ... | Manifest, page and schema types |
| `schema/manifest.schema.json` | JSON Schema for editors; `x-oep-rules` lists the cross-field rules |
| `packPlugin(dir)`, `verifyPackage(bytes)`, `parseManifest(bytes)` | Host-parity packer and parser (same rules and archive bytes as OEP) |
| `checkManifestSchema(manifest)` | Field-level schema check |
| `HostMethods`, `hostMethods`, `hostErrors`, `JobUpdate` | Generic host RPC surface with typed params and results |
| `sdkVersion`, `contractVersion`, `hostCompatibility` | See `docs/host-compatibility.md` |
| `python/oep_plugin_testing.py` | Fake `oep_plugin` host for worker unit tests |

Requires Node.js 24. Runtime dependencies: `fflate` (MIT) and `semver` (ISC), pinned to the versions OEP uses.
