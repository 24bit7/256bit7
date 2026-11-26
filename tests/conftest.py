import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import pytest


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch):
    """The refresh paces its group searches; the tests need not wait."""
    import photos
    monkeypatch.setattr(photos, "LABEL_PAUSE", 0)
