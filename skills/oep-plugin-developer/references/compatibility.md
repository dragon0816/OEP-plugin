# SDK and OEP compatibility

`npm run oep-plugin -- info` prints three values:

- **SDK version** (`sdkVersion`): the version of `@oep/plugin-sdk` tools, types and templates.
- **Host contract version** (`contractVersion`): the version of the rules the SDK encodes for `oep.plugin/v1` (manifest, archive, page format and RPC surface).
- **Host compatibility** (`hostCompatibility`): the OEP releases whose plugin host matches that contract. Templates use it as `oepCompatibility`.

The host contract lives in OEP. OEP keeps a copy of the templates' manifests and the schema as test fixtures, with the SDK version, and fails its own tests when a host rule changes without an updated schema and contract version. So a package that passes `oep-plugin validate` with an SDK whose host compatibility covers your OEP release is accepted by that OEP release.

When the author's OEP release is not covered, use the SDK version that covers it, or ask the OEP maintainers. Do not widen `oepCompatibility` beyond releases you tested. The full bump rules are in `docs/host-compatibility.md` in the OEP-plugin repository.
