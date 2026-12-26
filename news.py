r"""A headline along the bottom of the show (Ben, 25 Dec 2026), from a news source's top stories feed.

The feeds are free and need no key. Each is read every fifteen minutes while a show runs (kept.py).
The page crawls through them one at a time. A feed more than two hours old isn't shown at all.

Sources (Ben, 26 Dec 2026): the BBC, Sky News, Al Jazeera, RNZ, the New York Times, CBS News and NBC
News, as many as are ticked per profile (`news_from`, Ben, 26 Dec 2026: "can we not have multiple news
sources?"). They take turns, the first of each, then the second of each (`Newsroom`), each source with
its own skip words and its own cache file, so one feed that's down leaves the others showing. Each was tried on 26 Dec 2026 and gave at least ten current
headlines. Left out: Reuters (no public feeds since 2020), CNN and the Wall Street Journal (feeds
frozen years ago), AP and USA Today (refused), and the Guardian, the FT, the Economist and NPR, whose
feeds read more like features than news, or ran short.

Skip (Ben, 25 and 26 Dec 2026: quizzes and "Watch:" videos are no use on a screensaver): each source
has its own words (`news_skips`). A word on its own leaves out a headline with that whole word in it,
in any case. A star matches against the whole headline: "Quiz*" starts with Quiz, "*quiz" ends with
it, "*quiz*" has it anywhere, even inside a word. Up to thirty headlines are kept so the ten shown are
still ten after skipping, and the words are checked each time the show asks, so a change needs no new
fetch.
"""
import re
import time
import xml.etree.ElementTree as ET

import kept
from pathlib import Path

from kept import Kept

SOURCES = {  # key: (the name on screen, the feed)
    "bbc": ("BBC News", "https://feeds.bbci.co.uk/news/rss.xml"),
    "sky": ("Sky News", "https://feeds.skynews.com/feeds/rss/home.xml"),
    "aljazeera": ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    "rnz": ("RNZ", "https://www.rnz.co.nz/rss/national.xml"),
    "nyt": ("New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"),
    "cbs": ("CBS News", "https://www.cbsnews.com/latest/rss/main"),
    "nbc": ("NBC News", "https://feeds.nbcnews.com/nbcnews/public/news"),
}
DEFAULT = "bbc"
SKIP_DEFAULTS = {"bbc": ["Quiz*", "Watch*"]}  # the BBC's quizzes and "Watch:" videos
FEED = SOURCES[DEFAULT][1]
SOURCE = SOURCES[DEFAULT][0]
INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")  # Sky's headlines hide zero-width spaces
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
        title = " ".join(INVISIBLE.sub("", item.findtext("title") or "").split())
        if title and title not in out:
            out.append(title)
        if len(out) == KEEP:
            break
    return out


def pattern(word):
    """One skip word as a regular expression: whole word anywhere, or with stars, the whole headline."""
    word = " ".join(word.split())
    if "*" in word:
        return "^" + ".*".join(re.escape(part) for part in word.split("*")) + "$"
    return r"(?<!\w)" + re.escape(word) + r"(?!\w)"


def skipping(words):
    """A test for a headline that any of the words leaves out, in any case. None when there are none."""
    words = [w for w in (words or []) if isinstance(w, str) and w.replace("*", "").strip()]
    if not words:
        return None
    return re.compile("|".join(f"(?:{pattern(w)})" for w in words), re.IGNORECASE | re.DOTALL).search


def shown(titles, skip=()):
    """The ten headlines to show, skipping those with a skip word in them."""
    test = skipping(skip)
    return [t for t in titles if not (test and test(t))][:TOP]


class News:
    """The show's headlines: {source, headlines} or None. Never waits on the internet (kept.py)."""

    def __init__(self, path, log=None, get=None, clock=time.time, background=True, skip=(), source=DEFAULT):
        self.source = source if source in SOURCES else DEFAULT
        self.name, feed = SOURCES[self.source]
        self.skip = list(skip or ())
        # keyed on the feed, so another source's cached headlines are never shown under this name
        self.kept = Kept(path, lambda: headlines((get or kept.http_get)(feed)), feed, EVERY, STALE, log=log, clock=clock,
                         background=background)

    def now(self):
        titles = shown(self.kept.get() or [], self.skip)
        return {"source": self.name, "headlines": titles} if titles else None


def sources_from(given):
    """The ticked sources, in SOURCES order; the BBC when none is known. One key on its own, as settings
    held it before 26 Dec 2026, still reads."""
    given = [given] if isinstance(given, str) else given if isinstance(given, (list, tuple)) else []
    return [k for k in SOURCES if k in given] or [DEFAULT]


def turns(lists):
    """The first of each list, then the second of each, and so on."""
    out = []
    for i in range(max((len(x) for x in lists), default=0)):
        out += [x[i] for x in lists if i < len(x)]
    return out


class Newsroom:
    """Headlines from one or more sources, taking turns: {names, headlines: [{source, text}]} or None.
    `names` are all the ticked sources, so the page can leave room for the longest."""

    def __init__(self, path, log=None, get=None, clock=time.time, background=True, sources=(DEFAULT,), skips=None):
        path = Path(path)
        self.desks = [News(path.with_name(f"{path.stem}_{k}{path.suffix}"), log=log, get=get, clock=clock,
                           background=background, skip=(skips or {}).get(k) or (), source=k)
                      for k in sources_from(sources)]

    def now(self):
        got = [d.now() for d in self.desks]
        lists = [[{"source": g["source"], "text": t} for t in g["headlines"]] for g in got if g]
        return {"names": [d.name for d in self.desks], "headlines": turns(lists)} if lists else None
