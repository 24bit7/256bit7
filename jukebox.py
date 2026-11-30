r"""The kids' jukebox (Ben, 28 Nov 2026; mock-up https://claude.ai/artifact/NToPSnArPLeiiAbZipNrXA).

Each grandchild's phone asks for a look (Silly Faces' looks by name) and it goes on every face in
the photo box for a minute. A request while one is on waits in the queue, and the queue is fair:
everyone gets a turn before anyone has a second. Ben's phone is an admin: it can stop the look
that's on, re-order the queue, cancel anyone's request, change how long a request lasts, give it
a rest (the kids' phones can't ask, and the queue is cleared) and turn a phone off.

A phone joins with a one-time code from Settings (ten minutes, one phone) and gets a key of its
own; only a hash of it is kept. The listener is the only thing that writes cache\jukebox.json:
Settings asks the listener (the /pc calls, with a key of their own), and the show only reads it.

What's on is worked out from the clock rather than by a timer: the look on now runs until its
`until`, then the queue plays back to back. `settle` brings the state up to a moment, and anyone
reading can do the same on a copy, so the show and the app agree without anything ticking.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import asked

# the same seventeen as ui\silly.js's LOOKS (tests\test_jukebox.py checks); Mugshot and Wanted are
# the Cut Out row (29 Nov 2026); Speech Bubble goes in the Dress Up row (30 Nov)
LOOKS = ("Sunglasses", "Moustache", "Party Hat", "Dog", "Googly Eyes", "Santa Hat", "Cat Eyes", "Zombie",
         "Demon", "Big Eyes", "Tiny Mouth", "Big Head", "Squash", "Face Swap", "Mugshot", "Wanted", "Speech Bubble")
# the app's rows (Ben, 30 Nov 2026, board PickShelves), each in the order the app shows them; the look a
# phone asked for last leads its row on that phone (Jukebox.state). Pick On is the app's fourth row.
ROWS = (("Dress Up", ("Cat Eyes", "Dog", "Googly Eyes", "Moustache", "Party Hat", "Santa Hat", "Speech Bubble", "Sunglasses")),
        ("Change the Face", ("Big Eyes", "Big Head", "Demon", "Face Swap", "Squash", "Tiny Mouth", "Zombie")),
        ("Cut Out", ("Mugshot", "Wanted")))


def icon_name(look):
    """The look's line icon in ui/icons, served to the app at /app/icon/<this>: "speech-bubble.svg"."""
    return look.lower().replace(" ", "-") + ".svg"


def rows(led=None):
    """The rows for one phone: [{"title", "looks": [{"name", "icon"}]}], the look it asked for last first."""
    led = led or {}
    out = []
    for title, looks in ROWS:
        first = [x for x in looks if x == led.get(title)]
        out.append({"title": title, "looks": [{"name": x, "icon": icon_name(x)} for x in first + [x for x in looks if x not in first]]})
    return out


LASTS = (30, 60, 120, 300)  # half a minute, a minute, two, five: the admin's choices
DEFAULT_LASTS = 60
CODE_LIFE = 600  # a join code works once, for ten minutes
MOST_WAITING = 3  # requests one phone can have waiting, so a tap-happy six-year-old doesn't fill it
RESTS = {"quarter": 900, "half": 1800, "hour": 3600, "tomorrow": None}
MORNING = 7  # "until tomorrow" ends at seven in the morning
LONGEST_NAME = 20
NOT_SET_UP = "This phone isn't set up for the photo box. Ask a grown-up for a new code."


class Refused(Exception):
    """A request the jukebox won't do: an HTTP code and what the app shows."""

    def __init__(self, code, say):
        super().__init__(say)
        self.code, self.say = code, say


def _hash(secret):
    return hashlib.sha256(str(secret).encode("utf-8")).hexdigest()


def blank():
    return {"phones": {}, "codes": {}, "queue": [], "now": None, "lasts": DEFAULT_LASTS,
            "rest_until": None, "next": 1}


