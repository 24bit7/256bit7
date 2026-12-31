r"""Run the screensaver: the effects page full screen, fed from the cache.

The page (ui\effects.html) does the drawing. It asks Python for its settings
once and for the next photo each time, through pywebview's js_api, and asks to
quit when the mouse moves or a key goes down. A Feeder thread keeps a photo or
two ready, fetching screen-sized copies from Amazon when they aren't cached yet
and falling back to what is cached when Amazon can't be reached. If the index is
a day old, a second thread refreshes it meanwhile.
"""
import base64
import json
import os
import queue
import random
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import rules as rules_mod
import settings as settings_mod
from amazon import AmazonError
import photos as photos_mod
import removals
from photos import Library, Rule

import faces as faces_mod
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


class Solo:
    """Pick On (jukebox.py): photos of that person alone, from the whole library."""

    def __init__(self, name):
        self.name = name

    def matches(self, photo):
        return photos_mod.solo(photo, self.name)


class Faces:
    """While the kids' jukebox has a look on (jukebox.py): photos with a face in, from what the show
    would pick anyway; for Face Swap, two or more people named in it."""

    def __init__(self, rule=None, two=False):
        self.rule, self.two = rule, two

    def matches(self, photo):
        if not photo.faces or (self.two and len(photo.people) < 2):
            return False
        return self.rule is None or self.rule.matches(photo)


def stamp(item, look, person=None):
    """The jukebox's look put on a photo, or taken off it: None for a photo with no face while a look
    is on. The feeder does it as it picks and Api.next again just before the photo shows, since the
    photos ready ahead were picked before the request came in. While a person is picked on, a photo
    with them in goes silly with whatever look silly.js picks, a different one each photo; one without
    them, picked ahead or because none of theirs is to hand, shows as it is."""
    if not look and not person and "asked" not in item:
        return item  # nothing asked for, as most of the time: the photo as it was picked
    item = dict(item)
    item.setdefault("plan_silly", bool(item.get("silly")))  # a Silly Faces rule's, kept for when the look comes off
    item.pop("look", None)
    if look:
        if not item.get("faces"):
            return None
        item.update(silly=True, look=look, asked=True)
    elif person and item.get("faces") and person.lower() in [p.lower() for p in item.get("people") or []]:
        item.update(silly=True, asked=True)
    else:
        item.pop("asked", None)
        if not item["plan_silly"]:
            item.pop("silly", None)
    return item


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
        self.look_now = None  # () -> jukebox.current(...) or None; set by run()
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

    def _asked(self):
        try:
            return (self.look_now() if self.look_now else None) or {}
        except Exception as e:
            self.log(f"jukebox not read: {e}")
            return {}

    def asked_look(self):
        """The look a phone asked for that's on now (jukebox.py), or None."""
        return self._asked().get("look")

    def asked_person(self):
        """The person a phone is picking on now (jukebox.py), or None."""
        return self._asked().get("person")

    def one(self):
        """The next photo to show, as the page wants it, or None if nothing can be shown yet."""
        among = None
        if self.offline and self.client() is None:
            among = {p.id for p in self.lib.all(self.rule) if self.lib.cached_path(p).exists()}
            if not among:
                return None
        look, person = self.asked_look(), self.asked_person()
        special = None if look or person else self.next_on_this_day()
        plan = self.todays_plan()
        rule = self.rule
        if plan and (not plan.mixed or (self.served + 1) % rules_mod.MIXED_EVERY == 0):
            rule = plan.matcher
        if person:  # their photos alone, then any with them in
            choices = (self.lib.pick(TRIES, Solo(person), among=among)
                       or self.lib.pick(TRIES, Faces(Rule(people=(person,))), among=among)
                       or self.lib.pick(TRIES, rule, among=among))
        elif look:  # faces from what the show would pick, then any faces, so the look always has somewhere to go
            choices = (self.lib.pick(TRIES, Faces(rule, two=look == "Face Swap"), among=among)
                       or self.lib.pick(TRIES, Faces(), among=among))
        else:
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
                    "source": self.names.get(p.owner, ""), "people": list(p.people), "turn": p.turn,
                    "faces": bool(p.faces), "tags": list(p.tags)}  # tags: Speech Bubble's lines (ui/silly.js)
            if p.faces and len(p.people) == 1 and photos_mod.solo(p, p.people[0]) and faces_mod.wants(p.people[0]):
                item["face_for"] = p.people[0]  # the page finds the face and hands it back for Pick On's card (faces.py)
            if plan and plan.silly and p.faces:  # while a Silly Faces rule runs, every photo with a face (ui/silly.js)
                item["silly"] = True
                if plan.halloween:  # Zombie and Demon (rules.RuleDef.halloween)
                    item["halloween"] = True
            if plan and plan.border:  # on every photo while the rule runs, its own or mixed in (ui/effects.html drawBorder)
                item["border"] = plan.border
            if look or person:
                item = stamp(item, look, person)
            today = self.lib._now().date()
            if p.date and (p.date.month, p.date.day) == (today.month, today.day) and p.date.year < today.year:
                # any photo from today's date gets "Three years ago today", not only On This Day's (Ben, 29 Nov 2026)
                item["years_ago"] = today.year - p.date.year
            if p is special:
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


