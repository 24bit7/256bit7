"""The kids' jukebox (jukebox.py, 28 Nov 2026): phones that join with a one-time code, a fair
queue worked out from the clock, the admin's phone, rests, and the listener's /app and /pc calls."""
import json
import re
import threading
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest

import jukebox
import listen
from jukebox import Jukebox, Refused

T0 = datetime(2026, 11, 28, 16, 12).timestamp()


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def box(tmp_path):
    clock = Clock()
    b = Jukebox(tmp_path / "cache" / "jukebox.json", clock)
    b.tick = clock
    return b


def join(box, name, admin=False):
    key, pid = box.join(box.new_code(admin)["code"], name)
    return pid


def family(box):
    return {n: join(box, n) for n in ("Evie", "Max", "Ruby")} | {"Ben": join(box, "Ben", admin=True)}


def order_of(box, pid):
    st = box.state(pid)
    return ([f"{st['now']['name']} {st['now']['look']}"] if st["now"] else []) + \
        [f"{q['name']} {q['look']}" for q in st["queue"]]


def test_the_looks_are_the_shows_looks():
    js = (Path(jukebox.__file__).parent / "ui" / "silly.js").read_text(encoding="utf-8")
    stickers = re.findall(r"'([^']+)': '", re.search(r"const STICKERS = \{([^}]*)\}", js).group(1))
    paints = re.findall(r"'([^']+)'", re.search(r"const PAINTS = \[([^\]]*)\]", js).group(1))
    funny = re.findall(r"'([^']+)'", re.search(r"const FUNNY = \[([^\]]*)\]", js).group(1))
    assert list(jukebox.LOOKS) == stickers + paints + funny + ["Face Swap", "Mugshot", "Wanted", "Speech Bubble"]


def test_everyone_gets_a_turn_before_anyone_has_a_second(box):
    """Ben, 28 Nov 2026: the queue is fair. The look on now counts as that phone's turn."""
    f = family(box)
    box.ask(f["Max"], "Zombie")  # nothing on: straight on
    box.ask(f["Max"], "Big Head")
    box.ask(f["Ruby"], "Dog")
    box.ask(f["Evie"], "Santa Hat")
    assert order_of(box, f["Evie"]) == ["Max Zombie", "Ruby Dog", "Evie Santa Hat", "Max Big Head"]
    box.ask(f["Ruby"], "Squash")  # Ruby's second: after Max's second, as he asked first
    box.ask(f["Evie"], "Cat Eyes")
    box.ask(f["Max"], "Demon")  # his third
    assert order_of(box, f["Evie"]) == ["Max Zombie", "Ruby Dog", "Evie Santa Hat", "Max Big Head",
                                        "Ruby Squash", "Evie Cat Eyes", "Max Demon"]


def test_the_queue_moves_with_the_clock_and_says_how_long(box):
    f = family(box)
    box.ask(f["Max"], "Zombie")
    box.ask(f["Ruby"], "Dog")
    box.ask(f["Evie"], "Santa Hat")
    box.tick.t += 18
    st = box.state(f["Evie"])
    assert st["now"]["left"] == 42 and [q["in"] for q in st["queue"]] == [42, 102]
    assert [q["mine"] for q in st["queue"]] == [False, True] and st["me"] == {"name": "Evie", "admin": False, "on": True}
    box.tick.t += 42 + 61  # Zombie done, Dog done, a second into Santa Hat
    st = box.state(f["Evie"])
    assert st["now"]["look"] == "Santa Hat" and st["now"]["left"] == 59 and st["queue"] == []
    assert jukebox.current(box.path, box.tick.t)["look"] == "Santa Hat", "the show reads the same"
    box.tick.t += 600
    assert box.state(f["Evie"])["now"] is None and jukebox.current(box.path, box.tick.t) is None
    box.ask(f["Ruby"], "Dog")  # long after: it goes on when asked, not back-dated
    assert box.state(f["Ruby"])["now"]["left"] == 60


