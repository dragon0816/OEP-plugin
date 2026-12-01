"""Shared paths and helpers for the knowledge dashboard tests (synthetic data only)."""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "payload"
SAMPLES = ROOT / "samples"
SDK_PYTHON = ROOT.parents[1] / "sdk" / "python"
for path in (PAYLOAD, SDK_PYTHON):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

AS_OF = "2026-12-02T00:00:00Z"


def edition(name="edition-2026-12.json"):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def sample_text(name="edition-2026-12.json"):
    return (SAMPLES / name).read_text(encoding="utf-8")


def compile_sample(name="edition-2026-12.json", previous=None, mutate=None, complete=None):
    import kd_pipeline

    document = copy.deepcopy(edition(name))
    if mutate:
        mutate(document["cards"])
    state = None
    if previous:
        old = edition(previous)
        state = kd_pipeline.build(old["cards"], old["edition"], as_of=AS_OF)["compiled"]["state"]
    return kd_pipeline.build(document["cards"], document["edition"], previous_state=state, as_of=AS_OF, complete=complete)


def find(cards, key):
    for card in cards:
        if card.get("key") == key:
            return card
    raise KeyError(key)
