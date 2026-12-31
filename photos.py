"""The local index and cache of Ben's photos.

- `Library.refresh(amazon)` walks Amazon's search and keeps one row per photo in
  a SQLite file: when it was taken, its size, who's in it and what Amazon tagged.
  Photos that have gone from Amazon are marked gone, not deleted, so history stays.
- `Library.pick(n, rule)` chooses photos at random, leaning away from ones shown
  lately, within an optional rule (a span of the year, people, tags).
- `Library.path(photo, amazon)` gives the screen-sized JPEG, fetching it if it
  isn't cached. The cache is capped by size; the least recently shown go first.

No originals are ever downloaded. A 1080p copy is about a quarter of a megabyte.
"""
import json
import random
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

MEGABYTE = 1_000_000
# Amazon's tags that make a photo with nobody in it scenery worth showing (Ben, 26 Nov 2026:
# "humans only except holiday pics of nature"). Baked in; trim if one lets junk through.
SCENERY = ("sea", "beach", "ocean", "waterfront", "mountain", "hill", "countryside", "lake", "waterfall",
           "sunset", "red_sky", "sky", "snow", "cave", "canyon", "farm", "garden", "lawn", "tree", "plant",
           "flower", "leaf", "rock")
# A face group named with "skip" in it (skip1, skip2 ...) is someone Ben doesn't want on the
# screen: other families' kids at a party (Ben, 28 Nov 2026). A photo whose only named faces
# are Skip ones is never shown; with someone else named in it, it stays, without the Skip name.
SKIP = "skip"
PICK_ON_MIN = 4  # photos of someone alone before the kids can pick on them (Ben, 29 Nov 2026: "more than 3")
LABEL_PAUSE = 0.25  # seconds between the group searches of a refresh
CAP = 1000 * MEGABYTE  # about four thousand screen-sized copies, the whole library in time, so a show
# Amazon has signed out still has every photo already shown (Ben, 9 Dec 2026; it was a hundred, about 450)
SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    id TEXT PRIMARY KEY,
    owner TEXT,
    name TEXT,
    taken TEXT,
    year INTEGER, month INTEGER, day INTEGER,
    width INTEGER, height INTEGER,
    people TEXT DEFAULT '[]',
    tags TEXT DEFAULT '[]',
    place TEXT DEFAULT '',
    first_seen TEXT,
    last_seen TEXT,
    last_shown TEXT,
    shown INTEGER DEFAULT 0,
    bytes INTEGER DEFAULT 0,
    gone INTEGER DEFAULT 0,
    faces INTEGER DEFAULT 0,
    turn INTEGER DEFAULT 0,
    others INTEGER DEFAULT 0,
    marked INTEGER DEFAULT 0,
    listed INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS photos_shown ON photos(last_shown);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


@dataclass
class Photo:
    id: str
    owner: str
    name: str
    taken: str | None
    width: int
    height: int
    people: list
    tags: list
    place: str
    last_shown: str | None = None
    faces: bool = False  # Amazon found a face in it, named or not
    turn: int = 0  # degrees clockwise, for a photo that shows on its side (the R key in the show)
    others: bool = False  # a face in it that isn't a named person's (an unnamed group, or a Skip one)

    @property
    def date(self):
        return date.fromisoformat(self.taken[:10]) if self.taken else None

    @property
    def scenery(self):
        return any(t in SCENERY for t in self.tags)

    @property
    def portrait(self):
        return bool(self.height and self.width and self.height > self.width)


@dataclass
class Rule:
    """What to show: any photo within the span of the year, with these people or tags.

    `span` is ((month, day), (month, day)), inclusive, any year, and may cross New Year.
    `people` and `tags` match if the photo has any of them (case-insensitive).
    `faces` True keeps only photos Amazon found a face in; with `scenery` True as
    well, a photo with nobody in it still passes if it is scenery (SCENERY tags).
    Empty fields don't restrict.
    """
    span: tuple | None = None
    people: tuple = ()
    tags: tuple = ()
    faces: bool = False
    scenery: bool = False

    def matches(self, photo, today=None):
        d = photo.date
        if self.span:
            if not d or not in_span(d, self.span):
                return False
        if self.faces and not (photo.faces or (self.scenery and photo.scenery)):
            return False
        if self.people and not any(p.lower() in {x.lower() for x in photo.people} for p in self.people):
            return False
        if self.tags and not any(t.lower() in {x.lower() for x in photo.tags} for t in self.tags):
            return False
        return True


