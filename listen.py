r"""The listener for the photo box Alexa skill (stage two of the Alexa plan, 27 Nov 2026).

Runs as `256bit7.exe /listen` (started at login) or `py cli.py listen`. It listens on this PC
only, 127.0.0.1:52190; Tailscale Funnel passes the skill's requests to it at /256bit7, beside
24bit7's own route. Every request must bring the key in cache\voice_key.txt.

  POST /command  header X-256bit7-Key: <key>
                 body {"intent": "open" | "show" | "play" | "who" | "stop" | "help", "value": "Evie"}
                 reply {"status": "started" | "said" | "problem", "speech": "Showing Evie."}
  GET  /ping     same header; reply {"ok": true, "app": "256bit7"}

The kids' jukebox app (jukebox.py) comes in the same way, under /app, each phone with its own key
in X-256bit7-Phone; Settings adds and removes phones under /pc, with the key in cache\pc_key.txt
(not the skill's, which lives in the Alexa console). See `app_handler` for the calls.

"show" and "play" take the same names: a profile, then a rule (the everyday profile's first),
then people ("Evie and Bear"). Names are matched on this PC, by rules, against what the settings
and the index hold, so nobody's name is in the skill. The show runs as its own process, one at a
time: a new request ends the show that's on, Windows' own included, and starts its own. Every
show notes what's on screen in cache\now_showing.json (show.note_showing), which is how who's
this and stop find it.
"""
import hmac
import json
import os
import re
import secrets
import subprocess
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import paths

PORT = 52190
@dataclass
class Raw:
    """A reply that isn't JSON: an icon or a face for the app."""
    data: bytes
    kind: str


PREFIX = "/256bit7"  # Funnel's path; taken off if it comes through
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW
OURS = ("python.exe", "pythonw.exe", "256bit7.scr", "256bit7.exe")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
HELP = ("Say open, to start the show. Show, then a name, for someone's photos or one of your rules. "
        "Play, then a profile. Who's this, for who's on screen. Or stop.")
NOT_CAUGHT = "Sorry, I didn't catch that. Say help to hear what I can do."
# words around a name that Alexa may pass on: "show me Evie", "photos of Bear", "the Christmas photos"
LEAD = {"me", "us", "the", "some", "photos", "photo", "pictures", "picture", "of", "profile", "rule"}
TRAIL = {"photos", "photo", "pictures", "picture", "please", "profile", "rule", "now"}


def norm(text):
    """A name as it's compared: lower case, letters and digits, a possessive and the words
    around it gone. "Evie's photos" and "evie" are the same; "Nana Special" and "nana special"."""
    t = str(text or "").lower().replace("&", " and ").replace("’", "'").replace(",", " and ")
    t = re.sub(r"'s\b", "", t)
    words = re.sub(r"[^a-z0-9 ]+", " ", t).split()
    while words and words[0] in LEAD:
        words.pop(0)
    while words and words[-1] in TRAIL:
        words.pop()
    while words and words[-1] == "and":
        words.pop()
    return " ".join(words)


@dataclass
class Pick:
    """What a name turned out to be, and how to ask the show for it."""
    kind: str  # "profile", "rule" or "who"
    profile: str = None  # None: the everyday one
    rule: str = None
    who: list = field(default_factory=list)
    rule_kind: str = field(default=None, compare=False)  # an everyday rule takes over, a dated one doesn't

    @property
    def takes_over(self):
        """People, a profile or an everyday rule hold for a while (asked.py); a dated rule is one show."""
        return self.kind != "rule" or self.rule_kind == "everyday"

    @property
    def label(self):
        if self.kind == "profile":
            return self.profile
        if self.kind == "rule":
            return self.rule
        return spoken_list(self.who)

    def args(self, until=None):
        out = ["--voice"] + (["--until", str(int(until))] if until else [])
        for name in self.who:
            out += ["--who", name]
        if self.rule:
            out += ["--rule", self.rule]
        if self.profile:
            out.append(self.profile)
        return out


