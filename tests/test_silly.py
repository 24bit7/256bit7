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
    assert [r["name"] for r in s["profiles"]["Home"]["rules"]] == ["Christmas", "Halloween Faces", "April Fools"]
    assert [r["name"] for r in s["profiles"]["Nana Special"]["rules"]] == ["Halloween Faces", "April Fools"]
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


# ---------- Halloween Faces (Ben, 28 Nov 2026) ----------

def test_halloween_faces_beats_halloween_on_the_day_and_its_faces_are_zombies_and_demons(tmp_path):
    rules = settings_mod.flat(settings_mod.clean({}))["rules"]
    defs = settings_mod.plan_pieces(settings_mod.flat(settings_mod.clean({})))[1]
    assert [r["name"] for r in rules].index("Halloween Faces") < [r["name"] for r in rules].index("Halloween")
    on_the_day = plan_for(datetime(2027, 10, 31, 20, 0), [], defs)
    assert on_the_day.label == "Halloween Faces" and on_the_day.silly and on_the_day.halloween
    before = plan_for(datetime(2027, 10, 30, 20, 0), [], defs)
    assert before.label == "Halloween" and not before.silly and not before.halloween
    fools = plan_for(datetime(2027, 4, 1, 9, 0), [], defs)
    assert fools.silly and not fools.halloween, "April Fools gets the everyday looks"
    lib, am = library(tmp_path, [node(1, people=["Evie"]), node(2)])
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda now: on_the_day
    item = feeder.one()
    assert item["silly"] is True and item["halloween"] is True and item["id"] == "node0001"
    feeder.plan_for = lambda now: fools
    assert "halloween" not in feeder.one()
    lib.close()


def test_halloween_faces_asked_for_by_voice_in_march_still_brings_zombies():
    s = settings_mod.flat(settings_mod.clean({}))
    assert voice_plan(s, rule_name="halloween faces").halloween is True
    assert voice_plan(s, rule_name="april fools").halloween is False


def test_a_rule_only_counts_as_halloween_with_silly_faces_ticked_and_31_october_in_its_days():
    assert RuleDef("Spooky week", "dates", (10, 25), (11, 2), silly=True).halloween()
    assert not RuleDef("Spooky week", "dates", (10, 25), (11, 2), silly=False).halloween()
    assert not RuleDef("Bonfire", "dates", (11, 5), (11, 5), silly=True).halloween()
    assert not RuleDef("Every day", "everyday", silly=True).halloween(), "every day isn't Halloween"


def test_halloween_faces_goes_in_above_halloween_in_settings_from_before_it():
    old = {"profiles": {"Home": {"rules": [{"name": "Christmas", "kind": "dates", "start": [12, 20], "end": [12, 27]},
                                           {"name": "Halloween", "kind": "dates", "start": [10, 29], "end": [11, 1]},
                                           {"name": "April Fools", "kind": "dates", "start": [4, 1], "end": [4, 1], "silly": True}]}},
           "seeded": ["Christmas", "Halloween", "Guy Fawkes Night", "Easter weekend", "April Fools"]}
    s = settings_mod.clean(old)
    assert [r["name"] for r in s["profiles"]["Home"]["rules"]] == ["Christmas", "Halloween Faces", "Halloween", "April Fools"]
    assert "Halloween Faces" in s["seeded"]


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
        spooky = p.eval("Array.from({length: 40}, () => Silly.pickLook(3, Math.random, true))")
    stickers = {"Sunglasses", "Moustache", "Party Hat", "Dog", "Googly Eyes", "Santa Hat", "Cat Eyes", "Speech Bubble"}
    assert looks == ["Sunglasses", "Moustache", "Party Hat", "Dog", "Googly Eyes", "Santa Hat", "Cat Eyes", "Zombie", "Demon",
                     "Big Eyes", "Tiny Mouth", "Big Head", "Squash", "Face Swap", "Mugshot", "Wanted", "Speech Bubble"]
    assert set(small) == stickers, "no face big enough: a sticker, a painted face or a speech bubble"
    assert set(one) == stickers | {"Big Eyes", "Tiny Mouth", "Big Head", "Squash"}, "one big face: no Face Swap"
    assert "Face Swap" in many and not {"Zombie", "Demon"} & set(many), "Zombie and Demon only at Halloween"
    assert set(spooky) == {"Zombie", "Demon"} and all(a != b for a, b in zip(spooky, spooky[1:])), "Halloween: the two, taking turns"
    for run in (small, one, many):
        assert all(a != b for a, b in zip(run, run[1:]))
    assert funny == ["Big Eyes", None, "Big Eyes"], "the small face is left as it is, not given a sticker"
    assert stuck == ["Moustache"] * 3, "every face gets the same sticker"


