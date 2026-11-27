"""The effects page and the Effects card agree with settings.EFFECTS, and Prints is a short run in a mix."""
import re
from pathlib import Path

from settings import EFFECTS, clean, clean_flat

UI = Path(__file__).resolve().parent.parent / "ui"
SHOW = (UI / "effects.html").read_text(encoding="utf-8")
CARD = (UI / "settings.html").read_text(encoding="utf-8")


def test_thirteen_effects_and_the_new_nine_are_kept():
    new = ["wipe", "split", "clock", "zoom", "cube", "flip", "doors", "blinds", "checkerboard"]
    assert len(EFFECTS) == 13 and all(e in EFFECTS for e in new)
    assert clean_flat({"effects": new + ["shred"]})["effects"] == new  # an unknown one is dropped, the nine survive


def test_every_effect_has_a_renderer_a_style_and_a_tick():
    names = dict(re.findall(r"(\w+): '([\w-]+)'", SHOW[SHOW.index("const FX_NAMES"):SHOW.index("const SWITCH_EVERY")]))
    assert set(names) == set(EFFECTS)
    for e, cls in names.items():
        assert f".{cls} " in SHOW, f"no CSS for {e}"
        assert f'data-fx="{e}"' in CARD, f"no tick for {e}"
        assert f".{e} i" in CARD, f"no swatch for {e}"


def test_prints_runs_five_in_a_mix_then_cuts_to_another_effect():
    """Prints needs thirty photos to fill its table, so eight in a mix never showed it; Ben chose five and a hard cut."""
    assert "const PRINTS_IN_MIX = 5;" in SHOW
    assert "return fx === 'prints' ? PRINTS_IN_MIX : SWITCH_EVERY;" in SHOW
    assert "sinceSwitch >= runLength()" in SHOW
    assert "const others = list.filter(f => f !== fx);" in SHOW  # the next effect is never the one just run


def test_a_new_effect_every_photo_and_never_the_same_twice():
    """Eight photos per effect felt samey; Ben wants a random one each photo, never repeated, Prints still five (27 Nov 2026)."""
    assert "const SWITCH_EVERY = 1;" in SHOW
    assert "const PRINTS_IN_MIX = 5;" in SHOW


def test_the_cursor_is_nudged_so_webview_hides_it():
    """The page's cursor: none only applied once the mouse moved, so the arrow sat on screen all show."""
    import ctypes
    from show import Api, nudge_cursor

    class User32:
        def __init__(self):
            self.moves = []

        def SendInput(self, n, ref, size):
            dx = ctypes.cast(ref, ctypes.POINTER(ctypes.c_uint32 * 4)).contents[2]  # type, padding, then dx
            self.moves.append(ctypes.c_int32(dx).value)
            return n

    u = User32()
    assert nudge_cursor(u) is True
    assert u.moves == [1, -1]  # one pixel and back: far under the twenty four that ends the show
    assert hasattr(Api, "hide_cursor")
    start = SHOW[SHOW.index("async function startLive"):]
    assert "for (const ms of [0, 1500, 4000, 8000]) setTimeout(() => pywebview.api.hide_cursor(), ms);" in start  # 8 of the 24 pixels
    assert ".live { cursor: none; }" in SHOW


def test_settings_text_starts_at_eighty_percent_and_ctrl_wheel_keeps_it(tmp_path):
    """The settings text was too big; 80% to start, Ctrl and the wheel to change it, kept straight away."""
    from config import ConfigApi
    from settings import clean, load, save
    assert clean({})["text_size"] == 0.8
    assert clean({"text_size": 3})["text_size"] == 1.4 and clean({"text_size": 0.1})["text_size"] == 0.6
    assert clean({"text_size": "big"})["text_size"] == 0.8
    path = tmp_path / "settings.json"
    save({"hold": 12}, path)
    api = ConfigApi({"settings": path})
    assert api.text_size(1.1) == 1.1
    s = load(path)
    assert s["text_size"] == 1.1 and s["profiles"]["Home"]["hold"] == 12  # the rest of the settings untouched
    assert "html.live { zoom: var(--z, 1); }" in CARD and "calc(100vh / var(--z, 1))" in CARD
    assert "if (!e.ctrlKey || !document.body.classList.contains('live')) return;" in CARD
    assert "text_size: textSize };" in CARD  # OK keeps it too, rather than putting it back to the default
