r"""Where things live.

Beside the program, as 24bit7 does it: the settings, the index, the cookies and
the cache sit in the folder the scripts run from, or the folder 256bit7.scr sits
in. Only a .scr in a folder it can't write to (System32, say) keeps them under
%LOCALAPPDATA%\256bit7 instead. The pages come from beside the code, or out of
the bundle when packaged.

Not AppData by default, for a reason found the hard way on 26 Nov 2026: the
Claude desktop app is a packaged (MSIX) app, and every process started from a
session in it, Python included, sees a private copy of AppData. Data kept there
while developing from Claude is neither what Windows sees nor what the .scr
sees, and a tidy-up of the private copy deleted a sign-in and an index.
"""
import os
import sys
import uuid
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
APP = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))  # the code and the bundled ui\
HOME = Path(sys.executable).parent if FROZEN else Path(__file__).parent


def writable(folder):
    try:
        probe = Path(folder) / f".write-test-{uuid.uuid4().hex}"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def data_folder(home=HOME):
    if writable(home):
        return Path(home)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "256bit7"


DATA = data_folder()
UI = APP / "ui"
CACHE = DATA / "cache"
ENV = DATA / ".env"
SETTINGS = DATA / "settings.json"
JAR = CACHE / "cookies.json"
UA = CACHE / "user_agent.txt"
PROFILE = CACHE / "webview"
DB = CACHE / "256bit7.db"
PHOTOS = CACHE / "photos"
SHOW_LOG = CACHE / "show.log"
SIGNIN_LOG = CACHE / "signin.log"


def show_command():
    """How to start the show in its own process (the settings window's Preview)."""
    if FROZEN:
        return [sys.executable, "/s"]
    return [sys.executable, str(APP / "cli.py"), "show"]


def config_paths():
    return {"settings": SETTINGS, "db": DB, "photos": PHOTOS, "env": ENV, "jar": JAR, "ua": UA,
            "profile": PROFILE, "signin_log": SIGNIN_LOG, "show_command": show_command()}
