r"""Run the screensaver: the effects page full screen, fed from the cache.

The page (ui\effects.html) does the drawing. It asks Python for its settings
once and for the next photo each time, through pywebview's js_api, and asks to
quit when the mouse moves or a key goes down. A Feeder thread keeps a photo or
two ready, fetching screen-sized copies from Amazon when they aren't cached yet
and falling back to what is cached when Amazon can't be reached. If the index is
a day old, a second thread refreshes it meanwhile.
"""
import queue
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from amazon import AmazonError
from photos import Library, Rule

import paths

PAGE = paths.UI / "effects.html"
AHEAD = 2
REFRESH_EVERY = timedelta(days=1)
TRIES = 5  # photos to try for one that can be shown
RETRY_ONLINE = 300  # seconds offline before trying Amazon again
SIGN_IN = "Sign in to Amazon Photos in 256bit7 Settings."
FETCHING = "Fetching your photos."
NONE_MATCH = "No photos match. Check the ticks in 256bit7 Settings."


def file_url(path):
    return Path(path).resolve().as_uri()


def rule_from(settings, rule=None):
    """The show's rule: whatever was asked for, narrowed by the Show setting."""
    show = settings.get("show", "everything")
    if show in ("people", "people_and_scenery"):
        rule = rule or Rule()
        return Rule(rule.span, rule.people, rule.tags, faces=True, scenery=(show == "people_and_scenery"))
    return rule


def refresh_due(lib, now=None):
    last = lib.refreshed()
    return last is None or (now or datetime.now()) - last >= REFRESH_EVERY


class Feeder:
    """Picks photos and makes sure their screen-sized copies are on disk, a couple
    ahead, on its own thread. All use of the Library happens on that thread."""

    def __init__(self, lib, open_amazon, rule=None, ahead=AHEAD, log=None, now=None):
        self.lib = lib
        self.open_amazon = open_amazon
        self.rule = rule
        self.ready = queue.Queue(maxsize=ahead)
        self.stop = threading.Event()
        self.amazon = None
        self.offline = False
        self.offline_since = None
        self.now = now or time.monotonic
        self.log = log or (lambda msg: None)
        self.served = 0

    def start(self):
        threading.Thread(target=self.fill, daemon=True).start()
        return self

    def fill(self):
        while not self.stop.is_set():
            try:
                item = self.one()
            except Exception as e:  # whatever it is, the show must go on
                self.log(f"feeder: {type(e).__name__}: {e}")
                item = None
            if item is None:
                time.sleep(5)
                continue
            while not self.stop.is_set():
                try:
                    self.ready.put(item, timeout=0.5)
                    break
                except queue.Full:
                    pass
        self.close()

    def go_offline(self, why):
        if not self.offline:
            self.log(f"offline, cached photos only: {why}")
        self.offline = True
        self.offline_since = self.now()
        if self.amazon is not None:
            try:
                self.amazon.close()
            except Exception:
                pass
            self.amazon = None

    def client(self):
        """Amazon, opened once; None while it can't be reached (cached photos only).
        After a while offline it is tried again."""
        if self.offline and self.now() - self.offline_since >= RETRY_ONLINE:
            self.offline = False
            self.log("trying Amazon again")
        if self.amazon is None and not self.offline:
            try:
                self.amazon = self.open_amazon()
            except Exception as e:
                self.go_offline(str(e))
        return self.amazon

    def one(self):
        """The next photo to show, as the page wants it, or None if nothing can be shown yet."""
        among = None
        if self.offline and self.client() is None:
            among = {p.id for p in self.lib.all(self.rule) if self.lib.cached_path(p).exists()}
            if not among:
                return None
        for p in self.lib.pick(TRIES, self.rule, among=among):
            path = self.lib.cached_path(p)
            if not path.exists():
                am = self.client()
                if am is None:
                    continue
                try:
                    path = self.lib.path(p, am)
                except AmazonError as e:
                    self.go_offline(f"fetch failed for {p.id}: {e}")
                    continue
            self.lib.mark_shown(p)
            self.served += 1
            if self.served % 10 == 0:
                self.log(f"feeder: {self.served} photos served, {'offline' if self.offline else 'online'}")
            return {"src": file_url(path), "taken": p.taken, "name": p.name, "id": p.id}
        return None

    def message(self):
        """Why nothing is showing, for the page."""
        if self.offline:
            return SIGN_IN
        if self.rule and not self.lib.count(self.rule):
            return NONE_MATCH
        return FETCHING

    def close(self):
        if self.amazon is not None:
            try:
                self.amazon.close()
            except Exception:
                pass
        self.lib.close()


class Api:
    """What the page can call: pywebview exposes the public methods."""

    def __init__(self, feeder, settings, wait=15):
        self.feeder = feeder
        self._settings = settings
        self.wait = wait
        self.on_quit = lambda: None

    def settings(self):
        return dict(self._settings)

    def next(self):
        try:
            return self.feeder.ready.get(timeout=self.wait)
        except queue.Empty:
            return {"empty": True, "message": self.feeder.message()}

    def quit(self):
        self.on_quit()

    def log(self, msg):
        """The page's own notes: an image that failed to load, a script error."""
        self.feeder.log(f"page: {msg}")


def refresh_in_background(db, photos_dir, open_amazon, log=None):
    """Bring the index up to date on its own connection, so the show isn't held up."""
    def work():
        lib = Library(db, photos_dir)
        try:
            if refresh_due(lib):
                with open_amazon() as am:
                    seen, new, gone = lib.refresh(am)
                if log:
                    log(f"refreshed: {seen} seen, {new} new, {gone} gone")
        except Exception as e:
            if log:
                log(f"refresh skipped: {e}")
        finally:
            lib.close()
    threading.Thread(target=work, daemon=True).start()


def run(settings, db, photos_dir, open_amazon, rule=None, fullscreen=True, log=None):
    """Open the screensaver and block until it quits."""
    import webview  # here, so the tests never load it

    lib = Library(db, photos_dir)
    feeder = Feeder(lib, open_amazon, rule_from(settings, rule), log=log).start()
    refresh_in_background(db, photos_dir, open_amazon, log)
    api = Api(feeder, settings)
    window = webview.create_window("256bit7", file_url(PAGE), js_api=api, fullscreen=fullscreen,
                                   frameless=True, background_color="#000000")
    api.on_quit = window.destroy
    webview.start(private_mode=True)
    feeder.stop.set()
