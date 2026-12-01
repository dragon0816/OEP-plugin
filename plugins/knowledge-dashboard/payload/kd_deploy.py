"""Deploy the dashboard site to Cloudflare Pages with the Direct Upload API.

Credentials are referenced by name only (default names "cloudflare-pages-token" and "cloudflare-account-id").
Their values come from the worker environment that the OEP host fills in (see kd_host.credential); they are
never read from the repository, the manifest, the job input or the plugin workspace, and never logged.

Dry-run mode (the default) builds the full request plan without network access or credential values, so tests
and owners can see exactly what a live deploy would send. Live mode talks only to the hosts in ALLOWED_HOSTS,
which must equal the outbound hosts declared in host-contract.next.json.

Live upload follows the Pages Direct Upload flow (upload token, check missing assets, upload, upsert hashes,
create deployment). Asset keys are content hashes; this module uses SHA-256 where the official CLI uses BLAKE3.
Live mode has not been verified against a real Cloudflare account yet; run it once on a test project first.
"""

import base64
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid

import kd_host

API_BASE = "https://api.cloudflare.com/client/v4"
ALLOWED_HOSTS = ("api.cloudflare.com",)
DEFAULT_TOKEN_CREDENTIAL = "cloudflare-pages-token"
DEFAULT_ACCOUNT_CREDENTIAL = "cloudflare-account-id"
PROJECT = re.compile(r"^[a-z0-9][a-z0-9-]{0,57}$")
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,63}$")
ACCOUNT = re.compile(r"^[a-f0-9]{32}$")
SPECIAL_FILES = ("_headers", "_redirects")
UPLOAD_BATCH_BYTES = 4 * 1024 * 1024
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


class DeployError(RuntimeError):
    pass


def _extension(path):
    name = path.rsplit("/", 1)[-1]
    return name[name.rfind("."):] if "." in name else ""


def content_type(path):
    return CONTENT_TYPES.get(_extension(path), "application/octet-stream")


def asset_hash(path, data):
    encoded = base64.b64encode(data).decode("ascii")
    return hashlib.sha256((encoded + _extension(path).lstrip(".")).encode("ascii")).hexdigest()[:32]


def check_config(config):
    config = dict(config or {})
    project = config.get("project")
    if not isinstance(project, str) or not PROJECT.match(project):
        raise DeployError("deploy.project must be a Cloudflare Pages project name (lowercase letters, digits, hyphens)")
    branch = config.get("branch", "main")
    if not isinstance(branch, str) or not BRANCH.match(branch):
        raise DeployError("deploy.branch is not a valid branch name")
    token_name = config.get("tokenCredential", DEFAULT_TOKEN_CREDENTIAL)
    account_name = config.get("accountCredential", DEFAULT_ACCOUNT_CREDENTIAL)
    for name in (token_name, account_name):
        kd_host.credential_env_name(name)
    return {"project": project, "branch": branch, "tokenCredential": token_name, "accountCredential": account_name}


def plan(site, config):
    """Describe the deployment without sending anything."""
    config = check_config(config)
    assets, special = [], {}
    for path in sorted(site):
        data = site[path]
        if path in SPECIAL_FILES:
            special[path] = data
            continue
        assets.append({"path": path, "hash": asset_hash(path, data), "size": len(data), "contentType": content_type(path)})
    manifest = {"/" + item["path"]: item["hash"] for item in assets}
    account = f"<credential {config['accountCredential']}>"
    project = config["project"]
    requests = [
        {"method": "GET", "url": f"{API_BASE}/accounts/{account}/pages/projects/{project}/upload-token",
         "auth": f"Bearer <credential {config['tokenCredential']}>"},
        {"method": "POST", "url": f"{API_BASE}/pages/assets/check-missing", "auth": "Bearer <upload token>",
         "body": f"{len(assets)} asset hashes"},
        {"method": "POST", "url": f"{API_BASE}/pages/assets/upload", "auth": "Bearer <upload token>",
         "body": "missing assets, base64, in batches"},
        {"method": "POST", "url": f"{API_BASE}/pages/assets/upsert-hashes", "auth": "Bearer <upload token>",
         "body": f"{len(assets)} asset hashes"},
        {"method": "POST", "url": f"{API_BASE}/accounts/{account}/pages/projects/{project}/deployments",
         "auth": f"Bearer <credential {config['tokenCredential']}>",
         "body": "multipart: manifest, branch" + "".join(f", {name}" for name in sorted(special))},
    ]
    return {"config": config, "assets": assets, "manifest": manifest, "special": special, "requests": requests,
            "bytes": sum(item["size"] for item in assets) + sum(len(data) for data in special.values())}


def _host_allowed(url):
    parsed = urllib.parse.urlsplit(url)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS and parsed.port in (None, 443)