# A drawn stand-in for the face tracker's 478 points: only the ones the looks use are placed, each
# contour on an ellipse in the tracker's own order, the rest at the middle of the face. On a plain
# grey 600 by 600 canvas, eyes 84 pixels apart. `nose` moves the nose tip across, as a turned head would.
FACE_JS = """
function face(nose = 0) {
  const cx = 0.5, cy = 0.55, f = Array.from({length: 478}, () => ({x: cx, y: cy, z: 0}));
  const put = (i, x, y) => { f[i] = {x: cx + x, y: cy + y, z: 0}; };
  const ring = (idx, x, y, rx, ry, start, step) => idx.forEach((i, k) => {
    const t = (start + k * step) * Math.PI / 180; put(i, x + Math.cos(t) * rx, y + Math.sin(t) * ry); });
  ring([10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109], 0, 0, 0.17, 0.23, -90, 10);
  ring([33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246], -0.07, -0.04, 0.035, 0.015, 180, 22.5);
  ring([263,249,390,373,374,380,381,382,362,398,384,385,386,387,388,466], 0.07, -0.04, 0.035, 0.015, 0, 22.5);
  ring([61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185], 0, 0.1, 0.05, 0.02, 180, -18);
  ring([78,95,88,178,87,14,317,402,318,324,308,415,310,311,312,13,82,81,80,191], 0, 0.1, 0.04, 0.01, 180, -18);
  put(468, -0.07, -0.04); put(473, 0.07, -0.04); put(1, nose, 0.03); put(2, nose * 0.8, 0.06);
  put(105, -0.07, -0.08); put(334, 0.07, -0.08);
  return f;
}
function grey() { const c = document.createElement('canvas'); c.width = c.height = 600; const g = c.getContext('2d'); g.fillStyle = 'rgb(128,128,128)'; g.fillRect(0, 0, 600, 600); return c; }
function at(c, x, y) { return Array.from(c.getContext('2d').getImageData(Math.round(x * 600), Math.round(y * 600), 1, 1).data.slice(0, 3)); }
function where(c, x0, y0, x1, y1, test) {  // the pixels in a box that pass the test: how many, and their middle
  const d = c.getContext('2d').getImageData(x0, y0, x1 - x0, y1 - y0).data; let n = 0, sx = 0;
  for (let i = 0; i < d.length; i += 4) if (test(d[i], d[i + 1], d[i + 2])) { n++; sx += x0 + (i / 4) % (x1 - x0); }
  return { n, x: n ? sx / n : null };
}
"""


def dressed(tmp_path, script):
    (tmp_path / "t.html").write_text(f'<!doctype html><base href="{UI.as_uri()}/"><script src="silly.js"></script><script>{FACE_JS}</script>', encoding="utf-8")
    with edge.Page((tmp_path / "t.html").as_uri()) as p:
        return p.eval(script)