def load(path):
    try:
        s = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(s, dict):
            out = blank()
            out.update({k: s[k] for k in out if k in s})
            return out
    except (OSError, ValueError):
        pass
    return blank()


def settle(s, t):
    """Bring the state up to time t: a finished look comes off, the queue moves up, a rest that's
    over ends. The queue plays back to back from when the look before it ended."""
    if s["rest_until"] and t >= s["rest_until"]:
        s["rest_until"] = None
    start = t
    if s["now"]:
        if t < s["now"]["until"]:
            return s
        start = s["now"]["until"]
        s["now"] = None
    while s["queue"]:
        item = s["queue"].pop(0)
        until = start + s["lasts"]
        if t < until:
            s["now"] = {**item, "since": start, "until": until}
            break
        start = until
    return s


def current(path, t=None):
    """The look on now and who asked, for the show: {"look", "name", "until"} or None. Reads only."""
    s = settle(load(path), t if t is not None else time.time())
    now = s["now"]
    if not now:
        return None
    phone = s["phones"].get(now["phone"]) or {}
    return {"look": now.get("look"), "person": now.get("person"), "name": phone.get("name", ""), "until": now["until"]}


def _theirs(s, phone):
    return [q for q in s["queue"] if q["phone"] == phone]


def _insert(s, item):
    """Fair: a request goes after every request from someone with no more turns lined up than
    this phone has (the look on now counts as a turn)."""
    turns = len(_theirs(s, item["phone"])) + (1 if s["now"] and s["now"]["phone"] == item["phone"] else 0)
    seen = {s["now"]["phone"]: 1} if s["now"] else {}
    at = len(s["queue"])
    for i, q in enumerate(s["queue"]):
        n = seen.get(q["phone"], 0)
        seen[q["phone"]] = n + 1
        if n > turns:
            at = i
            break
    s["queue"].insert(at, item)


def _drop(s, phone):
    s["queue"] = [q for q in s["queue"] if q["phone"] != phone]
    if s["now"] and s["now"]["phone"] == phone:
        s["now"] = None


def rest_until(which, t):
    if which == "tomorrow":
        d = datetime.fromtimestamp(t)
        morning = d.replace(hour=MORNING, minute=0, second=0, microsecond=0)
        if morning <= d:
            morning += timedelta(days=1)
        return morning.timestamp()
    return asked.until_for(RESTS[which], t)


def rest_text(until, t):
    """"Back at half past four", "Back in the morning"."""
    end, now = datetime.fromtimestamp(until), datetime.fromtimestamp(t)
    if end.hour == MORNING and end.minute == 0 and end.date() > now.date():
        return "Back in the morning"
    return f"Back at {asked._clock(end, True)}"


def _turn(s, other, on):
    p = s["phones"].get(other)
    if not p:
        raise Refused(404, "That phone isn't set up any more.")
    if p["admin"]:
        raise Refused(400, "A grown-up's phone can't be turned off. Remove it in Settings instead.")
    p["on"] = bool(on)
    if not on:
        _drop(s, other)
    return True


