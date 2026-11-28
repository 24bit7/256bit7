"""The listener for the photo box Alexa skill (27 Nov 2026), and what the show gained for it:
--who, --rule and --voice after /s, the note of what's on screen, and Windows stepping aside."""
import json
import os
import threading
import urllib.error
import urllib.request
from datetime import date, datetime

import pytest

import listen
import main
import show
from fakes import FakeAmazon, node
from listen import Pick, Shows, month_year, norm, resolve, respond, who_speech
from photos import Library
from settings import clean, flat


@pytest.fixture
def lib(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, people=["Evie"]), node(2, people=["Evie", "Bear"]), node(3, people=["Nana Nana"]),
                            node(4, taken="2019-12-22T10:00:00.000Z", tags=["tree"]), node(5)]))
    yield lib
    lib.close()


SETTINGS = clean({"everyday": "Home", "profiles": {
    "Home": {"rules": [{"name": "Christmas", "kind": "dates", "start": [12, 20], "end": [12, 27], "tags": ["tree"]},
                       {"name": "Witching Hour", "kind": "everyday", "hours": ["00:00", "01:00"], "mixed": False}]},
    "Nana Special": {"rules": [{"name": "Pick on Julie", "kind": "everyday", "who": ["Julie"], "mixed": False},
                               {"name": "Christmas", "kind": "everyday"}]},
    "Christmas Party": {"rules": []}}})
PEOPLE = ["Evie", "Bear", "Nana Nana"]


class FakeShows:
    def __init__(self, note=None):
        self.started, self.stopped, self.note = [], 0, note

    def start(self, args):
        self.started.append(list(args))

    def stop(self):
        self.stopped += 1
        return self.note is not None

    def noted(self):
        return self.note


def test_names_are_compared_without_the_words_around_them():
    assert norm("Evie's photos") == norm("me evie") == norm("photos of Evie") == norm("EVIE") == "evie"
    assert norm("the Christmas photos please") == "christmas"
    assert norm("Nana   Special!") == "nana special"
    assert norm("Evie, Bear") == "evie and bear" and norm("Evie & Bear") == "evie and bear"
    assert norm("") == "" and norm(None) == ""


def test_a_name_is_a_profile_then_a_rule_then_people():
    assert resolve("nana special", SETTINGS, PEOPLE) == Pick("profile", profile="Nana Special")
    assert resolve("christmas", SETTINGS, PEOPLE) == Pick("rule", rule="Christmas")  # the everyday profile's first
    assert resolve("pick on julie", SETTINGS, PEOPLE) == Pick("rule", profile="Nana Special", rule="Pick on Julie")
    assert resolve("christmas party", SETTINGS, PEOPLE) == Pick("profile", profile="Christmas Party")
    assert resolve("evie", SETTINGS, PEOPLE) == Pick("who", who=["Evie"])
    assert resolve("Evie and Bear", SETTINGS, PEOPLE) == Pick("who", who=["Evie", "Bear"])
    assert resolve("evie and evie", SETTINGS, PEOPLE).who == ["Evie"]
    assert resolve("nana nana", SETTINGS, PEOPLE).who == ["Nana Nana"]
    assert resolve("evie and somebody", SETTINGS, PEOPLE) is None  # every name must be known
    assert resolve("gandalf", SETTINGS, PEOPLE) is None and resolve("photos", SETTINGS, PEOPLE) is None


def test_a_pick_becomes_the_shows_arguments():
    assert Pick("who", who=["Evie", "Bear"]).args() == ["--voice", "--who", "Evie", "--who", "Bear"]
    assert Pick("rule", profile="Nana Special", rule="Pick on Julie").args() == ["--voice", "--rule", "Pick on Julie", "Nana Special"]
    assert Pick("profile", profile="Nana Special").args() == ["--voice", "Nana Special"]
    assert Pick("who", who=["Evie", "Bear", "Tori"]).label == "Evie, Bear and Tori"


def test_the_shows_arguments_come_back_out_of_main():
    assert main.show_args(["--voice", "--who", "Evie", "--who", "Bear"]) == \
        {"profile": None, "who": ["Evie", "Bear"], "rule_name": None, "voice": True, "until": None}
    assert main.show_args(["--voice", "--until", "1700000000", "--rule", "Pick on Julie", "Nana", "Special"]) == \
        {"profile": "Nana Special", "who": [], "rule_name": "Pick on Julie", "voice": True, "until": 1700000000.0}
    assert main.show_args(["Nana", "Special"])["profile"] == "Nana Special"  # Preview, as before
    assert main.show_args([]) == {"profile": None, "who": [], "rule_name": None, "voice": False, "until": None}
    assert main.mode(["256bit7.exe", "/listen"]) == "listen"


