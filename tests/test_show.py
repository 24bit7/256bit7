"""show.py without a window: the feeder, the page API, the daily refresh check."""
import queue
from datetime import datetime, timedelta

import pytest

import show
from amazon import AuthError
from fakes import FakeAmazon, node
from photos import Library
from show import Api, Feeder, refresh_due


@pytest.fixture
def lib(tmp_path):
    lib = Library(tmp_path / "db.sqlite", tmp_path / "photos")
    yield lib
    lib.close()


def filled(lib, n=3):
    am = FakeAmazon([node(i) for i in range(n)])
    lib.refresh(am)
    return am


def test_feeder_fetches_a_copy_and_hands_a_file_url(lib):
    am = filled(lib)
    feeder = Feeder(lib, lambda: am)
    item = feeder.one()
    assert item["src"].startswith("file:///") and item["src"].endswith(".jpg")
    assert item["taken"].startswith("2024-06-01")
    assert len(am.thumb_calls) == 1
    assert lib.all()[0].last_shown or any(p.last_shown for p in lib.all())


def test_feeder_falls_back_to_cached_photos_when_amazon_is_down(lib):
    am = filled(lib)
    # cache one photo first, while Amazon answers
    Feeder(lib, lambda: am).one()
    cached = [p for p in lib.all() if lib.cached_path(p).exists()]
    assert len(cached) == 1

    def down():
        raise AuthError("Sign in again.")
    feeder = Feeder(lib, down)
    items = [feeder.one() for _ in range(4)]
    assert all(i is not None for i in items)
    assert {i["id"] for i in items} == {cached[0].id}
    assert feeder.offline and feeder.message() == show.SIGN_IN


def test_feeder_has_nothing_when_no_cache_and_no_amazon(lib):
    filled(lib)

    def down():
        raise AuthError("Sign in again.")
    feeder = Feeder(lib, down)
    assert feeder.one() is None
    assert feeder.message() == show.SIGN_IN


def test_api_gives_the_page_its_settings_and_an_empty_answer_when_nothing_is_ready(lib):
    feeder = Feeder(lib, lambda: None)
    api = Api(feeder, {"effects": ["fade"], "hold": 8, "backdrop": True, "caption": True}, wait=0.1)
    assert api.settings()["effects"] == ["fade"]
    answer = api.next()
    assert answer == {"empty": True, "message": show.FETCHING}
    feeder.ready.put({"src": "file:///x.jpg", "taken": None, "name": "x", "id": "x"})
    assert api.next()["src"] == "file:///x.jpg"


def test_api_quit_calls_the_window(lib):
    api = Api(Feeder(lib, lambda: None), {})
    called = []
    api._on_quit = lambda: called.append(True)
    api.quit()
    assert called == [True]


def test_api_quit_logs_what_ended_the_show(lib):
    # Ben, 26 Dec 2026: two shows closed by themselves with nothing in the log to say why
    said = []
    api = Api(Feeder(lib, lambda: None, log=said.append), {})
    api.quit("the mouse")
    api.quit()
    assert said == ["quit: the mouse", "quit: asked"]


def test_refresh_is_due_after_a_day(lib):
    assert refresh_due(lib)  # never refreshed
    lib.refresh(FakeAmazon([node(1)]))
    now = lib.refreshed()
    assert not refresh_due(lib, now + timedelta(hours=23))
    assert refresh_due(lib, now + timedelta(hours=25))


def test_the_page_has_its_live_hooks():
    html = show.PAGE.read_text(encoding="utf-8")
    for needle in ("pywebviewready", "pywebview.api.next", "pywebview.api.settings", "pywebview.api.quit", "years ago today", "last.linger"):
        assert needle in html
    assert "/*PHOTOS*/[]" in html  # the mock-up build still has its hook


def test_show_setting_becomes_a_rule():
    from photos import Rule
    from show import rule_from
    assert rule_from({"show": "everything"}) is None
    assert rule_from({"show": "people"}) == Rule(faces=True)
    assert rule_from({"show": "people_and_scenery"}) == Rule(faces=True, scenery=True)
    r = rule_from({"show": "people"}, Rule(people=("Evie",)))
    assert r.people == ("Evie",) and r.faces and not r.scenery


