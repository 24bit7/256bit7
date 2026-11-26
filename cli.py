r"""Stage-one command line, until there's a window.

  py cli.py refresh          walk Amazon and bring the index up to date
  py cli.py stats            what the index holds: counts, years, people, tags
  py cli.py fetch [n]        pick n photos (default 5) and cache screen-sized copies
  py cli.py groups           what Amazon itself has grouped (people, things, places)
  py cli.py signin           open the Sign In window; saves the cookies when you're in

Cookies come from cache\cookies.json (saved after each run) or .env, whichever is newer.
"""
import sys
from collections import Counter
from pathlib import Path

from amazon import Amazon, AmazonError, AuthError
from photos import Library

HERE = Path(__file__).parent
CACHE = HERE / "cache"
ENV = HERE / ".env"
JAR = CACHE / "cookies.json"
UA = CACHE / "user_agent.txt"
PROFILE = CACHE / "webview"
DB = CACHE / "256bit7.db"
PHOTOS = CACHE / "photos"


def open_amazon():
    try:
        return Amazon.from_files(ENV, JAR, ua_path=UA)
    except AuthError as e:
        sys.exit(f"{e}\nFill in .env (see .env.example) and try again.")


def cmd_refresh(lib):
    with open_amazon() as am:
        def progress(done, total):
            print(f"\r  {done} of {total}", end="", flush=True)

        def label_progress(field, match, i, of):
            print(f"\r  tags and faces: {i} of {of} groups ({match})".ljust(70), end="", flush=True)
        seen, new, gone = lib.refresh(am, progress=progress, label_progress=label_progress)
    print(f"\n{seen} photos seen, {new} new, {gone} gone. Index holds {lib.count()}.")


def cmd_stats(lib):
    photos = lib.all()
    print(f"{len(photos)} photos in the index, refreshed {lib.refreshed() or 'never'}.")
    years = Counter(p.date.year if p.date else "undated" for p in photos)
    print("By year: " + ", ".join(f"{y}: {n}" for y, n in sorted(years.items(), key=lambda kv: str(kv[0]))))
    portrait = sum(1 for p in photos if p.portrait)
    print(f"{portrait} portrait, {len(photos) - portrait} landscape.")
    people = lib.people()
    print("People: " + (", ".join(f"{n} ({c})" for n, c in people[:15]) if people else "none yet"))
    tags = lib.tags()
    print("Tags: " + (", ".join(f"{n} ({c})" for n, c in tags[:15]) if tags else "none yet"))
    print(f"Cache: {lib.cache_bytes() / 1_000_000:.0f} MB in {len(list(PHOTOS.glob('*.jpg')))} files.")


def cmd_fetch(lib, n=5):
    with open_amazon() as am:
        for p in lib.pick(n):
            path = lib.path(p, am)
            lib.mark_shown(p)
            print(f"  {p.name:36.36} {p.taken or 'undated':10.10} {path.stat().st_size // 1024:4d} KB  {'portrait' if p.portrait else 'landscape'}")
    print(f"Cache: {lib.cache_bytes() / 1_000_000:.0f} MB.")


def cmd_groups(lib):
    with open_amazon() as am:
        groups = am.groups()
    for k in ("people", "allPeople", "things", "location", "time", "familyMembers", "type"):
        v = groups.get(k, [])
        names = ", ".join(f"{x.get('match')} ({x.get('count')})" for x in v[:15] if isinstance(x, dict))
        print(f"{k}: {len(v)}" + (f": {names}" if names else ""))


def cmd_signin():
    import signin
    if signin.run(JAR, PROFILE, UA, log_path=CACHE / "signin.log"):
        print("Signed in. Cookies saved; the window closed itself.")
        return 0
    print("The window closed before Amazon signed you in. Nothing saved. See cache/signin.log.")
    return 1


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "stats"
    if cmd == "signin":
        return cmd_signin()
    lib = Library(DB, PHOTOS)
    try:
        if cmd == "refresh":
            cmd_refresh(lib)
        elif cmd == "stats":
            cmd_stats(lib)
        elif cmd == "fetch":
            cmd_fetch(lib, int(argv[2]) if len(argv) > 2 else 5)
        elif cmd == "groups":
            cmd_groups(lib)
        else:
            print(__doc__)
            return 2
    except AuthError as e:
        print(e)
        return 1
    except AmazonError as e:
        print(f"Amazon trouble: {e}")
        return 1
    finally:
        lib.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