def test_a_phone_joins_once_with_a_code_that_runs_out(box):
    code = box.new_code()["code"]
    with pytest.raises(Refused) as r:
        box.join(code, "  ")
    assert r.value.code == 400
    key, pid = box.join(code, " Evie ")
    assert box.phone(key) == pid and box.state(pid)["me"]["name"] == "Evie"
    with pytest.raises(Refused) as r:
        box.join(code, "Max")
    assert r.value.code == 401, "a code works once"
    late = box.new_code()["code"]
    box.tick.t += 601
    with pytest.raises(Refused):
        box.join(late, "Max")
    with pytest.raises(Refused) as r:
        box.join(box.new_code()["code"], "EVIE")
    assert r.value.code == 409 and "already called EVIE" in r.value.say
    for bad in ("", pid, pid + ".nope", key + "x"):
        with pytest.raises(Refused):
            box.phone(bad)
    assert "key" not in json.dumps(box.phones()) and key.split(".")[1] not in box.path.read_text(), \
        "only a hash of the key is kept"


def test_only_the_admin_phone_runs_things_and_kids_cancel_their_own(box):
    f = family(box)
    a = box.ask(f["Max"], "Zombie")
    b = box.ask(f["Ruby"], "Dog")
    c = box.ask(f["Evie"], "Santa Hat")
    for kid_does in (lambda: box.stop(f["Evie"]), lambda: box.order(f["Evie"], [c, b]),
                     lambda: box.set_lasts(f["Evie"], 120), lambda: box.rest(f["Evie"], "hour"),
                     lambda: box.set_on(f["Evie"], f["Max"], False), lambda: box.cancel(f["Evie"], b)):
        with pytest.raises(Refused) as r:
            kid_does()
        assert r.value.code == 403
    assert "phones" not in box.state(f["Evie"]) and len(box.state(f["Ben"])["phones"]) == 4
    assert box.cancel(f["Evie"], c) and order_of(box, f["Ben"]) == ["Max Zombie", "Ruby Dog"]
    c = box.ask(f["Evie"], "Santa Hat")
    box.order(f["Ben"], [c, b])
    assert order_of(box, f["Ben"]) == ["Max Zombie", "Evie Santa Hat", "Ruby Dog"]
    with pytest.raises(Refused) as r:
        box.order(f["Ben"], [c])
    assert r.value.code == 409
    assert box.stop(f["Ben"]) and box.state(f["Ben"])["now"]["look"] == "Santa Hat", "stop: the next goes on"
    assert box.cancel(f["Ben"], b) and box.state(f["Ben"])["queue"] == []
    assert box.cancel(f["Ben"], a) is False, "gone already"


def test_how_long_a_request_lasts(box):
    f = family(box)
    box.ask(f["Max"], "Zombie")
    box.ask(f["Ruby"], "Dog")
    box.set_lasts(f["Ben"], 120)
    st = box.state(f["Ben"])
    assert st["lasts"] == 120 and st["now"]["left"] == 60, "the look on now keeps its end"
    box.tick.t += 60 + 119
    assert box.state(f["Ben"])["now"]["look"] == "Dog"
    with pytest.raises(Refused):
        box.set_lasts(f["Ben"], 45)


def test_a_rest_clears_the_queue_and_only_the_admin_can_ask(box):
    f = family(box)
    box.ask(f["Max"], "Zombie")
    box.ask(f["Ruby"], "Dog")
    box.rest(f["Ben"], "quarter")
    st = box.state(f["Evie"])
    assert st["now"] is None and st["queue"] == []
    assert st["rest"]["text"] == "Back at half past four", "16:12 plus a quarter, on the next five minutes"
    with pytest.raises(Refused) as r:
        box.ask(f["Evie"], "Dog")
    assert r.value.code == 403 and r.value.say == "The photo box is having a rest. Back at half past four."
    box.ask(f["Ben"], "Moustache")
    assert box.state(f["Ben"])["now"]["look"] == "Moustache"
    box.tick.t = datetime(2026, 11, 28, 16, 30).timestamp()
    box.ask(f["Evie"], "Dog")
    assert box.state(f["Evie"])["rest"] is None
    box.rest(f["Ben"], "tomorrow")
    st = box.state(f["Evie"])
    assert st["rest"]["text"] == "Back in the morning"
    assert datetime.fromtimestamp(st["rest"]["until"]) == datetime(2026, 11, 29, 7, 0)
    box.rest(f["Ben"], "off")
    box.ask(f["Evie"], "Dog")


