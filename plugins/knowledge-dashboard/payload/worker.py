"""Knowledge dashboard worker: compile an edition into dashboard data, propose mappings, deploy.

Triggers (see kd_host.py):
- Manual file: the owner runs the page action with an edition export file selected and a draft title.
  The worker compiles, keeps the results in the plugin workspace, proposes new or changed mappings to the
  draft for review and makes a deploy dry run.
- Event: `knowledge.edition.activated` starts the worker. It reads the active edition's cards, proposes
  mappings for review and can deploy through the host network broker.

Settings come from the job input `options` and the plugin page's settings.json.
"""

import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kd_deploy  # noqa: E402
import kd_host  # noqa: E402
import kd_pipeline  # noqa: E402
import kd_review  # noqa: E402
from kd_site import DATA_FILES  # noqa: E402

PLUGIN = "community.knowledge-dashboard"
EVENT_COMPILED = f"{PLUGIN}.compiled"
EVENT_PENDING = f"{PLUGIN}.mappings-pending"
EVENT_INVALID = f"{PLUGIN}.validation-failed"
REVIEW_TYPE = f"{PLUGIN}.mapping-review"
SETTINGS_PATH = "settings.json"
LEGACY_SETTINGS_PATH = "config/dashboard.json"
STATE_PATH = "compiled/state.json"
MAX_DATA_BYTES = 128 * 1024
DEFAULTS = {"knowledgeBaseIds": [], "staleAfterDays": 365, "model": True, "maxModelCalls": 6,
            "deploy": {"mode": "dry-run", "project": "knowledge-dashboard", "branch": "main"}}


def _read_json(read_data, path):
    try:
        return json.loads(read_data(path).decode("utf-8"))
    except Exception:  # noqa: BLE001 - a missing file is a normal first run
        return None


def settings(options, read_data):
    stored = _read_json(read_data, SETTINGS_PATH)
    if stored is None:
        stored = _read_json(read_data, LEGACY_SETTINGS_PATH)
    stored = stored or {}
    if not isinstance(stored, dict) or not isinstance(stored.get("deploy", {}), dict):
        raise ValueError("dashboard settings and deploy must be JSON objects")
    merged = {**DEFAULTS, **{key: value for key, value in stored.items() if key in DEFAULTS}}
    merged["deploy"] = {**DEFAULTS["deploy"], **stored.get("deploy", {})}
    for key, value in (options or {}).items():
        if key == "deploy" and isinstance(value, dict):
            merged["deploy"] = {**merged["deploy"], **value}
        elif key == "deploy" and value in ("off", "dry-run", "live"):
            merged["deploy"]["mode"] = value
        elif key in DEFAULTS and key != "deploy":
            merged[key] = value
    allowed = merged["knowledgeBaseIds"]
    if not isinstance(allowed, list) or not all(isinstance(item, str) and item for item in allowed):
        raise ValueError("knowledgeBaseIds must be a list of knowledge base IDs")
    if merged["deploy"].get("mode") not in ("off", "dry-run", "live"):
        raise ValueError("deploy.mode must be off, dry-run or live")
    return merged