def _devmode():
    import ctypes
    from ctypes import wintypes

    class DEVMODEW(ctypes.Structure):
        _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD), ("dmDriverVersion", wintypes.WORD),
                    ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                    ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG), ("dmDisplayOrientation", wintypes.DWORD),
                    ("dmDisplayFixedOutput", wintypes.DWORD), ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                    ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
                    ("dmFormName", wintypes.WCHAR * 32), ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
                    ("dmDisplayFrequency", wintypes.DWORD), ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                    ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD), ("dmReserved1", wintypes.DWORD),
                    ("dmReserved2", wintypes.DWORD), ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]
    return DEVMODEW


SMOOTH = (1920, 1080, 60)  # the screen the show runs on when Windows' own mode is slower than SLOW
SLOW = 50
ENUM_CURRENT, ENUM_SAVED = -1, -2


def smooth_screen(user32=None, log=None):
    """For the show only, 1920 by 1080 at sixty frames a second when the screen Windows has saved runs
    slower than fifty (Ben, 26 Dec 2026: the TV at 4096 by 2160 can only run at twenty-nine, and the
    news crawl and the effects moved in steps). The photos are at most 1080 tall, so they lose nothing.
    Never saved, so a restart puts Windows' own mode back. Returns what puts it back (the saved mode),
    or None when nothing changed: a quick screen, or one that doesn't offer 1080p at sixty."""
    import ctypes
    log = log or (lambda msg: None)
    try:
        user32 = user32 or ctypes.windll.user32
        DEVMODEW = _devmode()

        def mode(i):
            d = DEVMODEW()
            d.dmSize = ctypes.sizeof(DEVMODEW)
            return d if user32.EnumDisplaySettingsW(None, i, ctypes.byref(d)) else None

        saved = mode(ENUM_SAVED) or mode(ENUM_CURRENT)
        if saved is None or saved.dmDisplayFrequency >= SLOW:
            return None
        w, h, hz = SMOOTH
        i, offered = 0, False
        while not offered:
            d = mode(i)
            if d is None:
                break
            offered = (d.dmPelsWidth, d.dmPelsHeight, d.dmDisplayFrequency) == SMOOTH
            i += 1
        was = f"{saved.dmPelsWidth} by {saved.dmPelsHeight} at {saved.dmDisplayFrequency}"
        if not offered:
            log(f"screen: left at {was}, it doesn't offer {w} by {h} at {hz}")
            return None
        want = mode(ENUM_CURRENT) or saved
        want.dmPelsWidth, want.dmPelsHeight, want.dmDisplayFrequency = w, h, hz
        want.dmFields = 0x80000 | 0x100000 | 0x400000  # DM_PELSWIDTH, DM_PELSHEIGHT, DM_DISPLAYFREQUENCY
        r = user32.ChangeDisplaySettingsExW(None, ctypes.byref(want), None, 0, None)  # 0: for now, not saved
        if r != 0:
            log(f"screen: left at {was}, the change was refused ({r})")
            return None
        log(f"screen: {w} by {h} at {hz} for the show, from {was}")

        def back():
            # no mode given puts back the one Windows has saved, even after a show that crashed
            r = user32.ChangeDisplaySettingsExW(None, None, None, 0, None)
            log(f"screen: back to {was}" if r == 0 else f"screen: not put back ({r})")
        return back
    except Exception as e:
        log(f"screen: left as it was ({type(e).__name__}: {e})")
        return None


INSIDE = "256BIT7_SCREEN_SET"  # set for the show started again once the screen is switched