def test_feeder_says_so_when_no_photo_matches(lib):
    from photos import Rule
    am = filled(lib)
    feeder = Feeder(lib, lambda: am, rule=Rule(faces=True))
    assert feeder.one() is None
    assert feeder.message() == show.NONE_MATCH


def test_feeder_survives_an_error_and_keeps_going(lib):
    am = filled(lib)
    feeder = Feeder(lib, lambda: am, ahead=1)
    calls = {"n": 0}
    real_one = feeder.one

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return real_one()
    feeder.one = flaky
    import threading, time as _t
    show.time.sleep = lambda s: None  # no five-second wait in the test
    try:
        t = threading.Thread(target=feeder.fill, daemon=True)
        t.start()
        item = feeder.ready.get(timeout=5)
        feeder.stop.set()
        assert item["src"].endswith(".jpg") and calls["n"] >= 2
    finally:
        show.time.sleep = _t.sleep


def test_feeder_tries_amazon_again_after_a_while(lib):
    am = filled(lib)
    clock = {"t": 0.0}
    attempts = {"n": 0}

    def opener():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise AuthError("down")
        return am
    feeder = Feeder(lib, opener, now=lambda: clock["t"])
    assert feeder.one() is None and feeder.offline  # nothing cached, Amazon down
    clock["t"] = 100
    assert feeder.one() is None and attempts["n"] == 1  # too soon to try again
    clock["t"] = 400
    assert feeder.one() is not None and not feeder.offline and attempts["n"] == 2


def test_thumbnail_fails_fast_for_the_show():
    from amazon import Amazon, AmazonError
    from fakes import fake_transport
    am = Amazon({"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3"}, transport=fake_transport([node(1)], throttle=99))
    waits = []
    am.sleep = waits.append
    with pytest.raises(AmazonError):
        am.thumbnail("node0001", "AOWNER1")
    assert len(waits) == 2  # one retry, then give up


def test_api_objects_keep_nothing_public_but_methods(lib):
    """pywebview walks public attributes as nested APIs; a window or a feeder there is a recursion."""
    import config
    api = Api(Feeder(lib, lambda: None), {})
    assert [a for a in vars(api) if not a.startswith("_")] == []
    capi = config.ConfigApi({}, None)
    assert [a for a in vars(capi) if not a.startswith("_")] == []


def test_feeder_names_the_source(lib):
    from fakes import OWNER
    am = filled(lib)
    item = Feeder(lib, lambda: am, names={OWNER: "Ben"}).one()
    assert item["source"] == "Ben"
    assert Feeder(lib, lambda: am).one()["source"] == ""


def test_on_this_day_takes_every_nth_slot_with_its_own_linger(tmp_path):
    from datetime import datetime
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 26, 20, 0))
    am = FakeAmazon([node(i) for i in range(1, 7)] + [node(9, taken="2023-11-26T10:00:00.000Z")])
    lib.refresh(am)
    feeder = Feeder(lib, lambda: am, otd_every=3, otd_linger=20)
    items = [feeder.one() for _ in range(6)]
    slots = [n for n, i in enumerate(items) if i.get("linger")]
    assert slots == [2, 5]  # the third and the sixth; the one photo comes round again
    special = [items[n] for n in slots]
    assert all(s["id"] == "node0009" and s["years_ago"] == 3 and s["linger"] == 20 for s in special)
    assert all("linger" not in items[n] for n in range(6) if n not in slots)
    lib.close()


def test_any_photo_from_todays_date_says_how_many_years_ago(tmp_path):
    """Ben, 29 Nov 2026: not only On This Day's own photos. A photo picked at random that was taken on
    today's date says "Three years ago today" too, without On This Day's longer hold."""
    from datetime import datetime
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 26, 20, 0))
    am = FakeAmazon([node(1, taken="2023-11-26T10:00:00.000Z"), node(2, taken="2023-11-25T10:00:00.000Z"),
                     node(3, taken="2026-11-26T08:00:00.000Z")])
    lib.refresh(am)
    feeder = Feeder(lib, lambda: am)
    items = {i["id"]: i for i in (feeder.one() for _ in range(9))}
    assert items["node0001"]["years_ago"] == 3 and "linger" not in items["node0001"]
    assert "years_ago" not in items["node0002"], "the day before isn't today's date"
    assert "years_ago" not in items["node0003"], "taken this morning: no years ago"
    lib.close()


