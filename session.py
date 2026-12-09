r"""Keeping 256bit7 signed in to Amazon (Ben, 9 Dec 2026).

The show's own copy of the sign-in (cache\cookies.json) went dead on 29 Nov, under a day after
Ben signed in, and the show ran on its cached photos for ten days without anyone knowing. Yet
Amazon still knew the sign-in window's browser: Sign In got fresh cookies in four seconds, no
password typed. So when Amazon turns the show away, 256bit7 does what that button press did, out
of sight: `256bit7.exe /renew` opens the sign-in window hidden, takes the cookies if Amazon hands
them over, and gives up quietly if Amazon wants a person. Only then does Settings say, in amber,
that Amazon signed 256bit7 out and since when.

cache\session.json keeps:
  out_since    when Amazon first turned this sign-in away, and the jar's mtime then
  rejected     the jar's mtime when Amazon last said 401 to it (the cookies are all there, but dead)
  renew_tried  when the quiet sign-in last ran, so a sign-in Amazon wants a password for isn't
               tried again every five minutes

A newer jar (Sign In, a quiet sign-in, or a show saving Amazon's rotated tokens) clears both
marks by itself, since they only hold for the jar they were made against.
"""
import json
import os
import subprocess
import time
from pathlib import Path

from amazon import AuthError

RENEW_EVERY = 6 * 3600  # a quiet sign-in that failed isn't tried again for six hours
GIVE_UP = 45  # seconds the quiet sign-in waits for Amazon before deciding it wants a person


def _mtime(path):
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return None


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def rejected(path, jar_path):
    """Amazon said 401 to this jar: its cookies are all there, but dead."""
    data = load(path)
    data["rejected"] = _mtime(jar_path)
    _save(path, data)


def is_rejected(path, jar_path):
    m = load(path).get("rejected")
    return m is not None and m == _mtime(jar_path)


def signed_out(path, jar_path, now=None):
    """Note when Amazon first turned this jar away, if not noted already."""
    data = load(path)
    m = _mtime(jar_path)
    out = data.get("out_since")
    if not out or out.get("jar") != m:
        data["out_since"] = {"at": now or time.time(), "jar": m}
        _save(path, data)


def out_since(path, jar_path):
    """When Amazon signed 256bit7 out (seconds since 1970), or None while the sign-in holds.
    A jar saved since then means someone, or the quiet sign-in, got back in."""
    out = load(path).get("out_since")
    if not out or out.get("jar") != _mtime(jar_path):
        return None
    return out.get("at")


def may_renew(path, now=None):
    """True, and noted, unless the quiet sign-in ran in the last six hours."""
    now = now or time.time()
    data = load(path)
    if now - (data.get("renew_tried") or 0) < RENEW_EVERY:
        return False
    data["renew_tried"] = now
    _save(path, data)
    return True


def renew(command, popen=subprocess.Popen):
    """Start the quiet sign-in in its own process (the sign-in window's browser profile needs a
    fresh one) and don't wait: the show goes on with its cached photos, and its next try at Amazon,
    five minutes on, finds the new jar. The process outlives a show that ends meanwhile."""
    try:
        popen(command)
        return True
    except OSError:
        return False


def opener(open_amazon, renew_now, path, jar_path, log=None, clock=time.time):
    """open_amazon, kept signed in. A jar Amazon has turned away (cookies missing, or a 401 since)
    is noted for Settings and starts the quiet sign-in, at most every six hours; the AuthError goes
    on to the show, which runs offline until the new jar is there. A new jar clears the note."""
    def note(msg):
        if log:
            log(msg)

    def watched(am):
        am.on_rejected = lambda: rejected(path, jar_path)
        am.log = log
        return am

    def open_():
        try:
            if is_rejected(path, jar_path):
                raise AuthError("Amazon no longer accepts these cookies.")
            return watched(open_amazon())
        except AuthError as e:
            signed_out(path, jar_path, clock())
            if may_renew(path, clock()) and renew_now():
                note(f"Amazon turned 256bit7 away ({e}), so signing in again out of sight")
            raise
    return open_
