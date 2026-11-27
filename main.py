r"""256bit7.scr: what Windows runs.

Windows starts a screensaver with a switch: /s to run the show, /c (or /c:hwnd)
to open its settings, /p hwnd to draw a preview in the little monitor in the
Screen Saver Settings dialog. Double-clicking the file, or anything else that
goes through the shell, runs it with /S whatever you meant; right-click >
Configure is how a person reaches the settings. No switch at all means settings.
We run the show, open the settings, and skip the preview: drawing into Windows'
thumbnail needs a window handle dance for a picture nobody looks at.
"""
import sys
import time

import paths


def mode(argv):
    arg = (argv[1] if len(argv) > 1 else "").strip().lower().lstrip("/-")
    if arg.startswith("s"):
        return "show"
    if arg.startswith("p"):
        return "preview"
    return "config"


def log(msg):
    paths.CACHE.mkdir(parents=True, exist_ok=True)
    with open(paths.SHOW_LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + chr(10))


def main(argv):
    m = mode(argv)
    if m == "preview":
        return 0
    try:
        if m == "show":
            import settings
            import show
            from cli import amazon
            # Windows passes /s alone; Preview (and, later, Alexa) add a profile's name after it
            show.run(settings.load(paths.SETTINGS), paths.DB, paths.PHOTOS, amazon, log=log,
                     profile=" ".join(argv[2:]) or None)
        else:
            import config
            config.run(paths.config_paths(), log=log)
    except Exception as e:
        log(f"{m} failed: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