def test_on_this_day_off_or_empty_changes_nothing(tmp_path):
    from datetime import datetime
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 26, 20, 0))
    am = FakeAmazon([node(i) for i in range(1, 4)])
    lib.refresh(am)
    assert all("years_ago" not in Feeder(lib, lambda: am, otd_every=2, otd_linger=20).one() for _ in range(3))
    assert all("years_ago" not in Feeder(lib, lambda: am).one() for _ in range(3))
    lib.close()


def test_feeder_follows_a_birthday_only_and_a_mixed_rule(tmp_path):
    from datetime import datetime
    import rules as rules_mod
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 3, 14, 20, 0))
    am = FakeAmazon([node(1, people=["Evie"]), node(2, people=["Evie"])] + [node(i) for i in range(3, 9)])
    lib.refresh(am)
    bds = [rules_mod.Birthday("Evie", 3, 14)]
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda today: rules_mod.plan_for(today, bds, [])
    assert all(i["id"] in ("node0001", "node0002") for i in (feeder.one() for _ in range(6)))  # only Evie
    mixed = rules_mod.RuleDef("Evie day", "dates", (3, 14), (3, 14), False, ["Evie"], (), True)
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda today: rules_mod.plan_for(today, [], [mixed])
    items = [feeder.one() for _ in range(6)]
    assert [i["id"] in ("node0001", "node0002") for i in items][2::3] == [True, True]  # every third is Evie
    lib.close()


def test_a_plan_with_no_photos_steps_aside(tmp_path):
    from datetime import datetime
    import rules as rules_mod
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 5, 20, 0))
    am = FakeAmazon([node(i) for i in range(1, 4)])
    lib.refresh(am)
    feeder = Feeder(lib, lambda: am)
    feeder.plan_for = lambda today: rules_mod.plan_for(today, [], list(rules_mod.DEFAULT_RULES))
    assert feeder.one() is not None and feeder.plan.label == "Guy Fawkes Night" and feeder.plan_count == 0
    lib.close()


def test_the_page_says_the_years_in_words():
    """The show's text has numbers in words: "Three years ago today", not "3 years ago today"."""
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from pathlib import Path
    page = Path(__file__).resolve().parent.parent / "ui" / "effects.html"
    with edge.Page(page.as_uri()) as p:
        p.wait_for("typeof yearsAgo === 'function'")
        got = p.eval("[1, 3, 6, 21].map(yearsAgo)")
    assert got == ["A year ago today", "Three years ago today", "Six years ago today", "Twenty one years ago today"]


# ---- Left and Right in the show (Ben, 25 Dec 2026): the kids want to see a photo again

def test_showing_notes_a_photo_the_page_stepped_back_to(lib):
    """Who's this names the photo on screen, so Left tells the PC which one it brought back."""
    noted = []
    feeder = Feeder(lib, lambda: None)
    api = Api(feeder, {}, wait=0.1, note=noted.append)
    for i in range(3):
        feeder.ready.put({"src": f"file:///{i}.jpg", "taken": None, "name": str(i), "id": f"p{i}", "people": [f"Kid {i}"]})
        api.next()
    assert [n["id"] for n in noted] == ["p0", "p1", "p2"]
    assert api.showing("p1") is True and noted[-1]["people"] == ["Kid 1"]
    assert api.showing("gone") is False and noted[-1]["id"] == "p1", "a photo it no longer has changes nothing"
    for i in range(3, 3 + show.RECENT):
        feeder.ready.put({"src": f"file:///{i}.jpg", "taken": None, "name": str(i), "id": f"p{i}"})
        api.next()
    assert api.showing("p0") is False, "only the recent ones are kept"