@needs_edge
def test_zombie_and_demon_colour_the_skin_but_leave_the_eyes_teeth_and_hairline_alone(tmp_path):
    """Ben, 28 Nov 2026: the first mock-up was rough round the edges. The paint keeps to the face,
    fades out up the forehead, and the whites of the eyes and the teeth stay as they were."""
    got = dressed(tmp_path, """(() => {
      const out = {};
      for (const look of ['Zombie', 'Demon']) {
        const c = grey(), note = Silly.dress(c, [face()], look);
        out[look] = { note, cheek: at(c, 0.6, 0.58), eye: at(c, 0.43, 0.51), teeth: at(c, 0.5, 0.65),
                      brow: at(c, 0.5, 0.45), hairline: at(c, 0.5, 0.37), outside: at(c, 0.1, 0.9) };
      }
      return out;
    })()""")
    z, d = got["Zombie"], got["Demon"]
    assert z["note"] == "Zombie on 1 face" and d["note"] == "Demon on 1 face"
    r, g, b = z["cheek"]
    assert g > r + 10 and g > b + 10, f"a zombie's cheek is green: {z['cheek']}"
    r, g, b = d["cheek"]
    assert r > g + 40 and r > b + 40, f"a demon's cheek is red: {d['cheek']}"
    spread = lambda px: max(px) - min(px)  # noqa: E731
    for look in (z, d):
        assert look["outside"] == [128, 128, 128], "nothing outside the face"
        assert all(abs(v - 128) <= 12 for v in look["teeth"]), f"the teeth are left alone: {look['teeth']}"
        assert spread(look["hairline"]) < spread(look["brow"]) * 0.6, f"the colour fades out before the hairline: {look}"
    assert all(abs(v - 128) <= 12 for v in z["eye"]), f"a zombie's eye whites are left alone: {z['eye']}"


@needs_edge
def test_cat_eyes_put_a_slit_pupil_in_a_green_eye(tmp_path):
    got = dressed(tmp_path, """(() => { const c = grey(), note = Silly.dress(c, [face()], 'Cat Eyes');
      return { note, pupil: at(c, 0.43, 0.51), iris: at(c, 0.43 + 12 / 600, 0.51) }; })()""")
    assert got["note"] == "Cat Eyes on 1 face"
    assert sum(got["pupil"]) + 200 < sum(got["iris"]), f"a dark slit down the middle (the glow tints it): {got}"
    r, g, b = got["iris"]
    assert g > 150 and g > b + 60, f"green round it: {got['iris']}"


@needs_edge
def test_the_santa_hat_and_horns_sit_on_the_head_and_follow_it_round(tmp_path):
    """Ben, 28 Nov 2026: "the hats are off, in the wrong position". They were hung from the top of the
    face, so on a turned head the hat sat on the forehead. They go on the head now, so when the face
    turns the hat and horns move back over the skull, away from the way the nose points."""
    got = dressed(tmp_path, """(() => {
      const red = (r, g, b) => r > g + 60 && r > b + 60, horn = (r, g, b) => r + g + b < 150 && r >= g;
      const top = Math.round(0.32 * 600), out = {};
      for (const [name, nose] of [['ahead', 0], ['turned', 0.12]]) {
        const hat = grey(); Silly.dress(hat, [face(nose)], 'Santa Hat');
        const dem = grey(); Silly.dress(dem, [face(nose)], 'Demon');
        out[name] = { hat: where(hat, 0, 0, 600, top, red), horns: where(dem, 0, 0, 600, top, horn),
                      chin: at(hat, 0.5, 0.75) };
      }
      return out;
    })()""")
    ahead, turned = got["ahead"], got["turned"]
    assert ahead["hat"]["n"] > 5000, f"a hat above the face: {ahead}"
    assert abs(ahead["hat"]["x"] - 300) < 40, f"over the middle of a head facing the camera: {ahead['hat']['x']}"
    assert ahead["chin"] == [128, 128, 128], "nothing on the face itself"
    assert ahead["horns"]["n"] > 100, f"horns above the face: {ahead}"
    assert abs(ahead["horns"]["x"] - 300) < 30, f"a horn either side of the middle: {ahead['horns']['x']}"
    assert turned["hat"]["x"] < ahead["hat"]["x"] - 25, f"the nose turns right, the hat moves back over the skull: {got}"
    assert turned["horns"]["x"] < ahead["horns"]["x"] - 15, f"and so do the horns: {got}"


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


