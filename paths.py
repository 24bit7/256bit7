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


def documents():
    """The Documents folder, wherever Windows has it."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
    except (ImportError, OSError):
        return Path.home() / "Documents"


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
TO_REMOVE = documents() / "Photos to Remove.csv"  # what Delete marked in the show, for Ben to work through (removals.py)
SHOW_LOG = CACHE / "show.log"
SIGNIN_LOG = CACHE / "signin.log"
NOW_SHOWING = CACHE / "now_showing.json"  # the show that's on and its photo, for the listener
LISTEN_LOG = CACHE / "listen.log"
VOICE_KEY = CACHE / "voice_key.txt"
VOICE_LAST = CACHE / "voice_last.json"  # the last thing Alexa asked, for the Voice card
LISTEN_PID = CACHE / "listen.pid"  # the listener that's running, so the Voice card can stop it
ASKED = CACHE / "asked.json"  # what Alexa was asked for, for a while (asked.py)
JUKEBOX = CACHE / "jukebox.json"  # the kids' phones, their queue and rests (jukebox.py); the listener writes it
PC_KEY = CACHE / "pc_key.txt"  # Settings' key for the listener's /pc calls (adding and removing phones)
WEATHER = CACHE / "weather.json"  # the forecast the show last fetched (weather.py)
NEWS = CACHE / "news.json"  # the headlines the show last fetched (news.py)
SESSION = CACHE / "session.json"  # when Amazon signed 256bit7 out, and the quiet sign-in's last try (session.py)
FACES = CACHE / "faces"  # Pick On's faces for the app's cards (faces.py); the show writes, the listener reads


def show_command():
    """How to start the show in its own process (the settings window's Preview)."""
    if FROZEN:
        return [sys.executable, "/s"]
    return [sys.executable, str(APP / "cli.py"), "show"]


def renew_command():
    """The quiet sign-in (session.py) in its own process: 256bit7.exe /renew, or cli.py renew."""
    if FROZEN:
        return [str(Path(sys.executable).with_name("256bit7.exe")), "/renew"]
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return [str(quiet if quiet.exists() else sys.executable), str(APP / "cli.py"), "renew"]


def listen_command():
    """How to start the listener: 256bit7.exe /listen beside the .scr, never the .scr itself, since
    Windows runs anything ending .scr as the screensaver whatever comes after it."""
    if FROZEN:
        return [str(Path(sys.executable).with_name("256bit7.exe")), "/listen"]
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return [str(quiet if quiet.exists() else sys.executable), str(APP / "cli.py"), "listen"]


def config_paths():
    return {"settings": SETTINGS, "db": DB, "photos": PHOTOS, "env": ENV, "jar": JAR, "ua": UA,
            "profile": PROFILE, "signin_log": SIGNIN_LOG, "show_command": show_command(),
            "voice_key": VOICE_KEY, "voice_last": VOICE_LAST, "listen_pid": LISTEN_PID,
            "listen_command": listen_command(), "asked": ASKED, "pc_key": PC_KEY, "session": SESSION}
