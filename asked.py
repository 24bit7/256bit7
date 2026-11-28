r"""What Alexa was asked for, for a while (Ben, 27 Nov 2026, mock-up ui\mock_asked.html).

"Show Evie", "show Evie and Bear", "play Nana Special" and an everyday rule such as "show Pick
on Julie" take over: every show uses it until the time is up, Windows' own screensaver too, and
then it's the everyday show again. How long is said on the end ("for a day", "for an hour", "for
two days"); with nothing said it's three hours. A dated rule asked for out of season ("show
Christmas") doesn't take over: it is one show, as before. A new request replaces the one that's
on, and stop or the settings page's End Now ends it.

It lives in cache\asked.json: {kind, profile, rule, who, label, until}, until in epoch seconds.
"""
import json
import time
from datetime import datetime
from pathlib import Path

DEFAULT = 3 * 3600
LONGEST = 31 * 86400
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20, "thirty": 30,
           "forty": 40, "forty five": 45, "ninety": 90, "couple": 2, "a couple": 2, "a couple of": 2}
UNITS = {"minute": 60, "minutes": 60, "min": 60, "mins": 60, "hour": 3600, "hours": 3600,
         "day": 86400, "days": 86400, "week": 7 * 86400, "weeks": 7 * 86400}
FILLER = {"please", "now"}
HOURS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def _length(words):
    """Seconds for the words after "for" ("an hour", "two days", "the day", "half an hour",
    "an hour and a half", "90 minutes"), or None when they aren't a length."""
    text = " ".join(words)
    if text in ("the day", "the whole day", "a whole day", "today"):
        return 86400
    if text in ("half an hour", "a half hour", "half hour"):
        return 1800
    half = text.endswith(" and a half")
    if half:
        text = text[: -len(" and a half")]
    parts = text.rsplit(" ", 1)
    if len(parts) != 2 or parts[1] not in UNITS:
        return None
    amount, unit = parts[0].removesuffix(" of"), UNITS[parts[1]]
    if amount in NUMBERS:
        n = NUMBERS[amount]
    else:
        try:
            n = float(amount)
        except ValueError:
            return None
    seconds = (n + (0.5 if half else 0)) * unit
    return int(seconds) if 0 < seconds <= LONGEST else None


def parse_length(heard):
    """("Evie", 86400) from "Evie for a day"; (heard, None) when no length is on the end."""
    words = str(heard or "").split()
    while words and words[-1].lower().strip(".,") in FILLER:
        words.pop()
    for i in range(len(words) - 1, 0, -1):
        if words[i].lower() == "for":
            seconds = _length([w.lower().strip(".,") for w in words[i + 1:]])
            if seconds:
                return " ".join(words[:i]), seconds
    return str(heard or "").strip(), None


def until_for(seconds=None, now=None):
    """When a request ends: now plus what was said, or three hours, on the next five minutes."""
    end = (now or time.time()) + (seconds or DEFAULT)
    return float(int((end + 299) // 300 * 300))


def save(path, pick, until):
    data = {"kind": pick.kind, "profile": pick.profile, "rule": pick.rule, "who": list(pick.who),
            "label": pick.label, "until": float(until)}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def current(path, now=None):
    """What's asked for, or None when nothing is or its time is up."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if float(data["until"]) > (now or time.time()):
            return data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def clear(path, now=None):
    """End it. True when something was asked for and still running."""
    was = current(path, now) is not None
    try:
        Path(path).unlink()
    except OSError:
        pass
    return was


def show_args(data):
    """The show's arguments for what's asked for (main.show_args's keys)."""
    return {"profile": data.get("profile"), "who": list(data.get("who") or []), "rule_name": data.get("rule")}


def _clock(dt, words):
    if not words:
        return f"{dt:%H:%M}"
    h, m = dt.hour, dt.minute
    name = {0: "midnight", 12: "midday"}

    def hour(x):
        return name.get(x % 24) or HOURS[(x % 12 or 12) - 1]
    if m == 0:
        return name.get(h) or f"{hour(h)} o'clock"
    if m == 15:
        return f"quarter past {hour(h)}"
    if m == 30:
        return f"half past {hour(h)}"
    if m == 45:
        return f"a quarter to {hour(h + 1)}"
    return f"{h % 12 or 12}:{m:02d}"


def until_text(until, now=None, spoken=False, seconds=None):
    """"until 02:45", "until 02:45 tomorrow", "until Sunday at 23:45"; spoken, for Alexa,
    "until a quarter to three" and, for a day exactly, "until this time tomorrow"."""
    now = datetime.fromtimestamp(now or time.time())
    end = datetime.fromtimestamp(until)
    days = (end.date() - now.date()).days
    if spoken and seconds == 86400:
        return "until this time tomorrow"
    clock = _clock(end, spoken)
    if days == 1 and end.hour < 6 and now.hour >= 18:
        days = 0  # the small hours after an evening are still tonight: "until a quarter to three"
    if days <= 0:
        return f"until {clock}"
    if days == 1:
        return f"until {clock} tomorrow"
    if days < 7:
        return f"until {end:%A} at {clock}"
    return f"until {end.day} {MONTHS[end.month - 1]} at {clock}"
