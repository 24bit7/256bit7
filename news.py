r"""A headline along the bottom of the show (Ben, 25 Dec 2026), from BBC News's top stories feed.

The feed is free, needs no key, and the BBC says it changes every fifteen minutes, so it's read
that often while a show runs (kept.py). The page shows the top ten in turn, a new one with each
photo. A feed more than two hours old isn't shown at all.
"""
import time
import xml.etree.ElementTree as ET

import kept
from kept import Kept

FEED = "https://feeds.bbci.co.uk/news/rss.xml"
SOURCE = "BBC News"
EVERY = 15 * 60
STALE = 2 * 60 * 60
TOP = 10


def headlines(xml):
    """The feed's first ten headlines, tidied. Raises ValueError on anything that isn't a plain feed."""
    if b"<!DOCTYPE" in xml[:2000].upper() or b"<!ENTITY" in xml.upper():
        raise ValueError("not a plain feed")
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        if title and title not in out:
            out.append(title)
        if len(out) == TOP:
            break
    return out


class News:
    """The show's headlines: {source, headlines} or None. Never waits on the internet (kept.py)."""

    def __init__(self, path, log=None, get=None, clock=time.time, background=True):
        self.kept = Kept(path, lambda: headlines((get or kept.http_get)(FEED)), FEED, EVERY, STALE, log=log, clock=clock,
                         background=background)

    def now(self):
        titles = self.kept.get()
        return {"source": SOURCE, "headlines": titles} if titles else None