ARROWS_API = """<script>
window.calls = { next: 0, quit: 0, showing: [], delays: [] };
const realTimeout = window.setTimeout;
window.setTimeout = (f, ms, ...a) => { calls.delays.push(ms); return realTimeout(f, ms === 60000 ? 400 : ms, ...a); };
window.pywebview = { api: {
  settings: async () => ({ effects: ['fade'], hold: 30, backdrop: false, caption: false, source: false }),
  next: async () => { calls.next++; return { src: '__PHOTO__', id: 'p' + calls.next, taken: null, people: [] }; },
  showing: async id => { calls.showing.push(id); return true; },
  mark: async id => { calls.marked = (calls.marked || []).concat(id); return [true, false, null][calls.marked.length - 1]; },
  quit: async () => { calls.quit++; },
  log: async () => null,
  hide_cursor: async () => null,
} };
addEventListener('load', () => dispatchEvent(new Event('pywebviewready')));
</script>"""


def test_left_and_right_step_through_the_show_and_a_photo_gone_back_to_holds_a_minute(tmp_path):
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from pathlib import Path
    from PIL import Image
    ui = Path(__file__).resolve().parent.parent / "ui"
    Image.new("RGB", (200, 100), (40, 90, 160)).save(tmp_path / "wide.jpg")
    page = (ui / "effects.html").read_text(encoding="utf-8")
    fake = ARROWS_API.replace("__PHOTO__", (tmp_path / "wide.jpg").as_uri())
    (tmp_path / "show.html").write_text(page.replace("<head>", f'<head><base href="{ui.as_uri()}/">' + fake, 1), encoding="utf-8")
    key = "document.dispatchEvent(new KeyboardEvent('keydown', {key: '%s'}))"
    with edge.Page((tmp_path / "show.html").as_uri()) as p:
        p.wait_for("calls.next === 1 && last && last.id === 'p1'")
        for n in (2, 3, 4):  # Right at the newest brings the next photo now
            p.eval(key % "ArrowRight")
            p.wait_for(f"last.id === 'p{n}'", 5)
        p.eval(key % "ArrowLeft")
        assert p.eval("[last.id, backAt, calls.delays.includes(60000)]") == ["p3", 2, True], "back one, held a minute"
        p.eval(key % "ArrowLeft")
        p.eval(key % "ArrowLeft")
        p.eval(key % "ArrowLeft")
        assert p.eval("last.id") == "p1", "no further back than the first"
        p.eval(key % "ArrowRight")
        assert p.eval("[last.id, calls.next]") == ["p2", 4], "Right steps forward through the ones gone back over"
        assert p.eval("calls.showing") == ["p3", "p2", "p1", "p2"], "the PC hears which photo is on screen"
        assert p.eval("calls.quit") == 0, "neither arrow ends the show"
        p.wait_for("last.id === 'p5' && backAt === null", 5)  # the minute's up: the show carries on with a new photo
        # the page sets other timers too (an old slide's removal, the cursor), so look for the hold among them
        assert p.eval("calls.delays.lastIndexOf(30000) > calls.delays.lastIndexOf(60000)"), "and back to the usual hold"
        p.eval(key % "x")
        p.wait_for("calls.quit === 1", 5)


def test_delete_marks_the_photo_on_screen_says_so_and_the_show_goes_on(tmp_path):
    # Ben, 31 Dec 2026: "I found a photo and selected delete but it exited the screen saver"
    with fresh_show(tmp_path, "['fade']") as p:
        delete, words = RIGHT.replace("ArrowRight", "Delete"), "[...document.getElementById('said').childNodes].map(n => n.textContent)"
        p.eval(RIGHT)
        p.wait_for("last.id === 'p2'", 5)
        for want in (["Marked to remove", "Delete again to keep it"], ["Keeping it"], ["Couldn't mark it"]):
            p.eval("document.getElementById('said').textContent = ''; true")
            p.eval(delete)
            p.wait_for("document.getElementById('said').textContent && !marking", 5)
            assert p.eval(words) == want and p.eval("document.getElementById('said').classList.contains('on')")
        assert p.eval("[calls.marked, calls.quit, live.on, last.id]") == [["p2", "p2", "p2"], 0, True, "p2"]
        p.wait_for("!document.getElementById('said').classList.contains('on')", 6)
        p.eval(RIGHT.replace("Right", "Left"))
        p.eval(delete)
        assert p.eval("calls.marked.at(-1)") == "p1", "one gone back to can be marked too"


