"""Profiles (27 Nov 2026): saved sets of the show's settings, with birthdays and the account shared,
and rules gaining Every day, hours and Silly Faces."""
from datetime import date, datetime

import config
import main
import rules as rules_mod
import settings as settings_mod
from fakes import FakeAmazon, node
from photos import Library
from rules import DEFAULT_RULES, RuleDef, clock, hours_from, plan_for, rule_from_dict, rule_to_dict
from settings import clean, flat, load, save
from show import Feeder


def test_a_file_from_before_profiles_becomes_one_called_home(tmp_path):
    old = {"effects": ["prints"], "hold": 20, "show": "people", "sources": {"A1": "Jo"},
           "birthdays": {"Evie": {"month": 3, "day": 14}}, "rules": [], "text_size": 0.9}
    s = clean(old)
    assert list(s["profiles"]) == ["Home"] and s["everyday"] == "Home"
    home = s["profiles"]["Home"]
    assert home["effects"] == ["prints"] and home["hold"] == 20 and home["show"] == "people"
    assert [r["name"] for r in home["rules"]] == ["Halloween Faces", "April Fools"]  # all four deleted; the two that came later are added once
    assert s["sources"] == {"A1": "Jo"} and s["birthdays"] == {"Evie": {"month": 3, "day": 14, "week": False}} and s["text_size"] == 0.9
    assert not {"sources", "birthdays", "text_size"} & set(home)  # the shared parts live once, at the top
    assert "effects" not in s  # and the profile's own parts don't
    path = tmp_path / "settings.json"
    save(old, path)
    assert load(path) == s


def test_profiles_are_cleaned_and_the_everyday_one_always_exists():
    s = clean({"profiles": {"  Nana   Special ": {"effects": ["fade"]}, "nana special": {"effects": ["zoom"]},
                            "": {"effects": ["flip"]}, "Bad": "junk", "Party": {"show": "cats"}},
               "everyday": "Gone"})
    assert list(s["profiles"]) == ["Nana Special", "Party"]  # tidied, a clash by case dropped, the empty and the junk gone
    assert s["profiles"]["Nana Special"]["effects"] == ["fade"] and s["profiles"]["Party"]["show"] == "everything"
    assert s["everyday"] == "Nana Special"  # the named everyday one is gone, so the first
    assert clean({"profiles": {"A": {}, "B": {}}, "everyday": " B "})["everyday"] == "B"
    assert len(clean({"profiles": {}})["profiles"]["Home"]["rules"]) == 6  # nothing usable: a fresh Home, rules seeded


def test_flat_gives_the_named_profile_or_the_everyday_one():
    s = clean({"sources": {"A1": "Jo"}, "everyday": "Home",
               "profiles": {"Home": {"effects": ["fade"]}, "Nana Special": {"effects": ["zoom"], "rules": [
                   {"name": "Pick on Julie", "kind": "everyday", "who": ["Julie"], "mixed": False, "silly": True}]}}})
    f = flat(s, "Nana Special")
    assert f["profile"] == "Nana Special" and f["effects"] == ["zoom"] and f["sources"] == {"A1": "Jo"}
    assert f["rules"][0]["silly"] is True and f["rules"][0]["kind"] == "everyday"
    assert flat(s)["profile"] == "Home" and flat(s, "Nobody")["profile"] == "Home"
    assert flat(f) is f  # flat already


def test_every_day_ignores_the_dates_and_the_taken_tick(tmp_path):
    r = RuleDef("Pick on Julie", "everyday", who=["Julie"], mixed=False)
    assert r.applies(date(2026, 7, 9)) and r.applies(datetime(2026, 2, 1, 15, 0))
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, taken="2019-06-01T10:00:00.000Z", people=["Julie"]), node(2, people=["Bear"])]))
    assert [p.id for p in lib.all(rules_mod.Matcher(rule=r))] == ["node0001"]  # taken stays True, yet any day counts
    lib.close()


def test_hours_count_and_past_midnight_belongs_to_the_evening_before():
    witching = RuleDef("Witching Hour", "everyday", hours=("00:00", "01:00"))
    assert witching.applies(datetime(2026, 11, 28, 0, 30)) and not witching.applies(datetime(2026, 11, 28, 1, 0))
    assert not witching.applies(datetime(2026, 11, 27, 23, 59))
    late = RuleDef("Halloween night", "dates", (10, 31), (10, 31), hours=("22:00", "02:00"))
    assert late.applies(datetime(2026, 10, 31, 23, 0)) and late.applies(datetime(2026, 11, 1, 1, 30))
    assert not late.applies(datetime(2026, 10, 31, 21, 0)) and not late.applies(datetime(2026, 11, 1, 2, 0))
    assert not late.applies(datetime(2026, 10, 31, 1, 30))  # the small hours of the 31st are the 30th's
    assert late.applies(date(2026, 10, 31))  # a plain date has no hours to ask


