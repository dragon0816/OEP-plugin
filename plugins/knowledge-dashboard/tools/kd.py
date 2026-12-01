"""Try the knowledge dashboard locally, without OEP.

  python -B plugins/knowledge-dashboard/tools/kd.py build --edition plugins/knowledge-dashboard/samples/edition-2026-12.json \
      --previous plugins/knowledge-dashboard/samples/edition-2026-11.json --out .tmp/kd-site
  python -B plugins/knowledge-dashboard/tools/kd.py deploy --site .tmp/kd-site --project my-dashboard        (dry run)
  python -B plugins/knowledge-dashboard/tools/kd.py validate-skills [folder]

`build` writes the static site (open index.html in a browser; it works offline), plus state.json and
proposals.json next to it. `--model-reply FILE` replays a canned model reply for every judgment call instead of
calling a model. `deploy --live` reads the credential values from OEP_CREDENTIAL_* environment variables.
"""

import argparse
import json
import sys
from pathlib import Path

PAYLOAD = Path(__file__).resolve().parents[1] / "payload"
sys.path.insert(0, str(PAYLOAD))

import kd_deploy  # noqa: E402
import kd_host  # noqa: E402
import kd_pipeline  # noqa: E402
from kd_site import write_site  # noqa: E402
from kd_skills import load_skills  # noqa: E402
from kd_units import Dictionary  # noqa: E402


def _edition(path):
    return kd_host.read_export(Path(path).read_bytes())


def command_build(args):
    previous = None
    if args.previous:
        edition, cards = _edition(args.previous)
        previous = kd_pipeline.build(cards, edition, as_of=args.as_of)["compiled"]["state"]
    elif args.previous_state:
        previous = json.loads(Path(args.previous_state).read_text(encoding="utf-8"))
    complete = None
    if args.model_reply:
        reply = Path(args.model_reply).read_text(encoding="utf-8")

        def complete(prompt, payload):
            return reply
    edition, cards = _edition(args.edition)
    result = kd_pipeline.build(cards, edition, previous_state=previous, as_of=args.as_of, complete=complete,
                               stale_after_days=args.stale_after_days)
    out = write_site(result["site"], args.out)
    compiled = result["compiled"]
    (out / "state.json").write_text(json.dumps(compiled["state"], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    proposals = [{key: match[key] for key in ("key", "verdict", "judgedBy", "basis")} for match in compiled["proposals"]]
    (out / "proposals.json").write_text(json.dumps(proposals, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    meta = compiled["files"]["meta.json"]
    report = compiled["report"]
    print(f"Edition {meta['edition'].get('editionId')} · data date {meta['dataDate']}")
    print("Counts: " + ", ".join(f"{key} {value}" for key, value in meta["counts"].items() if not isinstance(value, dict)))
    print(f"Validation: {len(report['errors'])} errors, {len(report['warnings'])} warnings")
    for item in report["errors"] + report["warnings"]:
        print(f"  {item['level']}: {item['code']} {item['card']}: {item['message']}")
    print(f"Changes: {len(compiled['files']['changes.json']['changes'])} · proposals for review: {len(proposals)}")
    print(f"Site: {(out / 'index.html').resolve()}")
    return 0 if report["ok"] else 1


def command_deploy(args):
    root = Path(args.site)
    site = {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*"))
            if path.is_file() and path.name not in ("state.json", "proposals.json")}
    config = {"project": args.project, "branch": args.branch}
    summary = kd_deploy.deploy(site, config, dry_run=not args.live)
    print(json.dumps({key: value for key, value in summary.items() if key != "manifest"}, indent=1))
    return 0


def command_validate_skills(args):
    dictionary = Dictionary.load()
    skills, problems = load_skills(dictionary, args.folder) if args.folder else load_skills(dictionary)
    for skill in skills.values():
        print(f"OK {skill.name}@{skill.version}: {', '.join(item['requirement'] for item in skill.parameters)}")
    for problem in problems:
        print(f"PROBLEM {problem}")
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Knowledge dashboard local tool")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="compile an edition export and write the static site")
    build.add_argument("--edition", required=True)
    build.add_argument("--previous", help="previous edition export, for the change list")
    build.add_argument("--previous-state", help="state.json from an earlier build")
    build.add_argument("--out", required=True)
    build.add_argument("--as-of", default=None, help="compile time (ISO 8601); default now")
    build.add_argument("--stale-after-days", type=int, default=365)
    build.add_argument("--model-reply", help="file with a canned model reply (JSON)")
    build.set_defaults(handler=command_build)
    deploy = commands.add_parser("deploy", help="deploy a built site to Cloudflare Pages (dry run by default)")
    deploy.add_argument("--site", required=True)
    deploy.add_argument("--project", required=True)
    deploy.add_argument("--branch", default="main")
    deploy.add_argument("--live", action="store_true", help="really upload; needs OEP_CREDENTIAL_* variables")
    deploy.set_defaults(handler=command_deploy)
    skills = commands.add_parser("validate-skills", help="check matching Skill folders")
    skills.add_argument("folder", nargs="?")
    skills.set_defaults(handler=command_validate_skills)
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
