r"""The handful of settings, kept in settings.json beside the app.

Few settings on purpose. Anything that has a sensible default and nobody would
change stays out of here. `show` (Ben, 26 Nov 2026: "no humans isn't okay", then
"except holiday pics of nature") is everything, people (photos Amazon found a
face in) or people_and_scenery (those plus outdoor scenes with nobody in them).
Everything by default, since a library of landscapes would otherwise show nothing.
`source` puts whose account the photo came from before the date ("Jo: 25
December 2023"); `sources` maps Amazon owner ids to the names Ben typed.
`on_this_day` (Ben, 26 Nov 2026) slips in a photo taken on today's date in an
earlier year every `otd_every` photos, held for `otd_linger` seconds and
captioned "Three years ago today"; they come round again when used up, since
nobody watches a screensaver like a film. `birthdays` {name: {month, day,
week}} and `rules` [rules.rule_to_dict] are stage three; the pre-built rules
are seeded when there is no rules key at all, and a deleted one stays deleted.
"""
import json
from pathlib import Path

import rules as rules_mod

EFFECTS = ("fade", "slide", "drift", "prints", "wipe", "split", "clock", "zoom", "cube", "flip", "doors", "blinds", "checkerboard")
SHOW = ("everything", "people", "people_and_scenery")
DEFAULTS = {"effects": list(EFFECTS), "hold": 8, "backdrop": True, "caption": True, "show": "everything",
            "source": False, "sources": {}, "on_this_day": False, "otd_every": 7, "otd_linger": 15,
            "birthdays": {}, "text_size": 0.8, "rules": [rules_mod.rule_to_dict(r) for r in rules_mod.DEFAULT_RULES]}
SHOW_NAMES = {"everything": "Everything", "people": "People", "people_and_scenery": "People and scenery"}
HOLD_MIN, HOLD_MAX = 3, 120
EVERY_MIN, EVERY_MAX = 2, 100
TEXT_MIN, TEXT_MAX = 0.6, 1.4  # the settings window's text, changed with Ctrl and the wheel (Ben, 27 Nov 2026)


def clean(raw):
    """Defaults filled in and bad values put right: unknown effects dropped, at
    least one effect kept, the hold time within sense, switches made true or false."""
    s = dict(DEFAULTS)
    if isinstance(raw, dict):
        effects = raw.get("effects")
        if isinstance(effects, list):
            kept = [e for e in EFFECTS if e in effects]
            if kept:
                s["effects"] = kept
        try:
            s["hold"] = int(raw.get("hold", s["hold"]))
        except (TypeError, ValueError):
            pass
        for k in ("backdrop", "caption", "source", "on_this_day"):
            if k in raw:
                s[k] = bool(raw[k])
        for k in ("otd_every", "otd_linger"):
            try:
                s[k] = int(raw.get(k, s[k]))
            except (TypeError, ValueError):
                pass
        if isinstance(raw.get("sources"), dict):
            s["sources"] = {str(k): str(v).strip() for k, v in raw["sources"].items() if str(v).strip()}
        if isinstance(raw.get("birthdays"), dict):
            s["birthdays"] = {b.name: {"month": b.month, "day": b.day, "week": b.week}
                              for b in rules_mod.birthdays_from_dict(raw["birthdays"])}
        if isinstance(raw.get("rules"), list):  # a list, even empty: the pre-built ones were seeded and may have been deleted
            kept = [rules_mod.rule_from_dict(d) for d in raw["rules"] if isinstance(d, dict)]
            s["rules"] = [rules_mod.rule_to_dict(r) for r in kept if r]
        try:
            s["text_size"] = round(float(raw.get("text_size", s["text_size"])), 2)
        except (TypeError, ValueError):
            pass
        if raw.get("show") in SHOW:
            s["show"] = raw["show"]
    s["hold"] = max(HOLD_MIN, min(HOLD_MAX, s["hold"]))
    s["otd_linger"] = max(HOLD_MIN, min(HOLD_MAX, s["otd_linger"]))
    s["otd_every"] = max(EVERY_MIN, min(EVERY_MAX, s["otd_every"]))
    s["text_size"] = max(TEXT_MIN, min(TEXT_MAX, s["text_size"]))
    return s


def plan_pieces(s):
    """The birthdays and rules a settings dict holds, as objects."""
    return rules_mod.birthdays_from_dict(s.get("birthdays", {})), \
        [r for r in (rules_mod.rule_from_dict(d) for d in s.get("rules", [])) if r]


def load(path):
    try:
        return clean(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return clean({})


def save(settings, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(settings), indent=2), encoding="utf-8")