def test_windows_own_show_steps_aside_while_another_is_on(monkeypatch):
    ran = []
    monkeypatch.setattr(main, "first_show", lambda: False)
    monkeypatch.setattr(show, "run", lambda *a, **k: ran.append(k))
    monkeypatch.setattr(main, "log", lambda msg: None)
    assert main.main(["256bit7.scr", "/s"]) == 0 and ran == []
    assert main.main(["256bit7.scr", "/s", "--voice", "--who", "Evie"]) == 0  # the listener's, which ended the other
    assert ran[0]["who"] == ["Evie"] and ran[0]["voice"] is True


def test_the_mutex_says_whether_a_show_holds_it():
    class K:
        def __init__(self, err):
            self.err = err

        def CreateMutexW(self, *a):
            return 7

        def GetLastError(self):
            return self.err
    assert main.first_show(K(0)) is True and main.first_show(K(183)) is False


def test_a_voice_plan_beats_the_day_and_ignores_season_and_hours(lib):
    f = flat(SETTINGS)
    rule = show.rule_from(f)
    who = show.voice_plan(f, rule, ["Evie"])
    assert who.label == "Evie" and not who.mixed and lib.count(who.matcher) == 2
    xmas = show.voice_plan(f, rule, rule_name="christmas")  # asked for in November
    assert xmas.label == "Christmas" and {p.id for p in lib.all(xmas.matcher)} == {"node0004"}
    witching = show.voice_plan(f, rule, rule_name="Witching Hour")
    assert witching.matcher.rule.hours is None and witching.matcher.rule.applies(date(2026, 7, 1))
    assert show.voice_plan(f, rule) is None and show.voice_plan(f, rule, rule_name="Pick on Julie") is None


LATE = datetime(2026, 11, 27, 23, 41).timestamp()  # asked at 23:41: three hours is 02:45, on the next five minutes
UNTIL = str(int(datetime(2026, 11, 28, 2, 45).timestamp()))


def test_respond_starts_the_show_it_was_asked_for(lib, tmp_path):
    s, a = FakeShows(), tmp_path / "asked.json"
    assert respond({"intent": "open"}, SETTINGS, lib, s, a, LATE) == ("started", "Here are your photos.")
    assert respond({"intent": "show", "value": "Evie and Bear"}, SETTINGS, lib, s, a, LATE) == \
        ("started", "Showing Evie and Bear until a quarter to three.")
    assert respond({"intent": "play", "value": "nana special"}, SETTINGS, lib, s, a, LATE) == \
        ("started", "Playing Nana Special until a quarter to three.")
    assert respond({"intent": "show", "value": "the Christmas photos"}, SETTINGS, lib, s, a, LATE) == ("started", "Showing Christmas.")
    assert s.started == [["--voice", "--until", UNTIL], ["--voice", "--until", UNTIL, "--who", "Evie", "--who", "Bear"],
                         ["--voice", "--until", UNTIL, "Nana Special"], ["--voice", "--until", UNTIL, "--rule", "Christmas"]]


def test_people_and_profiles_take_over_for_a_while_and_a_dated_rule_does_not(lib, tmp_path):
    import asked
    s, a = FakeShows(), tmp_path / "asked.json"
    assert respond({"intent": "show", "value": "Evie for a day"}, SETTINGS, lib, s, a, LATE) == \
        ("started", "Showing Evie until this time tomorrow.")
    held = asked.current(a, LATE)
    assert held["who"] == ["Evie"] and held["until"] == datetime(2026, 11, 28, 23, 45).timestamp()
    assert asked.current(a, held["until"]) is None, "and then it's the everyday show again"
    respond({"intent": "play", "value": "Nana Special for two hours"}, SETTINGS, lib, s, a, LATE)
    assert asked.current(a, LATE)["profile"] == "Nana Special", "a new request replaces the one that's on"
    respond({"intent": "show", "value": "Christmas"}, SETTINGS, lib, s, a, LATE)
    assert asked.current(a, LATE) is None, "a dated rule is one show, and replaces what was asked for"


def test_respond_says_so_when_it_cant(lib):
    s = FakeShows()
    assert respond({"intent": "show", "value": "Gandalf"}, SETTINGS, lib, s) == \
        ("problem", "I couldn't find anyone or anything called Gandalf.")
    assert respond({"intent": "show", "value": "pick on julie"}, SETTINGS, lib, s) == ("problem", "No photos fit Pick on Julie.")
    assert respond({"intent": "show"}, SETTINGS, lib, s)[0] == "problem"
    assert respond({"intent": "dance"}, SETTINGS, lib, s) == ("problem", listen.NOT_CAUGHT)
    assert respond({"intent": "help"}, SETTINGS, lib, s) == ("said", listen.HELP)
    assert s.started == []


