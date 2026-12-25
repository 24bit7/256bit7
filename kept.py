r"""Something fetched from outside now and then, kept in a JSON file in cache\.

The weather and the news (Ben, 25 Dec 2026) are the first things 256bit7 reads from anywhere but
Amazon. Both work the same way: the page asks for what's to hand and never waits on the internet.
`Kept.get()` answers at once with what the file holds, and when that is older than `every`, fetches
again on a thread of its own for next time. What is older than `stale` isn't shown at all, so the
screen never shows yesterday's weather as today's; a fetch that fails leaves the old answer in place
until it goes stale. `key` names what was asked for (the town and the units), so an answer for
another town or other units is never used.
"""
import json
import os
import threading
import time
from pathlib import Path

USER_AGENT = "256bit7"
TIMEOUT = 10


def http_get(url, params=None):
    """The body of a GET, as bytes. Raises on any failure."""
    import urllib.parse
    import urllib.request
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


class Kept:
    def __init__(self, path, fetch, key, every, stale, log=None, clock=time.time, background=True):
        self.path = Path(path)
        self.fetch = fetch  # () -> anything json can write; raises when it can't
        self.key = key
        self.every, self.stale = every, stale
        self.log = log or (lambda msg: None)
        self.clock = clock
        self.background = background  # the tests fetch on the calling thread
        self.lock = threading.Lock()
        self.busy = False

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if data.get("key") == self.key else None
        except (OSError, ValueError, AttributeError):
            return None

    def _work(self):
        try:
            value = self.fetch()
            tmp = Path(str(self.path) + ".tmp")
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps({"key": self.key, "at": self.clock(), "value": value}), encoding="utf-8")
            os.replace(tmp, self.path)
        except Exception as e:
            self.log(f"{self.path.stem} not fetched: {type(e).__name__}: {e}")
        finally:
            with self.lock:
                self.busy = False

    def get(self):
        """What's kept, or None when there's nothing fresh enough to show. Fetches again when due."""
        data = self._read()
        age = None if data is None else self.clock() - data.get("at", 0)
        if age is None or age >= self.every:
            with self.lock:
                start = not self.busy
                self.busy = True
            if start:
                if self.background:
                    threading.Thread(target=self._work, daemon=True).start()
                else:
                    self._work()
                    data = self._read()
                    age = None if data is None else self.clock() - data.get("at", 0)
        if data is None or age is None or age >= self.stale:
            return None
        return data.get("value")
