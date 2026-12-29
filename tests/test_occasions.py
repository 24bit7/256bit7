"""The countdowns (Ben, 29 Dec 2026): the dates each year, and the next five of any kind."""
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
    assert (on(2027)["Halloween"], on(2027)["Guy Fawkes"], on(2027)["Christmas"], on(2027)["New Year's Eve"]) == \
        (date(2027, 10, 31), date(2027, 11, 5), date(2027, 12, 25), date(2027, 12, 31))


def test_the_next_five_whatever_they_are_soonest_first_and_over_new_year():
    # Ben: "the next 5 next dates, regardless of birthdays etc."
    pat = Birthday("Pat", 1, 30)
    assert coming(date(2026, 12, 29), [ALEX, pat, SAM]) == [
        [2, "New Year's Eve"], [9, "Sam's birthday"], [17, "Alex's birthday"], [32, "Pat's birthday"], [42, "Pancake Day"]]
    assert [n for _, n in coming(date(2027, 8, 31))] == ["Halloween", "Guy Fawkes", "Christmas", "New Year's Eve", "Pancake Day"], "no birthdays set"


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
