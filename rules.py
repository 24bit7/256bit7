r"""Birthdays and rules: what the screensaver shows on a special day.

A birthday is a named person (from Amazon's people) with a day and month, shown
on the day or the week around it: their photos from any year. A rule has dates
(or Easter weekend, worked out per year), whether the photos must have been
taken in those days of any year, who (anyone, named people, or everything),
tags that count on their own, and whether it runs alone or mixed in one in
three. A birthday beats a rule; the first rule that fits wins; a rule with no
photos steps aside. Nothing here touches a window or Amazon.

Profiles (Ben, 27 Nov 2026) brought Every day as a kind, hours ("only from 00:00
to 01:00", which may run past midnight: then the small hours count as the day
before), and `silly`, stored for Silly Faces in stage three. Every day ignores
the taken tick, since every photo was taken on some day.

Borders (Ben, 25 Dec 2026): a rule may name a border drawn round the screen on its days
(`border`, one of BORDERS, "" for none); a birthday always gets the birthday one. Only drawn
while the Borders setting is on. A rule saved before borders, with no `border` key, takes the
pre-built rule's of the same name, so Christmas gets its lights without a trip to Settings.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
WEEK_EITHER_SIDE = 3
MIXED_EVERY = 3  # a Mixed in rule takes every third photo
BORDERS = ("christmas", "halloween", "fireworks", "easter")  # a rule's; "birthday" is a birthday's own
BIRTHDAY_BORDER = "birthday"


def easter(year):
    """Easter Sunday (Gregorian, the anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def clock(text):
    """'0:30', '00:30' or '0030' as '00:30'; None when it isn't a time of day."""
    t = str(text or "").strip().replace(".", ":")
    if ":" in t:
        h, _, m = t.partition(":")
    elif t.isdigit() and len(t) > 2:
        h, m = t[:-2], t[-2:]
    else:
        h, m = t, "0"
    try:
        h, m = int(h), int(m)
    except ValueError:
        return None
    return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None


def hours_from(v):
    """[from, to] as a pair of clock times, or None: not a pair, a bad time, or both the same."""
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        return None
    a, b = clock(v[0]), clock(v[1])
    return (a, b) if a and b and a != b else None


def safe_date(year, month, day):
    """29 February in a year without one is the 28th."""
    try:
        return date(year, month, day)
    except ValueError:
        return date(year, month, 28)


@dataclass
class Birthday:
    name: str
    month: int
    day: int
    week: bool = False

    def applies(self, today):
        bd = safe_date(today.year, self.month, self.day)
        if self.week:
            return abs((today - bd).days) <= WEEK_EITHER_SIDE or abs((today - safe_date(today.year - 1, self.month, self.day)).days) <= WEEK_EITHER_SIDE \
                or abs((today - safe_date(today.year + 1, self.month, self.day)).days) <= WEEK_EITHER_SIDE
        return today == bd


@dataclass
class RuleDef:
    name: str
    kind: str = "dates"  # or "easter", or "everyday"
    start: tuple = (1, 1)  # (month, day)
    end: tuple = (1, 1)
    taken: bool = True  # photos taken in those days of any year
    who: object = "anyone"  # "anyone", "everything", or a list of names
    tags: tuple = ()
    mixed: bool = True
    hours: tuple = None  # ("00:00", "01:00"), or None for all day
    silly: bool = False  # Silly Faces: only photos with faces in, and every face gets a look
    border: str = ""  # drawn round the screen on its days, one of BORDERS, "" for none

    def day_of(self, now):
        """The day whose rule this moment counts under, or None when it's outside the hours.
        A plain date has no time, so the hours aren't asked."""
        if not isinstance(now, datetime):
            return now
        if not self.hours:
            return now.date()
        t, (a, b) = now.strftime("%H:%M"), self.hours
        if a < b:
            return now.date() if a <= t < b else None
        if t >= a:
            return now.date()
        return now.date() - timedelta(days=1) if t < b else None  # past midnight: still the evening before

    def span(self, year):
        """The run of days this rule covers in a given year, as (first, last)."""
        if self.kind == "easter":
            sunday = easter(year)
            return sunday - timedelta(days=2), sunday + timedelta(days=1)
        first = safe_date(year, *self.start)
        last = safe_date(year, *self.end)
        if last < first:  # crosses New Year
            last = safe_date(year + 1, *self.end)
        return first, last

    def halloween(self):
        """Silly Faces on a rule whose days take in 31 October: Zombie and Demon, and only then
        (Ben, 28 Nov 2026). It goes by the rule's days rather than today's, so the rule asked for by
        voice in March still gets them."""
        return bool(self.silly) and self.kind == "dates" and self.applies(date(2001, 10, 31))

    def applies(self, now):
        today = self.day_of(now)
        if today is None:
            return False
        if self.kind == "everyday":
            return True
        for year in (today.year - 1, today.year):
            first, last = self.span(year)
            if first <= today <= last:
                return True
        return False

    def taken_in_days(self, d):
        if self.kind == "everyday":
            return True
        if d is None:
            return False
        for year in (d.year - 1, d.year):
            first, last = self.span(year)
            if first <= d <= last:
                return True
        return False


DEFAULT_RULES = (
    RuleDef("Christmas", "dates", (12, 20), (12, 27), True, "anyone", ("tree",), True, border="christmas"),
    # any photo with a face in, on the day, as a zombie or a demon (Ben, 28 Nov 2026). Above Halloween,
    # since the first rule that applies wins and Halloween's days take in the 31st.
    RuleDef("Halloween Faces", "dates", (10, 31), (10, 31), False, "anyone", (), False, None, True, "halloween"),
    RuleDef("Halloween", "dates", (10, 29), (11, 1), True, "anyone", (), True, border="halloween"),
    RuleDef("Guy Fawkes Night", "dates", (11, 5), (11, 5), True, "anyone", ("fireworks",), True, border="fireworks"),
    RuleDef("Easter weekend", "easter", (1, 1), (1, 1), True, "everything", (), True, border="easter"),
    # any photo with a face in, on the day, every one silly (Ben, 27 Nov 2026; added to existing files once, settings.SEEDED)
    RuleDef("April Fools", "dates", (4, 1), (4, 1), False, "anyone", (), False, None, True),
)


def rule_to_dict(r):
    return {"name": r.name, "kind": r.kind, "start": list(r.start), "end": list(r.end), "taken": r.taken,
            "who": r.who if isinstance(r.who, str) else list(r.who), "tags": list(r.tags), "mixed": r.mixed,
            "hours": list(r.hours) if r.hours else None, "silly": r.silly, "border": r.border}


def border_from(d, name):
    """A rule's border: as saved if it's one we draw, the pre-built rule's of that name when the
    rule was saved before borders (no key), else none."""
    if "border" in d:
        return d["border"] if d["border"] in BORDERS else ""
    return next((r.border for r in DEFAULT_RULES if r.name.lower() == name.lower()), "")


def rule_from_dict(d):
    try:
        who = d.get("who", "anyone")
        if not isinstance(who, str):
            who = [str(w) for w in who if str(w).strip()] or "anyone"
        elif who not in ("anyone", "everything"):
            who = "anyone"
        kind = d.get("kind") if d.get("kind") in ("dates", "easter", "everyday") else "dates"
        start = (int(d.get("start", [1, 1])[0]), int(d.get("start", [1, 1])[1]))
        end = (int(d.get("end", start)[0]), int(d.get("end", start)[1]))
        if not (1 <= start[0] <= 12 and 1 <= start[1] <= 31 and 1 <= end[0] <= 12 and 1 <= end[1] <= 31):
            return None
        name = str(d.get("name", "Rule")).strip() or "Rule"
        return RuleDef(name, kind, start, end, bool(d.get("taken", True)),
                       who, tuple(str(t) for t in d.get("tags", []) if str(t).strip()), bool(d.get("mixed", True)),
                       hours_from(d.get("hours")), bool(d.get("silly", False)), border_from(d, name))
    except (TypeError, ValueError, IndexError, AttributeError):
        return None


def birthdays_from_dict(d):
    out = []
    for name, v in (d or {}).items():
        try:
            m, day = int(v.get("month", 0)), int(v.get("day", 0))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= m <= 12 and 1 <= day <= 31:
            out.append(Birthday(str(name), m, day, bool(v.get("week", False))))
    return out


class Matcher:
    """Something with .matches(photo), as photos.Library.all wants, for a birthday or a rule.
    `show` is the everyday Rule from the Show setting (faces, scenery) or None."""

    def __init__(self, show=None, people=(), rule=None):
        self.show = show
        self.people = tuple(p.lower() for p in people)
        self.rule = rule

    def matches(self, photo):
        if self.people:  # a birthday: their photos from any year
            return any(p in {x.lower() for x in photo.people} for p in self.people)
        r = self.rule
        if r.silly and not photo.faces:
            return False  # Silly Faces needs a face to be silly with
        if r.taken and not r.taken_in_days(photo.date):
            return False
        if r.tags and any(t.lower() in {x.lower() for x in photo.tags} for t in r.tags):
            return True  # a tag you chose counts, nobody in it or not
        if r.who == "everything":
            return True
        if isinstance(r.who, list):
            return any(w.lower() in {x.lower() for x in photo.people} for w in r.who)
        return self.show.matches(photo) if self.show else True  # anyone: as Show has it


@dataclass
class Plan:
    """What applies today: a label for the Today line, the matcher, whether it's mixed in."""
    label: str
    matcher: object = None
    mixed: bool = False
    names: tuple = ()
    silly: bool = False  # the rule has Silly Faces ticked: every face in every photo gets a look
    halloween: bool = False  # and its days take in 31 October, so the looks are Zombie and Demon
    border: str = ""  # round the screen while it applies: the rule's, or BIRTHDAY_BORDER


def plan_for(now, birthdays, rules, show=None):
    """The plan for now (a datetime, so rule hours count; a date skips them), before counting
    photos. None when nothing special applies."""
    today = now.date() if isinstance(now, datetime) else now
    names = tuple(b.name for b in birthdays if b.applies(today))
    if names:
        return Plan(" and ".join(names) + ("'s birthday" if len(names) == 1 else "'s birthdays"),
                    Matcher(show, people=names), False, names, border=BIRTHDAY_BORDER)
    for r in rules:
        if r.applies(now):
            return Plan(r.name + (f" until {r.hours[1]}" if r.hours and isinstance(now, datetime) else ""),
                        Matcher(show, rule=r), r.mixed, silly=r.silly, halloween=r.halloween(), border=r.border)
    return None


def today_line(today, plan, count, show_name, show_count):
    """The sentence at the top of the Rules card."""
    day = f"{today.day} {MONTHS[today.month - 1]}"
    if plan is None:
        return f"Today, {day}: nothing special, so it's {show_name}, {show_count:,} photos."
    if count == 0:
        return f"Today, {day}: {plan.label}, but no photos fit, so it's {show_name}, {show_count:,} photos."
    how = "mixed in, one in three" if plan.mixed else "only"
    return f"Today, {day}: {plan.label}, {count:,} photos, {how}."
