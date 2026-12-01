# Deploy to Cloudflare Pages and restrict viewing with Cloudflare Access

## 繁體中文摘要

- 儀表板是純靜態網站，部署到 Cloudflare Pages。外掛只用「名稱」引用憑證（`cloudflare-pages-token`、`cloudflare-account-id`），實際的值由 OEP 在執行時放進工作程序的環境，不會出現在程式碼、設定檔或紀錄裡。
- 實際部署需要 OEP 宿主規則 ≥ 1.1.0（下一版）。在那之前只能做「部署演練」：列出會送出的請求，不連網、不需要憑證。
- 部署前請先在 Cloudflare 建好 Pages 專案，並用 Cloudflare Access 限制只有公司帳號能看（步驟見下方）。沒有設定 Access 的 Pages 網址任何人都能開啟。

## What gets deployed

`index.html`, `app.css`, `app.js`, `data.js`, `data/*.json` and `_headers` (a strict Content Security Policy, no referrer, no indexing). No external scripts, fonts or styles are loaded.

## One-time setup in Cloudflare

1. **Create the Pages project.** In the Cloudflare dashboard open **Workers & Pages → Create → Pages → Upload assets**, name the project (for example `kd-dashboard`) and upload any placeholder file once. The plugin deploys to this project name.
2. **Create an API token.** **My Profile → API Tokens → Create Token → Custom token** with the permission **Account → Cloudflare Pages → Edit**, limited to the one account. Do not give it other permissions.
3. **Store both values in OEP's credential store** (next host contract) under the names `cloudflare-pages-token` and `cloudflare-account-id`, and grant them to this plugin. Never put them in the repository, in `config/dashboard.json` or in a job input.

## Restrict viewing to company accounts (Cloudflare Access)

1. Open **Zero Trust → Access → Applications → Add an application → Self-hosted**.
2. Application domain: the project's `<project>.pages.dev`. Add a second domain `*.<project>.pages.dev` so preview deployments are protected too. If you use a custom domain, add it as well.
3. Add a policy with action **Allow** and an include rule such as **Emails ending in** `@example.invalid` (your company domain) or an identity provider group. Add no "Everyone" rule.
4. Under **Login methods**, keep only the company identity provider (or one-time PIN restricted by the email rule).
5. In the Pages project settings, turn on the access policy for preview deployments.
6. Check it: open the dashboard URL in a private browser window. You must see the Access login page; a non-company email must be refused.

Menu names change over time; if a step does not match, search the [Cloudflare documentation](https://developers.cloudflare.com/) for "Access self-hosted application" and "Pages preview deployments access".

## Plugin settings

Settings come from the job input `options`, then `config/dashboard.json` in the plugin workspace, then defaults:

```json
{
  "knowledgeBaseIds": ["kb-800vdc-demo"],
  "staleAfterDays": 365,
  "model": true,
  "maxModelCalls": 6,
  "deploy": {
    "mode": "dry-run",
    "project": "kd-dashboard",
    "branch": "main",
    "tokenCredential": "cloudflare-pages-token",
    "accountCredential": "cloudflare-account-id",
    "allowErrors": false
  }
}
```

- `deploy.mode`: `off`, `dry-run` (default) or `live`. A live deploy is refused while the validation report has errors, unless `allowErrors` is true.
- `knowledgeBaseIds`: in event mode, only editions of these knowledge bases are compiled. Empty means every edition that has dashboard cards.

## Dry run and local test

```powershell
python -B plugins/knowledge-dashboard/tools/kd.py deploy --site .tmp/kd-site --project kd-demo
```

prints the five requests a live deploy would send (upload token, check missing assets, upload, upsert hashes, create deployment), with credentials shown only as `<credential name>`. `--live` performs the upload with values from the `OEP_CREDENTIAL_CLOUDFLARE_PAGES_TOKEN` and `OEP_CREDENTIAL_CLOUDFLARE_ACCOUNT_ID` environment variables; use it only on a test project.

**Not verified yet:** the live upload follows Cloudflare's Direct Upload flow but has only been tested against a fake transport. Asset keys are SHA-256 based where Cloudflare's own CLI uses BLAKE3. Run the first live deploy on a throwaway project and check the result before relying on it.
