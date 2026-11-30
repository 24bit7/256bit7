r"""Pick On's faces (Ben, 30 Nov 2026, from the Looks tab mock-up): each card in the app's Pick On row
shows that person's face rather than an initial (Bear and Ben were both a "B").

The show page finds faces already (ui\silly.js, MediaPipe on the PC). When it shows a photo of one
named person alone, and that person has no clear face here yet, it finds the face and hands back a
square crop (show.Api.face). The crop is kept in cache\faces only if it beats the one already there,
so the cards get clearer as the show runs and stop changing once a face is big enough. Until then
the app draws an initial. The listener sends a crop to a phone only behind that phone's key, and only
for someone the app can pick on.

The show writes here and the listener reads, each file swapped in whole, so a reader never sees half.
"""
import hashlib
import json
import time
from pathlib import Path

import paths

GOOD = 0.2  # a face this wide, as a share of the photo's short side, makes a sharp card: stop looking
LEAST = 0.08  # smaller than this and the crop is a blur: not kept
LARGEST = 200_000  # bytes; a 240 pixel JPEG is about fifteen thousand


def _folder(folder):
    return Path(folder or paths.FACES)


def _key(name):
    return " ".join(str(name or "").split()).lower()


def _file(folder, name):
    return _folder(folder) / (hashlib.sha1(_key(name).encode("utf-8")).hexdigest()[:16] + ".jpg")


def _index(folder):
    try:
        got = json.loads((_folder(folder) / "index.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def size(name, folder=None):
    return float((_index(folder).get(_key(name)) or {}).get("size") or 0)


def wants(name, folder=None):
    """True while this person's face isn't as clear as a card needs."""
    return bool(_key(name)) and size(name, folder) < GOOD


def offer(name, face_size, jpeg, folder=None):
    """Keep this crop if it's a JPEG, big enough, and bigger than the one kept. True if kept."""
    try:
        face_size = float(face_size)
    except (TypeError, ValueError):
        return False
    if not _key(name) or not (LEAST <= face_size <= 1) or not isinstance(jpeg, bytes) \
            or not jpeg.startswith(b"\xff\xd8") or len(jpeg) > LARGEST or face_size <= size(name, folder):
        return False
    _write(_file(folder, name), jpeg)
    index = _index(folder)
    index[_key(name)] = {"size": round(face_size, 4), "at": int(time.time())}
    _write(_folder(folder) / "index.json", json.dumps(index).encode("utf-8"))
    return True


def stamp(name, folder=None):
    """When this person's face was last kept (so the app knows to fetch it again), or None."""
    got = _index(folder).get(_key(name))
    return int(got["at"]) if got and _file(folder, name).exists() else None


def read(name, folder=None):
    try:
        return _file(folder, name).read_bytes() if stamp(name, folder) else None
    except OSError:
        return None
