r"""A headline along the bottom of the show (Ben, 25 Dec 2026), from BBC News's top stories feed.

The feed is free, needs no key, and the BBC says it changes every fifteen minutes, so it's read
that often while a show runs (kept.py). The page shows the top ten in turn, a new one with each
photo. A feed more than two hours old isn't shown at all.

Skip (Ben, 25 Dec 2026: quizzes and "Watch:" videos are no use on a screensaver): a headline with
any of the profile's `news_skip` words in it, as a whole word in any case, is left out. Up to thirty
are kept so the ten shown are still ten after skipping, and the words are checked each time the show
asks, so a change needs no new fetch.
"""
import re
import time
import xml.etree.ElementTree as ET

import kept
from kept import Kept

FEED = "https://feeds.bbci.co.uk/news/rss.xml"
SOURCE = "BBC News"
EVERY = 15 * 60
STALE = 2 * 60 * 60
TOP = 10
KEEP = 30  # read from the feed, so there are still ten after skipping


def headlines(xml):
    """The feed's first thirty headlines, tidied. Raises ValueError on anything that isn't a plain feed."""
    if b"<!DOCTYPE" in xml[:2000].upper() or b"<!ENTITY" in xml.upper():
        raise ValueError("not a plain feed")
    root = ET.fromstring(xml)
    out = []
    for item in root.iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        if title and title not in out:
            out.append(title)
        if len(out) == KEEP:
            break
    return out


def skipping(words):
    """A test for a headline with any of the words in it, whole, in any case. None when there are none."""
    words = [w for w in (words or []) if isinstance(w, str) and w.strip()]
    if not words:
        return None
    pattern = re.compile("|".join(r"(?<!\w)" + re.escape(" ".join(w.split())) + r"(?!\w)" for w in words), re.IGNORECASE)
    return pattern.search


def shown(titles, skip=()):
    """The ten headlines to show, skipping those with a skip word in them."""
    test = skipping(skip)
    return [t for t in titles if not (test and test(t))][:TOP]


class News:
    """The show's headlines: {source, headlines} or None. Never waits on the internet (kept.py)."""

    def __init__(self, path, log=None, get=None, clock=time.time, background=True, skip=()):
        self.skip = list(skip or ())
        self.kept = Kept(path, lambda: headlines((get or kept.http_get)(FEED)), FEED, EVERY, STALE, log=log, clock=clock,
                         background=background)

    def now(self):
        titles = shown(self.kept.get() or [], self.skip)
        return {"source": SOURCE, "headlines": titles} if titles else None