# ---- Cut Out (Ben, 29 Nov 2026): Mugshot and Wanted, for farting and other silly crimes

@needs_edge
def test_a_cut_out_needs_a_big_face_looking_at_the_camera(tmp_path):
    """A turned head cut badly in the mock-up, so Mugshot and Wanted only come up with a face to the front."""
    got = dressed(tmp_path, """({
      none: Array.from({length: 300}, () => Silly.pickLook(1)),
      front: Array.from({length: 300}, () => Silly.pickLook(1, Math.random, false, 1)),
      spooky: Array.from({length: 40}, () => Silly.pickLook(1, Math.random, true, 1)),
      asked: Silly.chooseLook('Mugshot', 1, false, 1),
      turned: Silly.chooseLook('Wanted', 1, false, 0),
      small: Silly.chooseLook('Wanted', 0, false, 0) })""")
    assert not {"Mugshot", "Wanted"} & set(got["none"]), "no face to the front: no Cut Out"
    assert {"Mugshot", "Wanted"} <= set(got["front"])
    assert set(got["spooky"]) == {"Zombie", "Demon"}, "Halloween keeps to its two"
    assert got["asked"] == ["Mugshot", ""]
    assert got["turned"][0] != "Wanted" and got["turned"][1].startswith("asked for Wanted, but no big face here looks at the camera")
    assert got["small"][1].startswith("asked for Wanted, but no face here is big enough")


MUG = """(look, faces, photo) => {
  const c = grey(), note = Silly.dress(c, faces, look, photo), s = Silly.canvas(), g = s.getContext('2d');
  const px = (x, y) => Array.from(g.getImageData(Math.round(x * 1.2), Math.round(y * 1.2), 1, 1).data.slice(0, 3));
  return { note, w: s.width, h: s.height, replaced: s !== c, px: { board: px(540, 700), suit: px(500, 890), wall: px(200, 120),
           poster: px(560, 80), planks: px(100, 400), head: px(800, 330) } };
}"""


@needs_edge
def test_a_mugshot_replaces_the_photo_with_the_head_on_a_height_chart(tmp_path):
    got = dressed(tmp_path, f"""(() => {{ const run = {MUG};
      return {{ one: run('Mugshot', [face()], {{people: ['Evie'], taken: '2022-05-07T10:00:00.000Z'}}),
               two: run('Mugshot', [face(), face(0.06)], {{people: ['Evie'], taken: null}}) }}; }})()""")
    one, two = got["one"], got["two"]
    assert one["replaced"] and (one["w"], one["h"]) == (1920, 1080), "a scene for the TV, not the photo"
    assert one["note"].startswith("Mugshot for ") and one["note"].endswith(", of EVIE")
    assert one["note"][len("Mugshot for "):-len(", of EVIE")] in [c.lower() for c in dressed_crimes(tmp_path)]
    assert all(v < 40 for v in one["px"]["board"]), f"the black board: {one['px']['board']}"
    r, g, b = one["px"]["suit"]
    assert r > 180 and 80 < g < 150 and b < 80, f"an orange jumpsuit: {one['px']['suit']}"
    assert all(abs(v - 128) <= 20 for v in one["px"]["head"]), f"the face from the photo, pasted in: {one['px']['head']}"
    assert two["note"].endswith(", of the biggest face, 1 other face left out"), "two faces: nobody is named on the board"


def dressed_crimes(tmp_path):
    return dressed(tmp_path, "Silly.CRIMES")


