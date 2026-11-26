r"""The handful of settings, kept in settings.json beside the app.

Few settings on purpose. Anything that has a sensible default and nobody would
change stays out of here. `show` (Ben, 26 Nov 2026: "no humans isn't okay", then
"except holiday pics of nature") is everything, people (photos Amazon found a
face in) or people_and_scenery (those plus outdoor scenes with nobody in them).
Everything by default, since a library of landscapes would otherwise show nothing.
"""
import json
from pathlib import Path

EFFECTS = ("fade", "slide", "drift", "prints")
SHOW = ("everything", "people", "people_and_scenery")
DEFAULTS = {"effects": list(EFFECTS), "hold": 8, "backdrop": True, "caption": True, "show": "everything"}
HOLD_MIN, HOLD_MAX = 3, 120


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
        for k in ("backdrop", "caption"):
            if k in raw:
                s[k] = bool(raw[k])
        if raw.get("show") in SHOW:
            s["show"] = raw["show"]
    s["hold"] = max(HOLD_MIN, min(HOLD_MAX, s["hold"]))
    return s


def load(path):
    try:
        return clean(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return clean({})


def save(settings, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(settings), indent=2), encoding="utf-8")