def run(request):
    from oep_plugin import BrokerError, call, post_event, progress, read_data, read_source, write_data

    trigger = kd_host.parse_trigger(request)
    config = settings(trigger["options"], read_data)
    as_of = trigger["options"].get("asOf") or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    progress(5)

    source, source_text = None, None
    if trigger["mode"] == "event":
        edition = trigger["edition"]
        allowed = config["knowledgeBaseIds"]
        if allowed and edition["knowledgeBaseId"] not in allowed:
            return {"skipped": "knowledge base not selected for the dashboard", "edition": edition["editionId"]}
        raw_cards = kd_host.read_edition_cards(call, edition["editionId"])
    else:
        sources = call("sources.list")
        if not sources:
            raise ValueError("Choose an edition export file (kd.edition-export/v1 JSON)")
        source = sources[0]
        data = read_source(source["id"])
        edition, raw_cards = kd_host.read_export(data)
        source_text = data.decode("utf-8-sig")
    progress(20)

    complete = None
    if config["model"]:
        def complete(prompt, payload):
            return call("models.complete", prompt=prompt, input=payload)["content"]

    previous = _read_json(read_data, STATE_PATH)
    result = kd_pipeline.build(raw_cards, edition, previous_state=previous, as_of=as_of,
                               stale_after_days=int(config["staleAfterDays"]), complete=complete,
                               max_model_calls=int(config["maxModelCalls"]))
    compiled = result["compiled"]
    meta, report = compiled["files"]["meta.json"], compiled["report"]
    if meta["counts"]["nodes"] == 0 and meta["counts"]["products"] == 0:
        return {"skipped": "no dashboard cards in this edition", "edition": edition.get("editionId"),
                "ignoredCards": report["ignoredCards"]}
    progress(60)

    stored, too_large = [], []
    for name in DATA_FILES:
        data = json.dumps(compiled["files"][name], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_DATA_BYTES:
            too_large.append(name)
            continue
        write_data(f"compiled/{name}", data)
        stored.append(name)
    write_data(STATE_PATH, json.dumps(compiled["state"], ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    progress(70)

    review = {"proposed": 0, "deferred": 0, "skipped": 0, "pending": len(compiled["proposals"])}
    if compiled["proposals"]:
        draft = trigger["draft"]
        if source is None or draft:
            proposal, stats, card_ids = kd_review.build_proposal(
                compiled["proposals"], source_text, as_of[:10], cards=result["cards"] if source is None else None)
            if proposal is not None:
                if source is None:
                    edition_id = edition["editionId"]
                    if not draft:
                        draft = call("drafts.create", reviewType=REVIEW_TYPE,
                                     title=f"Dashboard mappings {as_of[:10]} ({edition_id[:12]})")["id"]
                    call("reviews.propose", draft=draft, editionId=edition_id, cardIds=card_ids, proposal=proposal)
                else:
                    call("reviews.propose", draft=draft, source=source["id"], proposal=proposal)
            review = {"proposed": stats["cards"], "deferred": stats["deferred"], "skipped": stats["skipped"], "pending": 0}
        else:
            keys = [match["key"] for match in compiled["proposals"]]
            write_data("proposals/pending.json", json.dumps({"edition": edition.get("editionId"), "keys": keys}).encode("utf-8"))
            post_event(EVENT_PENDING, {"edition": edition.get("editionId"), "count": len(keys)})
    progress(80)

    deploy_config = config["deploy"]
    mode = deploy_config.get("mode", "dry-run")
    deployment = {"mode": mode}
    if mode != "off":
        if mode == "live" and not report["ok"] and not deploy_config.get("allowErrors"):
            deployment = {"mode": mode, "error": "validation errors block a live deploy"}
        else:
            try:
                summary = kd_deploy.deploy(result["site"], deploy_config, dry_run=(mode != "live"), call=call)
                deployment = {key: summary[key] for key in ("mode", "project", "branch", "files", "bytes", "credentials")}
                if mode == "live":
                    deployment.update({"url": summary.get("url"), "deployment": summary.get("deployment")})
            except (BrokerError, kd_deploy.DeployError, kd_host.HostContractError) as error:
                deployment = {"mode": mode, "error": str(error)}
    progress(90)

    counts = meta["counts"]
    summary = {
        "edition": edition.get("editionId"), "dataDate": meta["dataDate"],
        "counts": {key: counts[key] for key in ("nodes", "companies", "requirements", "products", "gaps")},
        "validation": meta["validation"], "model": {key: result["model"][key] for key in ("calls", "judged", "pending")},
        "review": review, "deploy": deployment, "stored": len(stored), "tooLarge": too_large,
    }
    post_event(EVENT_COMPILED, {"edition": summary["edition"], "dataDate": summary["dataDate"], "gaps": counts["gaps"],
                                "errors": meta["validation"]["errors"], "warnings": meta["validation"]["warnings"],
                                "deploy": deployment.get("url") or deployment["mode"]})
    if not report["ok"]:
        post_event(EVENT_INVALID, {"edition": summary["edition"], "errors": meta["validation"]["errors"],
                                   "first": report["errors"][0]["message"][:300]})
    return summary