@needs_edge
def test_a_wanted_poster_hangs_on_planks_with_a_reward(tmp_path):
    got = dressed(tmp_path, f"""(() => {{ const run = {MUG};
      return [run('Wanted', [face()], {{people: [], taken: null}}), Silly.REWARDS]; }})()""")
    w, rewards = got
    assert (w["w"], w["h"]) == (1920, 1080)
    assert w["note"].startswith("Wanted for ") and w["note"].endswith(", of the biggest face")
    r, g, b = w["px"]["poster"]
    assert r > 180 and g > 150 and b > 100 and r > b + 40, f"the poster's paper: {w['px']['poster']}"
    r, g, b = w["px"]["planks"]
    assert 70 < r < 120 and g < r and b < g, f"wooden planks behind: {w['px']['planks']}"
    assert len(rewards) == 5


@needs_edge
def test_a_tilted_head_is_not_cut_out(tmp_path):
    """29 Nov 2026, on our photos: a head lying over on one side got through and its hair was cut sideways."""
    got = dressed(tmp_path, """(() => {
      const tilt = (f, a) => f.map(p => ({ x: 0.5 + (p.x - 0.5) * Math.cos(a) - (p.y - 0.55) * Math.sin(a),
                                           y: 0.55 + (p.x - 0.5) * Math.sin(a) + (p.y - 0.55) * Math.cos(a), z: 0 }));
      const c = grey();
      // the second is tilted and turned so its nose sits straight below the eyes on the picture
      return [[0, 0.2], [0.07 * Math.tan(0.7), 0.7]].map(([n, a]) =>
        Silly.dress(c, [tilt(face(n), a)], 'Mugshot', {people: []}).split(' ')[0]);
    })()""")
    assert got[0] == "Mugshot", "a little tilt is fine"
    assert got[1] != "Mugshot", "a head well over on its side gets another look"


@needs_edge
def test_a_head_looking_down_is_not_cut_out(tmp_path):
    """29 Nov 2026, on our photos: a child looking down was cut with the hair going sideways. Looking down
    shows as the nose tip dropping towards the mouth (ninety five per cent of the way there, against about
    seventy face on); looking up cut fine."""
    got = dressed(tmp_path, """(() => {
      const c = grey(), down = face(), up = face();
      down[1] = {x: 0.5, y: 0.55 + 0.093, z: 0};  // eyes at -0.04, mouth at 0.1: the nose most of the way down
      up[1] = {x: 0.5, y: 0.55 - 0.012, z: 0};
      return [down, up].map(f => Silly.dress(c, [f], 'Wanted', {people: []}).split(' ')[0]);
    })()""")
    assert got[0] != "Wanted", "looking down gets another look"
    assert got[1] == "Wanted", "looking up is fine"


# ---------- Speech Bubble (Ben, 30 Nov 2026) ----------

def test_the_show_hands_the_page_each_photos_tags_for_its_speech_bubble(tmp_path):
    lib, am = library(tmp_path, [node(1, people=["Evie"], tags=("pizza", "food"))])
    item = Feeder(lib, lambda: am).one()
    assert sorted(item["tags"]) == ["food", "pizza"]
    lib.close()


@needs_edge
def test_a_speech_bubble_line_comes_from_the_tags_half_the_time_and_never_twice_running(tmp_path):
    got = dressed(tmp_path, """({
      say: Silly.SAY, chat: Silly.CHAT.map(c => c.join('|')),
      pizza: Silly.lineFor(['Pizza', 'food'], false, () => 0),
      plain: Silly.lineFor(['pizza'], false, () => 0.9),
      cup: Silly.lineFor(['cup'], true, () => 0),
      none: Silly.lineFor([], true, () => 0),
      again: [Silly.lineFor(['hat'], false, () => 0), Silly.lineFor(['hat'], false, () => 0)],
      run: Array.from({length: 200}, () => Silly.lineFor(['car'], false)),
      chats: Array.from({length: 200}, () => Silly.lineFor(['car'], true).join('|')) })""")
    assert got["pizza"] == "Nobody touch my pizza", "pizza comes before food, and a tag in capitals still counts"
    assert got["plain"] in got["say"], "the other half of the time, one of the general lines"
    assert got["cup"] == ["Is there sugar in this?", "Drink it and find out."]
    assert "|".join(got["none"]) in got["chat"]
    assert got["again"][0] == "Do you like my hat?" and got["again"][1] != got["again"][0], "the hat line, then not again"
    for run in (got["run"], got["chats"]):
        assert all(a != b for a, b in zip(run, run[1:])), "never the same line twice running"
    assert "Are we there yet?" in got["run"] and len(set(got["run"])) > 5


