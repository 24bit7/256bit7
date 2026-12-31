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
A pre-built rule added later (April Fools and Halloween Faces, 28 Nov 2026) is added to every profile
once; `seeded` lists the pre-built rules a file has been given.

Profiles (Ben, 27 Nov 2026): saved, named sets of the show's settings, so "Nana
Special" can run Pick on Julie without the name giving it away. The file holds
the shared parts at the top (Source names, birthdays, the text size: one account,
one family) and `profiles` {name: the rest}, with `everyday` naming the one
Windows runs. A file from before profiles becomes a single profile called Home.

The weather and the news (Ben, 25 Dec 2026), both on by default. The town, the place Open-Meteo
found for it and the units are shared, one house, one town; `units` "" means from the town's
country. Per profile: `weather`, `weather_days` (highs, or highs and lows), `news`, `news_from` (the
ticked sources, news.SOURCES; one or more since 26 Dec 2026), `news_at` and `news_shade` (a fade or a band behind the line, Ben, 26 Dec 2026).
Each part of the weather (WEATHER_PARTS) has its own place and background since 28 Dec 2026: `now_at`,
`days_at`, `rain_at`, `tides_at` (left and right sit beside the photo, top and bottom over it, or off)
and `now_back` and so on. `weather_over` keeps the sides on over a photo that's in the way. A file
with the one `weather_at` and `rain_chart` from before has them carried over. The time and date, and the
countdowns (DATE_PARTS, Ben, 29 Dec 2026, occasions.py), are placed the same way, both off by default.
`countdowns_many` is how many show, one to eight (Ben, 31 Dec 2026). `dates` and `dates_off` are shared, as
birthdays are: dates of your own, and the ones the app knows that you'd rather leave out (occasions.py).
`news_skips` {source: words} is shared: the words are about the source, not who's watching (news.py).
`borders` (Ben, 25 Dec 2026, off by default, per profile) draws a rule's or a birthday's border
round the screen (rules.BORDERS).
The show and the Today line work on one profile at a time, flattened (`flat`).
"""
import json
from pathlib import Path

import news as news_mod
import occasions as occasions_mod
import rules as rules_mod

EFFECTS = ("fade", "slide", "drift", "prints", "wipe", "split", "clock", "zoom", "cube", "flip", "doors", "blinds", "checkerboard")
SHOW = ("everything", "people", "people_and_scenery")
FLAT_DEFAULTS = {"effects": list(EFFECTS), "hold": 8, "backdrop": True, "caption": True, "show": "everything",
            "source": False, "sources": {}, "on_this_day": False, "otd_every": 7, "otd_linger": 15,
            "birthdays": {}, "text_size": 0.8, "rules": [rules_mod.rule_to_dict(r) for r in rules_mod.DEFAULT_RULES],
            "weather": True, "weather_days": "highs", "weather_over": False, "weather_size": "large",
            "now_at": "right", "days_at": "right", "rain_at": "right", "wind_at": "off", "tides_at": "off",
            "now_back": "fade", "days_back": "fade", "rain_back": "fade", "wind_back": "fade", "tides_back": "fade",
            "time_at": "off", "countdowns_at": "off", "time_back": "fade", "countdowns_back": "fade",
            "countdowns_many": occasions_mod.HOW_MANY, "dates": [], "dates_off": [],
            "news": True, "news_from": [news_mod.DEFAULT], "news_at": "bottom", "news_shade": "fade", "news_size": "large",
            "news_skips": news_mod.SKIP_DEFAULTS, "borders": False, "town": "", "place": None, "units": ""}
SHOW_NAMES = {"everything": "Everything", "people": "People", "people_and_scenery": "People and scenery"}
HOLD_MIN, HOLD_MAX = 3, 120
EVERY_MIN, EVERY_MAX = 2, 100
TEXT_MIN, TEXT_MAX = 0.6, 1.4  # the settings window's text, changed with Ctrl and the wheel (Ben, 27 Nov 2026)
WEATHER_DAYS = ("highs", "highs_lows")
WEATHER_PARTS = ("now", "days", "rain", "wind", "tides")
DATE_PARTS = ("time", "countdowns")  # placed like the weather, but they need no forecast and no town
WEATHER_AT = ("off", "left", "right", "top", "bottom")
WEATHER_BACK = ("fade", "panel", "none")
NEWS_AT = ("top", "centre", "bottom")
SIZES = ("small", "medium", "large")  # large: the size before there was a choice (Ben, 28 Dec 2026)
NEWS_SHADE = ("fade", "band", "none")
SKIP_MAX, WORD_MAX = 30, 40  # news_skips: how many words a source has, and how long each
UNITS = ("", "celsius", "fahrenheit")  # "": from the town's country (weather.units_for)
TOWN_MAX = 80
SHARED = ("sources", "birthdays", "text_size", "town", "place", "units", "news_skips", "dates", "dates_off")  # one house, one town
PROFILE_KEYS = tuple(k for k in FLAT_DEFAULTS if k not in SHARED)
FIRST_PROFILE = "Home"
FIRST_SEEDED = ("Christmas", "Halloween", "Guy Fawkes Night", "Easter weekend")  # the pre-built rules before April Fools
NAME_MAX = 40


def profile_name(text):
    """A profile's name, tidied: spaces squeezed, kept short. Empty when there's nothing left."""
    return " ".join(str(text or "").split())[:NAME_MAX].strip()


def clean(raw):
    """The whole file, put right: the shared parts, every profile cleaned, and an
    everyday profile that exists. A file without profiles becomes one called Home."""
    raw = raw if isinstance(raw, dict) else {}
    shared = clean_flat(raw)
    profiles = {}
    given = raw.get("profiles")
    if isinstance(given, dict):
        for name, v in given.items():
            name = profile_name(name)
            if name and name.lower() not in {n.lower() for n in profiles} and isinstance(v, dict):
                f = clean_flat(v)
                profiles[name] = {k: f[k] for k in PROFILE_KEYS}
    if not profiles:
        profiles[FIRST_PROFILE] = {k: shared[k] for k in PROFILE_KEYS}
    everyday = profile_name(raw.get("everyday"))
    everyday = everyday if everyday in profiles else next(iter(profiles))
    seeded = raw.get("seeded")
    if not isinstance(seeded, list):  # a file from before `seeded` was given the first four; a new one has them all
        seeded = list(FIRST_SEEDED) if ("rules" in raw or "profiles" in raw) else [r.name for r in rules_mod.DEFAULT_RULES]
    seeded = [str(n) for n in seeded]
    for k, r in enumerate(rules_mod.DEFAULT_RULES):
        if r.name not in seeded:
            later = {d.name.lower() for d in rules_mod.DEFAULT_RULES[k + 1:]}
            for p in profiles.values():
                if not any(d["name"].lower() == r.name.lower() for d in p["rules"]):
                    # in front of the pre-built rule it comes before, since the first rule that applies wins
                    at = next((i for i, d in enumerate(p["rules"]) if d["name"].lower() in later), len(p["rules"]))
                    p["rules"].insert(at, rules_mod.rule_to_dict(r))
            seeded.append(r.name)
    return {**{k: shared[k] for k in SHARED}, "profiles": profiles, "everyday": everyday, "seeded": seeded}


def flat(s, name=None):
    """One profile with the shared parts, the shape the show and the Today line use.
    The everyday profile unless another is named and exists; `profile` says which.
    Settings that are flat already come back as they are."""
    if "profiles" not in s:
        return s
    name = name if name in s["profiles"] else s["everyday"]
    return {**{k: s[k] for k in SHARED}, **s["profiles"][name], "profile": name}


def clean_flat(raw):
    """One profile's settings, or the shared parts, with defaults filled in and bad
    values put right: unknown effects dropped, at least one effect kept, the hold
    time within sense, switches made true or false."""
    s = dict(FLAT_DEFAULTS)
    s["news_skips"] = {k: list(v) for k, v in news_mod.SKIP_DEFAULTS.items()}
    s["news_from"] = list(s["news_from"])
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
        for k in ("backdrop", "caption", "source", "on_this_day", "weather", "weather_over", "news", "borders"):
            if k in raw:
                s[k] = bool(raw[k])
        for k in ("otd_every", "otd_linger", "countdowns_many"):
            try:
                s[k] = int(raw.get(k, s[k]))
            except (TypeError, ValueError):
                pass
        if isinstance(raw.get("sources"), dict):
            s["sources"] = {str(k): str(v).strip() for k, v in raw["sources"].items() if str(v).strip()}
        if isinstance(raw.get("birthdays"), dict):
            s["birthdays"] = {b.name: {"month": b.month, "day": b.day, "week": b.week}
                              for b in rules_mod.birthdays_from_dict(raw["birthdays"])}
        s["dates"], s["dates_off"] = occasions_mod.own_from(raw.get("dates")), occasions_mod.off_from(raw.get("dates_off"))
        if isinstance(raw.get("rules"), list):  # a list, even empty: the pre-built ones were seeded and may have been deleted
            kept = [rules_mod.rule_from_dict(d) for d in raw["rules"] if isinstance(d, dict)]
            s["rules"] = [rules_mod.rule_to_dict(r) for r in kept if r]
        try:
            s["text_size"] = round(float(raw.get("text_size", s["text_size"])), 2)
        except (TypeError, ValueError):
            pass
        if raw.get("show") in SHOW:
            s["show"] = raw["show"]
        if raw.get("weather_at") in WEATHER_AT:  # from before each part had its own place
            s["now_at"] = s["days_at"] = s["rain_at"] = raw["weather_at"]
        if "rain_chart" in raw and not raw["rain_chart"]:
            s["rain_at"] = "off"
        for k, allowed in (("weather_days", WEATHER_DAYS), ("weather_size", SIZES), ("news_size", SIZES), ("news_at", NEWS_AT), ("news_shade", NEWS_SHADE), ("units", UNITS),
                           *((f"{p}_at", WEATHER_AT) for p in WEATHER_PARTS + DATE_PARTS), *((f"{p}_back", WEATHER_BACK) for p in WEATHER_PARTS + DATE_PARTS)):
            if raw.get(k) in allowed:
                s[k] = raw[k]
        if "news_from" in raw:
            s["news_from"] = news_mod.sources_from(raw["news_from"])
        if isinstance(raw.get("news_skips"), dict):  # a list, even empty, stays: the starting words may have been removed
            for source, given in raw["news_skips"].items():
                if source in news_mod.SOURCES and isinstance(given, list):
                    words = []
                    for w in given:
                        w = " ".join(w.split())[:WORD_MAX] if isinstance(w, str) else ""
                        if w.replace("*", "").strip() and w.lower() not in (x.lower() for x in words):
                            words.append(w)
                    s["news_skips"][source] = words[:SKIP_MAX]
        if isinstance(raw.get("town"), str):
            s["town"] = " ".join(raw["town"].split())[:TOWN_MAX]
        s["place"] = clean_place(raw.get("place"))
    s["hold"] = max(HOLD_MIN, min(HOLD_MAX, s["hold"]))
    s["otd_linger"] = max(HOLD_MIN, min(HOLD_MAX, s["otd_linger"]))
    s["otd_every"] = max(EVERY_MIN, min(EVERY_MAX, s["otd_every"]))
    s["countdowns_many"] = max(occasions_mod.MANY_MIN, min(occasions_mod.MANY_MAX, s["countdowns_many"]))
    s["text_size"] = max(TEXT_MIN, min(TEXT_MAX, s["text_size"]))
    return s


def clean_place(p):
    """The town as weather.find_place found it, or None: a position to two decimal places, a name."""
    if not isinstance(p, dict):
        return None
    try:
        lat, lon = round(float(p["lat"]), 2), round(float(p["lon"]), 2)
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not str(p.get("name") or "").strip():
        return None
    return {"name": str(p["name"]).strip()[:TOWN_MAX], "admin1": str(p.get("admin1") or "")[:TOWN_MAX],
            "country": str(p.get("country") or "")[:TOWN_MAX], "country_code": str(p.get("country_code") or "")[:2].upper(),
            "lat": lat, "lon": lon}


DEFAULTS = clean({})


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
    """The settings page sends what it shows, which has no `seeded`; the file's is kept."""
    path = Path(path)
    if isinstance(settings, dict) and "seeded" not in settings:
        settings = {**settings, "seeded": load(path)["seeded"] if path.exists() else list(FIRST_SEEDED)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(settings), indent=2), encoding="utf-8")