def test_the_page_keeps_twenty_photos_to_step_back_through():
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from pathlib import Path
    page = Path(__file__).resolve().parent.parent / "ui" / "effects.html"
    with edge.Page(page.as_uri()) as p:
        p.wait_for("typeof remember === 'function'")
        got = p.eval("shown = []; for (let i = 1; i <= 25; i++) remember({ id: 'p' + i }); [shown.length, shown[0].id, shown.at(-1).id]")
    assert got == [20, "p6", "p25"]


def fresh_show(tmp_path, effects):
    """The show page with a stand-in for Python that goes on counting photos when the page loads again."""
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from pathlib import Path
    from PIL import Image
    ui = Path(__file__).resolve().parent.parent / "ui"
    Image.new("RGB", (200, 100), (40, 90, 160)).save(tmp_path / "wide.jpg")
    fake = (ARROWS_API.replace("__PHOTO__", (tmp_path / "wide.jpg").as_uri()).replace("effects: ['fade']", f"news: true, weather: true, effects: {effects}")
            .replace("calls.next++;", "calls.next++; sessionStorage.n = Number(sessionStorage.n || 0) + 1;").replace("'p' + calls.next", "'p' + sessionStorage.n")
            .replace("  log: async () => null,", "  log: async m => { calls.said = (calls.said || []).concat(m); }, weather: async () => null,\n"
                     "  news: async () => ({ source: 'BBC News', headlines: ['One', 'Two', 'Three'] }),"))
    page = (ui / "effects.html").read_text(encoding="utf-8")
    (tmp_path / "show.html").write_text(page.replace("<head>", f'<head><base href="{ui.as_uri()}/">' + fake, 1), encoding="utf-8")
    p = edge.Page((tmp_path / "show.html").as_uri())
    p.wait_for("typeof last !== 'undefined' && last && last.id === 'p1' && !!newsBox.querySelector('.item')")
    return p


FRESH = "typeof live !== 'undefined' && !window.old && live.since === 1 && !!newsBox.querySelector('.item')"
RIGHT = "document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight'})); true"


def test_the_page_loads_itself_again_after_two_hundred_photos_and_carries_the_show_over(tmp_path):
    # Ben, 28 Dec 2026: "look into the climbing memory". WebView2 keeps some of every photo until the page goes
    with fresh_show(tmp_path, "['fade']") as p:
        assert p.eval("newsBox.querySelector('.item').textContent") == "One", "the top story first"
        p.eval(RIGHT)
        p.wait_for("last.id === 'p2'", 5)
        p.eval("window.old = true; toggleWeather(); flair.tides.at = 1234; out.headline = 1; live.since = 198; live.count = 398; true")
        p.eval(RIGHT)
        p.wait_for("last.id === 'p3'", 5)
        p.eval(RIGHT)
        p.wait_for("last.id === 'p4'", 5)
        assert p.eval("[!!window.old, live.since]") == [True, 200], "not before its time"
        p.eval(RIGHT)
        p.wait_for(FRESH, 10)
        assert p.eval("[last.id, shown.map(s => s.id), live.count]") == ["p5", ["p1", "p2", "p3", "p4", "p5"], 401]
        assert p.eval("[out.weatherOn, out.newsOn]") == [False, True], "W still counts"
        assert p.eval("flair.tides.at") == 1234, "and the tide doesn't draw itself again for it"
        assert p.eval("newsBox.querySelector('.item').textContent") == "Two", "the headline cut short comes again"
        assert p.eval("sessionStorage.getItem(CARRY)") is None, "only over the join"
        assert not p.eval("(calls.said || []).some(m => m.startsWith('live:'))"), "the settings go in the log once a show"
        p.eval(RIGHT.replace("Right", "Left"))
        assert p.eval("[last.id, calls.quit]") == ["p4", 0], "Left still goes back over the join"


