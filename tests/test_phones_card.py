"""Settings' Phones card (phones.py and ui\\settings.html, 28 Nov 2026): the kids' jukebox phones
as Settings sees them, through the listener's /pc calls, and the join code as a QR picture."""
import json
import threading
from datetime import datetime
from pathlib import Path

import pytest

import listen
import phones
from jukebox import Jukebox, Refused

T0 = datetime(2026, 11, 28, 19, 0).timestamp()
ADDRESS = "https://mediaserver.tail1234.ts.net/256bit7"


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def box(tmp_path):
    return Jukebox(tmp_path / "cache" / "jukebox.json", Clock())


@pytest.fixture
def card_paths(tmp_path):
    key = tmp_path / "cache" / "pc_key.txt"
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text("pc-key", encoding="utf-8")
    return {"pc_key": key}


@pytest.fixture
def via_listener(box, card_paths):
    """phones.call against a real listener on a free port, with Settings' key."""
    srv = listen.make_server("sesame", lambda body: ("said", "Hello."), port=0,
                             app=listen.app_handler(box, "pc-key"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    yield lambda p, method, path, body=None: phones.call(p, method, path, body, port=port)
    srv.shutdown()
    srv.server_close()


def join(box, name, admin=False):
    return box.join(box.new_code(admin)["code"], name)


def test_the_card_lists_phones_with_when_each_last_asked_in_words(box, card_paths, via_listener):
    key, evie = join(box, "Evie")
    _, ben = join(box, "Ben", admin=True)
    join(box, "max")
    box.clock.t = T0 + 30
    box.ask(evie, "Dog")
    got = phones.card(card_paths, now=T0 + 30 + 4 * 60 + 10, call=via_listener)
    assert got["listening"] is True and got["problem"] is None
    assert [ph["name"] for ph in got["phones"]] == ["Evie", "max", "Ben"], "kids by name, grown-ups after"
    when = {ph["name"]: ph["when"] for ph in got["phones"]}
    assert when["Evie"] == "asked four minutes ago"
    assert when["max"] == "joined four minutes ago, nothing asked yet"
    assert [ph["admin"] for ph in got["phones"]] == [False, False, True]


def test_ago_has_numbers_in_words():
    now = T0
    assert phones.ago(now - 20, now) == "just now"
    assert phones.ago(now - 60, now) == "a minute ago"
    assert phones.ago(now - 23 * 60, now) == "twenty three minutes ago"
    assert phones.ago(now - 3600, now) == "an hour ago"
    assert phones.ago(now - 5 * 3600, now) == "five hours ago"
    assert phones.ago(now - 86400, now) == "yesterday"
    assert phones.ago(now - 3 * 86400, now) == "three days ago"
    assert phones.ago(now - 30 * 86400, now).startswith("on ")


def test_turn_off_from_settings_drops_its_requests_and_turn_on_lets_it_ask_again(box, card_paths, via_listener):
    _, evie = join(box, "Evie")
    _, max_ = join(box, "Max")
    box.ask(evie, "Dog")
    box.ask(max_, "Zombie")
    box.ask(evie, "Moustache")
    got = phones.turn(card_paths, evie, False, call=via_listener)
    assert "error" not in got
    assert [ph["on"] for ph in got["phones"] if ph["name"] == "Evie"] == [False]
    assert [q["look"] for q in box.state(max_)["queue"]] == [] and box.state(max_)["now"]["look"] == "Zombie", \
        "Evie's requests went, on now and waiting"
    with pytest.raises(Refused):
        box.ask(evie, "Dog")
    phones.turn(card_paths, evie, True, call=via_listener)
    box.ask(evie, "Dog")


def test_an_admin_phone_cannot_be_turned_off_only_removed(box, card_paths, via_listener):
    _, ben = join(box, "Ben", admin=True)
    got = phones.turn(card_paths, ben, False, call=via_listener)
    assert got["error"].startswith("A grown-up's phone can't be turned off")
    assert got["phones"][0]["on"] is True
    got = phones.remove(card_paths, ben, call=via_listener)
    assert got["phones"] == [] and "error" not in got


def test_the_pc_calls_want_settings_key(box, tmp_path, via_listener):
    wrong = tmp_path / "wrong_key.txt"
    wrong.write_text("not-it", encoding="utf-8")
    code, got = via_listener({"pc_key": wrong}, "POST", "/pc/phone", {"id": "x", "on": False})
    assert code == 401


def test_with_the_listener_off_the_card_says_to_turn_it_on(card_paths):
    def down(*a, **k):
        raise ConnectionRefusedError()
    got = phones.card(card_paths, call=down)
    assert got == {"listening": False, "phones": [], "problem": phones.NOT_LISTENING}
    assert phones.new_code(card_paths, call=down, address=lambda: (ADDRESS, None)) == {"error": phones.NOT_LISTENING}


def test_the_qr_holds_the_funnel_address_and_the_code_after_a_hash(box, card_paths, via_listener, monkeypatch):
    """After the #, so a phone camera that opens it as a web page never sends the code anywhere."""
    held = []
    monkeypatch.setattr(phones, "qr_svg", lambda text: held.append(text) or "<svg/>")
    got = phones.new_code(card_paths, admin=True, call=via_listener, address=lambda: (ADDRESS, None))
    assert got == {"svg": "<svg/>", "until": T0 + 600, "admin": True}
    base, _, code = held[0].partition("#join=")
    assert base == ADDRESS and code
    key, pid = box.join(code, "Ben")
    assert box.state(pid)["me"]["admin"] is True, "the code in the picture is the one the listener made"


def test_with_no_funnel_address_no_code_is_made(box, card_paths):
    made = []
    got = phones.new_code(card_paths, call=lambda *a: made.append(a), address=lambda: (None, "no tailscale"))
    assert got == {"error": phones.NO_ADDRESS} and made == []


def test_the_qr_picture_is_an_svg_of_that_text():
    import segno
    text = phones.join_text(ADDRESS, "Xy3_kL9-mN2pQr7s")  # a code is sixteen characters
    svg = phones.qr_svg(text)
    side = segno.make(text, error="m").symbol_size(scale=1, border=2)[0]
    assert svg.startswith("<svg") and f'viewBox="0 0 {side} {side}"' in svg
    assert "width=" not in svg.split(">")[0], "sized by the page"


# ---- the card on the page, in headless Edge with a stand-in for pywebview.api

@pytest.fixture
def settings_page():
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    page = Path(__file__).resolve().parent.parent / "ui" / "settings.html"
    with edge.Page(page.as_uri()) as p:
        p.wait_for("typeof showPhones === 'function'")
        p.eval("""window.calls = []; window.reply = {}; window.pywebview = {api: new Proxy({}, {get: (_, name) =>
                    async (...args) => { calls.push([name, ...args]); return reply[name]; }})}; true""")
        yield p


KIDS = {"listening": True, "problem": None, "phones": [
    {"id": "p1", "name": "Evie", "admin": False, "on": True, "when": "asked four minutes ago"},
    {"id": "p2", "name": "Max", "admin": False, "on": False, "when": "asked yesterday"},
    {"id": "p3", "name": "Ben", "admin": True, "on": True, "when": "asked just now"}]}


def rows(p):
    return p.eval("""[...document.querySelectorAll('#phoneList .phone')].map(r =>
                      [r.querySelector('.who').textContent, [...r.querySelectorAll('button')].map(b => b.textContent)])""")


def test_the_page_lists_phones_with_turn_off_for_kids_and_remove_for_everyone(settings_page):
    p = settings_page
    p.eval(f"showPhones({json.dumps(KIDS)}); true")
    assert rows(p) == [["Evieasked four minutes ago", ["Turn Off", "Remove"]],
                       ["Maxturned off, so it can't ask", ["Turn On", "Remove"]],
                       ["Ben · adminasked just now", ["Remove"]]]
    assert p.eval("document.getElementById('addRow').classList.contains('hide')") is False
    p.eval(f"reply.phone_on = {json.dumps(KIDS)}; document.querySelector('[data-on]').click(); true")
    p.wait_for("calls.length > 0")
    assert p.eval("calls[0]") == ["phone_on", "p1", False]


def test_with_the_listener_off_the_page_hides_the_buttons_and_says_why(settings_page):
    p = settings_page
    p.eval(f"showPhones({json.dumps({'listening': False, 'phones': [], 'problem': phones.NOT_LISTENING})}); true")
    assert rows(p) == []
    assert p.eval("document.getElementById('addRow').classList.contains('hide')") is True
    assert p.eval("document.getElementById('phonesProblem').textContent") == phones.NOT_LISTENING


def test_the_code_shows_until_the_phone_joins_then_goes(settings_page):
    p = settings_page
    p.eval(f"showPhones({json.dumps(KIDS)}); true")
    svg = phones.qr_svg(phones.join_text(ADDRESS, "abc"))
    p.eval(f"reply.add_phone = {json.dumps({'svg': svg, 'until': 9e9, 'admin': False})}; addPhone(false).then(() => window.added = 1); true")
    p.wait_for("window.added === 1")
    assert p.eval("document.getElementById('qrBox').classList.contains('hide')") is False
    assert p.eval("document.querySelector('#qr svg') !== null") is True
    joined = dict(KIDS, phones=KIDS["phones"] + [{"id": "p4", "name": "Ruby", "admin": False, "on": True,
                                                    "when": "joined just now, nothing asked yet"}])
    p.eval(f"reply.phones = {json.dumps(joined)}; phonesTick().then(() => window.ticked = 1); true")
    p.wait_for("window.ticked === 1")
    assert p.eval("document.getElementById('qrBox').classList.contains('hide')") is True
    assert p.eval("document.getElementById('phonesNote').textContent") == "Ruby joined."
    assert p.eval("document.getElementById('qr').innerHTML") == ""


def test_a_code_that_runs_out_goes_too(settings_page):
    p = settings_page
    p.eval(f"showPhones({json.dumps(KIDS)}); true")
    p.eval(f"reply.add_phone = {json.dumps({'svg': '<svg></svg>', 'until': 1, 'admin': True})}; addPhone(true).then(() => window.added = 1); true")
    p.wait_for("window.added === 1")
    assert "grown-up's phone" in p.eval("document.getElementById('qrNote').textContent")
    p.eval(f"reply.phones = {json.dumps(KIDS)}; phonesTick().then(() => window.ticked = 1); true")
    p.wait_for("window.ticked === 1")
    assert p.eval("document.getElementById('qrBox').classList.contains('hide')") is True
    assert p.eval("document.getElementById('phonesNote').textContent") == "That code has run out. Add a Phone makes a new one."
