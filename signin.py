r"""Sign In to Amazon Photos in a window of the app's own.

The window is a WebView2 browser with its own profile under cache\webview, so
the session Amazon issues it is separate from Chrome's. Ben signs in as normal
(password, any one-time code: the app never sees them). As soon as the page
comes back signed in, every amazon.co.uk cookie is written to cache\cookies.json
and the window closes. From then on only amazon.Amazon uses that session, and it
keeps the jar in step as Amazon rotates tokens.

Run it with `py cli.py signin`. The parts that don't need a window are pure
functions, so they're tested; the window itself is not.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

PHOTOS_URL = "https://www.amazon.co.uk/photos"
NEEDED = ("session-id", "ubid-acbuk", "at-acbuk")


def cookie_dict(simple_cookies):
    """pywebview gives a list of http.cookies.SimpleCookie, one morsel each. Flatten to {name: value}."""
    out = {}
    for sc in simple_cookies:
        for name, morsel in sc.items():
            out[name] = morsel.value
    return out


def is_signed_in(cookies):
    return all(cookies.get(k) for k in NEEDED)


def page_of(url):
    """The host and path of a URL, for the log: sign-in flows carry tokens in the query."""
    parts = urlsplit(url or "")
    return parts.netloc + parts.path


def save_jar(cookies, jar_path, user_agent=None, ua_path=None):
    jar_path = Path(jar_path)
    jar_path.parent.mkdir(parents=True, exist_ok=True)
    jar_path.write_text(json.dumps(cookies), encoding="utf-8")
    if user_agent and ua_path:
        Path(ua_path).write_text(user_agent, encoding="utf-8")


def run(jar_path, profile_dir, ua_path=None, title="Sign In to Amazon Photos", log_path=None, every=2.0):
    """Open the window and wait. Returns True if a signed-in jar was saved.

    A signed-in visitor is sent to Amazon's Photos shop page, not the app, and a
    sign-in may never fire a page-loaded event. So a thread reads the cookies every
    couple of seconds, wherever the browser is, and saves as soon as the sign-in
    cookies are there. A log of what it saw (cookie names and page, never values)
    goes to log_path.
    """
    import threading
    import time

    import webview  # here, so the tests and the screensaver never load it

    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    log = open(log_path, "a", encoding="utf-8") if log_path else None

    def note(msg):
        if log:
            try:
                log.write(time.strftime("%H:%M:%S ") + msg + chr(10))
                log.flush()
            except ValueError:  # closed: the window has gone and the thread is winding down
                pass

    window = webview.create_window(title, PHOTOS_URL, width=1100, height=820)
    state = {"saved": False, "stop": False}

    def check():
        cookies = cookie_dict(window.get_cookies())
        note(f"{page_of(window.get_current_url())}: " + ", ".join(sorted(cookies)))
        if not is_signed_in(cookies):
            return False
        try:
            ua = window.evaluate_js("navigator.userAgent")
        except Exception as e:
            note(f"no user agent: {e}")
            ua = None
        save_jar(cookies, jar_path, ua, ua_path)
        state["saved"] = True
        note("saved the jar, closing")
        window.destroy()
        return True

    def poll():
        while not state["stop"] and not state["saved"]:
            time.sleep(every)
            try:
                check()
            except Exception as e:
                note(f"check failed: {type(e).__name__}: {e}")

    def on_closed():
        state["stop"] = True
        note("window closed, saved=%s" % state["saved"])

    window.events.closed += on_closed
    threading.Thread(target=poll, daemon=True).start()
    note("window opening")
    webview.start(private_mode=False, storage_path=str(profile_dir))
    state["stop"] = True
    if log:
        log.close()
    return state["saved"]