def in_fresh_process(argv, popen=None, env=None):
    """The same show again as a new process, waited for, after smooth_screen switched the mode.
    Windows fixes a program's scaling when it starts, so a show that switched from the TV's 300 per
    cent to 1080p's 150 kept the old one and opened a window twice the screen each way: the desktop
    showed and the mouse read wrong (Ben, 26 Dec 2026). A process started after the switch gets it right."""
    import subprocess
    popen = popen or subprocess.Popen
    cmd = [sys.executable] + ([] if paths.FROZEN else [os.path.abspath(argv[0])]) + list(argv[1:])
    return popen(cmd, env={**(os.environ if env is None else env), INSIDE: "1"}).wait()


def to_front(user32=None, pid=None, title="256bit7"):
    """Put this process's show window in front, for a show Alexa started (27 Nov 2026: with
    Chrome in front, a show started from the listener opened behind it). Windows only lets the
    process the user last used take the front. The show keeps itself on top whatever happens,
    joins the front window's input for a moment, and if that isn't enough taps Alt, which makes it
    the last process to send input (the page ends the show on a key going down, and this one
    goes down in the window in front, not the show's).
    True when the show is in front afterwards."""
    import ctypes
    from ctypes import wintypes
    try:
        u = user32 or ctypes.windll.user32
        pid = pid or os.getpid()
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(h, _):
            owner = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(owner))
            buf = ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(h, buf, 64)
            if owner.value == pid and buf.value == title and u.IsWindowVisible(h):
                found.append(h)
            return True
        u.EnumWindows(each, 0)
        if not found:
            return False
        hwnd = found[0]
        HWND_TOPMOST, SWP_NOMOVE, SWP_NOSIZE = -1, 0x2, 0x1
        u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
        front = u.GetForegroundWindow()
        if front == hwnd:
            return True
        theirs = u.GetWindowThreadProcessId(front, None)
        mine = u.GetWindowThreadProcessId(hwnd, None)
        joined = bool(theirs) and theirs != mine and u.AttachThreadInput(theirs, mine, True)
        try:
            u.BringWindowToTop(hwnd)
            u.SetForegroundWindow(hwnd)
        finally:
            if joined:
                u.AttachThreadInput(theirs, mine, False)
        if u.GetForegroundWindow() != hwnd:
            VK_MENU, KEYEVENTF_KEYUP = 0x12, 0x2
            u.keybd_event(VK_MENU, 0, 0, 0)
            u.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
            u.SetForegroundWindow(hwnd)
        return u.GetForegroundWindow() == hwnd
    except Exception:
        return False


RECENT = 40  # photos the page may step back to: its twenty, and room for the ones a phone's look skipped


