"""rules.py: Easter, spans, birthdays, precedence, and which photos a rule lets through."""
from datetime import date

from fakes import FakeAmazon, node
from photos import Library, Rule
from rules import (DEFAULT_RULES, Birthday, Matcher, RuleDef, birthdays_from_dict, easter, plan_for,
                   rule_from_dict, rule_to_dict, today_line)


def test_easter_sundays():
    assert [easter(y) for y in (2021, 2024, 2025, 2026)] == [date(2021, 4, 4), date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5)]


def test_rule_span_and_applies_including_new_year():
    xmas = RuleDef("Christmas", "dates", (12, 20), (12, 27))
    assert xmas.applies(date(2026, 12, 25)) and not xmas.applies(date(2026, 12, 28))
    ny = RuleDef("New Year", "dates", (12, 30), (1, 2))
    assert ny.applies(date(2026, 12, 31)) and ny.applies(date(2027, 1, 1)) and not ny.applies(date(2027, 1, 3))
    assert ny.taken_in_days(date(2024, 1, 1)) and not ny.taken_in_days(date(2024, 1, 5))
    easter_wknd = RuleDef("Easter", "easter")
    assert easter_wknd.span(2026) == (date(2026, 4, 3), date(2026, 4, 6))
    assert easter_wknd.applies(date(2026, 4, 3)) and not easter_wknd.applies(date(2026, 4, 7))
    assert easter_wknd.taken_in_days(date(2024, 3, 29)) and not easter_wknd.taken_in_days(date(2024, 4, 5))


def test_birthday_day_and_week():
    b = Birthday("Evie", 3, 14)
    assert b.applies(date(2026, 3, 14)) and not b.applies(date(2026, 3, 15))
    w = Birthday("Evie", 3, 14, week=True)
    assert w.applies(date(2026, 3, 11)) and w.applies(date(2026, 3, 17)) and not w.applies(date(2026, 3, 18))
    ny = Birthday("Jo", 1, 1, week=True)
    assert ny.applies(date(2026, 12, 30))  # the week wraps round the year
    assert Birthday("Leap", 2, 29).applies(date(2026, 2, 28))


def test_birthday_beats_a_rule_and_two_share_a_day():
    bds = [Birthday("Evie", 12, 25), Birthday("Bear", 12, 25)]
    plan = plan_for(date(2026, 12, 25), bds, list(DEFAULT_RULES))
    assert plan.names == ("Evie", "Bear") and plan.label == "Evie and Bear's birthdays" and not plan.mixed
    plan = plan_for(date(2026, 12, 26), bds, list(DEFAULT_RULES))
    assert plan.label == "Christmas" and plan.mixed
    assert plan_for(date(2026, 11, 26), bds, list(DEFAULT_RULES)) is None


def test_matcher_rules(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([
        node(1, taken="2023-12-25T10:00:00.000Z", people=["Evie"], inline=False),  # Christmas, a person
        node(2, taken="2023-12-24T10:00:00.000Z", tags=["tree"], inline=False),  # Christmas, a tree, nobody
        node(3, taken="2023-12-24T10:00:00.000Z", tags=["food"], inline=False),  # Christmas, a plate
        node(4, taken="2023-07-01T10:00:00.000Z", people=["Evie"], inline=False),  # summer
    ]))
    show = Rule(faces=True, scenery=True)
    xmas = DEFAULT_RULES[0]
    got = sorted(p.id for p in lib.all(Matcher(show, rule=xmas)))
    assert got == ["node0001", "node0002"]  # the plate stays out; the tree gets in on its tag
    everything = RuleDef("Any", "dates", (12, 20), (12, 27), True, "everything")
    assert len(lib.all(Matcher(show, rule=everything))) == 3
    named = RuleDef("Evie at Christmas", "dates", (12, 20), (12, 27), True, ["Evie"])
    assert [p.id for p in lib.all(Matcher(show, rule=named))] == ["node0001"]
    anyday = RuleDef("Evie any day", "dates", (12, 20), (12, 27), False, ["Evie"])
    assert sorted(p.id for p in lib.all(Matcher(show, rule=anyday))) == ["node0001", "node0004"]
    assert sorted(p.id for p in lib.all(Matcher(show, people=("evie",)))) == ["node0001", "node0004"]
    lib.close()


def test_rules_round_trip_and_bad_input():
    for r in DEFAULT_RULES:
        assert rule_from_dict(rule_to_dict(r)) == r
    assert rule_from_dict({"name": "x", "start": [13, 1], "end": [1, 1]}) is None
    assert rule_from_dict({"name": "x", "start": [5, 1], "who": "cats"}).who == "anyone"
    assert rule_from_dict({"name": "x", "start": [5, 1], "who": ["Evie", ""]}).who == ["Evie"]
    assert birthdays_from_dict({"Evie": {"month": 3, "day": 14}, "Bad": {"month": 0, "day": 1}, "Odd": "x"}) == [Birthday("Evie", 3, 14)]


def test_today_line_reads_right():
    plan = plan_for(date(2026, 12, 25), [], list(DEFAULT_RULES))
    assert today_line(date(2026, 12, 25), plan, 34, "People and scenery", 2143) == "Today, 25 December: Christmas, 34 photos, mixed in, one in three."
    assert today_line(date(2026, 11, 5), plan_for(date(2026, 11, 5), [], list(DEFAULT_RULES)), 0, "People and scenery", 2143) \
        == "Today, 5 November: Guy Fawkes Night, but no photos fit, so it's People and scenery, 2,143 photos."
    assert today_line(date(2026, 11, 26), None, 0, "Everything", 3600) == "Today, 26 November: nothing special, so it's Everything, 3,600 photos."
