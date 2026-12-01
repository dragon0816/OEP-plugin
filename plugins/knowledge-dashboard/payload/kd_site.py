"""Build the static dashboard site from compiled data.

The site works offline: index.html loads app.css, data.js and app.js from the same folder, with no external
scripts, fonts or styles. data.js embeds the compiled data (window.KD_DATA) so the page also opens from a local
file. data/*.json holds the same data for other readers such as an MCP service. `_headers` sets a strict
Content Security Policy when the site is served by Cloudflare Pages.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE_DIR = HERE / "dashboard"
TEMPLATE_FILES = ("index.html", "app.css", "app.js")
DATA_FILES = ("tree.json", "companies.json", "products.json", "gaps.json", "changes.json", "meta.json", "report.json")
DATA_KEYS = {"tree.json": "tree", "companies.json": "companies", "products.json": "products", "gaps.json": "gaps",
             "changes.json": "changes", "meta.json": "meta", "report.json": "report"}
HEADERS = """/*
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Robots-Tag: noindex
  Cache-Control: no-cache
"""


def _json(value, indent=None):
    separators = (",", ":") if indent is None else (",", ": ")
    return json.dumps(value, ensure_ascii=False, indent=indent, separators=separators, sort_keys=False)


def data_script(files):
    data = {DATA_KEYS[name]: files[name] for name in DATA_FILES}
    body = _json(data).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return f"window.KD_DATA = {body};\n"


def build_site(files, template_dir=TEMPLATE_DIR):
    """Return {relative path: bytes} for the whole site."""
    missing = [name for name in DATA_FILES if name not in files]
    if missing:
        raise ValueError("compiled data is missing " + ", ".join(missing))
    site = {}
    for name in TEMPLATE_FILES:
        site[name] = (Path(template_dir) / name).read_bytes()
    site["data.js"] = data_script(files).encode("utf-8")
    for name in DATA_FILES:
        site[f"data/{name}"] = (_json(files[name], indent=1) + "\n").encode("utf-8")
    site["_headers"] = HEADERS.encode("utf-8")
    return site


def write_site(site, directory):
    """Write the site to a local folder (for trying the sample or a manual upload)."""
    root = Path(directory)
    for name, data in site.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root
