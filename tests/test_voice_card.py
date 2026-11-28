"""The Voice card's side (voice.py): start with Windows, the listener now, the address, the last request."""
import json
import subprocess
import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

import listen
import paths
import voice


class FakeReg:
    """Just enough of winreg: one Run key, held in a dict."""
    HKEY_CURRENT_USER, REG_SZ = "HKCU", 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, root, path):
        return self._Key()

    CreateKey = OpenKey

    def QueryValueEx(self, k, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, k, name, _, kind, value):
        self.values[name] = value

    def DeleteValue(self, k, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


def card_paths(tmp_path):
    return {"listen_pid": tmp_path / "listen.pid", "voice_last": tmp_path / "voice_last.json",
            "voice_key": tmp_path / "voice_key.txt",
            "listen_command": [r"C:\Photos\256bit7.exe", "/listen"]}


def test_the_listener_starts_from_the_exe_never_the_scr(monkeypatch):
    # Windows runs anything ending .scr as the screensaver, whatever comes after it
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(sys, "executable", r"C:\Photos\256bit7.scr")
    assert paths.listen_command() == [r"C:\Photos\256bit7.exe", "/listen"]


def test_start_with_windows_is_the_run_value():
    reg = FakeReg()
    assert not voice.login_on(reg)
    voice.set_login(True, [r"C:\My Photos\256bit7.exe", "/listen"], reg)
    assert voice.login_on(reg)
    assert reg.values[voice.RUN_NAME] == r'"C:\My Photos\256bit7.exe" /listen'
    voice.set_login(False, [], reg)
    voice.set_login(False, [], reg)  # twice is fine
    assert not voice.login_on(reg)


def test_ok_with_the_tick_on_starts_the_listener_unless_it_is_running(tmp_path):
    p, reg, started, killed = card_paths(tmp_path), FakeReg(), [], []
    popen = lambda cmd, **kw: started.append(cmd)
    voice.apply(True, p, reg, alive=lambda pid: True, popen=popen, kill=killed.append)
    assert voice.login_on(reg) and started == [[r"C:\Photos\256bit7.exe", "/listen"]]
    p["listen_pid"].write_text("4242")
    voice.apply(True, p, reg, alive=lambda pid: True, popen=popen, kill=killed.append)
    assert len(started) == 1, "one listener at a time"
    voice.apply(False, p, reg, alive=lambda pid: True, popen=popen, kill=killed.append)
    assert not voice.login_on(reg) and killed == [4242]


def test_a_stale_pid_is_not_a_running_listener(tmp_path):
    (tmp_path / "listen.pid").write_text("4242")
    assert voice.running(tmp_path / "listen.pid", alive=lambda pid: False) is None
    assert voice.running(tmp_path / "nothing.pid", alive=lambda pid: True) is None


def test_the_last_request_reads_back_as_the_card_says_it(tmp_path):
    path = tmp_path / "voice_last.json"
    at = datetime(2026, 11, 27, 19, 4).timestamp()
    assert voice.last_asked(path) is None
    listen.note_asked(path, {"intent": "show", "value": "Evie "}, now=at)
    assert voice.last_asked(path, datetime(2026, 11, 27, 21, 0)) == "show Evie, today at 19:04"
    listen.note_asked(path, {"intent": "who", "value": ""}, now=at)
    assert voice.last_asked(path, datetime(2026, 11, 28, 8, 0)) == "who's this, yesterday at 19:04"


def test_every_request_is_noted(tmp_path, monkeypatch):
    import photos
    monkeypatch.setattr(photos, "Library", lambda *a: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(listen, "respond", lambda body, s, lib, shows: ("started", "Showing Evie."))
    handle = listen.handler(None, lambda m: None, settings_path=tmp_path / "settings.json",
                            last_path=tmp_path / "voice_last.json")
    handle({"intent": "show", "value": "Evie"})
    assert json.loads((tmp_path / "voice_last.json").read_text())["heard"] == "show Evie"


def tailscale(status=None, funnel=None, missing=False):
    def run(cmd, **kw):
        if missing:
            raise FileNotFoundError(cmd[0])
        out = status if cmd[1] == "status" else funnel
        return subprocess.CompletedProcess(cmd, 0 if out is not None else 1, json.dumps(out or {}), "")
    return run


ME = {"Self": {"DNSName": "mediaserver.tail1234.ts.net."}}
HOST = "mediaserver.tail1234.ts.net:443"
FUNNEL = {"Web": {HOST: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:52180"},
                                      "/256bit7": {"Proxy": "http://127.0.0.1:52190"}}}},
          "AllowFunnel": {HOST: True}}


def test_the_address_comes_from_tailscale():
    assert voice.address(tailscale(ME, FUNNEL)) == ("https://mediaserver.tail1234.ts.net/256bit7", None)


def test_no_tailscale_or_no_funnel_path_says_so():
    assert voice.address(tailscale(missing=True)) == (None, voice.NO_TAILSCALE)
    only_24bit7 = {"Web": {HOST: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:52180"}}}}, "AllowFunnel": {HOST: True}}
    assert voice.address(tailscale(ME, only_24bit7)) == ("https://mediaserver.tail1234.ts.net/256bit7", voice.NO_FUNNEL)
    served_not_funnelled = dict(FUNNEL, AllowFunnel={})
    assert voice.address(tailscale(ME, served_not_funnelled))[1] == voice.NO_FUNNEL


def test_copy_hands_clip_the_text_and_nothing_before_it():
    """28 Nov 2026: a byte-order mark in front reached the clipboard, and pasted into the
    Alexa console it put an invisible character ahead of the key, so every request was refused."""
    got = []
    voice.copy("k7Qm2xVb9pLr4tYw", run=lambda cmd, **kw: got.append((cmd, kw["input"])))
    assert got == [(["clip"], b"k7Qm2xVb9pLr4tYw")]


def test_the_settings_window_loads_even_when_voice_cannot_be_read(tmp_path, monkeypatch):
    import config

    def broken(p):
        raise OSError("no registry")
    monkeypatch.setattr(voice, "status", broken)
    api = config.ConfigApi(card_paths(tmp_path))
    assert api._voice() is None


def test_the_key_on_the_card_is_the_listeners(tmp_path):
    import config
    api = config.ConfigApi(card_paths(tmp_path))
    key = api.voice_key()
    assert key and listen.ensure_key(tmp_path / "voice_key.txt") == key
