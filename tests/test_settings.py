"""settings.py: defaults, bad values put right, round trip."""
import json

from settings import DEFAULTS, clean, load, save


def test_missing_file_gives_the_defaults(tmp_path):
    assert load(tmp_path / "none.json") == DEFAULTS


def test_bad_values_are_put_right():
    s = clean({"effects": ["prints", "wobble"], "hold": "200", "backdrop": 0, "caption": "yes"})
    assert s["effects"] == ["prints"]
    assert s["hold"] == 120
    assert s["backdrop"] is False and s["caption"] is True
    assert s["show"] == "everything"
    assert clean({"show": "people"})["show"] == "people"
    assert clean({"show": "cats"})["show"] == "everything"


def test_no_known_effect_keeps_all_four():
    assert clean({"effects": ["wobble"]})["effects"] == DEFAULTS["effects"]
    assert clean({"effects": []})["effects"] == DEFAULTS["effects"]


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    save({"effects": ["fade", "drift"], "hold": 12, "backdrop": False, "caption": True, "show": "people_and_scenery",
          "source": True, "sources": {"A1": "Jo"}}, path)
    assert load(path) == {"effects": ["fade", "drift"], "hold": 12, "backdrop": False, "caption": True, "show": "people_and_scenery",
                          "source": True, "sources": {"A1": "Jo"}, "on_this_day": False, "otd_every": 7, "otd_linger": 15}
    assert json.loads(path.read_text())["hold"] == 12


def test_broken_file_gives_the_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    assert load(path) == DEFAULTS


def test_source_and_names_are_kept_and_cleaned():
    s = clean({"source": 1, "sources": {"A1": " Jo ", "A2": "", "A3": 7}})
    assert s["source"] is True and s["sources"] == {"A1": "Jo", "A3": "7"}
    assert clean({})["source"] is False and clean({})["sources"] == {}


def test_on_this_day_numbers_are_kept_within_sense():
    s = clean({"on_this_day": True, "otd_every": "1", "otd_linger": 500})
    assert s["on_this_day"] is True and s["otd_every"] == 2 and s["otd_linger"] == 120
    assert clean({})["otd_every"] == 7 and clean({})["otd_linger"] == 15 and clean({})["on_this_day"] is False
