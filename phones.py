"""The Phones card's side: the kids' jukebox phones, as Settings sees them (28 Nov 2026).

The listener owns the phones (jukebox.py writes cache\\jukebox.json), so Settings asks it over
127.0.0.1 with its own key (cache\\pc_key.txt), never touching the file. Add a Phone gets a
one-time code from the listener and shows it as a QR picture holding the Funnel address and the
code after a #, so a phone camera that opens it as a web page never sends the code anywhere.
Turn Off, Turn On and Remove take effect at once: they aren't settings, so OK and Cancel don't
come into it.
"""
import json
import time
import urllib.error
import urllib.request

import listen
import voice

NOT_LISTENING = "Turn on Listen for Alexa first. The phones ask through the same listener."
NO_ADDRESS = "The phones need the Funnel address, as Alexa does. The Voice card says what's missing."

WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
         "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}


def words(n):
    """1 to 59 in words, as the card's text has numbers: "four", "twenty three"."""
    if n < 20:
        return WORDS[n]
    tens, ones = divmod(n, 10)
    return TENS[tens] + (" " + WORDS[ones] if ones else "")


def ago(then, now=None):
    """"just now", "four minutes ago", "an hour ago", "yesterday", "three days ago", "on 3 March"."""
    now = now or time.time()
    s = max(0, now - then)
    if s < 60:
        return "just now"
    if s < 3600:
        m = int(s // 60)
        return "a minute ago" if m == 1 else f"{words(m)} minutes ago"
    if s < 86400:
        h = int(s // 3600)
        return "an hour ago" if h == 1 else f"{words(h)} hours ago"
    days = int(s // 86400)
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{words(days)} days ago"
    t = time.localtime(then)
    return f"on {t.tm_mday} {time.strftime('%B', t)}"


def call(p, method, path, body=None, port=listen.PORT, timeout=5):
    """(status, reply) from the listener's /pc calls. OSError when it isn't running."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                 headers={"X-256bit7-Key": listen.ensure_key(p["pc_key"]),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def card(p, now=None, call=call):
    """What the card shows: {"listening", "phones": [{id, name, admin, on, when}]}, the kids'
    phones by name and the grown-ups' after them."""
    try:
        code, got = call(p, "GET", "/pc/phones")
    except OSError:
        return {"listening": False, "phones": [], "problem": NOT_LISTENING}
    if code != 200:
        return {"listening": False, "phones": [], "problem": got.get("error") or NOT_LISTENING}
    rows = []
    for ph in sorted(got.get("phones") or [], key=lambda x: (x["admin"], x["name"].lower())):
        when = f"asked {ago(ph['asked'], now)}" if ph.get("asked") else \
            (f"joined {ago(ph['joined'], now)}, nothing asked yet" if ph.get("joined") else "nothing asked yet")
        rows.append({"id": ph["id"], "name": ph["name"], "admin": ph["admin"], "on": ph["on"], "when": when})
    return {"listening": True, "phones": rows, "problem": None}


def join_text(address, code):
    """What the QR holds: the Funnel address, then the code after a # (never sent by a browser)."""
    return f"{address}#join={code}"


def qr_svg(text):
    """The QR picture as an SVG tag, dark on white with a quiet edge, sized by the page."""
    import segno
    return segno.make(text, error="m").svg_inline(scale=1, border=2, dark="#1b1d22", light="#ffffff",
                                                  omitsize=True)


def new_code(p, admin=False, call=call, address=voice.address):
    """Add a Phone or Add an Admin: {"svg", "until", "admin"}, or {"error"}."""
    url, _problem = address()
    if not url:
        return {"error": NO_ADDRESS}
    try:
        code, got = call(p, "POST", "/pc/code", {"admin": bool(admin)})
    except OSError:
        return {"error": NOT_LISTENING}
    if code != 200:
        return {"error": got.get("error") or NOT_LISTENING}
    return {"svg": qr_svg(join_text(url, got["code"])), "until": got["until"], "admin": got["admin"]}


def turn(p, phone, on, call=call):
    """Turn Off or Turn On; the card again, or {"error"}."""
    return _then_card(p, call, "/pc/phone", {"id": phone, "on": bool(on)})


def remove(p, phone, call=call):
    return _then_card(p, call, "/pc/remove", {"id": phone})


def _then_card(p, call, path, body):
    try:
        code, got = call(p, "POST", path, body)
    except OSError:
        return {"listening": False, "phones": [], "problem": NOT_LISTENING}
    out = card(p, call=call)
    if code != 200:
        out["error"] = got.get("error") or "That didn't work."
    return out
