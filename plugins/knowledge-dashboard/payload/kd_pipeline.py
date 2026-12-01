"""The host-independent pipeline: cards -> matches -> (model judgment) -> compiled data -> static site.

Used by the OEP worker (worker.py) and by the local tool (tools/kd.py), so both produce the same files.
"""

from kd_cards import load_cards
from kd_compile import DEFAULT_STALE_DAYS, compile_edition
from kd_matching import DEFAULT_MODEL_CALLS, judge, match_all
from kd_schema import Validator, load_registry
from kd_site import build_site
from kd_skills import SKILLS_DIR, load_skills
from kd_units import Dictionary


def resources(skills_dir=SKILLS_DIR):
    dictionary = Dictionary.load()
    skills, problems = load_skills(dictionary, skills_dir)
    return Validator(load_registry()), dictionary, skills, problems


def build(raw_cards, edition, previous_state=None, as_of=None, stale_after_days=DEFAULT_STALE_DAYS, complete=None,
          max_model_calls=DEFAULT_MODEL_CALLS, skills_dir=SKILLS_DIR):
    validator, dictionary, skills, problems = resources(skills_dir)
    cards = load_cards(raw_cards, validator)
    matches = match_all(cards, skills, dictionary)
    waiting = sum(1 for match in matches if match["needsJudgment"])
    if complete is None:
        model = {"calls": 0, "judged": 0, "pending": waiting, "error": None, "enabled": False}
    else:
        model = judge(matches, cards, skills, complete, max_calls=max_model_calls)
        model["enabled"] = True
    compiled = compile_edition(cards, matches, dictionary, skills, edition, previous_state=previous_state, as_of=as_of,
                               stale_after_days=stale_after_days, skill_problems=problems, model_stats=model)
    site = build_site(compiled["files"])
    return {"compiled": compiled, "site": site, "matches": matches, "model": model, "cards": cards}
