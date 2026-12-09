"""Keeping 256bit7 signed in to Amazon (Ben, 9 Dec 2026; session.py). The show's copy of the sign-in
went dead on 29 Nov while the sign-in window's browser was still signed in, and nobody knew for ten
days. Now a dead copy is never saved over a good one, Amazon turning the show away starts a quiet
sign-in, and Settings says honestly when Amazon signed 256bit7 out."""
import json
import os
import time

import pytest

import config
import main
import photos
import session
from amazon import Amazon, AuthError
from fakes import FakeAmazon, fake_transport, node
from photos import Library

COOKIES = {"session-id": "111-1", "ubid-acbuk": "222-2", "at-acbuk": "Atza|333", "session-token": "tok1"}


def test_a_jar_amazon_has_dropped_a_sign_in_cookie_from_is_not_saved_over_the_good_one(tmp_path):
    jar = tmp_path / "cookies.json"
    jar.write_text(json.dumps(COOKIES))
    said = []
    am = Amazon(COOKIES, jar_path=jar, transport=fake_transport([node(1)]))
    am.log = said.append
    am.search()
    am.client.cookies.delete("at-acbuk")  # as the jar was found on 29 Nov: Amazon's session gone from it
    am.close()
    assert json.loads(jar.read_text())["at-acbuk"] == "Atza|333", "the good sign-in is kept"
    assert said == ["Amazon dropped at-acbuk, so the saved sign-in is kept as it was"]


def opener_for(tmp_path, opens, clock):
    jar, state, started, said = tmp_path / "cookies.json", tmp_path / "session.json", [], []
    return session.opener(opens, lambda: started.append(1) or True, state, jar, log=said.append, clock=clock), jar, state, started, said


def test_amazon_turning_the_show_away_starts_one_quiet_sign_in_and_notes_when(tmp_path):
    t = [1_796_000_000.0]

    def no_cookies():
        raise AuthError("Not signed in: missing at-acbuk")
    open_, jar, state, started, said = opener_for(tmp_path, no_cookies, lambda: t[0])
    jar.write_text(json.dumps({"session-id": "1"}))
    with pytest.raises(AuthError):
        open_()
    assert started == [1] and said[0].startswith("Amazon turned 256bit7 away")
    assert session.out_since(state, jar) == t[0]
    t[0] += 300
    with pytest.raises(AuthError):
        open_()
    assert started == [1], "not again within six hours, while Amazon wants a person"
    assert session.out_since(state, jar) == t[0] - 300, "since the first time"
    t[0] += session.RENEW_EVERY
    with pytest.raises(AuthError):
        open_()
    assert started == [1, 1], "six hours on, another go"


def test_a_new_jar_clears_the_sign_out(tmp_path):
    def no_cookies():
        raise AuthError("Not signed in")
    open_, jar, state, started, said = opener_for(tmp_path, no_cookies, time.time)
    jar.write_text("{}")
    os.utime(jar, (time.time() - 60, time.time() - 60))
    with pytest.raises(AuthError):
        open_()
    assert session.out_since(state, jar)
    jar.write_text(json.dumps(COOKIES))  # the quiet sign-in, or Sign In and Refresh, saved a new one
    assert session.out_since(state, jar) is None


def test_a_401_marks_the_jar_dead_so_the_next_show_signs_in_again_without_asking_amazon(tmp_path):
    jar, state = tmp_path / "cookies.json", tmp_path / "session.json"
    jar.write_text(json.dumps(COOKIES))
    os.utime(jar, (time.time() - 60, time.time() - 60))
    opened, started = [], []

    def opens():
        am = Amazon(COOKIES, jar_path=jar, transport=fake_transport([], status=401))
        opened.append(am)
        return am
    open_ = session.opener(opens, lambda: started.append(1) or True, state, jar, clock=time.time)
    am = open_()
    with pytest.raises(AuthError):
        am.search()
    assert session.is_rejected(state, jar)
    with pytest.raises(AuthError):
        open_()
    assert len(opened) == 1 and started == [1], "known dead: straight to the quiet sign-in"


def test_the_quiet_sign_in_is_its_own_switch_and_never_waits():
    assert main.mode(["256bit7.exe", "/renew"]) == "renew"
    ran = []
    assert session.renew(["256bit7.exe", "/renew"], popen=ran.append) is True
    assert ran == [["256bit7.exe", "/renew"]]

    def fails(cmd):
        raise OSError("gone")
    assert session.renew(["x"], popen=fails) is False


def test_settings_says_when_amazon_signed_256bit7_out_and_how_many_photos_the_show_has(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1), node(2)]))
    jar, state = tmp_path / "cookies.json", tmp_path / "session.json"
    jar.write_text(json.dumps(COOKIES))
    cache = tmp_path / "photos"
    cache.mkdir(exist_ok=True)
    for i in range(3):
        (cache / f"p{i}.jpg").write_bytes(b"x")
    now = lib.refreshed()
    st = config.status(lib, jar, cache, now=now, session_path=state)
    assert st["signed_in"] is True and st["out_since"] is None and st["cached"] == 3
    session.signed_out(state, jar, now.timestamp() - 3600)
    st = config.status(lib, jar, cache, now=now, session_path=state)
    lib.close()
    assert st["signed_in"] is False, "the cookies are on disk, but Amazon has turned them away"
    assert st["out_since"].startswith("today at") or st["out_since"].startswith("yesterday at")


def test_one_button_signs_in_and_refreshes_and_the_cache_holds_a_gigabyte():
    html = config.PAGE.read_text(encoding="utf-8")
    assert "Sign In and Refresh" in html and "Refresh Now" not in html
    assert "Amazon signed 256bit7 out ${st.out_since}." in html
    assert photos.CAP == 1_000_000_000