class Api:
    """What the page can call: pywebview exposes the public methods.

    Public attributes get walked too, as nested APIs, so anything that isn't a
    method for the page is kept under an underscore (26 Nov 2026: a public
    window attribute had pywebview serialising the browser until the recursion
    limit)."""

    def __init__(self, feeder, settings, wait=15, note=None, front=None, turn=None, weather=None, news=None, countdowns=None, mark=None):
        self._feeder = feeder
        self._outside = {"weather": weather, "news": news, "countdowns": countdowns}  # weather.Forecast, news.News and occasions.Coming, or None when off
        self._turn = turn  # photo id -> its turn now (turn_photo)
        self._mark = mark  # photo id -> whether it's marked to remove now (mark_photo)
        self._settings = settings
        self._wait = wait
        self._on_quit = lambda: None
        self._note = note or (lambda item: None)  # what's on screen, for who's this
        self._recent = []  # the photos handed to the page, newest last, for showing() (Left in the show)
        self._front = front  # a show Alexa started comes to the front (to_front)

    def settings(self):
        return dict(self._settings)

    def next(self):
        end = time.monotonic() + self._wait
        while True:
            try:
                item = self._feeder.ready.get(timeout=max(0.05, end - time.monotonic()))
            except queue.Empty:
                return {"empty": True, "message": self._feeder.message()}
            item = stamp(item, self._feeder.asked_look(), getattr(self._feeder, "asked_person", lambda: None)())
            if item is not None:
                break  # else a photo with no face, picked before a look was asked for: the next one
        self._recent = (self._recent + [item])[-RECENT:]
        try:
            self._note(item)
        except Exception as e:
            self._feeder.log(f"now showing not noted: {e}")
        return item

    def showing(self, photo_id):
        """Left or Right in the show brought back a photo it had shown: note it again, so who's this
        names the photo on screen. False if it's no longer among the recent ones."""
        for item in reversed(self._recent):
            if str(item.get("id")) == str(photo_id):
                try:
                    self._note(item)
                except Exception as e:
                    self._feeder.log(f"now showing not noted: {e}")
                return True
        return False

    def quit(self, why=""):
        # what ended it, so a show that closed by itself can be told apart (Ben, 26 Dec 2026)
        self._feeder.log(f"quit: {why or 'asked'}")
        self._on_quit()

    def _from_outside(self, what):
        source = self._outside.get(what)
        if source is None:
            return None
        try:
            return source.now()
        except Exception as e:
            self._feeder.log(f"{what}: {type(e).__name__}: {e}")
            return None

    def weather(self):
        """What the page draws for the weather, or None: off, no town, or nothing fresh to hand (weather.py)."""
        return self._from_outside("weather")

    def news(self):
        """{source, headlines}, or None (news.py)."""
        return self._from_outside("news")

    def countdowns(self):
        """[[days to go, name]] for the next few dates, or None when they're off (occasions.py)."""
        return self._from_outside("countdowns")

    def turn(self, photo_id):
        """R in the show: a quarter turn clockwise for the photo on screen, remembered. None if it failed."""
        try:
            turn = self._turn(str(photo_id))
        except Exception as e:
            self._feeder.log(f"turn failed for {photo_id}: {type(e).__name__}: {e}")
            return None
        self._feeder.log(f"turned {photo_id} to {turn} degrees")
        return turn

    def mark(self, photo_id):
        """Delete in the show: mark the photo on screen to remove from Amazon, or take the mark off.
        True: marked now. False: not. None if it failed."""
        try:
            marked = self._mark(str(photo_id))
        except Exception as e:
            self._feeder.log(f"mark failed for {photo_id}: {type(e).__name__}: {e}")
            return None
        self._feeder.log(f"{photo_id} {'marked to remove' if marked else 'not marked now'}")
        return marked

    def hide_cursor(self):
        if self._front:
            self._feeder.log(f"in front: {self._front()}")
        self._feeder.log(f"cursor nudged: {nudge_cursor()}")

    def face(self, name, size, src):
        """A face for Pick On's card, from a photo of `name` alone: a JPEG data URL. Kept if it beats the last."""
        try:
            data = str(src or "")
            if not data.startswith("data:image/jpeg;base64,") or len(data) > faces_mod.LARGEST * 2:
                return False
            kept = faces_mod.offer(str(name or ""), size, base64.b64decode(data.split(",", 1)[1], validate=True))
        except Exception as e:
            self._feeder.log(f"face not kept for {name}: {type(e).__name__}: {e}")
            return False
        if kept:
            self._feeder.log(f"face kept for {name}, {round(float(size) * 100)} per cent of the photo")
        return kept

    def log(self, msg):
        """The page's own notes: an image that failed to load, a script error."""
        self._feeder.log(f"page: {msg}")


def refresh_in_background(db, photos_dir, open_amazon, log=None, names=None, to_remove=None):
    """Bring the index up to date on its own connection, so the show isn't held up, and then the
    list of photos to remove (removals.py)."""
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
        try:
            removals.tidy(lib, to_remove or paths.TO_REMOVE, names, log)
        except Exception as e:
            if log:
                log(f"to remove: {type(e).__name__}: {e}")
        finally:
            lib.close()
    threading.Thread(target=work, daemon=True).start()


def voice_plan(settings, show_rule=None, who=(), rule_name=None):
    """What Alexa asked for, as a plan that beats birthdays and rules for this show: only these
    people's photos from any year, or one of the profile's rules, out of season and outside its
    hours. None when nothing was asked for, or the rule isn't the profile's."""
    who = tuple(w for w in who if w)
    if who:
        return rules_mod.Plan(" and ".join(who), rules_mod.Matcher(show_rule, people=who), False, who)
    if rule_name:
        for r in settings_mod.plan_pieces(settings)[1]:
            if r.name.lower() == rule_name.strip().lower():
                return rules_mod.Plan(r.name, rules_mod.Matcher(show_rule, rule=replace(r, hours=None)), False, silly=r.silly,
                                      halloween=r.halloween(), border=r.border)
    return None


def turn_photo(db, photos_dir, photo_id):
    """A quarter turn for one photo, on a connection of its own: the page calls from pywebview's
    thread while the feeder uses its Library on another."""
    lib = Library(db, photos_dir)
    try:
        return lib.turn(photo_id)
    finally:
        lib.close()


def mark_photo(db, photos_dir, photo_id, names=None, log=None, to_remove=None):
    """Delete for one photo, on a connection of its own, as turn_photo."""
    lib = Library(db, photos_dir)
    try:
        return removals.mark(lib, to_remove or paths.TO_REMOVE, photo_id, names, log)
    finally:
        lib.close()


