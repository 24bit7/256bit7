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


def open_window(jar_path, ua_path=None, title="Sign In to Amazon Photos", log_path=None, every=2.0, on_done=None,
                hidden=False, give_up=None):
    """Create the window and the thread that watches its cookies. Works before
    webview.start() and from inside a running loop (the settings window's Sign In).
    on_done(saved) is called when the window closes, from the watching thread.

    Amazon sends a signed-in visitor to its Photos shop page, not the app, and a
    sign-in may never fire a page-loaded event. So the thread reads the cookies
    every couple of seconds, wherever the browser is, and saves as soon as the
    sign-in cookies are there. A log of what it saw (cookie names and page, never
    values) goes to log_path.

    hidden and give_up are the quiet sign-in's (session.py): the window never shows, and after
    give_up seconds without the sign-in cookies it closes, since Amazon wants a person.
    """
    import threading
    import time

    import webview  # here, so the tests and the screensaver never load it

    log = open(log_path, "a", encoding="utf-8") if log_path else None

    def note(msg):
        if log:
            try:
                log.write(time.strftime("%H:%M:%S ") + msg + chr(10))
                log.flush()
            except ValueError:  # closed: the window has gone and the thread is winding down
                pass

    window = webview.create_window(title, PHOTOS_URL, width=1100, height=820, hidden=hidden)
    state = {"saved": False, "stop": False}
    started = time.monotonic()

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
            if give_up and not state["saved"] and time.monotonic() - started > give_up:
                note("gave up: Amazon wants a person to sign in")
                try:
                    window.destroy()
                except Exception:
                    pass
                break
        if log:
            log.close()
        if on_done:
            on_done(state["saved"])

    def on_closed():
        state["stop"] = True
        note("window closed, saved=%s" % state["saved"])

    window.events.closed += on_closed
    threading.Thread(target=poll, daemon=True).start()
    note("window opening, out of sight" if hidden else "window opening")
    window.signin_state = state  # not .state: pywebview's Window has its own, and refuses a dict (9 Dec 2026)
    return window


def run(jar_path, profile_dir, ua_path=None, title="Sign In to Amazon Photos", log_path=None, every=2.0,
        hidden=False, give_up=None):
    """Open the window on its own and wait. Returns True if a signed-in jar was saved."""
    import webview

    Path(profile_dir).mkdir(parents=True, exist_ok=True)
    window = open_window(jar_path, ua_path, title, log_path, every, hidden=hidden, give_up=give_up)
    webview.start(private_mode=False, storage_path=str(profile_dir))
    window.signin_state["stop"] = True
    return window.signin_state["saved"]
