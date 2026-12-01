# Host compatibility and versioning / 版本與相容規則

## 繁體中文摘要

- 外掛的規則（manifest 欄位、打包格式、頁面格式、可呼叫的宿主方法）由 OEP 決定，這個專案的 SDK 照抄一份方便離線開發。
- `npm run oep-plugin -- info` 會顯示三個版本：SDK 版本、宿主規則版本、適用的 OEP 版本範圍。
- OEP 有一個測試保存這份規則的副本。OEP 改了規則卻沒同步更新時，OEP 的測試會失敗，維護者必須同步更新這裡的 SDK 並調整版本號，因此不會出現「SDK 說可以、OEP 卻拒絕」的情況。

## Three versions

| Value | Where | Meaning |
| --- | --- | --- |
| `sdkVersion` | `sdk/src/version.ts`, `sdk/package.json` | The SDK package: CLI, types, schema file, templates, docs. |
| `contractVersion` | `sdk/src/version.ts`, `x-oep-contract-version` in the schema | The host rules the SDK encodes for `oep.plugin/v1`. |
| `hostCompatibility` | `sdk/src/version.ts`, `x-oep-host-compatibility` in the schema | OEP releases whose plugin host matches the contract. Templates use it as `oepCompatibility`. |

All copies must agree; `sdk/test/contract.test.ts` checks that.

## Where the contract lives

The host contract lives in OEP (`apps/adapter/src/plugins/package.ts`, `zip.ts`, `runtime.ts`). This repository is the authoring home and mirrors it:

- `sdk/src/parser.ts` and `sdk/src/zip.ts` apply the same acceptance rules, with readable reasons added.
- `sdk/src/pack.ts` writes the same archive bytes as OEP's `scripts/plugins/package.mjs`.
- `sdk/schema/manifest.schema.json` describes the structure; `x-oep-rules` lists what JSON Schema cannot express.
- `sdk/src/rpc.ts` lists the generic RPC methods.

OEP keeps the templates' manifests and the schema in `tests/fixtures/plugin-sdk/` with a `contract.json` (SDK version, contract version, host compatibility, template archive digests and a fingerprint of the host rule sources). Its contract test packs the fixtures with the host packer, checks the parser accepts them and gives the same SHA-256 as this SDK, checks the schema's enums and limits against the parser, and fails when the host rule files change without a refreshed fingerprint.

## Bump rules

Contract version (`contractVersion`):

- **MAJOR** when a package that was valid can now be rejected, the archive format changes, or an RPC method is removed or changes incompatibly. Also start a new `hostCompatibility` range at the first OEP release with the change, and bump the manifest format if OEP does (`oep.plugin/v2`).
- **MINOR** when OEP accepts something new and every old package still passes: a new optional field, enum value, component array or RPC method. Set the lower bound of `hostCompatibility` to the first OEP release that accepts it, because a package using it would fail on older OEP.
- **PATCH** when only reasons, wording or docs change and acceptance is the same.

SDK version (`sdkVersion`): MAJOR for an incompatible CLI or TypeScript API change or a contract MAJOR; MINOR for new features or a contract MINOR; PATCH for fixes.

Upper bound: `hostCompatibility` ends before the next OEP major (`<2.0.0`). When OEP ships a breaking plugin change inside 1.x, cap the range at that release and publish a new SDK version for the releases after it.

## Changing a rule (maintainers)

1. Change the host in OEP and its tests.
2. Update this repository: `parser.ts`/`zip.ts`/`pack.ts`, `manifest.ts`, the schema and its `x-oep-rules`, `rpc.ts`, docs and the Skill; add valid and invalid cases to `sdk/test/manifest.test.ts`; bump `contractVersion`, `hostCompatibility` and `sdkVersion` in `version.ts`, `sdk/package.json` and the schema.
3. Copy the schema, the template manifests and payloads and the new versions into OEP `tests/fixtures/plugin-sdk/`, refresh `contract.json` (template digests from `oep-plugin validate`, host fingerprint from the failing test's message), and record the decision in OEP `docs/DECISIONS.md`.
