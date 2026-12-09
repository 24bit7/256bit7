"""config.py without a window: the status line, signed-in check, sign out, the page's hooks."""
import json
from pathlib import Path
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
    assert st["signed_in"] is False and st["cache_mb"] == 0 and st["cap_mb"] == 1000
    assert st["owners"] == [{"id": "AOWNER1", "count": 2, "me": True}]
    assert st["names"] == [["Evie", 1]] and len(st["rule_counts"]) == 6 and st["today"].startswith("Today, ")
    assert "plant" in st["tag_names"]


def test_sign_out_removes_the_jar_and_user_agent(tmp_path):
    jar, ua = tmp_path / "cookies.json", tmp_path / "ua.txt"
    jar.write_text("{}"); ua.write_text("x")
    sign_out(jar, ua)
    assert not jar.exists() and not ua.exists()
    sign_out(jar, ua)  # a second time is fine


def test_the_settings_page_has_its_hooks():
    html = config.PAGE.read_text(encoding="utf-8")
    for needle in ("data-switch=\"source\"", "function fillSources", "data-switch=\"on_this_day\"", "otdEvery", "otdLinger",
                   "function fillBirthdays", "function fillRules", "pywebview.api.today", "id=\"addRule\"", "pywebviewready", "pywebview.api.load", "pywebview.api.save", "pywebview.api.refresh",
                   "pywebview.api.sign_in", "pywebview.api.sign_out", "pywebview.api.preview", "pywebview.api.close",
                   "function progress", "function refreshed", "function signedIn"):
        assert needle in html, needle


def test_status_today_line_follows_the_settings(tmp_path):
    from datetime import datetime
    lib = Library(tmp_path / "db", tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, people=["Evie"]), node(2)]))
    s = {"show": "everything", "birthdays": {"Evie": {"month": 3, "day": 14}}, "rules": []}
    st = status(lib, tmp_path / "none.json", tmp_path / "photos", now=datetime(2026, 3, 14, 12), settings=s)
    assert st["today"] == "Today, 14 March: Evie's birthday, 1 photos, only."
    st = status(lib, tmp_path / "none.json", tmp_path / "photos", now=datetime(2026, 3, 15, 12), settings=s)
    assert st["today"] == "Today, 15 March: nothing special, so it's Everything, 2 photos."
    lib.close()


def test_window_fits_a_small_screen():
    """The settings window was 760 tall and ran off a 720-pixel screen; now it's 640 at most and shrinks to fit, and the page scrolls."""
    import config
    assert config.window_size(1080) == (600, 640)
    assert config.window_size(720) == (600, 620)
    assert config.window_size(None) == (600, 640)
    assert config.window_size(300) == (600, 400)
    page = (Path(__file__).resolve().parent.parent / "ui" / "settings.html").read_text(encoding="utf-8")
    assert ".live .body { flex: 1; overflow-y: auto;" in page
    assert "</div>\n  <div class=\"btns\">" in page  # the buttons sit outside the scrolling body


def test_rules_fold_to_one_line():
    """Four open rules filled the window; a rule is one line (name, summary, count) until clicked, and a new one opens."""
    page = (Path(__file__).resolve().parent.parent / "ui" / "settings.html").read_text(encoding="utf-8")
    assert ".rule .fold { display: none; }" in page and ".rule.open .fold { display: block; }" in page
    assert "function ruleSummary(d)" in page and "openRules.add(rulesData.length)" in page
    assert "if (e.target.closest('input, .x')) return; d.classList.toggle('open')" in page