def test_a_fresh_page_waits_for_prints_to_end_and_for_a_photo_gone_back_to(tmp_path):
    with fresh_show(tmp_path, "['fade', 'prints']") as p:
        due = "(() => { window.keep = [fx, sinceSwitch, live.since, backAt]; [fx, sinceSwitch, live.since, backAt] = %s; const d = freshDue(); [fx, sinceSwitch, live.since, backAt] = keep; return d; })()"
        for state, wanted in (("['prints', 5, 199, null]", False), ("['prints', 5, 200, null]", True), ("['prints', 4, 200, null]", False),
                              ("['fade', 1, 200, null]", False), ("['fade', 1, 260, null]", True), ("['prints', 5, 300, 2]", False)):
            assert p.eval(due % state) is wanted, state


def test_dressed_photos_too_big_to_carry_lose_the_oldest_and_the_show_goes_on(tmp_path):
    with fresh_show(tmp_path, "['fade']") as p:
        p.eval("window.old = true; shown = []; for (let i = 1; i <= 20; i++) remember({ id: 'q' + i, src: 'data:,' + 'x'.repeat(900000) }); freshPage(); true")
        p.wait_for(FRESH, 15)
        ids = p.eval("shown.map(s => s.id)")
        assert ids[-2:] == ["q20", "p2"] and 3 <= len(ids) < 20, ids


class FakeScreen:
    """user32's display modes: `saved` is the mode Windows has saved, `modes` what the screen offers."""

    def __init__(self, saved, modes, refuse=False):
        self.saved, self.modes, self.refuse = saved, modes, refuse
        self.now = saved
        self.changes = []

    def EnumDisplaySettingsW(self, device, i, ref):
        d = ref._obj
        if i in (show.ENUM_CURRENT, show.ENUM_SAVED):
            mode = self.now if i == show.ENUM_CURRENT else self.saved
        elif 0 <= i < len(self.modes):
            mode = self.modes[i]
        else:
            return 0
        d.dmPelsWidth, d.dmPelsHeight, d.dmDisplayFrequency = mode
        return 1

    def ChangeDisplaySettingsExW(self, device, ref, hwnd, flags, param):
        mode = None if ref is None else (ref._obj.dmPelsWidth, ref._obj.dmPelsHeight, ref._obj.dmDisplayFrequency)
        self.changes.append((mode, flags))
        if self.refuse:
            return -1
        self.now = mode or self.saved
        return 0


TV = (4096, 2160, 29)
TV_MODES = [(1920, 1080, 30), (1920, 1080, 60), (3840, 2160, 30), TV]


def test_a_slow_screen_runs_the_show_at_1080p_sixty_and_goes_back_after():
    # Ben, 26 Dec 2026: the TV at 4K can only run at twenty-nine, and the crawl moved in steps;
    # "it looks good but do I have to sacrifice the resolution? ... when not in screen saver"
    said = []
    screen = FakeScreen(TV, TV_MODES)
    back = show.smooth_screen(screen, said.append)
    assert screen.now == (1920, 1080, 60)
    assert screen.changes == [((1920, 1080, 60), 0)], "flags 0: for now, never saved"
    back()
    assert screen.now == TV and screen.changes[-1] == (None, 0), "Windows' own saved mode back"
    assert said == ["screen: 1920 by 1080 at 60 for the show, from 4096 by 2160 at 29", "screen: back to 4096 by 2160 at 29"]


def test_a_quick_screen_or_one_without_1080p_sixty_is_left_alone():
    said = []
    quick = FakeScreen((2560, 1440, 60), [(1920, 1080, 60), (2560, 1440, 60)])
    assert show.smooth_screen(quick, said.append) is None and quick.changes == []
    old = FakeScreen((3840, 2160, 30), [(1920, 1080, 30), (3840, 2160, 30)])
    assert show.smooth_screen(old, said.append) is None and old.changes == []
    refused = FakeScreen(TV, TV_MODES, refuse=True)
    assert show.smooth_screen(refused, said.append) is None and refused.now == TV
    assert said == ["screen: left at 3840 by 2160 at 30, it doesn't offer 1920 by 1080 at 60",
                    "screen: left at 4096 by 2160 at 29, the change was refused (-1)"]
    assert show.smooth_screen(object(), said.append) is None and said[-1].startswith("screen: left as it was")