def note_showing(path, what, item=None):
    """Write what's on screen beside the show's process id: how the listener finds the show to end
    it and answers who's this. Written whole each time, so a reader never sees half."""
    photo = None if item is None else {"people": list(item.get("people") or []), "taken": item.get("taken"),
                                       "source": item.get("source", "")}
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps({"pid": os.getpid(), "what": what, "photo": photo}), encoding="utf-8")
    os.replace(tmp, path)


def forget_showing(path):
    """Remove the note, if it's still this show's."""
    try:
        if json.loads(Path(path).read_text(encoding="utf-8")).get("pid") == os.getpid():
            Path(path).unlink()
    except (OSError, ValueError, AttributeError):
        pass


def keep_awake():
    """A show Alexa started has no screensaver timer behind it, so it asks Windows to keep the
    screen on while it runs (the main thread's state, which lasts as long as the window does)."""
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x1, 0x2
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED))
    except Exception:
        return False


def outside(settings, log=None, weather_path=None, news_path=None):
    """The weather and the news for a show, as the profile asks: (weather.Forecast or None, news.Newsroom or None).
    No weather without a town Settings found."""
    import news as news_mod
    import weather as weather_mod
    forecast = None
    place = settings.get("place")
    on = [p for p in settings_mod.WEATHER_PARTS if settings.get(f"{p}_at", "off") != "off"]
    if settings.get("weather") and place and on:
        unit = settings.get("units") or weather_mod.units_for(place.get("country_code"))
        forecast = weather_mod.Forecast(weather_path or paths.WEATHER, place, unit, log=log, tides="tides" in on)
    headlines = (news_mod.Newsroom(news_path or paths.NEWS, log=log, sources=news_mod.sources_from(settings.get("news_from")),
                                   skips=settings.get("news_skips") or {})
                 if settings.get("news") else None)
    return forecast, headlines


def countdowns(settings, birthdays):
    """The next dates for a show, as the profile asks, or None. Nothing is fetched, so no town is needed."""
    import occasions
    if not settings.get("weather") or settings.get("countdowns_at", "off") == "off":
        return None
    return occasions.Coming(birthdays, how_many=settings.get("countdowns_many", occasions.HOW_MANY),
                            own=settings.get("dates", ()), off=settings.get("dates_off", ()))


def run(settings, db, photos_dir, open_amazon, rule=None, fullscreen=True, log=None, profile=None,
        who=(), rule_name=None, voice=False, now_path=None, until=None):
    """Open the screensaver and block until it quits: the everyday profile, or the one named,
    for this show only. Alexa adds `who` or `rule_name` (voice_plan) and `voice`."""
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
    asked = voice_plan(settings, show_rule, who, rule_name)
    if asked:
        feeder.plan_for = lambda now: asked
        if log:
            log(f"asked for: {asked.label}")
    else:
        feeder.plan_for = lambda now: rules_mod.plan_for(now, birthdays, rule_defs, show_rule)
    import jukebox
    feeder.look_now = lambda: jukebox.current(paths.JUKEBOX)  # a look one of the kids' phones asked for
    if voice and log:
        log(f"screen kept on: {keep_awake()}")
    now_path = now_path or paths.NOW_SHOWING
    what = asked.label if asked else settings.get("profile", "")
    try:
        note_showing(now_path, what)
    except OSError:
        pass
    feeder.start()
    names = settings.get("sources") or {}
    refresh_in_background(db, photos_dir, open_amazon, log, names)
    forecast, headlines = outside(settings, log)
    api = Api(feeder, settings, note=lambda item: note_showing(now_path, what, item), front=to_front if voice else None,
              turn=lambda photo_id: turn_photo(db, photos_dir, photo_id), weather=forecast, news=headlines,
              countdowns=countdowns(settings, birthdays), mark=lambda photo_id: mark_photo(db, photos_dir, photo_id, names, log))
    window = webview.create_window("256bit7", file_url(PAGE), js_api=api, fullscreen=fullscreen,
                                   frameless=True, background_color="#000000")
    api._on_quit = window.destroy
    if until:  # a show Alexa asked for ends when its time is up, and the screen can sleep
        import threading
        import time
        timer = threading.Timer(max(0.0, until - time.time()), window.destroy)
        timer.daemon = True
        timer.start()
        if log:
            log(f"ends at {time.strftime('%H:%M on %d %b', time.localtime(until))}")
    try:
        webview.start(private_mode=True)
    finally:
        if log:
            log("show closed")
        feeder.stop.set()
        forget_showing(now_path)