def test_times_and_hours_are_tidied_and_kept():
    assert [clock(t) for t in ("0", "0:30", "00.30", "130", "2359", "24:00", "x", "")] == \
        ["00:00", "00:30", "00:30", "01:30", "23:59", None, None, None]
    assert hours_from(["0", "1"]) == ("00:00", "01:00")
    assert hours_from(["01:00", "1"]) is None and hours_from(["0"]) is None and hours_from("00:00") is None
    r = rule_from_dict({"name": "Witching Hour", "kind": "everyday", "hours": ["0", "1:00"], "silly": 1})
    assert r.kind == "everyday" and r.hours == ("00:00", "01:00") and r.silly is True
    assert rule_from_dict(rule_to_dict(r)) == r
    assert rule_to_dict(rule_from_dict({"name": "x"}))["hours"] is None
    assert rule_from_dict({"name": "x", "kind": "weekly"}).kind == "dates"


def test_the_plan_says_until_when_a_rule_has_hours():
    witching = RuleDef("Witching Hour", "everyday", hours=("00:00", "01:00"), mixed=False)
    assert plan_for(datetime(2026, 11, 28, 0, 15), [], [witching]).label == "Witching Hour until 01:00"
    assert plan_for(datetime(2026, 11, 28, 14, 0), [], [witching]) is None


def test_the_feeder_changes_plan_when_the_hours_start_and_end(tmp_path):
    clock_now = [datetime(2026, 11, 27, 23, 50)]
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: clock_now[0])
    am = FakeAmazon([node(1, people=["Julie"])] + [node(i) for i in range(2, 6)])
    lib.refresh(am)
    witching = RuleDef("Witching Hour", "everyday", who=["Julie"], hours=("00:00", "01:00"), mixed=False)
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda now: plan_for(now, [], [witching])
    feeder.one()
    assert feeder.plan is None
    clock_now[0] = datetime(2026, 11, 28, 0, 5)
    assert all(feeder.one()["id"] == "node0001" for _ in range(3)) and feeder.plan_count == 1
    clock_now[0] = datetime(2026, 11, 28, 1, 0)
    feeder.one()
    assert feeder.plan is None
    lib.close()


def test_the_today_line_and_counts_follow_the_profile_on_screen(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, people=["Julie"]), node(2)]))
    s = clean({"profiles": {"Home": {"rules": []}, "Nana Special": {"rules": [
        {"name": "Pick on Julie", "kind": "everyday", "who": ["Julie"], "mixed": False}]}},
        "seeded": [r.name for r in DEFAULT_RULES]})
    st = config.status(lib, tmp_path / "none.json", tmp_path / "photos", now=datetime(2026, 11, 27, 12), settings=s)
    assert st["today"].startswith("Today, 27 November: nothing special") and st["rule_counts"] == []
    st = config.status(lib, tmp_path / "none.json", tmp_path / "photos", now=datetime(2026, 11, 27, 12),
                       settings={**s, "current": "Nana Special"})
    assert st["today"] == "Today, 27 November: Pick on Julie, 1 photos, only." and st["rule_counts"] == [1]
    lib.close()


def test_preview_runs_the_profile_on_screen(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(config.subprocess, "Popen", lambda cmd: ran.append(cmd))
    api = config.ConfigApi({"show_command": ["256bit7.scr", "/s"]})
    api.preview("Nana Special")
    api.preview()
    assert ran == [["256bit7.scr", "/s", "Nana Special"], ["256bit7.scr", "/s"]]


def test_the_scr_passes_a_profile_name_after_s(monkeypatch):
    import show
    got = []
    monkeypatch.setattr(settings_mod, "load", lambda path: {})
    monkeypatch.setattr(show, "run", lambda *a, **k: got.append(k.get("profile")))
    monkeypatch.setattr(main, "first_show", lambda: True)  # no other show on
    assert main.main(["256bit7.scr", "/s", "Nana", "Special"]) == 0
    assert main.main(["256bit7.scr", "/s"]) == 0
    assert got == ["Nana Special", None]


def test_the_settings_page_has_the_profile_card():
    html = config.PAGE.read_text(encoding="utf-8")
    for needle in ('id="prof"', 'id="saveAs"', 'id="renameP"', 'id="deleteP"', 'id="everyday"', "function showProfile",
                   "pywebview.api.preview(current)", 'value="everyday"', "tick hrs", "tick silly", "function clockText",
                   "profiles: Object.assign"):
        assert needle in html, needle
