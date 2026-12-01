# Deploy to Cloudflare Pages and restrict viewing with Cloudflare Access

## 繁體中文摘要

- 儀表板是純靜態網站，部署到 Cloudflare Pages。外掛只用「名稱」引用憑證（`cloudflare-pages-token`、`cloudflare-account-id`），實際的值由 OEP 在執行時放進工作程序的環境，不會出現在程式碼、設定檔或紀錄裡。
- 實際部署由 OEP 1.0.37 以上版本的網路代理處理。部署預設為「演練」，列出會送出的請求，不連網、不需要憑證。
- 部署前請先在 Cloudflare 建好 Pages 專案，並用 Cloudflare Access 限制只有公司帳號能看（步驟見下方）。沒有設定 Access 的 Pages 網址任何人都能開啟。

## What gets deployed

`index.html`, `app.css`, `app.js`, `data.js`, `data/*.json` and `_headers` (a strict Content Security Policy, no referrer, no indexing). No external scripts, fonts or styles are loaded.

## One-time setup in Cloudflare

1. **Create the Pages project.** In the Cloudflare dashboard open **Workers & Pages → Create → Pages → Upload assets**, name the project (for example `kd-dashboard`) and upload any placeholder file once. The plugin deploys to this project name.
2. **Create an API token.** **My Profile → API Tokens → Create Token → Custom token** with the permission **Account → Cloudflare Pages → Edit**, limited to the one account. Do not give it other permissions.
3. **Provision the two values in Windows Credential Manager** using the targets `OEP/PLUGIN/cloudflare-pages-token` and `OEP/PLUGIN/cloudflare-account-id`. OEP injects the values into the worker environment at run time.

## Restrict viewing to company accounts (Cloudflare Access)

1. Open **Zero Trust → Access → Applications → Add an application → Self-hosted**.
2. Application domain: the project's `<project>.pages.dev`. Add a second domain `*.<project>.pages.dev` so preview deployments are protected too. If you use a custom domain, add it as well.
3. Add a policy with action **Allow** and an include rule such as **Emails ending in** `@example.invalid` (your company domain) or an identity provider group. Add no "Everyone" rule.
4. Under **Login methods**, keep only the company identity provider (or one-time PIN restricted by the email rule).
5. In the Pages project settings, turn on the access policy for preview deployments.
6. Check it: open the dashboard URL in a private browser window. You must see the Access login page; a non-company email must be refused.

Menu names change over time; if a step does not match, search the [Cloudflare documentation](https://developers.cloudflare.com/) for "Access self-hosted application" and "Pages preview deployments access".

## Plugin settings

Open **Settings** on the plugin page and save a JSON object. The worker reads `settings.json`. Job input `options` can override the saved values. For upgrades, the worker reads `config/dashboard.json` until the page first saves settings.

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

This prints the five planned requests with credential names. To upload from OEP, set `deploy.mode` to `live` on the plugin page and compile a file or activate an edition.

Tests simulate the Cloudflare responses through the host RPC. A live Cloudflare Pages upload remains unverified. The plugin derives asset keys from SHA-256, and Cloudflare's CLI uses BLAKE3.
