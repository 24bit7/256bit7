r"""The settings window: ui\settings.html made live.

Windows calls a screensaver with /c to configure it; this is that window. The
page shows the handful of settings and the state of the library, and calls back
into ConfigApi for everything else: save, Refresh Now, Sign In and Sign Out,
Preview (the show in its own process) and Close. The sign-in window opens as a
second window in the same loop, so the two share the browser profile under
cache\webview; Sign Out clears that profile's cookies and removes the jar.
"""
import json
import subprocess
import threading
from datetime import datetime
from pathlib import Path

import rules as rules_mod
import session as session_mod
import settings as settings_mod
import signin
import phones
import voice
from photos import MEGABYTE, Library, Rule
from show import rule_from

import paths

PAGE = paths.UI / "settings.html"


def signed_in(jar_path):
    try:
        return signin.is_signed_in(json.loads(Path(jar_path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def when(then, now=None):
    """'today at 18:00', 'yesterday at 09:12', 'on 20 November', 'on 3 March 2025', or 'never'."""
    if then is None:
        return "never"
    now = now or datetime.now()
    days = (now.date() - then.date()).days
    if days == 0:
        return f"today at {then:%H:%M}"
    if days == 1:
        return f"yesterday at {then:%H:%M}"
    if then.year == now.year:
        return f"on {then.day} {then:%B}"
    return f"on {then.day} {then:%B %Y}"


def status(lib, jar_path, cache_dir, now=None, settings=None, session_path=None):
    """What the Photos box shows, and the Birthdays and Rules cards' counts and Today line,
    for the profile the page is showing (`current`), or the everyday one. Signed in means Amazon
    still takes the sign-in, not just that the cookies are on disk (Ben, 9 Dec 2026): out_since is
    when Amazon signed 256bit7 out and the quiet sign-in couldn't get back in (session.py)."""
    photos = lib.count()
    settings = settings_mod.flat(settings or settings_mod.clean({}), (settings or {}).get("current"))
    show_rule = rule_from(settings)
    show_count = lib.count(show_rule)
    show_name = settings_mod.SHOW_NAMES.get(settings.get("show"), "Everything")
    birthdays, rule_defs = settings_mod.plan_pieces(settings)
    now = now or datetime.now()
    today = now.date()
    plan = rules_mod.plan_for(now, birthdays, rule_defs, show_rule)
    plan_count = lib.count(plan.matcher) if plan else 0
    out = session_mod.out_since(session_path, jar_path) if session_path else None
    return {
        "today": rules_mod.today_line(today, plan, plan_count, show_name, show_count),
        "names": [[n, c] for n, c in lib.people()],
        "rule_counts": [lib.count(rules_mod.Matcher(show_rule, rule=r)) for r in rule_defs],
        "tag_names": [n for n, c in lib.tags()],
        "signed_in": signed_in(jar_path) and out is None,
        "out_since": when(datetime.fromtimestamp(out), now) if out else None,
        "cached": sum(1 for _ in Path(cache_dir).glob("*.jpg")) if Path(cache_dir).is_dir() else 0,
        "photos": photos,
        "people": len(lib.people()),
        "with_faces": lib.with_faces(),
        "skipped": lib.skipped(),
        "with_scenery": lib.count(Rule(faces=True, scenery=True)),
        "owners": [{"id": o, "count": n, "me": o == lib.me()} for o, n in lib.owners()],
        "tags": len(lib.tags()),
        "refreshed": when(lib.refreshed(), now),
        "cache_mb": round(lib.cache_bytes() / 1_000_000),
        "cap_mb": round(lib.cap_bytes / MEGABYTE),
    }


def sign_out(jar_path, ua_path):
    for p in (jar_path, ua_path):
        try:
            Path(p).unlink()
        except OSError:
            pass


class ConfigApi:
    """What the settings page can call."""

    def __init__(self, paths, log=None):
        # paths: settings, db, photos, env, jar, ua, profile, signin_log, show_command (see paths.config_paths).
        # Underscored: pywebview walks public attributes of a js_api object as nested APIs.
        self._p = paths
        self._log = log or (lambda msg: None)
        self._window = None
        self._signin_window = None

    def _lib(self):
        return Library(self._p["db"], self._p["photos"])

    def load(self):
        lib = self._lib()
        try:
            if lib.me() is None and lib.count() and signed_in(self._p["jar"]):
                try:  # one quick question to Amazon, so the Source rows can say which account is you
                    from amazon import Amazon
                    with Amazon.from_files(self._p["env"], self._p["jar"], ua_path=self._p["ua"]) as am:
                        lib.learn_me(am)
                except Exception as e:
                    self._log(f"learn_me: {e}")
            return {"settings": settings_mod.load(self._p["settings"]),
                    "status": status(lib, self._p["jar"], self._p["photos"], session_path=self._p.get("session"), settings=settings_mod.load(self._p["settings"])),
                    "voice": self._voice(), "asked": self._asked()}
        finally:
            lib.close()

    def _voice(self):
        try:
            return voice.status(self._p)
        except Exception as e:
            self._log(f"voice status: {type(e).__name__}: {e}")
            return None

    def _asked(self):
        """What Alexa was asked for, for the line above Today, or None."""
        import asked
        data = asked.current(self._p.get("asked") or paths.ASKED)
        return dict(data, until_text=asked.until_text(data["until"])) if data else None

    def end_asked(self):
        """End Now: back to the everyday show."""
        import asked
        asked.clear(self._p.get("asked") or paths.ASKED)
        return True

    def voice(self, on):
        """OK with Listen for Alexa changed: start with Windows or not, and the listener now."""
        voice.apply(bool(on), self._p)
        return self._voice()

    def voice_key(self):
        """The key, for the card's Show and Copy; made the first time, as the listener would."""
        import listen
        return listen.ensure_key(self._p["voice_key"])

    def copy(self, text):
        return voice.copy(text)

    # ---- Phones (the kids' jukebox, 28 Nov 2026): through the listener, at once, not on OK

    def phones(self):
        return phones.card(self._p)

    def add_phone(self, admin=False):
        return phones.new_code(self._p, admin)

    def phone_on(self, phone, on):
        return phones.turn(self._p, phone, on)

    def remove_phone(self, phone):
        return phones.remove(self._p, phone)

    def save(self, values):
        settings_mod.save(values, self._p["settings"])
        return True

    def find_town(self, text):
        """The Town box, looked up when it changes: {place, line, units} or {place: None, error}."""
        import weather
        try:
            place = weather.find_place(text)
        except Exception as e:
            self._log(f"find_town: {type(e).__name__}: {e}")
            return {"place": None, "error": "Couldn't reach Open-Meteo. Check the internet and try again."}
        if not place:
            return {"place": None, "error": "Not found. Try the nearest big town."}
        return {"place": place, "line": weather.place_line(place), "units": weather.units_for(place["country_code"])}

    def text_size(self, size):
        """Ctrl and the wheel: kept at once, so it holds even if the window is cancelled."""
        s = settings_mod.load(self._p["settings"])
        s["text_size"] = size
        settings_mod.save(s, self._p["settings"])
        return settings_mod.load(self._p["settings"])["text_size"]

    def today(self, values):
        """The Today line for settings not yet saved, as the page edits them."""
        lib = self._lib()
        try:
            return status(lib, self._p["jar"], self._p["photos"], session_path=self._p.get("session"), settings={**settings_mod.clean(values), "current": values.get("current")})
        finally:
            lib.close()

    def refresh(self):
        """Refresh Now, on a thread; progress goes to the page as it happens."""
        def work():
            lib = self._lib()
            try:
                from amazon import Amazon
                with Amazon.from_files(self._p["env"], self._p["jar"], ua_path=self._p["ua"]) as am:
                    def progress(done, total):
                        self._js(f"progress('{done} of {total} photos')")

                    def labels(field, label, i, of):
                        self._js(f"progress('tags and people: {i} of {of}')")
                    seen, new, gone = lib.refresh(am, progress=progress, label_progress=labels)
                self._js(f"refreshed({json.dumps(status(lib, self._p['jar'], self._p['photos'], session_path=self._p.get('session'), settings=settings_mod.load(self._p['settings'])))}, "
                         f"'{new} new, {gone} gone.')")
            except Exception as e:
                self._log(f"refresh failed: {e}")
                self._js(f"refreshed(null, {json.dumps(str(e))})")
            finally:
                lib.close()
        threading.Thread(target=work, daemon=True).start()
        return True

    def sign_in(self):
        def done(saved):
            self._signin_window = None
            self._js(f"signedIn({json.dumps(saved)})")
        self._signin_window = signin.open_window(self._p["jar"], self._p["ua"], log_path=self._p["signin_log"], on_done=done)
        return True

    def sign_out(self):
        sign_out(self._p["jar"], self._p["ua"])
        try:
            self._window.clear_cookies()
        except Exception as e:
            self._log(f"clear_cookies: {e}")
        return True

    def preview(self, profile=None):
        """The show in its own process, as the profile on screen."""
        subprocess.Popen(self._p["show_command"] + ([profile] if profile else []))
        return True

    def close(self):
        if self._window:
            self._window.destroy()
        return True

    def _js(self, code):
        if self._window:
            try:
                self._window.evaluate_js(code)
            except Exception as e:
                self._log(f"evaluate_js: {e}")


WIDTH, HEIGHT = 600, 640
MARGIN = 100  # room for the taskbar and a bit of desktop above and below


def screen_height():
    """The main screen's height in logical pixels, or None when Windows won't say."""
    try:
        import ctypes
        return int(ctypes.windll.user32.GetSystemMetrics(1)) or None
    except (AttributeError, OSError, ValueError):
        return None


def window_size(screen=None):
    """600 by 640, or shorter on a small screen; the page scrolls when it's taller than the window."""
    height = HEIGHT
    if screen:
        height = max(400, min(HEIGHT, screen - MARGIN))
    return WIDTH, height


def run(paths, log=None):
    import webview

    api = ConfigApi(paths, log)
    Path(paths["profile"]).mkdir(parents=True, exist_ok=True)
    Path(paths["settings"]).parent.mkdir(parents=True, exist_ok=True)
    width, height = window_size(screen_height())
    window = webview.create_window("256bit7 Settings", PAGE.resolve().as_uri(), js_api=api,
                                   width=width, height=height, resizable=False, background_color="#1b1d22")
    api._window = window
    webview.start(private_mode=False, storage_path=str(paths["profile"]))
