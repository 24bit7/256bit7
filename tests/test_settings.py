"""settings.py: defaults, bad values put right, round trip."""
import json

from settings import DEFAULTS, FLAT_DEFAULTS, clean, clean_flat, flat, load, save


def test_missing_file_gives_the_defaults(tmp_path):
    assert load(tmp_path / "none.json") == DEFAULTS


def test_bad_values_are_put_right():
    s = clean_flat({"effects": ["prints", "wobble"], "hold": "200", "backdrop": 0, "caption": "yes"})
    assert s["effects"] == ["prints"]
    assert s["hold"] == 120
    assert s["backdrop"] is False and s["caption"] is True
    assert s["show"] == "everything"
    assert clean_flat({"show": "people"})["show"] == "people"
    assert clean_flat({"show": "cats"})["show"] == "everything"


def test_no_known_effect_keeps_all_four():
    assert clean_flat({"effects": ["wobble"]})["effects"] == FLAT_DEFAULTS["effects"]
    assert clean_flat({"effects": []})["effects"] == FLAT_DEFAULTS["effects"]


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    save({"effects": ["fade", "drift"], "hold": 12, "backdrop": False, "caption": True, "show": "people_and_scenery",
          "source": True, "sources": {"A1": "Jo"}}, path)
    got = flat(load(path))  # a file from before profiles: it all lands in Home
    assert got["profile"] == "Home"
    assert {k: got[k] for k in ("effects", "hold", "backdrop", "caption", "show", "source", "sources")} == {
        "effects": ["fade", "drift"], "hold": 12, "backdrop": False, "caption": True, "show": "people_and_scenery",
        "source": True, "sources": {"A1": "Jo"}}
    assert got["on_this_day"] is False and got["otd_every"] == 7 and got["otd_linger"] == 15
    assert got["birthdays"] == {} and len(got["rules"]) == 6  # the pre-built rules, seeded
    assert json.loads(path.read_text())["profiles"]["Home"]["hold"] == 12


def test_broken_file_gives_the_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    assert load(path) == DEFAULTS


def test_source_and_names_are_kept_and_cleaned():
    s = clean_flat({"source": 1, "sources": {"A1": " Jo ", "A2": "", "A3": 7}})
    assert s["source"] is True and s["sources"] == {"A1": "Jo", "A3": "7"}
    assert clean_flat({})["source"] is False and clean_flat({})["sources"] == {}


def test_on_this_day_numbers_are_kept_within_sense():
    s = clean_flat({"on_this_day": True, "otd_every": "1", "otd_linger": 500})
    assert s["on_this_day"] is True and s["otd_every"] == 2 and s["otd_linger"] == 120
    assert clean_flat({})["otd_every"] == 7 and clean_flat({})["otd_linger"] == 15 and clean_flat({})["on_this_day"] is False


def test_prebuilt_rules_are_seeded_once_and_stay_deleted():
    from rules import DEFAULT_RULES
    assert [r["name"] for r in clean_flat({})["rules"]] == [r.name for r in DEFAULT_RULES]
    assert clean_flat({"rules": []})["rules"] == []  # the user deleted them all; they don't come back
    kept = clean_flat({"rules": [{"name": "Christmas", "start": [12, 20], "end": [12, 27]}, {"name": "bad", "start": [13, 1]}, "junk"]})["rules"]
    assert [r["name"] for r in kept] == ["Christmas"]


def test_birthdays_are_cleaned():
    s = clean_flat({"birthdays": {"Evie": {"month": 3, "day": 14, "week": 1}, "Bad": {"month": 0, "day": 3}}})
    assert s["birthdays"] == {"Evie": {"month": 3, "day": 14, "week": True}}
