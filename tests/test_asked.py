"""What Alexa was asked for, for a while (asked.py), and the shows that follow it (main.with_asked)."""
from datetime import datetime

import pytest

import asked
import main
import paths
from listen import Pick


@pytest.mark.parametrize("heard, name, seconds", [
    ("Evie for a day", "Evie", 86400),
    ("Evie for an hour", "Evie", 3600),
    ("Evie and Bear for two days please", "Evie and Bear", 2 * 86400),
    ("Nana Special for 3 hours", "Nana Special", 3 * 3600),
    ("Evie for half an hour", "Evie", 1800),
    ("Evie for an hour and a half", "Evie", 5400),
    ("Evie for a couple of hours", "Evie", 7200),
    ("Evie for forty five minutes", "Evie", 2700),
    ("Evie for the day", "Evie", 86400),
    ("Evie", "Evie", None),
    ("Pick on Julie", "Pick on Julie", None),
    ("Evie for ages", "Evie for ages", None),  # not a length: left on the name, so the listener says it can't find it
])
def test_how_long_is_said_on_the_end(heard, name, seconds):
    assert asked.parse_length(heard) == (name, seconds)


def at(*a):
    return datetime(*a).timestamp()


def test_three_hours_unless_said_on_the_next_five_minutes():
    assert asked.until_for(None, at(2026, 11, 27, 23, 41)) == at(2026, 11, 28, 2, 45)
    assert asked.until_for(3600, at(2026, 11, 27, 14, 0)) == at(2026, 11, 27, 15, 0)


def test_until_reads_as_alexa_says_it_and_as_the_page_shows_it():
    now = at(2026, 11, 27, 23, 45)  # a Friday
    assert asked.until_text(at(2026, 11, 28, 2, 45), now, spoken=True) == "until a quarter to three"
    assert asked.until_text(at(2026, 11, 28, 2, 45), now) == "until 02:45"
    assert asked.until_text(at(2026, 11, 28, 23, 45), now, spoken=True, seconds=86400) == "until this time tomorrow"
    assert asked.until_text(at(2026, 11, 29, 23, 45), now, spoken=True) == "until Sunday at a quarter to midnight"
    assert asked.until_text(at(2026, 11, 29, 23, 45), now) == "until Sunday at 23:45"
    noon = at(2026, 11, 27, 10, 0)
    assert asked.until_text(at(2026, 11, 28, 9, 30), noon) == "until 09:30 tomorrow"
    assert asked.until_text(at(2026, 11, 27, 13, 0), noon, spoken=True) == "until one o'clock"
    assert asked.until_text(at(2026, 11, 27, 12, 0), noon, spoken=True) == "until midday"
    assert asked.until_text(at(2026, 11, 27, 13, 20), noon, spoken=True) == "until 1:20"


def test_a_show_that_names_nothing_follows_what_was_asked_for_until_it_is_up(tmp_path):
    now = at(2026, 11, 27, 23, 45)
    asked.save(paths.ASKED, Pick("who", who=["Evie"]), at(2026, 11, 28, 2, 45))
    windows = main.show_args([])
    assert main.with_asked(windows, now) == {**windows, "who": ["Evie"], "until": at(2026, 11, 28, 2, 45)}
    opened = main.show_args(["--voice", "--until", str(int(at(2026, 11, 28, 1, 0)))])
    assert main.with_asked(opened, now)["until"] == at(2026, 11, 28, 1, 0), "open photo box keeps its own three hours"
    preview = main.show_args(["Home"])
    assert main.with_asked(preview, now) == preview, "Preview and named shows are what they say"
    assert main.with_asked(windows, at(2026, 11, 28, 3, 0)) == windows, "and after it's up, the everyday show"


def test_end_now_and_stop_clear_it(tmp_path):
    asked.save(paths.ASKED, Pick("profile", profile="Nana Special"), 4102444800)
    import config
    api = config.ConfigApi({"asked": paths.ASKED})
    assert api._asked()["label"] == "Nana Special" and api._asked()["until_text"].startswith("until ")
    api.end_asked()
    assert api._asked() is None and asked.clear(paths.ASKED) is False