# A face from FACE_JS, squeezed and moved across a wide grey canvas, so there's room for a bubble beside it.
WIDE = """
function wide() { const c = document.createElement('canvas'); c.width = 2000; c.height = 600; const g = c.getContext('2d'); g.fillStyle = 'rgb(128,128,128)'; g.fillRect(0, 0, 2000, 600); return c; }
function across(f, cx) { return f.map(p => ({x: cx + (p.x - 0.5) * 0.3, y: p.y, z: 0})); }
function count(c, x0, y0, x1, y1, test) {
  const d = c.getContext('2d').getImageData(x0, y0, x1 - x0, y1 - y0).data; let n = 0;
  for (let i = 0; i < d.length; i += 4) if (test(d[i], d[i + 1], d[i + 2])) n++;
  return n;
}
const white = (r, g, b) => r > 235 && g > 235 && b > 235, ink = (r, g, b) => r < 40 && g < 40 && b < 40;
"""


@needs_edge
def test_one_face_says_a_line_in_a_bubble_beside_it_with_the_tail_at_its_mouth(tmp_path):
    """The face spans x 598 to 802, its mouth at about (700, 390): the bubble goes on the side with room, and
    between the face and the bubble there is only the tail."""
    got = dressed(tmp_path, f"""(() => {{ {WIDE}
      const c = wide(), note = Silly.dress(c, [across(face(), 0.35)], 'Speech Bubble', {{tags: []}});
      return {{ note, say: Silly.SAY, bubble: count(c, 860, 0, 2000, 600, white), text: count(c, 860, 0, 2000, 600, ink),
               left: count(c, 0, 0, 590, 600, white), tail: count(c, 805, 240, 850, 390, white),
               face: count(c, 610, 200, 790, 500, white) }}; }})()""")
    assert got["note"].startswith('Speech Bubble: "') and got["note"][len('Speech Bubble: "'):-1] in got["say"]
    assert got["bubble"] > 20000 and got["text"] > 500, "a white bubble with the line written in it, right of the face"
    assert got["left"] == 0, "nothing on the other side"
    assert got["tail"] > 50, "the tail runs from the bubble to the mouth"
    assert got["face"] < 400, "the face itself is left clear"


@needs_edge
def test_two_faces_about_as_big_have_a_chat_left_first(tmp_path):
    got = dressed(tmp_path, f"""(() => {{ {WIDE}
      const c = wide(), note = Silly.dress(c, [across(face(), 0.65), across(face(), 0.35)], 'Speech Bubble', {{tags: ['cup']}});
      return {{ note, chat: Silly.CHAT.map(c => c.join('|')), left: count(c, 0, 0, 590, 600, white),
               right: count(c, 1410, 0, 2000, 600, white), middle: count(c, 1000, 0, 1001, 600, white) }}; }})()""")
    assert got["note"].startswith('Speech Bubble, a chat: "'), got["note"]
    said = got["note"][len('Speech Bubble, a chat: "'):-1].split('" "')
    assert "|".join(said) in got["chat"] or said == ["Is there sugar in this?", "Drink it and find out."]
    # the lines are random: "No." makes a bubble of about twelve thousand pixels, a long line three times that
    assert got["left"] > 8000 and got["right"] > 8000, "a bubble on the outer side of each face"
    assert got["middle"] == 0, "nothing between them"


