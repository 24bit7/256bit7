r"""The Voice card's side of the photo box skill (Ben, 27 Nov 2026, mock-up ui\mock_voice.html).

Listen for Alexa is one tick, the same in every profile. It isn't kept in settings.json: it is
the Windows Run value that starts the listener at login (256bit7.exe /listen), so what the card
shows is what Windows will do. OK applies it: on, the value is written and the listener started
if it isn't running; off, the value goes and the running listener is stopped.

The card also shows the address to paste into the skill, from Tailscale itself (this PC's name,
with /256bit7 on the end) and whether the Funnel passes that path here, the key, and the last
thing Alexa asked.
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path

import listen

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "256bit7 listener"
DETACHED = 0x00000008  # DETACHED_PROCESS: the listener outlives the settings window
TAILSCALE = (r"C:\Program Files\Tailscale\tailscale.exe", "tailscale")
NO_TAILSCALE = "Tailscale isn't on this PC, so Alexa can't reach it. The README says how to set it up."
NO_FUNNEL = "Tailscale Funnel isn't passing /256bit7 to this PC yet. The README says how."


def _winreg():
    import winreg
    return winreg


def login_on(winreg=None):
    """True when Windows starts the listener at login."""
    w = winreg or _winreg()
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY) as k:
            return bool(w.QueryValueEx(k, RUN_NAME)[0])
    except OSError:
        return False


def set_login(on, command, winreg=None):
    w = winreg or _winreg()
    with w.CreateKey(w.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            w.SetValueEx(k, RUN_NAME, 0, w.REG_SZ, subprocess.list2cmdline([str(c) for c in command]))
        else:
            try:
                w.DeleteValue(k, RUN_NAME)
            except OSError:
                pass


def running(pid_path, alive=listen.alive):
    """The listener's process id when it is running, else None."""
    try:
        pid = int(Path(pid_path).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return pid if alive(pid) else None


def start(command, popen=subprocess.Popen):
    popen([str(c) for c in command], creationflags=DETACHED | listen.NO_WINDOW, close_fds=True)


def stop(pid_path, alive=listen.alive, kill=listen.kill):
    pid = running(pid_path, alive)
    if pid:
        kill(pid)
    return bool(pid)


def last_asked(path, now=None):
    """'show Evie, today at 19:04', or None when Alexa hasn't asked anything yet."""
    try:
        note = json.loads(Path(path).read_text(encoding="utf-8"))
        heard, at = str(note["heard"]), datetime.fromtimestamp(float(note["at"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    from config import when
    return f"{heard}, {when(at, now)}"


def _tailscale(args, run=subprocess.run):
    for exe in TAILSCALE:
        try:
            out = run([exe] + list(args), capture_output=True, text=True, timeout=5,
                      creationflags=listen.NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0:
            return json.loads(out.stdout or "{}")
    return None


def address(run=subprocess.run):
    """(the address for the skill, or None; what's wrong, or None)."""
    try:
        me = _tailscale(["status", "--json"], run)
    except ValueError:
        me = None
    name = ((me or {}).get("Self") or {}).get("DNSName", "").rstrip(".")
    if not name:
        return None, NO_TAILSCALE
    url = f"https://{name}{listen.PREFIX}"
    try:
        funnel = _tailscale(["funnel", "status", "--json"], run) or {}
    except ValueError:
        funnel = {}
    for host, web in (funnel.get("Web") or {}).items():
        handler = (web.get("Handlers") or {}).get(listen.PREFIX) or {}
        if host.split(":")[0] == name and str(listen.PORT) in str(handler.get("Proxy", "")) \
                and (funnel.get("AllowFunnel") or {}).get(host):
            return url, None
    return url, NO_FUNNEL


def status(p, now=None, run=subprocess.run, winreg=None, alive=listen.alive):
    """What the Voice card shows. `p` is config_paths()."""
    url, problem = address(run)
    return {"on": login_on(winreg), "listening": running(p["listen_pid"], alive) is not None,
            "last": last_asked(p["voice_last"], now), "address": url, "problem": problem}


def apply(on, p, winreg=None, alive=listen.alive, popen=subprocess.Popen, kill=listen.kill):
    """OK on the settings page: start with Windows or not, and start or stop the listener now."""
    set_login(on, p["listen_command"], winreg)
    if on and running(p["listen_pid"], alive) is None:
        start(p["listen_command"], popen)
    elif not on:
        stop(p["listen_pid"], alive, kill)
    return True


def copy(text, run=subprocess.run):
    """Text onto the clipboard, for the card's Copy buttons. Plain bytes: the address and the key are
    always plain letters, digits and punctuation, and clip keeps a byte-order mark as a character."""
    run(["clip"], input=str(text).encode("ascii", "ignore"), creationflags=listen.NO_WINDOW, check=False)
    return True