def resolve(heard, settings, people):
    """A profile, then a rule (the everyday profile's, then the others'), then people, or None."""
    h = norm(heard)
    if not h:
        return None
    profiles = settings.get("profiles", {})
    everyday = settings.get("everyday")
    for name in profiles:
        if norm(name) == h:
            return Pick("profile", profile=name)
    for name in [everyday] + [p for p in profiles if p != everyday]:
        for d in (profiles.get(name) or {}).get("rules", []):
            if isinstance(d, dict) and norm(d.get("name")) == h:
                return Pick("rule", profile=None if name == everyday else name, rule=d["name"],
                            rule_kind=d.get("kind"))
    by = {norm(n): n for n in people if norm(n)}
    if h in by:
        return Pick("who", who=[by[h]])
    parts = [norm(x) for x in h.split(" and ")]
    if len(parts) > 1 and all(p in by for p in parts):
        return Pick("who", who=list(dict.fromkeys(by[p] for p in parts)))
    return None


def spoken_list(names):
    names = list(names)
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def month_year(taken):
    """"2019-08-03T10:00:00Z" as "August 2019"; None without a real date (Amazon's year 1000)."""
    try:
        y, m = int(str(taken)[:4]), int(str(taken)[5:7])
    except (TypeError, ValueError):
        return None
    return f"{MONTHS[m - 1]} {y}" if y >= 1900 and 1 <= m <= 12 else None


def who_speech(note):
    if not note:
        return "There's no show on."
    photo = note.get("photo")
    if not photo:
        return "The show's just starting. Ask me again in a moment."
    names, when = spoken_list(photo.get("people") or []), month_year(photo.get("taken"))
    if names:
        return f"That's {names}, {when}." if when else f"That's {names}."
    return f"Nobody's named in this one. It's from {when}." if when else "Nobody's named in this one, and it has no date."


# ---- the show's process

def _image(pid):
    """The file name of a running process's program, lower case, or None when it isn't running."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            code = wintypes.DWORD()
            if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:  # STILL_ACTIVE
                return None
            buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return None
            return Path(buf.value).name.lower()
        finally:
            k.CloseHandle(h)
    except Exception:
        return None


def alive(pid):
    """A show's process still running: the pid is alive and is one of ours (not a reused number)."""
    return _image(pid) in OURS


def kill(pid):
    """End a show and what it started (WebView2's own processes)."""
    subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)