def is_skip(name):
    return SKIP in str(name).lower()


def skipped(people):
    """True when every name in the photo is a Skip one (and there is at least one)."""
    return bool(people) and all(is_skip(n) for n in people)


def solo(photo, name):
    """The photo is of that one named person and nobody else: no unnamed face, no Skip face."""
    return photo.faces and not photo.others and [p.lower() for p in photo.people] == [str(name).lower()]


def in_span(d, span):
    (m1, d1), (m2, d2) = span
    md = (d.month, d.day)
    if (m1, d1) <= (m2, d2):
        return (m1, d1) <= md <= (m2, d2)
    return md >= (m1, d1) or md <= (m2, d2)  # crosses New Year


def _listify(value):
    """Amazon's tag shapes vary: a list of strings, a list of {name} dicts, or nothing."""
    if not value:
        return []
    out = []
    for v in value:
        if isinstance(v, dict):
            v = v.get("name") or v.get("match") or v.get("label") or ""
        if v:
            out.append(str(v))
    return out


def node_to_row(node):
    """The fields the index keeps, from one node of Amazon's search JSON."""
    cp = node.get("contentProperties", {}) or {}
    im = cp.get("image", {}) or {}
    taken = im.get("dateTimeOriginal") or im.get("dateTime") or cp.get("contentDate") or None
    year = month = day = None
    if taken:
        try:
            d = datetime.fromisoformat(taken.replace("Z", "+00:00"))
            if d.year > 1900:
                year, month, day = d.year, d.month, d.day
            else:
                taken = None  # Amazon files undated photos under the year 1000
        except ValueError:
            taken = None
    people = _listify(node.get("people")) or _listify(node.get("clusters")) or _listify(im.get("people"))
    tags = _listify(node.get("keywords")) or _listify(node.get("labels")) or _listify(im.get("things")) or _listify(cp.get("things"))
    loc = node.get("location") or im.get("location") or cp.get("location") or {}
    if isinstance(loc, dict):
        place = ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)
    else:
        place = str(loc)
    return {
        "id": node["id"], "owner": node.get("ownerId", ""), "name": node.get("name", ""),
        "taken": taken, "year": year, "month": month, "day": day,
        "width": int(im.get("width") or 0), "height": int(im.get("height") or 0),
        "people": json.dumps(people), "tags": json.dumps(tags), "place": place,
    }


