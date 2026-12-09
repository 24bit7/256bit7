"""signin.py's windowless parts: flattening cookies, knowing when we're in, saving the jar."""
import json
from http.cookies import SimpleCookie

from amazon import Amazon, load_cookies
from signin import cookie_dict, is_signed_in, page_of, save_jar


def simple(name, value):
    sc = SimpleCookie()
    sc[name] = value
    return sc


def test_cookie_dict_flattens_pywebview_cookies():
    got = cookie_dict([simple("session-id", "1"), simple("at-acbuk", "Atza|x"), simple("x-acbuk", "y")])
    assert got == {"session-id": "1", "at-acbuk": "Atza|x", "x-acbuk": "y"}


def test_signed_in_needs_all_three():
    assert not is_signed_in({"session-id": "1", "ubid-acbuk": "2"})
    assert not is_signed_in({"session-id": "1", "ubid-acbuk": "2", "at-acbuk": ""})
    assert is_signed_in({"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3", "session-token": "t"})


def test_log_shows_the_page_but_not_the_query():
    assert page_of("https://www.amazon.co.uk/ap/mfa?ie=UTF8&arb=f796d07b") == "www.amazon.co.uk/ap/mfa"
    assert page_of(None) == ""


def test_signed_in_counts_on_any_page():
    """Amazon sends a signed-in visitor to its Photos shop page, not the app, so the page can't be the test."""
    assert is_signed_in({"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3"})


def test_saved_jar_is_what_amazon_loads(tmp_path):
    jar = tmp_path / "cookies.json"
    ua = tmp_path / "ua.txt"
    cookies = {"session-id": "1", "ubid-acbuk": "2", "at-acbuk": "3", "session-token": "t"}
    save_jar(cookies, jar, "Mozilla/5.0 Edge", ua)
    assert json.loads(jar.read_text()) == cookies
    assert load_cookies(tmp_path / ".env", jar) == cookies  # no .env at all is fine
    am = Amazon.from_files(tmp_path / ".env", jar, ua_path=ua)
    assert am.client.headers["user-agent"] == "Mozilla/5.0 Edge"
    assert am.client.headers["x-amzn-sessionid"] == "1"


def test_the_window_keeps_its_watch_where_pywebview_lets_it(monkeypatch, tmp_path):
    """9 Dec 2026: the window was given .state, which pywebview's Window has as its own property and
    refuses a dict for, so `py cli.py signin` and the quiet sign-in failed before the window opened."""
    import sys
    import types

    class Window:
        def __init__(self):
            self.events = types.SimpleNamespace(closed=_Hook())
            self.hidden = None

        @property
        def state(self):
            return None

        @state.setter
        def state(self, value):
            raise TypeError("State must be an instance of State class")

    class _Hook:
        def __iadd__(self, f):
            return self

    made = []

    def create_window(title, url, width=0, height=0, hidden=False):
        w = Window()
        w.hidden = hidden
        made.append(w)
        return w
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(create_window=create_window))
    import signin
    w = signin.open_window(tmp_path / "jar.json", every=60, hidden=True, give_up=5)
    w.signin_state["stop"] = True
    assert w is made[0] and w.hidden is True and w.signin_state["saved"] is False
