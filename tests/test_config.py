"""config.py without a window: the status line, signed-in check, sign out, the page's hooks."""
import json
from datetime import datetime

import config
from config import sign_out, signed_in, status, when
from fakes import FakeAmazon, node
from photos import Library


def test_when_reads_like_a_person_wrote_it():
    now = datetime(2026, 11, 26, 19, 0)
    assert when(None, now) == "never"
    assert when(datetime(2026, 11, 26, 18, 0), now) == "today at 18:00"
    assert when(datetime(2026, 11, 25, 9, 12), now) == "yesterday at 09:12"
    assert when(datetime(2026, 11, 20, 9, 12), now) == "on 20 November"
    assert when(datetime(2025, 3, 3, 9, 12), now) == "on 3 March 2025"


def test_signed_in_needs_a_jar_with_the_three_cookies(tmp_path):
    jar = tmp_path / "cookies.json"
    assert not signed_in(jar)
    jar.write_text(json.dumps({"session-id": "1"}))
    assert not signed_in(jar)
    jar.write_text(json.dumps({"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3"}))
    assert signed_in(jar)


def test_status_counts_the_library(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, people=["Evie"], tags=["plant"]), node(2, tags=["plant", "food"])]))
    st = status(lib, tmp_path / "none.json", tmp_path / "photos", now=lib.refreshed())
    lib.close()
    assert st["photos"] == 2 and st["people"] == 1 and st["tags"] == 2 and st["with_faces"] == 1
    assert st["with_scenery"] == 2  # plant is scenery, so the food photo with a plant in it counts
    assert st["refreshed"].startswith("today at")
    assert st["signed_in"] is False and st["cache_mb"] == 0 and st["cap_mb"] == 100
    assert st["owners"] == [{"id": "AOWNER1", "count": 2, "me": True}]


def test_sign_out_removes_the_jar_and_user_agent(tmp_path):
    jar, ua = tmp_path / "cookies.json", tmp_path / "ua.txt"
    jar.write_text("{}"); ua.write_text("x")
    sign_out(jar, ua)
    assert not jar.exists() and not ua.exists()
    sign_out(jar, ua)  # a second time is fine


def test_the_settings_page_has_its_hooks():
    html = config.PAGE.read_text(encoding="utf-8")
    for needle in ("data-switch=\"source\"", "function fillSources", "data-switch=\"on_this_day\"", "otdEvery", "otdLinger", "pywebviewready", "pywebview.api.load", "pywebview.api.save", "pywebview.api.refresh",
                   "pywebview.api.sign_in", "pywebview.api.sign_out", "pywebview.api.preview", "pywebview.api.close",
                   "function progress", "function refreshed", "function signedIn"):
        assert needle in html, needle