class Library:
    def __init__(self, db_path, cache_dir, cap_bytes=CAP, box=(1920, 1080), now=None):
        self.db_path = Path(db_path)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cap_bytes = cap_bytes
        self.box = box
        self._now = now or (lambda: datetime.now())
        # The show's feeder uses the Library on its own thread, and a refresh may run
        # on a second connection meanwhile. WAL lets them share, and every write
        # starts with BEGIN IMMEDIATE so a writer takes the lock up front and waits
        # its turn (26 Nov 2026: a deferred write that began as a read and found the
        # index changed under it failed at once with "database is locked", and the
        # show stopped after five photos while a refresh ran).
        self.db = sqlite3.connect(self.db_path, timeout=60, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._migrate()

    # -- the index --------------------------------------------------------

    def _begin(self):
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")

    def _commit(self):
        if self.db.in_transaction:
            self.db.execute("COMMIT")

    def _rollback(self):
        if self.db.in_transaction:
            self.db.execute("ROLLBACK")

    def _migrate(self):
        """Columns added since an index was first made."""
        have = {r[1] for r in self.db.execute("PRAGMA table_info(photos)")}
        for column in ("faces", "turn", "others", "marked", "listed"):
            if column not in have:
                self._begin()
                self.db.execute(f"ALTER TABLE photos ADD COLUMN {column} INTEGER DEFAULT 0")
                self._commit()

    def refresh(self, amazon, progress=None, label_progress=None):
        """Walk Amazon and bring the index up to date. Returns (seen, new, gone).

        progress(done, total) follows the walk; label_progress(field, match, i, of)
        follows the group searches that give each photo its tags and faces."""
        stamp = self._now().isoformat(timespec="seconds")
        seen = new = 0
        try:
            return self._refresh(amazon, progress, label_progress, stamp)
        except BaseException:
            self._rollback()
            raise

    def _refresh(self, amazon, progress, label_progress, stamp):
        # The walk leaves each photo's people, tags and faces as they were: they're replaced only at the
        # end, once every group search is back, so a refresh that stops partway (Settings closed during
        # Refresh Now, 28 Nov 2026) doesn't leave the photos it reached with nobody in them.
        seen = new = 0
        inline = {}  # what a node carried itself, kept for the labelling
        for node in amazon.walk("type:(PHOTOS)", context="all", progress=progress):
            row = node_to_row(node)
            inline[row["id"]] = (json.loads(row["people"]), json.loads(row["tags"]))
            seen += 1
            self._begin()  # a short transaction per page: the show may be waiting to write
            cur = self.db.execute("SELECT id FROM photos WHERE id = ?", (row["id"],)).fetchone()
            if cur is None:
                new += 1
                self.db.execute(
                    "INSERT INTO photos (id, owner, name, taken, year, month, day, width, height, people, tags, place, first_seen, last_seen)"
                    " VALUES (:id, :owner, :name, :taken, :year, :month, :day, :width, :height, :people, :tags, :place, :stamp, :stamp)",
                    row | {"stamp": stamp})
            else:
                self.db.execute(
                    "UPDATE photos SET owner=:owner, name=:name, taken=:taken, year=:year, month=:month, day=:day,"
                    " width=:width, height=:height, place=:place, last_seen=:stamp, gone=0 WHERE id=:id",
                    row | {"stamp": stamp})
            if seen % 200 == 0:
                self._commit()
        self._commit()
        self._label(amazon, label_progress, inline)
        try:
            self.learn_me(amazon)
        except Exception:
            pass  # a nicety for the Source labels; never fails a refresh
        self._begin()
        gone = self.db.execute("UPDATE photos SET gone=1 WHERE last_seen < ? AND gone=0", (stamp,)).rowcount
        self.db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('refreshed', ?)", (stamp,))
        self._commit()
        return seen, new, gone

    def _label(self, amazon, progress, inline):
        """Give each photo its tags and faces.

        A node from Amazon's search carries neither: Amazon only answers them
        through its search filters, things:(plant) and people:(<cluster id>), so
        each group is walked in turn (26 Nov 2026: eighty five things and eleven
        named people, about a hundred short requests). Only the face groups Ben
        has named in Amazon Photos are indexed, under their names: the unnamed
        ones (`clusterId`) are codes nobody can ask for. Anything a node did
        carry inline is kept too. Every photo the walk saw (`inline`) gets its people, tags and faces
        replaced in one go, so a name taken off in Amazon goes too."""
        groups = amazon.groups()
        found = {"tags": {}, "people": {}}
        faces, unnamed = set(), set()
        jobs = [("things", x["match"], x["match"], "tags") for x in groups.get("things", []) if isinstance(x, dict)]
        jobs += [("people", x["match"], x.get("searchData", {}).get("clusterName") or x["match"], "people")
                 for x in groups.get("people", []) if isinstance(x, dict)]
        # the unnamed face groups: nobody can ask for them, but they say a person is in the photo
        jobs += [("clusterId", x["match"], None, "faces") for x in groups.get("clusterId", []) if isinstance(x, dict)]
        for i, (field, match, label, column) in enumerate(jobs, 1):
            if progress:
                progress(field, label or "faces", i, len(jobs))
            if i > 1:
                time.sleep(LABEL_PAUSE)  # a hundred searches back to back earned a 429 once
            for n in amazon.walk(f"type:(PHOTOS) AND {field}:({match})", context="all"):
                if column == "faces":
                    faces.add(n["id"])
                    unnamed.add(n["id"])
                else:
                    found[column].setdefault(n["id"], set()).add(label)
        faces |= set(found["people"])
        done = 0
        for pid, (own_people, own_tags) in inline.items():
            if done % 200 == 0:
                self._commit()  # the show may be waiting to mark a photo shown
                self._begin()
            tags = sorted(set(own_tags) | found["tags"].get(pid, set()))
            people = sorted(set(own_people) | found["people"].get(pid, set()))
            others = pid in unnamed or any(is_skip(n) for n in people)  # for Pick On: is anyone else in it
            self.db.execute("UPDATE photos SET tags=?, people=?, faces=?, others=? WHERE id=?",
                            (json.dumps(tags), json.dumps(people), int(pid in faces or bool(people)), int(others), pid))
            done += 1
        self._commit()

    def on_this_day(self, rule=None, today=None):
        """Photos taken on today's month and day in an earlier year, newest year first."""
        today = today or self._now().date()
        return [p for p in self.all(rule)
                if p.date and p.date.month == today.month and p.date.day == today.day and p.date.year < today.year]

    def owners(self):
        """Whose account each photo came from: [(owner id, count)], most first."""
        return [(r[0], r[1]) for r in self.db.execute(
            "SELECT owner, count(*) FROM photos WHERE gone=0 GROUP BY owner ORDER BY count(*) DESC")]

    def me(self):
        """The signed-in account's owner id, once learn_me has asked Amazon; else None."""
        row = self.db.execute("SELECT value FROM meta WHERE key='me'").fetchone()
        return row["value"] if row else None

    def learn_me(self, amazon):
        """Ask Amazon for one of the account's own photos, to know which owner is you."""
        page = amazon.search(limit=1, context="customer")
        data = page.get("data") or []
        if data and data[0].get("ownerId"):
            self._begin()
            self.db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('me', ?)", (data[0]["ownerId"],))
            self._commit()
        return self.me()

    def refreshed(self):
        row = self.db.execute("SELECT value FROM meta WHERE key='refreshed'").fetchone()
        return datetime.fromisoformat(row["value"]) if row else None

    def count(self, rule=None):
        return len(self.all(rule))

    def all(self, rule=None):
        # Android keeps a deleted photo in its bin for a month as .trashed-<stamp>-<name>,
        # and Amazon's app uploads the bin too (found 26 Nov 2026). Never show those,
        # nor the ones marked with Delete in the show (removals.py).
        rows = self.db.execute("SELECT * FROM photos WHERE gone=0 AND COALESCE(marked, 0)=0 AND name NOT LIKE '.trashed-%'").fetchall()
        photos = [self._photo(r) for r in rows if not skipped(json.loads(r["people"]))]
        if rule:
            photos = [p for p in photos if rule.matches(p)]
        return photos

    def turn(self, photo_id):
        """A quarter turn clockwise for a photo that shows on its side (R in the show), kept in the
        index so it comes up the right way every time after; a refresh never touches it. Amazon
        isn't changed. Returns the photo's turn now, in degrees."""
        self._begin()
        try:
            self.db.execute("UPDATE photos SET turn=(COALESCE(turn, 0) + 90) % 360 WHERE id=?", (photo_id,))
            self._commit()
        except BaseException:
            self._rollback()
            raise
        row = self.db.execute("SELECT turn FROM photos WHERE id=?", (photo_id,)).fetchone()
        return int(row["turn"] or 0) if row else 0

    # -- photos to remove from Amazon (removals.py) -----------------------

    def _write(self, sql, values=()):
        self._begin()
        try:
            changed = self.db.execute(sql, values).rowcount
            self._commit()
            return changed
        except BaseException:
            self._rollback()
            raise

    def mark(self, photo_id):
        """Mark a photo to remove, or take the mark off. True: marked now. False: not. None: no such photo."""
        row = self.db.execute("SELECT marked FROM photos WHERE id=?", (photo_id,)).fetchone()
        if row is None:
            return None
        self._write("UPDATE photos SET marked=?, listed=0 WHERE id=?", (0 if row["marked"] else int(self._now().timestamp()), photo_id))
        return not row["marked"]

    def marked(self):
        """The marked photos, last marked first."""
        return [self._photo(r) for r in self.db.execute("SELECT * FROM photos WHERE marked>0 AND gone=0 ORDER BY marked DESC, rowid DESC")]

    def marks_listed(self):
        self._write("UPDATE photos SET listed=1 WHERE marked>0 AND gone=0")

    def settle_marks(self, there):
        """Take off the marks of photos gone from Amazon, and of those the list had but hasn't now.
        `there` is the ids in the list, or None when there's no list to go by."""
        off = [r["id"] for r in self.db.execute("SELECT id, listed, gone FROM photos WHERE marked>0")
               if r["gone"] or (there is not None and r["listed"] and r["id"] not in there)]
        for photo_id in off:
            self._write("UPDATE photos SET marked=0, listed=0 WHERE id=?", (photo_id,))

    def with_faces(self):
        return sum(1 for p in self.all() if p.faces)

    def skipped(self):
        """How many photos are kept off the screen because their only named faces are Skip ones."""
        return sum(1 for r in self.db.execute("SELECT people FROM photos WHERE gone=0 AND name NOT LIKE '.trashed-%'")
                   if skipped(json.loads(r["people"])))

    def people(self):
        """Names seen in the index with how many photos each, most first. Skip names never."""
        counts = {}
        for r in self.db.execute("SELECT people FROM photos WHERE gone=0"):
            for name in json.loads(r["people"]):
                if not is_skip(name):
                    counts[name] = counts.get(name, 0) + 1
        return sorted(counts.items(), key=lambda kv: -kv[1])

    def pick_on(self, least=PICK_ON_MIN):
        """Who the kids' app can pick on: everyone named with at least `least` photos of them alone,
        by name. Fewer than that and the show would go round the same few photos."""
        counts = {}
        for p in self.all():
            if len(p.people) == 1 and solo(p, p.people[0]):
                counts[p.people[0]] = counts.get(p.people[0], 0) + 1
        return sorted((n for n, c in counts.items() if c >= least), key=str.lower)

    def tags(self):
        counts = {}
        for r in self.db.execute("SELECT tags FROM photos WHERE gone=0"):
            for name in json.loads(r["tags"]):
                counts[name] = counts.get(name, 0) + 1
        return sorted(counts.items(), key=lambda kv: -kv[1])

    @staticmethod
    def _photo(r):
        return Photo(r["id"], r["owner"], r["name"], r["taken"], r["width"], r["height"],
                     [n for n in json.loads(r["people"]) if not is_skip(n)], json.loads(r["tags"]), r["place"], r["last_shown"], bool(r["faces"]), int(r["turn"] or 0),
                     bool(r["others"]))

    # -- picking ----------------------------------------------------------

    def pick(self, n=1, rule=None, avoid_days=3, rng=random, among=None):
        """n photos at random: ones never shown first, then from those not shown in the last
        `avoid_days`, or from the half not seen for longest if that's more. So a library seen
        right through comes round in a new order each time, and half of it goes by before any
        photo comes back (Ben, 30 Dec 2026: strictly longest ago first was the same loop for ever).
        `among`, a set of ids, limits the choice (the cached ones, when offline)."""
        photos = self.all(rule)
        if among is not None:
            photos = [p for p in photos if p.id in among]
        if not photos:
            return []
        cutoff = (self._now() - timedelta(days=avoid_days)).isoformat(timespec="seconds")
        new = [p for p in photos if not p.last_shown]
        seen = sorted((p for p in photos if p.last_shown), key=lambda p: p.last_shown)
        lot = max(sum(p.last_shown < cutoff for p in seen), (len(photos) + 1) // 2 - len(new), 0)
        due = seen[:lot]
        rng.shuffle(new)
        rng.shuffle(due)
        return (new + due + seen[lot:])[:n]

    def mark_shown(self, photo):
        self._begin()
        self.db.execute("UPDATE photos SET last_shown=?, shown=shown+1 WHERE id=?",
                        (self._now().isoformat(timespec="seconds"), photo.id))
        self._commit()

    # -- the cache --------------------------------------------------------

    def cached_path(self, photo):
        return self.cache_dir / f"{photo.id}.jpg"

    def path(self, photo, amazon):
        """The screen-sized JPEG for this photo, fetching it from Amazon if needed."""
        p = self.cached_path(photo)
        if not p.exists():
            data = amazon.thumbnail(photo.id, photo.owner, self.box)
            p.write_bytes(data)
            self._begin()
            self.db.execute("UPDATE photos SET bytes=? WHERE id=?", (len(data), photo.id))
            self._commit()
            self.trim(keep={photo.id})
        return p

    def cache_bytes(self):
        return sum(f.stat().st_size for f in self.cache_dir.glob("*.jpg"))

    def trim(self, keep=()):
        """Drop cached files, least recently shown first, until under the cap."""
        total = self.cache_bytes()
        if total <= self.cap_bytes:
            return 0
        self._begin()
        order = self.db.execute(
            "SELECT id, bytes FROM photos WHERE bytes > 0 ORDER BY last_shown IS NOT NULL, last_shown ASC, first_seen ASC").fetchall()
        dropped = 0
        for r in order:
            if total <= self.cap_bytes:
                break
            if r["id"] in keep:
                continue
            f = self.cache_dir / f"{r['id']}.jpg"
            if f.exists():
                total -= f.stat().st_size
                f.unlink()
                dropped += 1
            self.db.execute("UPDATE photos SET bytes=0 WHERE id=?", (r["id"],))
        self._commit()
        return dropped

    def close(self):
        self.db.close()
