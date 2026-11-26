"""Clock hook for Claude Code.

Runs on every message Ben sends. Prints one line saying what time it is,
how long since his last message, whether this is the first message of the
session, and how long since the last commit. Claude reads the line and
decides what to do with it; the rules live in CLAUDE.md.

It never reads the message itself, and it never fails loudly: on any
error it prints nothing and exits 0.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime

# Kept in .claude beside this script, so a session started in a subfolder (mockups) shares it
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "clock_state.json")


def humanise(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return "under a minute"
    units = [("day", 86400), ("hour", 3600), ("minute", 60)]
    parts = []
    for name, size in units:
        n, seconds = divmod(seconds, size)
        if n:
            parts.append(f"{n} {name}{'' if n == 1 else 's'}")
        if len(parts) == 2:
            break
    return " and ".join(parts)


def time_of_day(hour):
    if hour < 5:
        return "the small hours"
    if hour < 12:
        return "morning"
    if hour < 17:
        return "afternoon"
    if hour < 22:
        return "evening"
    return "late night"


def last_commit_age(now):
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        return humanise(now - int(out)) if out else None
    except Exception:
        return None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    cwd = payload.get("cwd")
    if cwd and os.path.isdir(cwd):
        os.chdir(cwd)
    session = payload.get("session_id") or ""
    now = time.time()

    state = {}
    try:
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    except Exception:
        pass

    first_of_session = state.get("session_id") != session
    last = state.get("last_ts")

    stamp = datetime.fromtimestamp(now)
    bits = [f"Clock: {stamp.strftime('%A %d %B %Y, %H:%M')} ({time_of_day(stamp.hour)})."]
    if first_of_session:
        bits.append("First message of this session.")
    if last:
        bits.append(f"Ben's last message was {humanise(now - last)} ago.")
    else:
        bits.append("No record of an earlier message on this PC.")
    commit = last_commit_age(now)
    if commit:
        bits.append(f"Last commit {commit} ago.")
    print(" ".join(bits))

    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump({"last_ts": now, "session_id": session}, f)
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