class Shows:
    """Starts and ends the show, one at a time."""

    def __init__(self, command=None, now_path=None, popen=subprocess.Popen, kill=kill, alive=alive):
        self.command = command or paths.show_command()
        self.now_path = Path(now_path or paths.NOW_SHOWING)
        self._popen, self._kill, self._alive = popen, kill, alive
        self.proc = None
        self.lock = threading.Lock()

    def noted(self):
        """The note of the show that's on, or None."""
        try:
            note = json.loads(self.now_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return note if isinstance(note, dict) and note.get("pid") and self._alive(note["pid"]) else None

    def stop(self):
        """End the show that's on, whoever started it. True if there was one."""
        with self.lock:
            return self._stop()

    def _stop(self):
        stopped = False
        note = self.noted()
        if note:
            self._kill(note["pid"])
            stopped = True
        if self.proc is not None and self.proc.poll() is None:
            self._kill(self.proc.pid)  # started, but not far enough in to have noted itself
            stopped = True
        self.proc = None
        try:
            self.now_path.unlink()
        except OSError:
            pass
        return stopped

    def start_if_none(self, args):
        """Start a show only if none is on (Windows' own counts), as one step, so two phones asking
        at once start one show. The process, or None when a show was on already."""
        with self.lock:
            if self.noted() or (self.proc is not None and self.proc.poll() is None):
                return None
            self.proc = self._popen(list(self.command) + list(args), creationflags=NO_WINDOW)
            return self.proc

    def start(self, args):
        with self.lock:
            self._stop()
            self.proc = self._popen(list(self.command) + list(args), creationflags=NO_WINDOW)
            return self.proc


# ---- what each request does

def open_args(now=None):
    """The show "open photo box" starts: the everyday one, held three hours (asked.until_for)."""
    import asked
    return ["--voice", "--until", str(int(asked.until_for(now=now)))]


def respond(body, settings, lib, shows, asked_path=None, now=None):
    """(status, speech) for one request from the skill."""
    import asked
    asked_path = asked_path or paths.ASKED
    intent = str(body.get("intent") or "").strip().lower()
    value = str(body.get("value") or "").strip()
    if intent == "open":
        shows.start(open_args(now))
        return "started", "Here are your photos."
    if intent in ("show", "play"):
        value, seconds = asked.parse_length(value)
        if not value:
            return "problem", "Say show, then a name."
        pick = resolve(value, settings, [n for n, _ in lib.people()])
        if pick is None:
            return "problem", f"I couldn't find anyone or anything called {value}."
        until = asked.until_for(seconds, now)
        lasts = " " + asked.until_text(until, now, spoken=True, seconds=seconds) if pick.takes_over else ""

        def begin():
            if pick.takes_over:
                asked.save(asked_path, pick, until)
            else:
                asked.clear(asked_path, now)  # a new request replaces the one that's on
            shows.start(pick.args(until))
        if pick.kind == "profile":
            begin()
            return "started", f"Playing {pick.label}{lasts}."
        import settings as settings_mod
        import show
        flat = settings_mod.flat(settings, pick.profile)
        show_rule = show.rule_from(flat)
        plan = show.voice_plan(flat, show_rule, pick.who, pick.rule)
        if plan is None or not lib.count(plan.matcher):
            return "problem", (f"There are no photos of {pick.label} yet." if pick.kind == "who"
                               else f"No photos fit {pick.label}.")
        begin()
        return "started", f"Showing {pick.label}{lasts}."
    if intent == "who":
        return "said", who_speech(shows.noted())
    if intent == "stop":
        had = asked.clear(asked_path, now)
        return "said", "Stopped. Back to the everyday show." if shows.stop() or had else "There's no show on."
    if intent == "help":
        return "said", HELP
    return "problem", NOT_CAUGHT


# ---- the server

def ensure_key(path=None):
    """The key the skill must bring, made the first time."""
    path = Path(path or paths.VOICE_KEY)
    try:
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(24)
    path.write_text(key, encoding="utf-8")
    return key


def make_server(key, handle, port=PORT, app=None):
    """The HTTP server; `handle(body)` gives (status, speech). `app(method, path, headers, body)`
    gives (code, payload) for the jukebox's /app and /pc calls."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _path(self):
            p = self.path.split("?")[0]
            return p[len(PREFIX):] if p.startswith(PREFIX + "/") else p

        def _reply(self, code, payload):
            raw = isinstance(payload, Raw)
            data = payload.data if raw else json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", payload.kind if raw else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _key_ok(self):
            return hmac.compare_digest(self.headers.get("X-256bit7-Key", ""), key)

        def _drain(self, length):
            # a body left unread makes Windows reset the connection, and the skill hears that rather than the answer
            left = min(max(0, length), 1_000_000)
            while left > 0:
                got = self.rfile.read(min(left, 65536))
                if not got:
                    break
                left -= len(got)

        def _app(self, method, body):
            try:
                code, payload = app(method, self._path(), self.headers, body)
            except Exception as e:
                getattr(handle, "log", lambda msg: None)(f"app error: {type(e).__name__}: {e}")
                code, payload = 500, {"error": "Something went wrong on the photo box's computer."}
            self._reply(code, payload)

        def _for_app(self):
            return app is not None and self._path().startswith(("/app/", "/pc/"))

        def do_GET(self):
            if self._for_app():
                return self._app("GET", {})
            if self._path() != "/ping":
                return self._reply(404, {"error": "not found"})
            if not self._key_ok():
                return self._reply(401, {"error": "wrong key"})
            self._reply(200, {"ok": True, "app": "256bit7"})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if self._for_app():
                try:
                    raw = self.rfile.read(min(max(0, length), 10000))
                    self._drain(length - len(raw))
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._reply(400, {"error": "The request wasn't understood."})
                return self._app("POST", body)
            if self._path() != "/command" or not self._key_ok():
                self._drain(length)
                return self._reply(404 if self._path() != "/command" else 401,
                                   {"error": "not found" if self._path() != "/command" else "wrong key"})
            try:
                raw = self.rfile.read(min(length, 10000))
                self._drain(length - len(raw))
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._reply(400, {"error": "body must be a JSON object"})
            try:
                status, speech = handle(body)
            except Exception as e:
                status, speech = "problem", "Something went wrong on the PC. The listener's log says what."
                getattr(handle, "log", lambda msg: None)(f"error: {type(e).__name__}: {e}")
            self._reply(200, {"status": status, "speech": speech})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def app_handler(box, pc_key, shows=None, people=None):
    """The jukebox's calls. A refusal comes back as its HTTP code and {"error": what to show}; the
    phone's calls that work give back the phone's state, so the app redraws from one reply.

      POST /app/join   {"code", "name"}  no key yet: the reply has {"phone": key to keep, "state"}
      GET  /app/state     with "rows" of looks and their icons, and "people" [{"name", "face"}]: the face's
                          stamp, or None while the show hasn't kept one (faces.py)
      GET  /app/icon/<look's icon>   an SVG from ui/icons
      GET  /app/face/<name>          a JPEG, for someone in "people" with a face
      POST /app/ask    {"look"} or {"person"} (Pick On: someone from the state's "people")
      POST /app/cancel {"id"}
                       with no show on, ask starts one as "open photo box" does: "started": true
      admin phones:    POST /app/stop, /app/order {"ids"}, /app/lasts {"seconds"},
                       /app/rest {"for": quarter|half|hour|tomorrow|off}, /app/phone {"id", "on"}
      Settings:        POST /pc/code {"admin"}, GET /pc/phones, POST /pc/remove {"id"},
                       POST /pc/phone {"id", "on"} (Turn Off, Turn On)
    """
    import faces
    import jukebox

    icons = {jukebox.icon_name(x) for x in jukebox.LOOKS}

    def pickable():
        try:
            return people() if people else []
        except Exception:
            return []  # the index is being refreshed, say: the looks still work

    def state(pid):
        out = box.state(pid)
        out["people"] = [{"name": n, "face": faces.stamp(n)} for n in pickable()]  # Pick On (photos.Library.pick_on)
        return out

    def ask(pid, body):
        if body.get("person"):
            name = next((n for n in pickable() if n.lower() == str(body["person"]).strip().lower()), None)
            if name is None:
                raise jukebox.Refused(400, "The photo box doesn't have enough photos of them on their own.")
            return box.ask(pid, person=name)
        return box.ask(pid, body.get("look"))

    def handle(method, path, headers, body):
        try:
            if path.startswith("/pc/"):
                if not hmac.compare_digest(headers.get("X-256bit7-Key", ""), pc_key):
                    return 401, {"error": "wrong key"}
                if (method, path) == ("POST", "/pc/code"):
                    return 200, box.new_code(bool(body.get("admin")))
                if (method, path) == ("GET", "/pc/phones"):
                    return 200, {"phones": box.phones()}
                if (method, path) == ("POST", "/pc/remove"):
                    return 200, {"removed": box.remove(str(body.get("id") or ""))}
                if (method, path) == ("POST", "/pc/phone"):
                    return 200, {"on": box.turn(str(body.get("id") or ""), bool(body.get("on")))}
                return 404, {"error": "not found"}
            if (method, path) == ("POST", "/app/join"):
                key, pid = box.join(str(body.get("code") or ""), body.get("name"))
                return 200, {"phone": key, "state": state(pid)}
            pid = box.phone(headers.get("X-256bit7-Phone", ""))
            if method == "GET" and path.startswith("/app/icon/"):
                name = unquote(path[len("/app/icon/"):])
                if name not in icons:
                    return 404, {"error": "not found"}
                return 200, Raw((paths.UI / "icons" / name).read_bytes(), "image/svg+xml")
            if method == "GET" and path.startswith("/app/face/"):
                name = unquote(path[len("/app/face/"):]).strip().lower()
                who = next((n for n in pickable() if n.lower() == name), None)
                data = faces.read(who) if who else None
                if data is None:
                    return 404, {"error": "No face for them yet."}
                return 200, Raw(data, "image/jpeg")
            calls = {
                ("GET", "/app/state"): lambda: None,
                ("POST", "/app/ask"): lambda: ask(pid, body),
                ("POST", "/app/cancel"): lambda: box.cancel(pid, body.get("id")),
                ("POST", "/app/stop"): lambda: box.stop(pid),
                ("POST", "/app/order"): lambda: box.order(pid, list(body.get("ids") or [])),
                ("POST", "/app/lasts"): lambda: box.set_lasts(pid, body.get("seconds")),
                ("POST", "/app/rest"): lambda: box.rest(pid, body.get("for")),
                ("POST", "/app/phone"): lambda: box.set_on(pid, str(body.get("id") or ""), body.get("on")),
            }
            if (method, path) not in calls:
                return 404, {"error": "not found"}
            calls[(method, path)]()
            out = {"state": state(pid)}
            if path == "/app/ask" and shows is not None:
                out["started"] = shows.start_if_none(open_args()) is not None
            return 200, out
        except jukebox.Refused as r:
            return r.code, {"error": r.say}
    return handle


def file_log(path):
    def log(msg):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + chr(10))
    return log


def note_asked(path, body, now=None):
    """What Alexa asked last and when, for the Voice card: "show Evie", "who's this"."""
    intent, value = str(body.get("intent") or ""), str(body.get("value") or "").strip()
    heard = {"who": "who's this", "open": "open"}.get(intent) or f"{intent} {value}".strip()
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"heard": heard, "at": (now or time.time())}), encoding="utf-8")
    except OSError:
        pass


def handler(shows, log, settings_path=None, db=None, photos_dir=None, last_path=None):
    """What the server runs for each request: fresh settings and index, so changes count at once."""
    import settings as settings_mod
    from photos import Library

    def handle(body):
        lib = Library(db or paths.DB, photos_dir or paths.PHOTOS)
        try:
            status, speech = respond(body, settings_mod.load(settings_path or paths.SETTINGS), lib, shows)
        finally:
            lib.close()
        log(f"{body.get('intent')} {str(body.get('value') or '')!r}: {status}, {speech}")
        note_asked(last_path or paths.VOICE_LAST, body)
        return status, speech
    handle.log = log
    return handle


def pick_on(db=None, photos_dir=None):
    """Who the kids' app can pick on, from the index as it is now."""
    from photos import Library
    lib = Library(db or paths.DB, photos_dir or paths.PHOTOS)
    try:
        return lib.pick_on()
    finally:
        lib.close()


def run(log=print, port=PORT):
    import jukebox
    key = ensure_key()
    shows = Shows()
    app = app_handler(jukebox.Jukebox(paths.JUKEBOX), ensure_key(paths.PC_KEY), shows, pick_on)
    try:
        server = make_server(key, handler(shows, log), port, app)
    except OSError as e:
        log(f"not listening: port {port} is in use ({e})")
        return 1
    log(f"listening on 127.0.0.1:{port}")
    pid_path = Path(paths.LISTEN_PID)
    try:
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        try:
            pid_path.unlink()
        except OSError:
            pass
    return 0