def test_a_phone_turned_off_cant_ask_and_its_requests_go(box):
    f = family(box)
    box.ask(f["Max"], "Zombie")
    box.ask(f["Ruby"], "Dog")
    box.set_on(f["Ben"], f["Max"], False)
    assert order_of(box, f["Ben"]) == ["Ruby Dog"]
    with pytest.raises(Refused) as r:
        box.ask(f["Max"], "Dog")
    assert r.value.say == "Your phone's been turned off for now."
    assert box.state(f["Max"])["me"]["on"] is False, "it can still see why"
    with pytest.raises(Refused):
        box.set_on(f["Ben"], f["Ben"], False)
    box.set_on(f["Ben"], f["Max"], True)
    box.ask(f["Max"], "Dog")
    assert box.remove(f["Ruby"]) and order_of(box, f["Ben"]) == ["Max Dog"]
    with pytest.raises(Refused):
        box.state(f["Ruby"])


def test_three_waiting_at_most_and_only_known_looks(box):
    f = family(box)
    box.ask(f["Max"], "Zombie")
    for look in ("Dog", "squash", "PARTY HAT"):
        box.ask(f["Max"], look)
    with pytest.raises(Refused) as r:
        box.ask(f["Max"], "Demon")
    assert r.value.code == 429
    assert order_of(box, f["Max"]) == ["Max Zombie", "Max Dog", "Max Squash", "Max Party Hat"]
    with pytest.raises(Refused) as r:
        box.ask(f["Evie"], "Clown")
    assert r.value.code == 400


# ---------- over HTTP, as the app and Settings call it

@pytest.fixture
def server(box):
    srv = listen.make_server("sesame", lambda body: ("said", "Hello."), port=0,
                             app=listen.app_handler(box, "pc-key"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/256bit7"
    srv.shutdown()
    srv.server_close()


def call(url, body=None, **headers):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers=headers, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_app_and_settings_over_the_listener(server):
    pc = {"X-256bit7-Key": "pc-key"}
    assert call(server + "/pc/code", {"admin": True})[0] == 401, "not without Settings' key"
    assert call(server + "/pc/code", {"admin": True}, **{"X-256bit7-Key": "sesame"})[0] == 401, "nor the skill's"
    code, got = call(server + "/pc/code", {"admin": True}, **pc)
    assert code == 200 and got["admin"] is True
    code, got = call(server + "/app/join", {"code": got["code"], "name": "Ben"})
    assert code == 200 and got["state"]["me"] == {"name": "Ben", "admin": True, "on": True}
    ben = {"X-256bit7-Phone": got["phone"]}
    _, kid = call(server + "/pc/code", {}, **pc)
    _, kid = call(server + "/app/join", {"code": kid["code"], "name": "Evie"})
    evie = {"X-256bit7-Phone": kid["phone"]}
    code, got = call(server + "/app/ask", {"look": "Santa Hat"}, **evie)
    assert code == 200 and got["state"]["now"]["look"] == "Santa Hat" and got["state"]["now"]["mine"]
    code, got = call(server + "/app/stop", {}, **evie)
    assert code == 403 and got == {"error": "Only a grown-up's phone can do that."}
    code, got = call(server + "/app/rest", {"for": "hour"}, **ben)
    assert code == 200 and got["state"]["rest"]["text"].startswith("Back at")
    assert call(server + "/app/ask", {"look": "Dog"}, **evie)[0] == 403
    assert call(server + "/app/state", **{"X-256bit7-Phone": "p1.nope"})[0] == 401
    assert call(server + "/app/nowhere", {}, **evie)[0] == 404
    _, got = call(server + "/pc/phones", **pc)
    assert [p["name"] for p in got["phones"]] == ["Ben", "Evie"]
    evie_id = kid["phone"].split(".")[0]
    assert call(server + "/pc/remove", {"id": evie_id}, **pc) == (200, {"removed": True})
    assert call(server + "/app/state", **evie)[0] == 401
    assert call(server + "/ping", **{"X-256bit7-Key": "sesame"})[0] == 200, "the skill's calls are as they were"


# ---------- stage two: the show takes the look

def show_library(tmp_path):
    from fakes import FakeAmazon, node
    from photos import Library
    nodes = [node(1, people=["Evie"]), node(2), node(3, people=["Evie", "Max"]), node(4, unnamed=("cl_x",))]
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 28, 16, 0))
    am = FakeAmazon(nodes)
    lib.refresh(am)
    return lib, am


