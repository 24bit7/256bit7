"""Silly Faces and turned photos (Ben, 27 and 28 Nov 2026; DECISIONS).

A rule with Silly Faces ticked shows only photos with faces in, and while it runs every photo with
a face is marked silly for the page, which paints a look on every face (ui/silly.js, with the face
tracker bundled in ui/vendor/mediapipe). R in the show turns the photo on screen a quarter turn and
the index keeps it. April Fools is a pre-built rule, added once to settings from before it."""
import json
import sqlite3
from datetime import datetime

import pytest
from PIL import Image

import edge
import settings as settings_mod
import show
from fakes import FakeAmazon, node
from photos import Library
from rules import DEFAULT_RULES, Matcher, Plan, RuleDef, plan_for
from show import Api, Feeder, voice_plan

UI = show.PAGE.parent
NOW = datetime(2027, 4, 1, 10, 0)


def library(tmp_path, nodes):
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: NOW)
    am = FakeAmazon(nodes)
    lib.refresh(am)
    return lib, am


# ---------- which photos go silly ----------

def test_a_silly_rule_shows_only_photos_with_faces_and_marks_every_one_silly(tmp_path):
    lib, am = library(tmp_path, [node(1, people=["Evie"]), node(2), node(3, unnamed=("cl_x",))])
    fools = next(r for r in DEFAULT_RULES if r.name == "April Fools")
    assert fools.silly and not fools.taken and not fools.mixed
    plan = plan_for(NOW, [], [fools])
    assert plan.silly and plan.label == "April Fools"
    assert sorted(p.id for p in lib.all(plan.matcher)) == ["node0001", "node0003"], "the photo with nobody in it stays out"
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda now: plan_for(now, [], [fools])
    items = [feeder.one() for _ in range(6)]
    assert all(i["silly"] is True and i["id"] in ("node0001", "node0003") for i in items)
    lib.close()


def test_without_a_silly_rule_nothing_is_silly_and_a_plain_rule_keeps_faceless_photos(tmp_path):
    lib, am = library(tmp_path, [node(1, people=["Evie"]), node(2)])
    christmas_ish = RuleDef("Every day", "everyday", taken=False, who="everything", mixed=False)
    assert len(lib.all(Matcher(rule=christmas_ish))) == 2
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda now: plan_for(now, [], [christmas_ish])
    assert not any(feeder.one().get("silly") for _ in range(6))
    lib.close()


def test_a_silly_rule_asked_for_by_voice_stays_silly():
    s = settings_mod.flat(settings_mod.clean({}))
    assert voice_plan(s, rule_name="april fools").silly is True
    assert voice_plan(s, rule_name="Christmas").silly is False
    assert voice_plan(s, who=["Evie"]).silly is False, "people asked for by name don't go silly (picking on one person was dropped)"


# ---------- April Fools, added once ----------

def test_april_fools_is_added_once_to_settings_from_before_it(tmp_path):
    old = {"profiles": {"Home": {"rules": [{"name": "Christmas", "kind": "dates", "start": [12, 20], "end": [12, 27]}]},
                        "Nana Special": {"rules": []}}, "everyday": "Home"}
    s = settings_mod.clean(old)
    assert [r["name"] for r in s["profiles"]["Home"]["rules"]] == ["Christmas", "April Fools"]
    assert [r["name"] for r in s["profiles"]["Nana Special"]["rules"]] == ["April Fools"]
    assert "April Fools" in s["seeded"]
    path = tmp_path / "settings.json"
    settings_mod.save(s, path)
    # the settings page deletes it and saves what it shows, which has no `seeded`: it stays deleted
    page = settings_mod.load(path)
    page.pop("seeded")
    page["profiles"]["Home"]["rules"] = page["profiles"]["Home"]["rules"][:1]
    settings_mod.save(page, path)
    assert [r["name"] for r in settings_mod.load(path)["profiles"]["Home"]["rules"]] == ["Christmas"]


def test_a_new_file_has_april_fools_once():
    names = [r["name"] for r in settings_mod.clean({})["profiles"]["Home"]["rules"]]
    assert names.count("April Fools") == 1 and len(names) == len(DEFAULT_RULES)


# ---------- the turn ----------

def test_a_turn_goes_round_in_quarters_and_a_refresh_keeps_it(tmp_path):
    lib, am = library(tmp_path, [node(1), node(2)])
    assert [lib.turn("node0001") for _ in range(5)] == [90, 180, 270, 0, 90]
    lib.refresh(am)
    assert {p.id: p.turn for p in lib.all()} == {"node0001": 90, "node0002": 0}
    feeder = Feeder(lib, lambda: am)
    seen = {i["id"]: i["turn"] for i in (feeder.one() for _ in range(6))}
    assert seen == {"node0001": 90, "node0002": 0}
    lib.close()


def test_an_index_from_before_turns_gets_the_column(tmp_path):
    db = sqlite3.connect(tmp_path / "db")
    db.execute("CREATE TABLE photos (id TEXT PRIMARY KEY, owner TEXT, name TEXT, taken TEXT, year INTEGER, month INTEGER,"
               " day INTEGER, width INTEGER, height INTEGER, people TEXT DEFAULT '[]', tags TEXT DEFAULT '[]', place TEXT DEFAULT '',"
               " first_seen TEXT, last_seen TEXT, last_shown TEXT, shown INTEGER DEFAULT 0, bytes INTEGER DEFAULT 0, gone INTEGER DEFAULT 0)")
    db.execute("INSERT INTO photos (id, owner, name) VALUES ('old1', 'A', 'x.jpg')")
    db.commit()
    db.close()
    lib = Library(tmp_path / "db", tmp_path / "photos")
    assert lib.all()[0].turn == 0 and lib.turn("old1") == 90
    lib.close()