@needs_edge
def test_a_speech_bubble_goes_on_a_small_face_too(tmp_path):
    """30 Nov 2026, on our photos: Grandad on the terrace and the hat photo read well in the mock-up, but
    their faces are too small for a funny face, so a big-face rule turned them into a Dog and a Santa Hat."""
    got = dressed(tmp_path, f"""(() => {{ {WIDE}
      const c = wide(), small = f => f.map(p => ({{x: 0.35 + (p.x - 0.5) * 0.08, y: 0.4 + (p.y - 0.55) * 0.25, z: 0}}));
      return {{ asked: Silly.chooseLook('Speech Bubble', 0), note: Silly.dress(c, [small(face())], 'Speech Bubble', {{tags: []}}),
               bubble: count(c, 0, 0, 2000, 600, white) }}; }})()""")
    assert got["asked"] == ["Speech Bubble", ""]
    assert got["note"].startswith('Speech Bubble: "') and got["bubble"] > 10000


@needs_edge
def test_a_bubble_with_no_room_beside_the_face_shrinks_rather_than_cover_the_eyes(tmp_path):
    """30 Nov 2026, on our photos: a big face near the top of the photo, no room either side, and a
    two-line bubble above the head came down over her eyes."""
    got = dressed(tmp_path, f"""(() => {{ {WIDE}
      Math.random = () => 0;  // the cup's line, "Is there sugar in this?"
      const c = grey(), f = face().map(p => ({{x: p.x, y: p.y - 0.25, z: 0}}));
      const note = Silly.dress(c, [f], 'Speech Bubble', {{tags: ['cup']}});
      return {{ note, eyes: count(c, 230, 140, 370, 172, white), bubble: count(c, 0, 0, 600, 140, white) }}; }})()""")
    assert got["note"] == 'Speech Bubble: "Is there sugar in this?"'
    assert got["bubble"] > 5000, "the bubble is above the head"
    assert got["eyes"] == 0, "and the eyes are clear"


# ---------- Pick On's faces (Ben, 30 Nov 2026) ----------

@needs_edge
def test_a_face_for_pick_on_is_one_face_to_the_front_cut_square(tmp_path):
    got = dressed(tmp_path, """(() => {
      const one = Silly.faceCrop([face()], grey());
      const moved = (f, dx, k = 1) => f.map(p => ({ x: 0.5 + (p.x - 0.5) * k + dx, y: 0.55 + (p.y - 0.55) * k, z: 0 }));
      const tilt = f => f.map(p => ({ x: 0.5 + (p.x - 0.5) * Math.cos(0.7) - (p.y - 0.55) * Math.sin(0.7),
                                      y: 0.55 + (p.x - 0.5) * Math.sin(0.7) + (p.y - 0.55) * Math.cos(0.7), z: 0 }));
      return { size: one.size, jpeg: one.src.startsWith('data:image/jpeg;base64,'),
               twice: Silly.faceCrop([face(), moved(face(), 0.02, 0.97)], grey()),
               two: Silly.faceCrop([moved(face(), -0.25, 0.6), moved(face(), 0.25, 0.6)], grey()),
               small: Silly.faceCrop([face(), moved(face(), 0.4, 0.3)], grey()),
               turned: Silly.faceCrop([face(0.1)], grey()), over: Silly.faceCrop([tilt(face())], grey()),
               none: Silly.faceCrop([], grey()) };
    })()""")
    assert got["jpeg"] and abs(got["size"] - 0.34) < 0.03, got["size"]
    assert got["twice"] and abs(got["twice"]["size"] - 0.34) < 0.03, "the same face found twice is still one face"
    assert got["two"] is None, "two people: not a photo of one alone after all"
    assert got["small"] and abs(got["small"]["size"] - 0.34) < 0.03, "a little face far behind doesn't spoil it"
    assert got["turned"] and got["turned"]["size"] < got["size"] * 0.7, "a turned head counts, but a face to the front beats it"
    assert got["over"] is None, "a head lying over on its side makes a poor card"
    assert got["none"] is None


