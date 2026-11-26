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
    api.on_quit = lambda: called.append(True)
    api.quit()
    assert called == [True]


def test_refresh_is_due_after_a_day(lib):
    assert refresh_due(lib)  # never refreshed
    lib.refresh(FakeAmazon([node(1)]))
    now = lib.refreshed()
    assert not refresh_due(lib, now + timedelta(hours=23))
    assert refresh_due(lib, now + timedelta(hours=25))


def test_the_page_has_its_live_hooks():
    html = show.PAGE.read_text(encoding="utf-8")
    for needle in ("pywebviewready", "pywebview.api.next", "pywebview.api.settings", "pywebview.api.quit"):
        assert needle in html
    assert "/*PHOTOS*/[]" in html  # the mock-up build still has its hook
