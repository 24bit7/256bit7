r"""The countdowns on the show: the next few dates, soonest first (Ben, 29 Dec 2026), six of them unless
Settings says otherwise (Ben, 31 Dec 2026).

Birthdays come from Settings; the occasions are worked out here for any year, so nothing is looked up and
nothing needs updating: Pancake Day, Mother's Day, Easter, Father's Day, the May, spring and August bank holidays, Halloween, Guy
Fawkes, Christmas and New Year's Eve. Days off that fall together count once, under the main one: Easter
for Good Friday and Easter Monday, Christmas for Boxing Day, New Year's Eve for New Year's Day. A bank
holiday moved or added for one year only (a coronation, a jubilee) isn't known here.

They're the UK's. For anywhere else (Ben: "in case someone from New Zealand ever wants to use the app")
Settings can leave any of them out (`dates_off`, by name) and add its own (`dates`), every year on a day
{name, month, day}, or on a weekday that moves {name, month, nth, weekday}: New Zealand's Mother's Day is
the second Sunday in May, nth 2 and weekday 6. nth -1 is the last. One of your own with the name of one
of these takes its place.
"""
from datetime import date, timedelta

from rules import easter, safe_date

HOW_MANY = 6
MANY_MIN, MANY_MAX = 1, 8
NAME_MAX, OWN_MAX = 40, 30  # how long a date's name is, and how many of your own
NTH = (1, 2, 3, 4, -1)


def nth_weekday(year, month, nth, weekday):
    """The first (1) to fourth (4), or the last (-1), of a weekday in a month; Monday is 0."""
    if nth < 0:
        end = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
        return end - timedelta(days=(end.weekday() - weekday) % 7)
    d = date(year, month, 1)
    return d + timedelta(days=(weekday - d.weekday()) % 7 + 7 * (nth - 1))


def occasions(year):
    """[(date, name)] for one year."""
    sunday = easter(year)
    return [(sunday - timedelta(days=47), "Pancake Day"), (sunday - timedelta(days=21), "Mother's Day"), (sunday, "Easter"),
            (nth_weekday(year, 5, 1, 0), "May bank holiday"), (nth_weekday(year, 5, -1, 0), "Spring bank holiday"),
            (nth_weekday(year, 6, 3, 6), "Father's Day"), (nth_weekday(year, 8, -1, 0), "August bank holiday"), (date(year, 10, 31), "Halloween"),
            (date(year, 11, 5), "Guy Fawkes"), (date(year, 12, 25), "Christmas"), (date(year, 12, 31), "New Year's Eve")]


NAMES = tuple(name for _, name in occasions(2026))


def own_from(given):
    """Your own dates as settings.json keeps them: tidied, and any that isn't a date left out."""
    out = []
    for d in given if isinstance(given, list) else ():
        try:
            name, month = " ".join(str(d.get("name") or "").split())[:NAME_MAX].strip(), int(d.get("month") or 0)
            if d.get("nth"):
                nth, weekday = int(d["nth"]), int(d.get("weekday"))
                good, kept = nth in NTH and 0 <= weekday <= 6 and 1 <= month <= 12, {"name": name, "month": month, "nth": nth, "weekday": weekday}
            else:
                day = int(d.get("day") or 0)
                good, kept = bool(date(2024, month, day)), {"name": name, "month": month, "day": day}  # a leap year, for the 29th of February
        except (AttributeError, TypeError, ValueError):
            continue
        if good and name:
            out.append(kept)
    return out[:OWN_MAX]


def off_from(given):
    """The names of the dates here that Settings leaves out."""
    return [n for n in NAMES if n in given] if isinstance(given, list) else []


def own_dates(year, own):
    return [(nth_weekday(year, d["month"], d["nth"], d["weekday"]) if d.get("nth") else safe_date(year, d["month"], d["day"]), d["name"]) for d in own]


def birthday_dates(year, birthdays):
    """[(date, name)] for one year, people who share a day on one line."""
    days = {}
    for b in birthdays:
        days.setdefault(safe_date(year, b.month, b.day), []).append(b.name)
    return [(d, names[0] + "'s birthday" if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] + "'s birthdays")
            for d, names in days.items()]


def coming(today, birthdays=(), how_many=HOW_MANY, own=(), off=()):
    """[[days to go, name]], soonest first; nought is today. On the same day a birthday comes first, then one of your own."""
    left_out = {n.lower() for n in off} | {d["name"].lower() for d in own}
    here = lambda year: [(d, name) for d, name in occasions(year) if name.lower() not in left_out]
    found = [(d, k, name) for year in (today.year, today.year + 1)
             for k, dates in enumerate((birthday_dates(year, birthdays), own_dates(year, own), here(year))) for d, name in dates if d >= today]
    return [[(d - today).days, name] for d, _, name in sorted(found)[:how_many]]


class Coming:
    """The countdowns for a show, worked out afresh each time it asks, so they change at midnight."""

    def __init__(self, birthdays=(), today=date.today, how_many=HOW_MANY, own=(), off=()):
        self.birthdays, self.today, self.how_many, self.own, self.off = list(birthdays), today, how_many, list(own), list(off)

    def now(self):
        return coming(self.today(), self.birthdays, self.how_many, self.own, self.off)
