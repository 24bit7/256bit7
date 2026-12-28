"""Borders round the screen (Ben, 25 Dec 2026; DECISIONS): a rule names one, a birthday always has
the birthday one, and they're drawn only while the Borders setting is on, off by default. A rule
saved before borders takes the pre-built rule's of the same name."""
import json
from datetime import date, datetime

import pytest

import settings as settings_mod
import show
from fakes import FakeAmazon, node
from photos import Library
from rules import BORDERS, DEFAULT_RULES, Birthday, RuleDef, plan_for, rule_from_dict, rule_to_dict
from show import Feeder, voice_plan
from test_weather_show import ON, settings_page, show_page  # noqa: F401 (settings_page is a fixture)

UI = show.PAGE.parent


# ---------- which rule has which border ----------

def test_the_pre_built_rules_carry_their_borders_and_a_saved_none_stays_none():
    have = {r.name: r.border for r in DEFAULT_RULES}
    assert have == {"Christmas": "christmas", "Halloween Faces": "halloween", "Halloween": "halloween",
                    "Guy Fawkes Night": "fireworks", "Easter weekend": "easter", "April Fools": ""}
    assert all(b in BORDERS for b in have.values() if b)
    for r in DEFAULT_RULES:
        assert rule_from_dict(rule_to_dict(r)) == r
    xmas = rule_to_dict(DEFAULT_RULES[0])
    assert rule_from_dict({**xmas, "border": ""}).border == "", "None picked for Christmas is kept"
    assert rule_from_dict({**xmas, "border": "disco"}).border == ""


def test_a_rule_saved_before_borders_takes_the_pre_built_ones_by_name():
    old = {k: v for k, v in rule_to_dict(DEFAULT_RULES[0]).items() if k != "border"}
    assert rule_from_dict(old).border == "christmas"
    assert rule_from_dict({**old, "name": "guy fawkes night"}).border == "fireworks"
    assert rule_from_dict({**old, "name": "Nana's visit"}).border == ""
    s = settings_mod.clean({"rules": [old]})  # Ben's file: Christmas got its lights without a trip to Settings
    assert s["profiles"][s["everyday"]]["rules"][0]["border"] == "christmas"


def test_a_birthday_has_the_birthday_border_and_beats_a_rules():
    xmas = DEFAULT_RULES[0]
    assert plan_for(datetime(2026, 12, 25, 9), [], [xmas]).border == "christmas"
    assert plan_for(datetime(2026, 12, 25, 9), [Birthday("Evie", 12, 25)], [xmas]).border == "birthday"
    assert plan_for(date(2026, 3, 3), [], [xmas]) is None


def test_a_rule_asked_for_by_voice_keeps_its_border():
    s = settings_mod.flat(settings_mod.clean({}))
    assert voice_plan(s, rule_name="halloween").border == "halloween"
    assert voice_plan(s, who=("Evie",)).border == ""


def test_borders_are_off_by_default_and_per_profile():
    assert settings_mod.DEFAULTS["profiles"][settings_mod.FIRST_PROFILE]["borders"] is False
    assert "borders" in settings_mod.PROFILE_KEYS
    assert settings_mod.clean_flat({"borders": 1})["borders"] is True


def test_every_photo_carries_the_border_while_the_rule_runs_mixed_in_or_not(tmp_path):
    now = datetime(2026, 12, 25, 10)
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: now)
    am = FakeAmazon([node(1, taken="2023-12-24T12:00:00.000Z"), node(2), node(3)])
    lib.refresh(am)
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda n: plan_for(n, [], [DEFAULT_RULES[0]])  # Christmas, mixed in one in three
    items = [feeder.one() for _ in range(6)]
    assert {i["id"] for i in items} > {"node0001"}, "the rule's photo and others"
    assert all(i["border"] == "christmas" for i in items)
    feeder.plan_for = lambda n: None
    feeder.plan_day = None
    assert "border" not in feeder.one()
    lib.close()


# ---------- the show page ----------

def test_the_border_is_drawn_under_the_weather_and_the_date_and_headline_step_inside(tmp_path):
    p = show_page(tmp_path, (400, 300), item={"border": "christmas"}, borders=True, caption=True, news_at="bottom")
    try:
        p.wait_for(ON % "frame", 5)
        assert p.eval("document.body.classList.contains('framed')")
        assert p.eval("border.band") == 46, "forty-six pixels on a 1080 line screen"
        assert p.eval("frameBox.querySelectorAll('svg.tw').length") == 3, "the lights twinkle on layers of their own"
        # under the weather, the date and the news: they come after it on the page
        order = p.eval("[...document.body.children].map(e => e.id).filter(i => ['frame', 'caption', 'weather', 'news'].includes(i))")
        assert order == ["frame", "caption", "weather", "news"]
        assert p.eval("newsBox.style.bottom") == "64px"
        p.eval("toggleNews(); true")
        assert p.eval("getComputedStyle(document.getElementById('caption')).bottom") == "64px"
    finally:
        p.close()


def test_with_borders_off_or_no_rule_running_there_is_none(tmp_path):
    for item, on in (({"border": "christmas"}, False), ({}, True)):
        p = show_page(tmp_path, (400, 300), item=item, borders=on)
        try:
            p.eval("new Promise(r => setTimeout(r, 1500))")
            assert not p.eval(ON % "frame") and not p.eval("document.body.classList.contains('framed')")
            assert p.eval("newsBox.style.bottom") == "28px", "level with the date"
        finally:
            p.close()


def test_every_border_draws_and_an_unknown_one_draws_nothing(tmp_path):
    p = show_page(tmp_path, (400, 300))
    try:
        for kind in ("christmas", "halloween", "fireworks", "easter", "birthday"):
            p.eval(f"setBorder('{kind}'); true")
            assert p.eval("border.kind") == kind, kind
            assert p.eval("frameBox.querySelectorAll('svg *').length") > 50, kind
        p.eval("setBorder('disco'); true")
        assert p.eval("[border.kind, document.body.classList.contains('framed')]") == ["", False]
    finally:
        p.close()


# ---------- Settings ----------

def test_settings_has_the_borders_switch_and_a_border_on_each_rule(settings_page):
    p = settings_page
    flat = settings_mod.flat(settings_mod.DEFAULTS)
    p.eval(f"fill({json.dumps(flat)}); fillTown({{}}); rulesData = {json.dumps(flat['rules'])}; fillRules(); true")
    assert p.eval("flatValues().borders") is False
    assert p.eval("[...document.querySelectorAll('#rules .rule .border')].map(s => s.value)") == [
        "christmas", "halloween", "halloween", "fireworks", "easter", ""]
    assert "christmas border" in p.eval("ruleSummary(document.querySelector('#rules .rule'))")
    p.eval("""document.querySelector('[data-switch=borders]').click();
              const s = document.querySelector('#rules .rule .border'); s.value = ''; s.dispatchEvent(new Event('change')); true""")
    v = p.eval("flatValues()")
    assert v["borders"] is True and v["rules"][0]["border"] == "" and v["rules"][1]["border"] == "halloween"
    assert "border" not in p.eval("document.querySelector('#rules .rule .sum').textContent")
    p.eval("document.getElementById('addRule').click(); true")
    assert p.eval("rulesValue().at(-1).border") == ""
