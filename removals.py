r"""Photos to take off Amazon by hand: Delete in the show marks the one on screen, and `Photos to Remove.csv`
in Documents lists them (Ben, 31 Dec 2026). 256bit7 only reads from Amazon, so it never deletes one itself.

A marked photo stays out of the show. The mark is kept in the index (photos.py: `marked`, when, and `listed`,
whether the list has it yet) and the list is written from there, so the two are brought together at the
start of each show and at each Delete:

- a row Ben deletes from the list puts its photo back in the show;
- a photo that has gone from Amazon drops off the list;
- while Excel has the list open nothing can be written, so the mark waits in the index for the next time.

A row is known by the photo's id in its link, whatever else is done to the file. A list with rows but no
links in it (a column deleted, say) is set aside as "(old)" and written afresh, rather than taken to mean
that every photo should go back.
"""
import csv
import io
import os
import re
import threading
from pathlib import Path

LINK = "https://www.amazon.co.uk/photos/all/gallery/{id}"
IN_LINK = re.compile(r"/photos/all/gallery/([\w-]+)")
HEADINGS = ["Taken", "File name", "Account", "People", "Link"]
_one_at_a_time = threading.Lock()  # the start of the show and a Delete come on different threads


def read(path):
    """The ids in the list; None with no list, or one that had to be set aside. OSError if it can't be read."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")  # as Excel saves a plain CSV
    ids = set(IN_LINK.findall(text))
    if not ids and sum(bool(line.strip(' ,;"')) for line in text.splitlines()) > 1:
        os.replace(path, path.with_name(f"{path.stem} (old){path.suffix}"))
        return None
    return ids


def write(path, photos, names):
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\r\n")
    rows.writerow(HEADINGS)
    for p in photos:
        rows.writerow([(p.taken or "")[:16].replace("T", " "), p.name, names.get(p.owner, ""), ", ".join(p.people), LINK.format(id=p.id)])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    try:
        fresh.write_bytes(out.getvalue().encode("utf-8-sig"))  # the mark at the start is how Excel knows accents
        os.replace(fresh, path)
    finally:
        fresh.unlink(missing_ok=True)


def _tidy(lib, path, names, log, photo_id=None):
    try:
        there = read(path)
    except OSError as e:
        log(f"to remove: the list can't be read, so marks wait: {type(e).__name__}")
        return lib.mark(photo_id) if photo_id else None
    lib.settle_marks(there)
    now = lib.mark(photo_id) if photo_id else None
    marked = lib.marked()
    if there is None and not marked or there == {p.id for p in marked}:
        return now
    try:
        write(path, marked, names)
    except OSError as e:
        log(f"to remove: the list is open or can't be written, so marks wait: {type(e).__name__}")
        return now
    lib.marks_listed()
    log(f"to remove: {len(marked)} in the list")
    return now


def tidy(lib, path, names=None, log=None):
    """Bring the marks and the list together."""
    with _one_at_a_time:
        _tidy(lib, path, names or {}, log or (lambda msg: None))


def mark(lib, path, photo_id, names=None, log=None):
    """Mark a photo, or take its mark off if it has one. True: marked now. False: not. None: no such photo."""
    with _one_at_a_time:
        return _tidy(lib, path, names or {}, log or (lambda msg: None), photo_id)