def test_while_a_look_is_on_the_show_picks_faces_and_puts_it_on(tmp_path):
    import show
    lib, am = show_library(tmp_path)
    feeder = show.Feeder(lib, lambda: am)
    asked = {"look": "Zombie"}
    feeder.look_now = lambda: asked
    items = [feeder.one() for _ in range(8)]
    assert {i["id"] for i in items} <= {"node0001", "node0003", "node0004"}, "never the photo with nobody in it"
    assert all(i["look"] == "Zombie" and i["silly"] is True for i in items), "Zombie any day, asked for"
    asked = {"look": "Face Swap"}
    assert {feeder.one()["id"] for _ in range(4)} == {"node0003"}, "Face Swap: two people in it"
    asked = None
    items = [feeder.one() for _ in range(12)]
    assert not any("look" in i or "silly" in i for i in items) and "node0002" in {i["id"] for i in items}
    lib.close()


def test_a_photo_picked_before_the_request_gets_the_look_or_is_skipped(tmp_path):
    """The feeder picks a couple ahead, so the look is put on again just before a photo shows: a
    look starts with the next photo rather than two photos later."""
    import show

    class F:
        ready = __import__("queue").Queue()
        look = None

        def asked_look(self):
            return self.look

        def message(self):
            return "nothing"

        def log(self, msg):
            pass
    f = F()
    api = show.Api(f, {}, wait=0.2)
    for item in ({"id": "a", "faces": False}, {"id": "b", "faces": True}, {"id": "c", "faces": True, "silly": True}):
        f.ready.put(item)
    f.look = "Dog"
    got = api.next()
    assert got["id"] == "b" and got["look"] == "Dog" and got["silly"] is True, "the faceless one is skipped"
    f.look = None
    got = api.next()
    assert got["id"] == "c" and got["silly"] is True and "look" not in got, "a Silly Faces rule's photo stays silly"
    f.ready.put(show.stamp({"id": "d", "faces": True}, "Dog"))  # picked while the look was on
    got = api.next()
    assert "look" not in got and "silly" not in got, "and the look comes off when its minute is up"
    assert api.next()["empty"] is True


@pytest.fixture
def edge_page(tmp_path):
    import edge
    import show
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    (tmp_path / "t.html").write_text(f'<!doctype html><base href="{show.PAGE.parent.as_uri()}/"><script src="silly.js"></script>',
                                     encoding="utf-8")
    with edge.Page((tmp_path / "t.html").as_uri()) as p:
        yield p


def test_the_page_paints_the_look_that_was_asked_for(edge_page):
    got = edge_page.eval("""[Silly.chooseLook('Zombie', 0), Silly.chooseLook('Big Head', 1), Silly.chooseLook('Face Swap', 2),
                             Silly.chooseLook('Big Head', 0), Silly.chooseLook('Face Swap', 1), Silly.chooseLook(undefined, 1)]""")
    assert got[:3] == [["Zombie", ""], ["Big Head", ""], ["Face Swap", ""]]
    assert got[3][0] != "Big Head" and got[3][1].startswith("asked for Big Head, but no face here is big enough, so ")
    assert got[4][0] != "Face Swap" and got[4][1].startswith("asked for Face Swap")
    assert got[5][1] == "" and got[5][0] in jukebox.LOOKS


