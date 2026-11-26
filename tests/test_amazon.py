"""amazon.py: cookies, paging, 401 handling, and the jar surviving a session."""
import json
import os
import time

import pytest

import amazon
from amazon import Amazon, AuthError, cookies_from_env, load_cookies, parse_cookie_header
from fakes import fake_transport, node

COOKIES = {"session-id": "111-1", "ubid-acbuk": "222-2", "at-acbuk": "Atza|333", "session-token": "tok1"}


def test_parse_cookie_header_splits_on_semicolons():
    got = parse_cookie_header("a=1; b=2=2; c=3;")
    assert got == {"a": "1", "b": "2=2", "c": "3"}


def test_env_prefers_the_whole_cookie_line(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SESSION_ID=x\nUBID_ACBUK=y\nAT_ACBUK=z\nCOOKIE=session-id=1; ubid-acbuk=2; at-acbuk=3; extra=4\n")
    assert cookies_from_env(env) == {"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3", "extra": "4"}


def test_env_falls_back_to_the_three_named_cookies(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# note\nSESSION_ID='x'\nUBID_ACBUK=\"y\"\nAT_ACBUK=z\nCOOKIE=\n")
    assert cookies_from_env(env) == {"session-id": "x", "ubid-acbuk": "y", "at-acbuk": "z"}


def test_missing_required_cookie_is_an_auth_error():
    with pytest.raises(AuthError):
        Amazon({"session-id": "1"})


def test_walk_pages_through_every_node():
    nodes = [node(i) for i in range(450)]
    am = Amazon(COOKIES, transport=fake_transport(nodes))
    seen = list(am.walk())
    assert [n["id"] for n in seen] == [n["id"] for n in nodes]


def test_walk_reports_progress():
    nodes = [node(i) for i in range(250)]
    am = Amazon(COOKIES, transport=fake_transport(nodes))
    steps = []
    list(am.walk(progress=lambda done, total: steps.append((done, total))))
    assert steps == [(200, 250), (250, 250)]


def test_401_is_an_auth_error_not_a_retry_loop():
    am = Amazon(COOKIES, transport=fake_transport([], status=401))
    t0 = time.time()
    with pytest.raises(AuthError):
        am.search()
    assert time.time() - t0 < 2


def test_thumbnail_asks_for_a_box_and_returns_jpeg_bytes():
    am = Amazon(COOKIES, transport=fake_transport([node(1)]))
    data = am.thumbnail("node0001", "AOWNER1", (1920, 1080))
    assert data[:2] == b"\xff\xd8"


def test_groups_come_from_the_search_aggregations():
    am = Amazon(COOKIES, transport=fake_transport([node(1)]))
    assert am.groups()["people"][0]["match"] == "Evie"


def test_rotated_cookie_is_saved_to_the_jar(tmp_path):
    jar = tmp_path / "cookies.json"
    am = Amazon(COOKIES, jar_path=jar, transport=fake_transport([node(1)], set_cookie="session-token=tok2; Path=/; Domain=.amazon.co.uk"))
    am.search()
    am.close()
    saved = json.loads(jar.read_text())
    assert saved["session-token"] == "tok2"
    assert saved["at-acbuk"] == "Atza|333"


def test_newer_jar_wins_over_env(tmp_path):
    env = tmp_path / ".env"
    jar = tmp_path / "cookies.json"
    env.write_text("COOKIE=session-id=old; ubid-acbuk=o; at-acbuk=o\n")
    jar.write_text(json.dumps({"session-id": "new", "ubid-acbuk": "n", "at-acbuk": "n"}))
    old = time.time() - 100
    os.utime(env, (old, old))
    assert load_cookies(env, jar)["session-id"] == "new"


def test_newer_env_wins_over_jar(tmp_path):
    env = tmp_path / ".env"
    jar = tmp_path / "cookies.json"
    jar.write_text(json.dumps({"session-id": "stale", "ubid-acbuk": "s", "at-acbuk": "s"}))
    old = time.time() - 100
    os.utime(jar, (old, old))
    env.write_text("COOKIE=session-id=pasted; ubid-acbuk=p; at-acbuk=p\n")
    assert load_cookies(env, jar)["session-id"] == "pasted"


def test_uk_address_is_co_uk():
    am = Amazon(COOKIES)
    assert am.drive_url.startswith("https://www.amazon.co.uk/")
    assert am.thumb_url.startswith("https://thumbnails-photos.amazon.co.uk/")


def test_jar_is_not_saved_after_a_sign_in_failure(tmp_path):
    jar = tmp_path / "cookies.json"
    am = Amazon(COOKIES, jar_path=jar, transport=fake_transport([], status=401))
    with pytest.raises(AuthError):
        am.search()
    am.close()
    assert not jar.exists()


def test_429_backs_off_and_then_succeeds():
    am = Amazon(COOKIES, transport=fake_transport([node(1)], throttle=3))
    waits = []
    am.sleep = waits.append
    assert am.search()["count"] == 1
    assert waits == [2.0, 4.0, 8.0]


def test_429_honours_retry_after():
    am = Amazon(COOKIES, transport=fake_transport([node(1)], throttle=1, retry_after=7))
    waits = []
    am.sleep = waits.append
    am.search()
    assert waits == [7.0]


def test_429_gives_up_after_the_retries():
    am = Amazon(COOKIES, transport=fake_transport([node(1)], throttle=99))
    waits = []
    am.sleep = waits.append
    with pytest.raises(amazon.AmazonError):
        am.search()
    assert len(waits) == amazon.RETRIES + 1 and max(waits) <= amazon.MAX_WAIT
