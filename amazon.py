"""A thin client for Amazon Photos' private web API.

Amazon Photos has no public API. This talks to the same endpoints the web app
uses, signed in with the browser's cookies. Three things learned the hard way:

- The three cookies named by the unofficial library's README are no longer
  enough: Amazon answers 401 unless the whole Cookie header comes along.
- Amazon rotates session tokens while you use them. A pasted copy stops working
  within the hour, so the jar is saved back to disk after every session and the
  saved jar is preferred over the pasted line when it is newer.
- The UK is amazon.co.uk, not amazon.uk.

Nothing here changes anything in the account: search and thumbnails only.
"""
import json
import time
from pathlib import Path

import httpx

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
PAGE = 200  # the most Amazon returns per search request
RETRIES = 5
MAX_WAIT = 60.0


def backoff(attempt, retry_after=None):
    """Seconds to wait before trying again: Amazon's Retry-After if it gave one, else 2, 4, 8, 16, 32."""
    if retry_after:
        try:
            return min(MAX_WAIT, max(1.0, float(retry_after)))
        except ValueError:
            pass
    return min(MAX_WAIT, 2.0 ** (attempt + 1))
REQUIRED = ("session-id", "ubid-acbuk", "at-acbuk")


class AmazonError(Exception):
    """Amazon answered, but not with what was asked for."""


class AuthError(AmazonError):
    """The cookies no longer sign in. Sign in again."""


def parse_cookie_header(line):
    """Turn 'a=1; b=2' into {'a': '1', 'b': '2'}."""
    out = {}
    for part in line.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            out[k.strip()] = v.strip()
    return out


def cookies_from_env(path):
    """Read cookies from a .env: a COOKIE= line, or the three named cookies."""
    values = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    if values.get("COOKIE"):
        return parse_cookie_header(values["COOKIE"])
    named = {"session-id": values.get("SESSION_ID", ""),
             "ubid-acbuk": values.get("UBID_ACBUK", ""),
             "at-acbuk": values.get("AT_ACBUK", "")}
    return {k: v for k, v in named.items() if v}


