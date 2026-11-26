"""main.py: Windows' screensaver switches."""
from main import mode


def test_windows_switches():
    assert mode(["x.scr", "/s"]) == "show"
    assert mode(["x.scr", "/S"]) == "show"
    assert mode(["x.scr", "-s"]) == "show"
    assert mode(["x.scr", "/c"]) == "config"
    assert mode(["x.scr", "/c:65842"]) == "config"
    assert mode(["x.scr"]) == "config"  # double-clicked
    assert mode(["x.scr", "/p", "65842"]) == "preview"
