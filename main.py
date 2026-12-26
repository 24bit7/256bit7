r"""256bit7.scr: what Windows runs.

Windows starts a screensaver with a switch: /s to run the show, /c (or /c:hwnd)
to open its settings, /p hwnd to draw a preview in the little monitor in the
Screen Saver Settings dialog. Double-clicking the file, or anything else that
goes through the shell, runs it with /S whatever you meant; right-click >
Configure is how a person reaches the settings. No switch at all means settings.
We run the show, open the settings, and skip the preview: drawing into Windows'
thumbnail needs a window handle dance for a picture nobody looks at.
"""
import os
import sys
import time

import paths


def mode(argv):
    arg = (argv[1] if len(argv) > 1 else "").strip().lower().lstrip("/-")
    if arg.startswith("s"):
        return "show"
    if arg == "listen":
        return "listen"
    if arg == "renew":
        return "renew"
    if arg.startswith("p"):
        return "preview"
    return "config"


def show_args(rest):
    """What follows /s: --who Name (as often as needed), --rule Name and --voice from the listener;
    any other words are a profile's name, as Preview passes it."""
    out, words, it = {"profile": None, "who": [], "rule_name": None, "voice": False, "until": None}, [], iter(rest)
    for a in it:
        if a == "--who":
            name = next(it, "").strip()
            if name:
                out["who"].append(name)
        elif a == "--rule":
            out["rule_name"] = next(it, "").strip() or None
        elif a == "--voice":
            out["voice"] = True
        elif a == "--until":
            try:
                out["until"] = float(next(it, ""))
            except ValueError:
                pass
        else:
            words.append(a)
    out["profile"] = " ".join(words).strip() or None
    return out


def with_asked(args, now=None):
    """A show that names nothing (Windows' own, or "open photo box") shows what Alexa was asked for
    while that lasts (asked.py), and ends when it's up."""
    if args["profile"] or args["who"] or args["rule_name"]:
        return args
    import asked
    data = asked.current(paths.ASKED, now)
    if not data:
        return args
    until = min(args["until"] or data["until"], data["until"])
    return {**args, **asked.show_args(data), "until": until}


_mutex = []  # held for the life of the process


def first_show(kernel32=None):
    """True unless another show holds the mutex. Windows starts its screensaver after five idle
    minutes even over a show Alexa started (nobody touches anything while watching), so a plain /s
    steps aside rather than replace it."""
    try:
        import ctypes
        k = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
        handle = k.CreateMutexW(None, False, "Local\\256bit7-show")
        err = k.GetLastError() if kernel32 is not None else ctypes.get_last_error()
        _mutex.append(handle)
        return err != 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def log(msg):
    paths.CACHE.mkdir(parents=True, exist_ok=True)
    with open(paths.SHOW_LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + chr(10))


def own_screen(log):
    """The TV at 1080p sixty for the show (show.smooth_screen): what puts it back, or None."""
    import show
    return show.smooth_screen(log=log)


def main(argv):
    m = mode(argv)
    if m == "preview":
        return 0
    try:
        if m == "show":
            # Windows passes /s alone; Preview adds a profile's name after it, the listener what Alexa heard
            rest = argv[2:]
            import show
            inside = os.environ.pop(show.INSIDE, None) == "1"  # started again by the show below
            if not inside and not first_show() and not rest:
                log("a show is on already, so Windows' screensaver steps aside")
                return 0
            back = None if inside else own_screen(log)
            if back:  # the show itself runs in a process started after the switch (show.in_fresh_process)
                try:
                    return show.in_fresh_process(argv)
                finally:
                    back()
            import session
            import settings
            from cli import amazon
            kept = session.opener(amazon, lambda: session.renew(paths.renew_command()), paths.SESSION, paths.JAR, log=log)
            show.run(settings.load(paths.SETTINGS), paths.DB, paths.PHOTOS, kept, log=log, **with_asked(show_args(rest)))
        elif m == "renew":  # the quiet sign-in (session.py): 0 if Amazon handed over a signed-in jar
            import session
            import signin
            ok = signin.run(paths.JAR, paths.PROFILE, paths.UA, log_path=paths.SIGNIN_LOG, hidden=True,
                            give_up=session.GIVE_UP)
            log("signed in again out of sight" if ok else
                "the quiet sign-in didn't get back in: Amazon wants Sign In and Refresh in Settings")
            return 0 if ok else 1
        elif m == "listen":
            import listen
            return listen.run(log=listen.file_log(paths.LISTEN_LOG))
        else:
            import config
            config.run(paths.config_paths(), log=log)
    except Exception as e:
        log(f"{m} failed: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