def load_cookies(env_path, jar_path):
    """The saved jar if it is newer than the .env, else the .env."""
    env_path, jar_path = Path(env_path), Path(jar_path)
    if jar_path.exists() and (not env_path.exists() or jar_path.stat().st_mtime >= env_path.stat().st_mtime):
        try:
            return json.loads(jar_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    if env_path.exists():
        return cookies_from_env(env_path)
    return {}


class Amazon:
    def __init__(self, cookies, tld="co.uk", jar_path=None, transport=None, user_agent=None):
        missing = [k for k in REQUIRED if k not in cookies]
        if missing:
            raise AuthError("Not signed in: missing " + ", ".join(missing))
        self.tld = tld
        self.drive_url = f"https://www.amazon.{tld}/drive/v1"
        self.thumb_url = f"https://thumbnails-photos.amazon.{tld}/v1/thumbnail"
        self.base_params = {"asset": "ALL", "tempLink": "false", "resourceVersion": "V2", "ContentType": "JSON"}
        self.jar_path = Path(jar_path) if jar_path else None
        self.auth_failed = False
        self.on_rejected = None  # session.opener's: a 401 marks this jar dead, so the next show signs in again
        self.log = None
        self.sleep = time.sleep  # the tests swap this out
        self.client = httpx.Client(
            follow_redirects=True, timeout=60, cookies=cookies, transport=transport,
            headers={"user-agent": user_agent or USER_AGENT, "x-amzn-sessionid": cookies["session-id"]})

    @classmethod
    def from_files(cls, env_path, jar_path, ua_path=None, **kw):
        """Cookies from the jar or the .env, and the browser's user agent if Sign In saved one."""
        ua = None
        if ua_path and Path(ua_path).exists():
            ua = Path(ua_path).read_text(encoding="utf-8").strip() or None
        return cls(load_cookies(env_path, jar_path), jar_path=jar_path, user_agent=ua, **kw)

    def _get(self, url, params=None, retries=RETRIES):
        """One request, backing off on trouble; 401 is final.

        A 429 means Amazon wants us to slow down (26 Nov 2026: a fifth full
        refresh in two hours got one part way through). We wait what its
        Retry-After says, or two, four, eight, sixteen, thirty two seconds."""
        last = None
        for attempt in range(retries + 1):
            try:
                r = self.client.get(url, params=params)
            except httpx.HTTPError as e:
                last = e
                self.sleep(backoff(attempt))
                continue
            if r.status_code == 401:
                self.auth_failed = True
                if self.on_rejected:
                    try:
                        self.on_rejected()
                    except Exception:
                        pass
                raise AuthError("Amazon no longer accepts these cookies. Sign in again.")
            if r.status_code >= 500 or r.status_code == 429:
                last = AmazonError(f"HTTP {r.status_code} from {url}")
                self.sleep(backoff(attempt, r.headers.get("retry-after")))
                continue
            if r.status_code != 200:
                raise AmazonError(f"HTTP {r.status_code} from {url}: {r.text[:200]}")
            return r
        raise AmazonError(f"Amazon isn't answering: {last}")

    def search(self, filters="type:(PHOTOS)", offset=0, limit=PAGE, context="all",
               sort="['contentProperties.contentDate DESC']", **extra):
        """One page of the search endpoint, as Amazon's JSON (count, data, aggregations)."""
        params = self.base_params | {
            "limit": limit, "offset": offset, "filters": filters, "lowResThumbnail": "true",
            "searchContext": context, "sort": sort} | extra
        return self._get(f"{self.drive_url}/search", params).json()

    def walk(self, filters="type:(PHOTOS)", context="all", progress=None):
        """Every node matching the filters, newest first, a page at a time."""
        offset = 0
        total = None
        while True:
            page = self.search(filters, offset=offset, limit=PAGE, context=context)
            data = page.get("data", [])
            total = page.get("count", 0) if total is None else total
            for node in data:
                yield node
            offset += len(data)
            if progress:
                progress(offset, total)
            if not data or offset >= total:
                break

    def groups(self):
        """What Amazon has grouped: people, things, places, years, as {category: [{match, count}]}."""
        page = self.search(limit=1, context="all", groupByForTime="year")
        return page.get("aggregations", {})

    def thumbnail(self, node_id, owner_id, box=(1920, 1080), retries=1):
        """A JPEG that fits inside the box, resized by Amazon. No original is downloaded.
        One retry only: the show is waiting, and it has cached photos to fall back on."""
        r = self._get(f"{self.thumb_url}/{node_id}", {"ownerId": owner_id, "viewBox": f"{box[0]},{box[1]}"}, retries=retries)
        if not r.headers.get("content-type", "").startswith("image/"):
            raise AmazonError(f"Not an image for {node_id}: {r.headers.get('content-type')}")
        return r.content

    def save_cookies(self):
        """Write the jar back so rotated tokens survive to the next run.
        Not after a sign-in failure: a dead jar must not outrank a fresh .env. Nor when Amazon has
        dropped one of the sign-in cookies (9 Dec 2026: the jar was found without all three on
        29 Nov, while the sign-in window's browser was still signed in): the jar on disk is kept,
        and the log says what went."""
        if not self.jar_path or self.auth_failed:
            return
        jar = {c.name: c.value for c in self.client.cookies.jar}
        missing = [k for k in REQUIRED if not jar.get(k)]
        if missing:
            if self.log:
                self.log(f"Amazon dropped {', '.join(missing)}, so the saved sign-in is kept as it was")
            return
        self.jar_path.parent.mkdir(parents=True, exist_ok=True)
        self.jar_path.write_text(json.dumps(jar), encoding="utf-8")

    def close(self):
        self.save_cookies()
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