def test_a_request_with_no_show_on_starts_one_and_only_one(tmp_path, box):
    """As "open photo box" does. Two phones asking at once start one show; a show already on
    (Windows' own included) is left alone."""
    class Proc:
        pid = 222

        def poll(self):
            return None
    started = []
    now = tmp_path / "now_showing.json"
    shows = listen.Shows(["256bit7.exe", "/s"], now, popen=lambda cmd, **k: started.append(cmd) or Proc(),
                         kill=lambda pid: None, alive=lambda pid: pid == 111)
    app = listen.app_handler(box, "pc-key", shows)
    key = {n: box.join(box.new_code()["code"], n)[0] for n in ("Evie", "Max")}
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key["Evie"]}, {"look": "Dog"})
    assert code == 200 and got["started"] is True
    assert started[0][:4] == ["256bit7.exe", "/s", "--voice", "--until"]
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key["Max"]}, {"look": "Dog"})
    assert got["started"] is False and len(started) == 1, "one show"
    shows.proc = None
    now.write_text(json.dumps({"pid": 111, "what": "Home", "photo": None}))  # Windows' own show
    _, got = app("POST", "/app/ask", {"X-256bit7-Phone": key["Evie"]}, {"look": "Moustache"})
    assert got["started"] is False and len(started) == 1


# ---- Pick On (Ben, 29 Nov 2026): a kid picks a person, and the show runs their photos alone

def test_the_app_lists_who_it_can_pick_on_and_asks_for_one(box):
    app = listen.app_handler(box, "pc-key", people=lambda: ["Evie", "Max"])
    key, pid = box.join(box.new_code()["code"], "Tori")
    code, got = app("GET", "/app/state", {"X-256bit7-Phone": key}, {})
    assert code == 200 and got["state"]["people"] == ["Evie", "Max"]
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key}, {"person": "evie"})
    assert code == 200 and got["state"]["now"]["person"] == "Evie" and got["state"]["now"]["look"] is None
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key}, {"person": "Julie"})
    assert code == 400 and "on their own" in got["error"], "not enough photos of Julie alone"
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key}, {"look": "Dog"})
    assert code == 200 and got["state"]["queue"][0]["look"] == "Dog" and got["state"]["queue"][0]["person"] is None
    assert jukebox.current(box.path, box.tick.t)["person"] == "Evie"


def test_with_the_index_unreadable_the_looks_still_work(box):
    def broken():
        raise OSError("refreshing")
    app = listen.app_handler(box, "pc-key", people=broken)
    key, _ = box.join(box.new_code()["code"], "Tori")
    code, got = app("POST", "/app/ask", {"X-256bit7-Phone": key}, {"look": "Dog"})
    assert code == 200 and got["state"]["people"] == []


def test_while_someone_is_picked_on_the_show_runs_their_photos_alone_each_with_a_look(tmp_path):
    import show
    from fakes import FakeAmazon, node
    from photos import Library
    nodes = [node(1, people=["Evie"]), node(2, people=["Evie"]), node(3, people=["Evie", "Max"]),
             node(4, people=["Evie"], unnamed=("cl_x",)), node(5), node(6, people=["Max"])]
    lib = Library(tmp_path / "db", tmp_path / "photos", now=lambda: datetime(2026, 11, 29, 10, 0))
    am = FakeAmazon(nodes)
    lib.refresh(am)
    feeder = show.Feeder(lib, lambda: am)
    asked = {"person": "Evie"}
    feeder.look_now = lambda: asked
    items = [feeder.one() for _ in range(8)]
    assert {i["id"] for i in items} == {"node0001", "node0002"}, "Evie alone: not with Max, not with a stranger"
    assert all(i["silly"] is True and "look" not in i for i in items), "silly.js gives each a different look"
    asked = None
    items = [feeder.one() for _ in range(12)]
    assert not any("silly" in i or "asked" in i for i in items) and "node0005" in {i["id"] for i in items}
    assert show.stamp({"id": "x", "faces": True, "people": ["Max"]}, None, "Evie") == {"id": "x", "faces": True, "people": ["Max"], "plan_silly": False}, \
        "a photo picked ahead without Evie in shows as it is"
    lib.close()