def test_the_page_turns_through_its_own_connection_and_a_failure_says_so(tmp_path):
    lib, _ = library(tmp_path, [node(1)])
    lib.close()
    logged = []
    feeder = type("F", (), {"log": staticmethod(logged.append)})()
    api = Api(feeder, {}, turn=lambda pid: show.turn_photo(tmp_path / "db", tmp_path / "photos", pid))
    assert api.turn("node0001") == 90 and logged == ["turned node0001 to 90 degrees"]

    def broken(pid):
        raise sqlite3.OperationalError("database is locked")
    assert Api(feeder, {}, turn=broken).turn("node0001") is None
    assert logged[-1] == "turn failed for node0001: OperationalError: database is locked"


# ---------- the page, in headless Edge ----------

needs_edge = pytest.mark.skipif(not edge.available(), reason="needs Microsoft Edge")


def test_silly_js_is_wired_into_the_show_and_r_is_handled_before_any_key_ends_it():
    page = (UI / "effects.html").read_text(encoding="utf-8")
    assert '<script src="silly.js"></script>' in page
    keys = page[page.index("document.addEventListener('keydown'"):]
    assert keys.index("e.key.toLowerCase() === 'r'") < keys.index("quitLive()")


@needs_edge
def test_the_tracker_loads_from_the_pc_alone_and_a_turn_is_drawn(tmp_path):
    """No web address can be reached in this browser, so the tracker must come from ui/vendor."""
    Image.new("RGB", (200, 100), (40, 90, 160)).save(tmp_path / "wide.jpg")
    (tmp_path / "t.html").write_text(f'<!doctype html><base href="{UI.as_uri()}/"><script src="silly.js"></script>', encoding="utf-8")
    with edge.Page((tmp_path / "t.html").as_uri()) as p:
        got = p.eval(f"Silly.prepare({{src: '{(tmp_path / 'wide.jpg').as_uri()}', turn: 90, silly: true}})"
                     ".then(r => [r.width, r.height, r.faces, r.note])")
    assert got == [100, 200, 0, "turned 90 degrees, silly: no face found"]


@needs_edge
def test_one_look_per_photo_never_the_same_twice_running(tmp_path):
    """Ben, 28 Nov 2026: consistent, rather than mixing it up, and no clown. A funny face only shows on a
    big face, and Face Swap on two small faces came out as a smudge."""
    (tmp_path / "t.html").write_text(f'<!doctype html><base href="{UI.as_uri()}/"><script src="silly.js"></script>', encoding="utf-8")
    with edge.Page((tmp_path / "t.html").as_uri()) as p:
        looks = p.eval("Silly.LOOKS")
        small = p.eval("Array.from({length: 300}, () => Silly.pickLook(0))")
        one = p.eval("Array.from({length: 300}, () => Silly.pickLook(1))")
        many = p.eval("Array.from({length: 300}, () => Silly.pickLook(3))")
        funny = p.eval("Silly.assign('Big Eyes', [true, false, true])")
        stuck = p.eval("Silly.assign('Moustache', [true, false, true])")
    stickers = {"Sunglasses", "Moustache", "Party Hat", "Dog", "Googly Eyes"}
    assert looks == ["Sunglasses", "Moustache", "Party Hat", "Dog", "Googly Eyes", "Big Eyes", "Tiny Mouth", "Big Head", "Squash", "Face Swap"]
    assert set(small) == stickers, "no face big enough: a sticker"
    assert set(one) == stickers | {"Big Eyes", "Tiny Mouth", "Big Head", "Squash"}, "one big face: no Face Swap"
    assert "Face Swap" in many
    for run in (small, one, many):
        assert all(a != b for a, b in zip(run, run[1:]))
    assert funny == ["Big Eyes", None, "Big Eyes"], "the small face is left as it is, not given a sticker"
    assert stuck == ["Moustache"] * 3, "every face gets the same sticker"


FAKE_API = """<script>
window.calls = { turn: [], quit: 0, next: 0, log: [] };
window.pywebview = { api: {
  settings: async () => ({ effects: ['fade'], hold: 60, backdrop: false, caption: false, source: false }),
  next: async () => { calls.next++; return { src: '__PHOTO__', id: 'node0001', taken: null, turn: 0, people: [] }; },
  turn: async id => { calls.turn.push(id); return 90; },
  quit: async () => { calls.quit++; },
  log: async m => { calls.log.push(m); },
  hide_cursor: async () => null,
} };
addEventListener('load', () => dispatchEvent(new Event('pywebviewready')));
</script>"""


@needs_edge
def test_r_turns_the_photo_on_screen_and_any_other_key_still_ends_the_show(tmp_path):
    Image.new("RGB", (200, 100), (200, 120, 40)).save(tmp_path / "wide.jpg")
    page = (UI / "effects.html").read_text(encoding="utf-8")
    fake = FAKE_API.replace("__PHOTO__", (tmp_path / "wide.jpg").as_uri())
    page = page.replace("<head>", f'<head><base href="{UI.as_uri()}/">' + fake, 1)
    (tmp_path / "show.html").write_text(page, encoding="utf-8")
    with edge.Page((tmp_path / "show.html").as_uri()) as p:
        p.wait_for("window.calls.next >= 1 && typeof last !== 'undefined' && last && last.id === 'node0001'")
        p.eval("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'r'}))")
        p.wait_for("calls.turn.length === 1 && last.turn === 90")
        assert p.eval("calls.quit") == 0
        assert p.eval("last.src.startsWith('data:image/jpeg') && last.plain.startsWith('file:')")
        assert p.eval("calls.log.some(m => m === 'turned 90 degrees')")
        p.eval("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'x'}))")
        p.wait_for("calls.quit === 1", 5)