def test_the_face_is_cut_before_a_look_is_painted():
    """The kids' cards show the face itself, never one in a Zombie look."""
    js = (UI / "silly.js").read_text(encoding="utf-8")
    body = js[js.index("async function prepare(p)"):js.index("// Pick On's card (Ben")]
    assert body.index("faceCrop(faces)") < body.index("paint(look, p)")


# ---- a phone's look skips photos it can't go on (Ben, 1 Dec 2026: "when I select one thing, all the things come up")

@needs_edge
def test_a_phones_look_that_cant_go_on_a_photo_skips_it_rather_than_swapping(tmp_path):
    got = dressed(tmp_path, """({
      small: Silly.chooseLook('Wanted', 0, false, 0, true),
      turned: Silly.chooseLook('Mugshot', 1, false, 0, true),
      fits: Silly.chooseLook('Wanted', 1, false, 1, true),
      swapped: Silly.chooseLook('Wanted', 0, false, 0) })""")
    assert got["small"] == [None, "asked for Wanted, but no face here is big enough, so skipped"]
    assert got["turned"] == [None, "asked for Mugshot, but no big face here looks at the camera, so skipped"]
    assert got["fits"] == ["Wanted", ""]
    assert got["swapped"][0] not in (None, "Wanted"), "past the cap the photo shows with another look, as before"


@needs_edge
def test_a_photo_with_no_face_found_is_skipped_too_while_a_phones_look_is_on(tmp_path):
    Image.new("RGB", (200, 100), (40, 90, 160)).save(tmp_path / "wide.jpg")
    (tmp_path / "t.html").write_text(f'<!doctype html><base href="{UI.as_uri()}/"><script src="silly.js"></script>', encoding="utf-8")
    src = (tmp_path / "wide.jpg").as_uri()
    with edge.Page((tmp_path / "t.html").as_uri()) as p:
        got = p.eval(f"""Promise.all([
          Silly.prepare({{src: '{src}', silly: true, look: 'Wanted', may_skip: true}}).then(r => [r.skip, r.note]),
          Silly.prepare({{src: '{src}', silly: true, look: 'Wanted'}}).then(r => [!!r.skip, r.note])])""")
    assert got[0] == [True, "silly: asked for Wanted, but no face found, so skipped"]
    assert got[1] == [False, "silly: no face found"]


@needs_edge
def test_the_show_skips_five_photos_at_most_then_shows_the_next_with_another_look():
    page = UI / "effects.html"
    with edge.Page(page.as_uri()) as p:
        p.wait_for("typeof fitting === 'function'")
        got = p.eval("""(async () => {
          const run = async (photos) => {
            const asked = [], logs = [];
            window.pywebview = { api: { next: async () => photos.shift() || { empty: true, message: 'none' },
                                        log: m => logs.push(m), face: () => {} } };
            Silly.prepare = async q => { asked.push(!!q.may_skip);
              return q.may_skip && !q.fits ? { skip: true, note: 'skipped ' + q.id } : { src: 'dressed ' + q.id, note: '' }; };
            const d = await fitting();
            return { id: d.id, src: d.src, asked, logs };
          };
          const photo = (id, fits) => ({ id, src: 'plain ' + id, silly: true, look: 'Wanted', fits });
          return {
            third: await run([photo(1, false), photo(2, false), photo(3, true), photo(4, true)]),
            capped: await run([1, 2, 3, 4, 5, 6, 7].map(i => photo(i, false))),
            plain: await run([{ id: 9, src: 'plain 9' }]) };
        })()""")
    third, capped, plain = got["third"], got["capped"], got["plain"]
    assert (third["id"], third["src"]) == (3, "dressed 3") and third["logs"] == ["skipped 1", "skipped 2"]
    assert capped["id"] == 6 and capped["src"] == "dressed 6", "five skipped, the sixth shows with another look"
    assert capped["asked"] == [True] * 5 + [False]
    assert plain["id"] == 9 and plain["asked"] == [], "no look asked for: nothing is skipped or dressed"
