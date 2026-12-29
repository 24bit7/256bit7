r"""The countdowns on the show: the next five dates, soonest first (Ben, 29 Dec 2026).

Birthdays come from Settings; the occasions are worked out here for any year, so nothing is looked up and
nothing needs updating: Pancake Day, Easter, the May, spring and August bank holidays, Halloween, Guy
Fawkes, Christmas and New Year's Eve. Days off that fall together count once, under the main one: Easter
for Good Friday and Easter Monday, Christmas for Boxing Day, New Year's Eve for New Year's Day. A bank
holiday moved or added for one year only (a coronation, a jubilee) isn't known here.
"""
from datetime import date, timedelta

from rules import easter, safe_date

HOW_MANY = 5


def first_monday(year, month):
    d = date(year, month, 1)
    return d + timedelta(days=-d.weekday() % 7)


def last_monday(year, month):
    d = date(year, month, 31)  # May and August
    return d - timedelta(days=d.weekday())


def occasions(year):
    """[(date, name)] for one year."""
    sunday = easter(year)
    return [(sunday - timedelta(days=47), "Pancake Day"), (sunday, "Easter"),
            (first_monday(year, 5), "May bank holiday"), (last_monday(year, 5), "Spring bank holiday"),
            (last_monday(year, 8), "August bank holiday"), (date(year, 10, 31), "Halloween"),
            (date(year, 11, 5), "Guy Fawkes"), (date(year, 12, 25), "Christmas"), (date(year, 12, 31), "New Year's Eve")]


def birthday_dates(year, birthdays):
    """[(date, name)] for one year, people who share a day on one line."""
    days = {}
    for b in birthdays:
        days.setdefault(safe_date(year, b.month, b.day), []).append(b.name)
    return [(d, names[0] + "'s birthday" if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] + "'s birthdays")
            for d, names in days.items()]


def coming(today, birthdays=(), how_many=HOW_MANY):
    """[[days to go, name]], soonest first; nought is today. A birthday comes before an occasion on the same day."""
    found = [(d, k, name) for year in (today.year, today.year + 1)
             for k, dates in enumerate((birthday_dates(year, birthdays), occasions(year))) for d, name in dates if d >= today]
    return [[(d - today).days, name] for d, _, name in sorted(found)[:how_many]]


class Coming:
    """The countdowns for a show, worked out afresh each time it asks, so they change at midnight."""

    def __init__(self, birthdays=(), today=date.today):
        self.birthdays, self.today = list(birthdays), today

    def now(self):
        return coming(self.today(), self.birthdays)
