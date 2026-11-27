"""The effects page and the Effects card agree with settings.EFFECTS, and Prints is a short run in a mix."""
import re
from pathlib import Path

from settings import EFFECTS, clean

UI = Path(__file__).resolve().parent.parent / "ui"
SHOW = (UI / "effects.html").read_text(encoding="utf-8")
CARD = (UI / "settings.html").read_text(encoding="utf-8")


def test_thirteen_effects_and_the_new_nine_are_kept():
    new = ["wipe", "split", "clock", "zoom", "cube", "flip", "doors", "blinds", "checkerboard"]
    assert len(EFFECTS) == 13 and all(e in EFFECTS for e in new)
    assert clean({"effects": new + ["shred"]})["effects"] == new  # an unknown one is dropped, the nine survive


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