def test_who_is_this_and_stop():
    note = {"pid": 1, "what": "Home", "photo": {"people": ["Evie", "Bear"], "taken": "2019-08-03T10:00:00.000Z"}}
    assert respond({"intent": "who"}, SETTINGS, None, FakeShows(note)) == ("said", "That's Evie and Bear, August 2019.")
    assert respond({"intent": "stop"}, SETTINGS, None, FakeShows(note)) == ("said", "Stopped. Back to the everyday show.")
    assert respond({"intent": "stop"}, SETTINGS, None, FakeShows()) == ("said", "There's no show on.")
    assert who_speech(None) == "There's no show on."
    assert who_speech({"pid": 1, "photo": None}).startswith("The show's just starting")
    assert who_speech({"pid": 1, "photo": {"people": [], "taken": "2021-03-01"}}) == "Nobody's named in this one. It's from March 2021."
    assert who_speech({"pid": 1, "photo": {"people": ["Evie"], "taken": "1000-01-01T00:00:00Z"}}) == "That's Evie."
    assert month_year("x") is None and month_year(None) is None


class Proc:
    def __init__(self, pid, running=True):
        self.pid, self.running = pid, running

    def poll(self):
        return None if self.running else 0


def test_a_new_show_ends_the_one_on_first(tmp_path):
    now = tmp_path / "now_showing.json"
    killed, started, live = [], [], {111}
    shows = Shows(["256bit7.exe", "/s"], now, popen=lambda cmd, **k: started.append(cmd) or Proc(222),
                  kill=killed.append, alive=lambda pid: pid in live)
    now.write_text(json.dumps({"pid": 111, "what": "Home", "photo": None}))  # Windows' own show
    shows.start(["--voice", "--who", "Evie"])
    assert killed == [111] and started == [["256bit7.exe", "/s", "--voice", "--who", "Evie"]] and not now.exists()
    live = {222}
    shows._alive = lambda pid: pid in live
    assert shows.stop() is True and killed == [111, 222]  # not noted yet, so its own process
    assert shows.stop() is False and killed == [111, 222]


def test_a_note_from_a_show_that_has_gone_counts_for_nothing(tmp_path):
    now = tmp_path / "now_showing.json"
    now.write_text(json.dumps({"pid": 999, "photo": None}))
    shows = Shows(["x"], now, alive=lambda pid: False, kill=lambda pid: pytest.fail("killed a stranger"))
    assert shows.noted() is None and shows.stop() is False
    now.write_text("half a note")
    assert shows.noted() is None


def test_the_show_notes_what_is_on_screen(tmp_path, lib):
    now = tmp_path / "now_showing.json"
    show.note_showing(now, "Evie")
    assert json.loads(now.read_text()) == {"pid": os.getpid(), "what": "Evie", "photo": None}
    am = FakeAmazon([node(1, people=["Evie"])])
    feeder = show.Feeder(lib, lambda: am)
    item = feeder.one()
    assert "people" in item
    feeder.ready.put(item)
    api = show.Api(feeder, {}, wait=0.1, note=lambda it: show.note_showing(now, "Evie", it))
    assert api.next() is item
    assert json.loads(now.read_text())["photo"]["people"] == item["people"]
    show.forget_showing(now)
    assert not now.exists()
    now.write_text(json.dumps({"pid": os.getpid() + 1}))
    show.forget_showing(now)
    assert now.exists()  # another show's note stays


def test_the_key_is_made_once(tmp_path):
    k = listen.ensure_key(tmp_path / "cache" / "voice_key.txt")
    assert len(k) >= 30 and listen.ensure_key(tmp_path / "cache" / "voice_key.txt") == k


@pytest.fixture
def server():
    got = []

    def handle(body):
        got.append(body)
        return "said", "Hello."
    srv = listen.make_server("sesame", handle, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", got
    srv.shutdown()
    srv.server_close()


def call(url, key="sesame", body=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-256bit7-Key": key}, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_server_wants_the_key_and_takes_funnels_path(server):
    url, got = server
    assert call(url + "/ping") == (200, {"ok": True, "app": "256bit7"})
    assert call(url + "/256bit7/ping")[0] == 200
    assert call(url + "/ping", key="wrong")[0] == 401
    assert call(url + "/command", key="wrong", body={"intent": "stop"})[0] == 401
    assert call(url + "/256bit7/command", body={"intent": "who"}) == (200, {"status": "said", "speech": "Hello."})
    assert call(url + "/elsewhere", body={})[0] == 404
    assert got == [{"intent": "who"}]


def test_a_show_alexa_started_comes_to_the_front_when_the_page_is_up(lib, monkeypatch):
    monkeypatch.setattr(show, "nudge_cursor", lambda: True)
    logged, fronted = [], []
    feeder = show.Feeder(lib, lambda: None, log=logged.append)
    show.Api(feeder, {}, front=lambda: fronted.append(1) or True).hide_cursor()
    show.Api(feeder, {}).hide_cursor()  # Windows' own show: Windows puts it in front
    assert fronted == [1] and logged == ["in front: True", "cursor nudged: True", "cursor nudged: True"]
