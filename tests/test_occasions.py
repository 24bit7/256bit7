"""The countdowns (Ben, 29 Dec 2026): the dates each year, and the next few of any kind."""
from datetime import date

import occasions
from occasions import Coming, coming
from rules import Birthday

SAM, ALEX = Birthday("Sam", 1, 7), Birthday("Alex", 1, 15)


def on(year):
    return {name: d for d, name in occasions.occasions(year)}


def test_the_dates_are_right_in_several_years():
    # from gov.uk's bank holidays and the church calendar
    assert [on(y)["Easter"] for y in (2024, 2025, 2026, 2027, 2028)] == \
        [date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28), date(2028, 4, 16)]
    assert [on(y)["Pancake Day"] for y in (2024, 2025, 2026, 2027)] == \
        [date(2024, 2, 13), date(2025, 3, 4), date(2026, 2, 17), date(2027, 2, 9)]
    assert [on(y)["May bank holiday"] for y in (2023, 2026, 2027)] == [date(2023, 5, 1), date(2026, 5, 4), date(2027, 5, 3)]
    assert [on(y)["Spring bank holiday"] for y in (2025, 2026, 2027)] == [date(2025, 5, 26), date(2026, 5, 25), date(2027, 5, 31)]
    assert [on(y)["August bank holiday"] for y in (2025, 2026, 2027)] == [date(2025, 8, 25), date(2026, 8, 31), date(2027, 8, 30)]
    assert [on(y)["Mother's Day"] for y in (2024, 2025, 2026, 2027)] == \
        [date(2024, 3, 10), date(2025, 3, 30), date(2026, 3, 15), date(2027, 3, 7)], "the UK's, Mothering Sunday"
    assert [on(y)["Father's Day"] for y in (2024, 2025, 2026, 2027)] == [date(2024, 6, 16), date(2025, 6, 15), date(2026, 6, 21), date(2027, 6, 20)]
    assert (on(2027)["Halloween"], on(2027)["Guy Fawkes"], on(2027)["Christmas"], on(2027)["New Year's Eve"]) == \
        (date(2027, 10, 31), date(2027, 11, 5), date(2027, 12, 25), date(2027, 12, 31))


def test_the_next_six_whatever_they_are_soonest_first_and_over_new_year():
    # Ben: "the next 5 next dates, regardless of birthdays etc.", then "from 1 - 8 in options, and go to 6 by default"
    pat = Birthday("Pat", 1, 30)
    assert coming(date(2026, 12, 29), [ALEX, pat, SAM]) == [
        [2, "New Year's Eve"], [9, "Sam's birthday"], [17, "Alex's birthday"], [32, "Pat's birthday"], [42, "Pancake Day"], [68, "Mother's Day"]]
    assert [n for _, n in coming(date(2027, 8, 31))] == ["Halloween", "Guy Fawkes", "Christmas", "New Year's Eve", "Pancake Day", "Mother's Day"], "no birthdays set"
    assert [len(Coming([], how_many=n).now()) for n in (1, 8)] == [1, 8]


def test_dates_of_your_own_and_ones_left_out():
    # Ben: "allow for custom dates in settings, in case someone from New Zealand ever wants to use the app"
    sunday, monday = 6, 0
    nz = occasions.own_from([{"name": "Mother's Day", "month": 5, "nth": 2, "weekday": sunday}, {"name": "Father's Day", "month": 9, "nth": 1, "weekday": sunday},
                             {"name": "Labour Day", "month": 10, "nth": 4, "weekday": monday}, {"name": " Waitangi  Day ", "month": 2, "day": 6},
                             {"name": "Last Friday", "month": 12, "nth": -1, "weekday": 4}])
    got = {n: date.fromordinal(date(2027, 1, 1).toordinal() + d) for d, n in reversed(coming(date(2027, 1, 1), how_many=99, own=nz, off=["Guy Fawkes", "May bank holiday"]))}
    assert (got["Mother's Day"], got["Father's Day"]) == (date(2027, 5, 9), date(2027, 9, 5)), "in place of the UK's"
    assert (got["Labour Day"], got["Waitangi Day"], got["Last Friday"]) == (date(2027, 10, 25), date(2027, 2, 6), date(2027, 12, 31))
    names = [n for _, n in coming(date(2027, 1, 1), how_many=99, own=nz, off=["Guy Fawkes", "May bank holiday"])]
    assert names.count("Mother's Day") == 2 and not {"Guy Fawkes", "May bank holiday"} & set(names)
    assert coming(date(2027, 12, 25), [Birthday("Noel", 12, 25)], own=[{"name": "Our day", "month": 12, "day": 25}])[:3] == \
        [[0, "Noel's birthday"], [0, "Our day"], [0, "Christmas"]]


def test_a_date_that_isnt_one_is_left_out():
    bad = [{"name": "", "month": 5, "day": 1}, {"name": "x", "month": 2, "day": 30}, {"name": "x", "month": 13, "day": 1}, {"name": "x", "month": 5},
           {"name": "x", "month": 5, "nth": 5, "weekday": 1}, {"name": "x", "month": 5, "nth": 1, "weekday": 7}, {"name": "x", "month": 5, "nth": 1},
           {"name": "x", "month": "May", "day": 1}, "x", None]
    assert occasions.own_from(bad) == [] and occasions.own_from("x") == []
    assert occasions.own_from([{"name": "Leap day", "month": 2, "day": 29}]) == [{"name": "Leap day", "month": 2, "day": 29}]
    assert occasions.off_from(["Easter", "Nonsense"]) == ["Easter"] and occasions.off_from(None) == []
    assert len(occasions.own_from([{"name": "x", "month": 1, "day": 1}] * 50)) == 30


def test_days_off_together_count_once():
    names = [n for _, n in coming(date(2027, 1, 1), how_many=40)]
    assert not {"Good Friday", "Easter Monday", "Boxing Day", "New Year's Day"} & set(names)
    assert names.count("Easter") == 2, "this year's and next"


def test_a_birthday_today_shared_and_on_the_29th_of_february():
    assert coming(date(2027, 1, 7), [SAM])[0] == [0, "Sam's birthday"]
    assert coming(date(2027, 1, 8), [SAM], 40)[-1][0] <= 730 and [364, "Sam's birthday"] in coming(date(2027, 1, 8), [SAM], 40), "then next year's"
    twin = Birthday("Robin", 1, 7)
    assert coming(date(2027, 1, 1), [SAM, twin])[0] == [6, "Sam and Robin's birthdays"]
    leap = Birthday("Lee", 2, 29)
    assert [27, "Lee's birthday"] in coming(date(2027, 2, 1), [leap]), "the 28th in a year without one"
    assert [28, "Lee's birthday"] in coming(date(2028, 2, 1), [leap])
    assert coming(date(2027, 12, 25), [Birthday("Noel", 12, 25)])[:2] == [[0, "Noel's birthday"], [0, "Christmas"]]


def test_the_days_change_at_midnight():
    day = [date(2026, 12, 30)]
    c = Coming([SAM], today=lambda: day[0])
    assert c.now()[0] == [1, "New Year's Eve"]
    day[0] = date(2026, 12, 31)
    assert c.now()[0] == [0, "New Year's Eve"]
    day[0] = date(2027, 1, 1)
    assert c.now()[0] == [6, "Sam's birthday"]
