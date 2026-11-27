r"""Run the screensaver: the effects page full screen, fed from the cache.

The page (ui\effects.html) does the drawing. It asks Python for its settings
once and for the next photo each time, through pywebview's js_api, and asks to
quit when the mouse moves or a key goes down. A Feeder thread keeps a photo or
two ready, fetching screen-sized copies from Amazon when they aren't cached yet
and falling back to what is cached when Amazon can't be reached. If the index is
a day old, a second thread refreshes it meanwhile.
"""
import queue
import random
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import rules as rules_mod
import settings as settings_mod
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

    def __init__(self, lib, open_amazon, rule=None, ahead=AHEAD, log=None, now=None, names=None,
                 otd_every=0, otd_linger=0):
        self.lib = lib
        self.names = names or {}  # owner id -> what to call them
        self.otd_every = otd_every  # 0: On This Day is off
        self.otd_linger = otd_linger
        self.otd_pool = []  # today's photos from earlier years, in the order they'll show
        self.otd_day = None
        self.plan_for = None  # today -> rules.Plan or None; set by run()
        self.plan = None
        self.plan_count = 0
        self.plan_day = None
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

    def todays_plan(self):
        """The birthday or rule that applies now, with how many photos fit, counted again only
        when the plan changes (a new day, or a rule's hours starting or ending).
        A plan with no photos steps aside (count 0)."""
        now = self.lib._now()
        plan = self.plan_for(now) if self.plan_for else None
        key = (now.date(), plan.label if plan else None)
        if self.plan_day != key:
            self.plan_day = key
            self.plan = plan
            self.plan_count = self.lib.count(self.plan.matcher) if self.plan else 0
            if self.plan:
                self.log(f"today: {self.plan.label}, {self.plan_count} photos, {'mixed in' if self.plan.mixed else 'only'}")
        return self.plan if self.plan_count else None

    def next_on_this_day(self):
        """The next On This Day photo, or None: every otd_every-th photo, from a pool
        that is reshuffled when used up (and rebuilt when the date changes)."""
        if not self.otd_every or (self.served + 1) % self.otd_every:
            return None
        today = self.lib._now().date()
        if self.otd_day != today:
            self.otd_day = today
            self.otd_pool = []
        if not self.otd_pool:
            pool = self.lib.on_this_day(self.rule, today)
            random.shuffle(pool)
            self.otd_pool = pool
        return self.otd_pool.pop() if self.otd_pool else None

    def one(self):
        """The next photo to show, as the page wants it, or None if nothing can be shown yet."""
        among = None
        if self.offline and self.client() is None:
            among = {p.id for p in self.lib.all(self.rule) if self.lib.cached_path(p).exists()}
            if not among:
                return None
        special = self.next_on_this_day()
        plan = self.todays_plan()
        rule = self.rule
        if plan and (not plan.mixed or (self.served + 1) % rules_mod.MIXED_EVERY == 0):
            rule = plan.matcher
        choices = ([special] if special else []) + self.lib.pick(TRIES, rule, among=among)
        for p in choices:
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
            item = {"src": file_url(path), "taken": p.taken, "name": p.name, "id": p.id,
                    "source": self.names.get(p.owner, "")}
            if p is special:
                item["years_ago"] = self.lib._now().date().year - p.date.year
                item["linger"] = self.otd_linger
            return item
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


def nudge_cursor(user32=None):
    """A one-pixel mouse move and back, so WebView2 applies the page's cursor: none.

    It only does that on a mouse move, so the arrow stayed on screen all show
    (Ben, 27 Nov 2026). SetCursorPos didn't do it reliably; a move sent as input
    did, every time. Two pixels in all is well under the page's twenty four, so
    the show doesn't take it for someone moving the mouse."""
    import ctypes
    from ctypes import wintypes

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("mi", MOUSEINPUT)]

    try:
        user32 = user32 or ctypes.windll.user32
        sent = 0
        for dx in (1, -1):
            move = INPUT(0, MOUSEINPUT(dx, 0, 0, 0x0001, 0, 0))  # INPUT_MOUSE, MOUSEEVENTF_MOVE, relative
            sent += user32.SendInput(1, ctypes.byref(move), ctypes.sizeof(move))
            time.sleep(0.05)
        return sent == 2
    except Exception:
        return False


class Api:
    """What the page can call: pywebview exposes the public methods.

    Public attributes get walked too, as nested APIs, so anything that isn't a
    method for the page is kept under an underscore (26 Nov 2026: a public
    window attribute had pywebview serialising the browser until the recursion
    limit)."""

    def __init__(self, feeder, settings, wait=15):
        self._feeder = feeder
        self._settings = settings
        self._wait = wait
        self._on_quit = lambda: None

    def settings(self):
        return dict(self._settings)

    def next(self):
        try:
            return self._feeder.ready.get(timeout=self._wait)
        except queue.Empty:
            return {"empty": True, "message": self._feeder.message()}

    def quit(self):
        self._on_quit()

    def hide_cursor(self):
        self._feeder.log(f"cursor nudged: {nudge_cursor()}")

    def log(self, msg):
        """The page's own notes: an image that failed to load, a script error."""
        self._feeder.log(f"page: {msg}")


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


def run(settings, db, photos_dir, open_amazon, rule=None, fullscreen=True, log=None, profile=None):
    """Open the screensaver and block until it quits: the everyday profile, or the one named,
    for this show only."""
    import webview  # here, so the tests never load it

    settings = settings_mod.flat(settings, profile)
    if log:
        log(f"profile: {settings.get('profile', '?')}")
    lib = Library(db, photos_dir)
    show_rule = rule_from(settings, rule)
    feeder = Feeder(lib, open_amazon, show_rule, log=log, names=settings.get("sources") or {},
                    otd_every=settings.get("otd_every", 0) if settings.get("on_this_day") else 0,
                    otd_linger=settings.get("otd_linger", 0))
    birthdays, rule_defs = settings_mod.plan_pieces(settings)
    feeder.plan_for = lambda now: rules_mod.plan_for(now, birthdays, rule_defs, show_rule)
    feeder.start()
    refresh_in_background(db, photos_dir, open_amazon, log)
    api = Api(feeder, settings)
    window = webview.create_window("256bit7", file_url(PAGE), js_api=api, fullscreen=fullscreen,
                                   frameless=True, background_color="#000000")
    api._on_quit = window.destroy
    webview.start(private_mode=True)
    feeder.stop.set()
