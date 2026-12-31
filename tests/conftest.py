import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import pytest


@pytest.fixture(autouse=True)
def asked_in_tmp(monkeypatch, tmp_path):
    """What Alexa was asked for (asked.py) goes to the test's own folder, never the app's cache."""
    import paths
    monkeypatch.setattr(paths, "ASKED", tmp_path / "asked.json")
    monkeypatch.setattr(paths, "TO_REMOVE", tmp_path / "Photos to Remove.csv")  # never the one in Documents
    monkeypatch.setattr(paths, "FACES", tmp_path / "faces")  # Pick On's faces (faces.py)


@pytest.fixture(autouse=True)
def no_weather_or_news_online(monkeypatch):
    """The weather and the news (kept.py) never reach the internet from a test."""
    import kept

    def offline(url, params=None):
        raise OSError(f"a test tried to fetch {url}")
    monkeypatch.setattr(kept, "http_get", offline)


@pytest.fixture(autouse=True)
def screen_left_alone(monkeypatch):
    """A test that runs main.main for a show never switches this PC's real screen (show.smooth_screen)."""
    import main
    monkeypatch.setattr(main, "own_screen", lambda log: None)


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch):
    """The refresh paces its group searches; the tests need not wait."""
    import photos
    monkeypatch.setattr(photos, "LABEL_PAUSE", 0)