class Jukebox:
    """cache\\jukebox.json, changed under a lock (the listener answers on several threads)."""

    def __init__(self, path, clock=time.time):
        self.path, self.clock = Path(path), clock
        self.lock = threading.Lock()

    # ---- the file

    def _save(self, s):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(s), encoding="utf-8")
        tmp.replace(self.path)

    def _change(self, fn):
        with self.lock:
            t = self.clock()
            s = settle(load(self.path), t)
            s["codes"] = {h: c for h, c in s["codes"].items() if c["until"] > t}
            out = fn(s, t)
            settle(s, t)
            self._save(s)
            return out

    # ---- who's asking

    def phone(self, header):
        """The phone a request's X-256bit7-Phone header ("<id>.<secret>") belongs to, or Refused."""
        pid, _, secret = str(header or "").partition(".")
        p = load(self.path)["phones"].get(pid)
        if not p or not secret or not hmac.compare_digest(p["key"], _hash(secret)):
            raise Refused(401, NOT_SET_UP)
        return pid

    @staticmethod
    def _me(s, pid, admin=False, on=True):
        p = s["phones"].get(pid)
        if not p:
            raise Refused(401, NOT_SET_UP)
        if admin and not p["admin"]:
            raise Refused(403, "Only a grown-up's phone can do that.")
        if on and not p["on"]:
            raise Refused(403, "Your phone's been turned off for now.")
        return p

    # ---- joining (the code comes from Settings, through the listener's /pc calls)

    def new_code(self, admin=False):
        code = secrets.token_urlsafe(12)

        def go(s, t):
            s["codes"][_hash(code)] = {"admin": bool(admin), "until": t + CODE_LIFE}
            return {"code": code, "admin": bool(admin), "until": t + CODE_LIFE}
        return self._change(go)

    def join(self, code, name):
        """(header value, phone id) for a new phone. The code is used up only when it works."""
        name = " ".join(str(name or "").split())

        def go(s, t):
            c = s["codes"].get(_hash(code)) if code else None
            if not c:
                raise Refused(401, "That code has run out or been used. Ask for a new one.")
            if not name or len(name) > LONGEST_NAME:
                raise Refused(400, "Type your name, up to twenty letters.")
            if any(p["name"].lower() == name.lower() for p in s["phones"].values()):
                raise Refused(409, f"Someone's already called {name}. Try another name.")
            del s["codes"][_hash(code)]
            pid, secret = "p" + secrets.token_hex(4), secrets.token_urlsafe(24)
            s["phones"][pid] = {"name": name, "key": _hash(secret), "admin": c["admin"], "on": True, "joined": t}
            return f"{pid}.{secret}", pid
        return self._change(go)

    # ---- what a phone sees

    def state(self, pid):
        """What the app draws: who you are, what's on, the queue, the rest; the phones for an admin."""
        t = self.clock()
        s = settle(load(self.path), t)
        me = s["phones"].get(pid)
        if not me:
            raise Refused(401, NOT_SET_UP)

        def name(phone):
            return (s["phones"].get(phone) or {}).get("name", "Someone")
        now, start = s["now"], t
        out = {"me": {"name": me["name"], "admin": me["admin"], "on": me["on"]}, "looks": list(LOOKS),
               "rows": rows(me.get("led")), "lasts": s["lasts"], "now": None, "queue": [], "rest": None}
        if now:
            out["now"] = {"id": now["id"], "look": now.get("look"), "person": now.get("person"), "name": name(now["phone"]),
                          "mine": now["phone"] == pid, "left": max(0, round(now["until"] - t))}
            start = now["until"]
        for q in s["queue"]:
            out["queue"].append({"id": q["id"], "look": q.get("look"), "person": q.get("person"), "name": name(q["phone"]),
                                 "mine": q["phone"] == pid, "in": max(0, round(start - t))})
            start += s["lasts"]
        if s["rest_until"]:
            out["rest"] = {"until": s["rest_until"], "text": rest_text(s["rest_until"], t)}
        if me["admin"]:
            out["phones"] = [{"id": k, "name": p["name"], "admin": p["admin"], "on": p["on"]}
                             for k, p in s["phones"].items()]
        return out

    # ---- asking and cancelling

    def ask(self, pid, look=None, person=None):
        """A look, or Pick On a person (Ben, 29 Nov 2026): that person's photos alone, each with a
        different look. The listener checks the person is one the app may pick (photos.Library.pick_on)."""
        person = " ".join(str(person or "").split())[:LONGEST_NAME * 2] or None
        if person is None:
            look = next((x for x in LOOKS if x.lower() == str(look or "").strip().lower()), None)

        def go(s, t):
            me = self._me(s, pid)
            if look is None and person is None:
                raise Refused(400, "The photo box doesn't know that look.")
            if s["rest_until"] and not me["admin"]:
                raise Refused(403, f"The photo box is having a rest. {rest_text(s['rest_until'], t)}.")
            if len(_theirs(s, pid)) >= MOST_WAITING:
                raise Refused(429, "You've got three waiting already. Wait for one to go on.")
            item = {"id": s["next"], "phone": pid, "look": None if person else look, "asked": t}
            if person:
                item["person"] = person
            me["asked"] = t  # for Settings' Phones card: "asked four minutes ago"
            if look:  # it leads its row on this phone from now on
                me["led"] = {**(me.get("led") or {}), **{title: look for title, looks in ROWS if look in looks}}
            s["next"] += 1
            _insert(s, item)
            return item["id"]
        return self._change(go)

    def cancel(self, pid, rid):
        """Your own request, waiting or on; an admin can cancel anyone's. False if it's gone already."""
        def go(s, t):
            me = self._me(s, pid)
            for q in list(s["queue"]) + ([s["now"]] if s["now"] else []):
                if q["id"] == rid:
                    if q["phone"] != pid and not me["admin"]:
                        raise Refused(403, "You can only cancel your own.")
                    if s["now"] and s["now"]["id"] == rid:
                        s["now"] = None  # the next one goes on now
                    else:
                        s["queue"].remove(q)
                    return True
            return False
        return self._change(go)

    # ---- the admin's phone

    def stop(self, pid):
        def go(s, t):
            self._me(s, pid, admin=True)
            was = s["now"] is not None
            s["now"] = None
            return was
        return self._change(go)

    def order(self, pid, ids):
        """The queue in a new order: the same requests, rearranged."""
        def go(s, t):
            self._me(s, pid, admin=True)
            by = {q["id"]: q for q in s["queue"]}
            if sorted(by) != sorted(ids or []):
                raise Refused(409, "The queue changed while you were moving it. Have another go.")
            s["queue"] = [by[i] for i in ids]
            return True
        return self._change(go)

    def set_lasts(self, pid, seconds):
        def go(s, t):
            self._me(s, pid, admin=True)
            if seconds not in LASTS:
                raise Refused(400, "A request lasts half a minute, a minute, two or five.")
            s["lasts"] = seconds  # the look on now keeps its own end; the queue moves to the new length
            return True
        return self._change(go)

    def rest(self, pid, which):
        """Give it a rest (quarter, half, hour, tomorrow): the kids' phones can't ask and the
        queue is cleared, the look on now included. "off" ends a rest early."""
        def go(s, t):
            self._me(s, pid, admin=True)
            if which == "off":
                s["rest_until"] = None
                return None
            if which not in RESTS:
                raise Refused(400, "A rest is a quarter of an hour, half an hour, an hour or until tomorrow.")
            s["rest_until"], s["queue"], s["now"] = rest_until(which, t), [], None
            return s["rest_until"]
        return self._change(go)

    def set_on(self, pid, other, on):
        """Turn a phone off (its requests go) or back on, from an admin phone. Not an admin's: Remove is for that."""
        def go(s, t):
            self._me(s, pid, admin=True)
            return _turn(s, other, on)
        return self._change(go)

    # ---- Settings (through the listener's /pc calls)

    def phones(self):
        s = load(self.path)
        return [{"id": k, "name": p["name"], "admin": p["admin"], "on": p["on"], "joined": p.get("joined"),
                 "asked": p.get("asked")} for k, p in s["phones"].items()]

    def turn(self, other, on):
        """Settings' Turn Off and Turn On."""
        return self._change(lambda s, t: _turn(s, other, on))

    def remove(self, other):
        def go(s, t):
            if s["phones"].pop(other, None) is None:
                return False
            _drop(s, other)
            return True
        return self._change(go)