def urllib_transport(method, url, headers, body=None, timeout=30):
    if not _host_allowed(url):
        raise DeployError(f"outbound host not allowed: {urllib.parse.urlsplit(url).hostname}")
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - host checked above
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read().decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        return error.code, payload
    except urllib.error.URLError as error:
        raise DeployError(f"cannot reach {urllib.parse.urlsplit(url).hostname}: {error.reason}") from error


def _multipart(fields):
    boundary = "kd-" + uuid.uuid4().hex
    chunks = []
    for name, value, filename in fields:
        disposition = f'form-data; name="{name}"' + (f'; filename="{filename}"' if filename else "")
        chunks.append(f"--{boundary}\r\nContent-Disposition: {disposition}\r\n".encode("ascii"))
        if filename:
            chunks.append(b"Content-Type: application/octet-stream\r\n")
        chunks.append(b"\r\n" + (value if isinstance(value, bytes) else value.encode("utf-8")) + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class _Session:
    def __init__(self, transport, secrets):
        self.transport = transport
        self.secrets = [secret for secret in secrets if secret]

    def redact(self, message):
        for secret in self.secrets:
            message = message.replace(secret, "<redacted>")
        return message

    def call(self, method, url, bearer, payload=None, raw=None, content=None):
        if not _host_allowed(url):
            raise DeployError(f"outbound host not allowed: {urllib.parse.urlsplit(url).hostname}")
        headers = {"Authorization": f"Bearer {bearer}", "Accept": "application/json"}
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content:
            headers["Content-Type"] = content
        status, data = self.transport(method, url, headers, body)
        if status >= 400 or not isinstance(data, dict) or data.get("success") is False:
            errors = data.get("errors") if isinstance(data, dict) else None
            detail = "; ".join(str(item.get("message", item)) for item in errors or [] if isinstance(item, dict)) or "no detail"
            path = urllib.parse.urlsplit(url).path
            raise DeployError(self.redact(f"Cloudflare {method} {path} failed with {status}: {detail}"))
        return data.get("result")


def deploy(site, config, dry_run=True, environ=None, transport=None):
    """Deploy `site` ({path: bytes}). Returns a summary without credential values."""
    described = plan(site, config)
    config = described["config"]
    summary = {"mode": "dry-run" if dry_run else "live", "project": config["project"], "branch": config["branch"],
               "files": len(described["assets"]) + len(described["special"]), "bytes": described["bytes"],
               "credentials": {name: kd_host.has_credential(name, environ)
                               for name in (config["tokenCredential"], config["accountCredential"])}}
    if dry_run:
        summary["requests"] = described["requests"]
        summary["manifest"] = described["manifest"]
        return summary
    token = kd_host.credential(config["tokenCredential"], environ)
    account = kd_host.credential(config["accountCredential"], environ)
    if not ACCOUNT.match(account):
        raise DeployError(f"credential {config['accountCredential']!r} is not a Cloudflare account ID")
    session = _Session(transport or urllib_transport, [token, account])
    project = urllib.parse.quote(config["project"], safe="")
    base = f"{API_BASE}/accounts/{account}/pages/projects/{project}"
    upload = session.call("GET", f"{base}/upload-token", token) or {}
    jwt = upload.get("jwt") if isinstance(upload, dict) else None
    if not jwt:
        raise DeployError("Cloudflare did not return an upload token")
    session.secrets.append(jwt)
    hashes = [item["hash"] for item in described["assets"]]
    missing = set(session.call("POST", f"{API_BASE}/pages/assets/check-missing", jwt, {"hashes": hashes}) or [])
    batch, size, uploaded = [], 0, 0
    for item in described["assets"]:
        if item["hash"] not in missing:
            continue
        value = base64.b64encode(site[item["path"]]).decode("ascii")
        if batch and size + len(value) > UPLOAD_BATCH_BYTES:
            session.call("POST", f"{API_BASE}/pages/assets/upload", jwt, batch)
            batch, size = [], 0
        batch.append({"key": item["hash"], "value": value, "metadata": {"contentType": item["contentType"]}, "base64": True})
        size += len(value)
        uploaded += 1
    if batch:
        session.call("POST", f"{API_BASE}/pages/assets/upload", jwt, batch)
    session.call("POST", f"{API_BASE}/pages/assets/upsert-hashes", jwt, {"hashes": hashes})
    fields = [("manifest", json.dumps(described["manifest"]), None), ("branch", config["branch"], None)]
    fields.extend((name, data, name) for name, data in sorted(described["special"].items()))
    body, content = _multipart(fields)
    result = session.call("POST", f"{base}/deployments", token, raw=body, content=content) or {}
    summary.update({"uploaded": uploaded, "deployment": result.get("id"), "url": result.get("url")})
    return summary