def test_after_a_show_that_crashed_the_next_one_still_puts_4k_back():
    screen = FakeScreen(TV, TV_MODES)
    screen.now = (1920, 1080, 60)  # the last show never put it back
    back = show.smooth_screen(screen)
    back()
    assert screen.now == TV


def _main_with_screen(monkeypatch, back):
    import main
    went, ran = [], []
    monkeypatch.setattr(main, "first_show", lambda: True)
    monkeypatch.setattr(main, "log", lambda msg: None)
    monkeypatch.setattr(main, "own_screen", lambda log: (lambda: went.append("back")) if back else None)
    monkeypatch.setattr(show, "run", lambda *a, **k: ran.append("in this process"))
    return main, went, ran


def test_a_switched_screen_runs_the_show_in_a_fresh_process_then_puts_it_back(monkeypatch):
    # Ben, 26 Dec 2026: a show that switched to 1080p itself kept 4K's scaling, a window twice the screen
    main, went, ran = _main_with_screen(monkeypatch, back=True)
    started = []
    monkeypatch.setattr(show, "in_fresh_process", lambda argv: started.append((list(argv), list(went))) or 0)
    assert main.main(["256bit7.scr", "/s"]) == 0
    assert started == [(["256bit7.scr", "/s"], [])]  # started after the switch, before putting it back
    assert ran == [] and went == ["back"]


def test_the_screen_goes_back_even_when_the_fresh_show_fails(monkeypatch):
    main, went, ran = _main_with_screen(monkeypatch, back=True)
    monkeypatch.setattr(show, "in_fresh_process", lambda argv: (_ for _ in ()).throw(OSError("no such file")))
    assert main.main(["256bit7.scr", "/s"]) == 1 and went == ["back"] and ran == []


def test_no_switch_runs_the_show_here_as_before(monkeypatch):
    main, went, ran = _main_with_screen(monkeypatch, back=False)
    monkeypatch.setattr(show, "in_fresh_process", lambda argv: pytest.fail("no switch, no second process"))
    monkeypatch.setattr("session.opener", lambda *a, **k: None)
    assert main.main(["256bit7.scr", "/s"]) == 0 and ran == ["in this process"]


def test_the_show_started_again_neither_switches_nor_steps_aside(monkeypatch):
    import os
    main, went, ran = _main_with_screen(monkeypatch, back=True)
    monkeypatch.setattr(main, "first_show", lambda: False)  # the first process holds the mutex
    monkeypatch.setattr(main, "own_screen", lambda log: pytest.fail("switched twice"))
    monkeypatch.setattr("session.opener", lambda *a, **k: None)
    monkeypatch.setenv(show.INSIDE, "1")
    assert main.main(["256bit7.scr", "/s"]) == 0 and ran == ["in this process"]
    assert show.INSIDE not in os.environ  # not handed on to anything this show starts


def test_the_fresh_process_is_the_same_show_with_the_flag(monkeypatch):
    import sys
    seen = []

    class Proc:
        def wait(self):
            return 3

    def popen(cmd, env):
        seen.append((cmd, env))
        return Proc()
    monkeypatch.setattr(show.paths, "FROZEN", True)
    assert show.in_fresh_process(["C:\\x\\256bit7.scr", "/s", "--who", "Evie"], popen, env={"TEMP": "t"}) == 3
    assert seen[0] == ([sys.executable, "/s", "--who", "Evie"], {"TEMP": "t", show.INSIDE: "1"})
    monkeypatch.setattr(show.paths, "FROZEN", False)
    show.in_fresh_process(["main.py", "/s"], popen, env={})
    assert seen[1][0][0] == sys.executable and seen[1][0][1].endswith("main.py") and seen[1][0][2:] == ["/s"]
