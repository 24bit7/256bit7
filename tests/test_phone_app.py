"""Photo Box, the phone app (android/, 1 Dec 2026). Its unit tests read a state the listener sent
(android/app/src/test/resources/state.json); this checks the listener still sends exactly that, so a
change to the state on the PC side fails here until the app's sample, and the app, catch up."""
import json
from pathlib import Path

import listen
from jukebox import Jukebox

ROOT = Path(__file__).resolve().parent.parent


def test_the_apps_sample_state_is_what_the_listener_sends(tmp_path):
    box = Jukebox(tmp_path / "jukebox.json", lambda: 1_796_000_000.0)
    app = listen.app_handler(box, "pc-key", people=lambda: ["Evie", "Max"])
    _, joined = app("POST", "/app/join", {}, {"code": box.new_code()["code"], "name": "Evie"})
    other, _ = box.join(box.new_code()["code"], "Max")
    hdr = {"X-256bit7-Phone": joined["phone"]}
    app("POST", "/app/ask", {"X-256bit7-Phone": other}, {"look": "Dog"})
    app("POST", "/app/ask", hdr, {"look": "Speech Bubble"})
    code, got = app("GET", "/app/state", hdr, {})
    sample = json.loads((ROOT / "android/app/src/test/resources/state.json").read_text(encoding="utf-8"))
    assert code == 200 and got == sample, "the state changed: rewrite the app's sample and check ReadTest.kt"


def test_the_app_reads_the_join_code_the_way_settings_writes_it():
    import phones
    kt = (ROOT / "android/app/src/main/java/io/github/twentyfourbit7/photobox/Box.kt").read_text(encoding="utf-8")
    assert phones.join_text("https://box.example/256bit7", "abc") == "https://box.example/256bit7#join=abc"
    assert '"#join="' in kt and f'"{listen.PREFIX[1:]}' not in kt, "the app takes the address from the code, not its own"
