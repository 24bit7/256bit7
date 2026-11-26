"""Read-only probe: does the unofficial Amazon Photos library still answer?

Reads the three cookies from .env, then:
  1. asks for the account's usage (photo and video counts),
  2. lists the newest photos with date taken and size,
  3. lists what Amazon has grouped (people, things, years),
  4. fetches one screen-sized copy of the newest photo into the cache folder.

Nothing is uploaded, moved, trashed or changed.
"""
import io
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
CACHE = HERE / "cache"


def read_env(path=HERE / ".env"):
    """Return the cookies from .env.

    Either COOKIE= holds the whole Cookie header copied from one request in the
    browser's Network tab, or the three named cookies are given one per line.
    """
    out = {}
    if not path.exists():
        sys.exit("No .env yet. Copy .env.example to .env and fill in the cookies.")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    if out.get("COOKIE"):
        cookies = {}
        for part in out["COOKIE"].split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies[k] = v
        missing = [k for k in ("session-id", "ubid-acbuk", "at-acbuk") if k not in cookies]
        if missing:
            sys.exit(f"COOKIE= is missing {', '.join(missing)}. Copy the whole Cookie header.")
        return cookies
    missing = [k for k in ("SESSION_ID", "UBID_ACBUK", "AT_ACBUK") if not out.get(k)]
    if missing:
        sys.exit(f"Missing in .env: {', '.join(missing)}")
    return {
        "session-id": out["SESSION_ID"],
        "ubid-acbuk": out["UBID_ACBUK"],
        "at-acbuk": out["AT_ACBUK"],
    }


class UKAmazonPhotos:
    """The library turns at-acbuk into amazon.uk, which doesn't exist. Use co.uk."""

    def __new__(cls, **kwargs):
        from amazon_photos import AmazonPhotos

        class Fixed(AmazonPhotos):
            def determine_tld(self, cookies):
                tld = super().determine_tld(cookies)
                return "co.uk" if tld == "uk" else tld

        return Fixed(**kwargs)


def step(title):
    print(f"\n== {title}")


def main():
    cookies = read_env()
    print(f"{len(cookies)} cookies read from .env")
    CACHE.mkdir(exist_ok=True)

    # The library scans the whole library into a parquet file on first run
    # unless one exists. An empty one keeps the probe light.
    db = CACHE / "ap.parquet"
    if not db.exists():
        import pandas as pd
        pd.DataFrame({"id": pd.Series([], dtype="object")}).to_parquet(db)

    step("Signing in with the cookies")
    t0 = time.time()
    try:
        ap = UKAmazonPhotos(cookies=cookies, db_path=db, tmp=str(CACHE / "tmp"))
    except Exception as e:
        print(f"FAILED to sign in: {type(e).__name__}: {e}")
        print("Most likely the cookies are wrong or stale, or the endpoints have moved.")
        return 1
    print(f"Signed in, owner {ap.root.get('ownerId', '?')[:6]}..., {time.time() - t0:.1f}s")

    step("Usage")
    try:
        usage = ap.usage()
        print(usage[["type", "total_count", "total_bytes"]].to_string(index=False))
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")

    step("Newest photos")
    newest = None
    try:
        r = ap.client.get(f"{ap.drive_url}/search", params=ap.base_params | {
            "limit": 5, "offset": 0, "filters": "type:(PHOTOS)", "lowResThumbnail": "true",
            "searchContext": "customer", "sort": "['contentProperties.contentDate DESC']"})
        data = r.json().get("data", []) if r.status_code == 200 else []
        print(f"HTTP {r.status_code}, {r.json().get('count', '?')} photos in all")
        for n in data:
            cp = n.get("contentProperties", {})
            im = cp.get("image", {})
            print(f"  {n.get('name')!s:40.40} taken {im.get('dateTime') or cp.get('contentDate')}  {im.get('width')} by {im.get('height')}")
        newest = data[0] if data else None
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")

    step("What Amazon has grouped (people, things, years, family)")
    try:
        r = ap.client.get(f"{ap.drive_url}/search", params=ap.base_params | {
            "limit": 1, "lowResThumbnail": "true", "searchContext": "all", "groupByForTime": "year"})
        agg = r.json().get("aggregations", {}) if r.status_code == 200 else {}
        for k in ("people", "allPeople", "things", "location", "time", "familyMembers", "type"):
            v = agg.get(k, [])
            names = [f"{x.get('match')} ({x.get('count')})" for x in v[:12] if isinstance(x, dict)]
            print(f"  {k}: {len(v)}" + (": " + ", ".join(names) if names else ""))
        if not agg.get("people") and not agg.get("allPeople"):
            print("  No people groups. Face grouping is off for this account or not offered in the UK;")
            print("  the screensaver will need its own face matching for Evie.")
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")

    step("One screen-sized copy")
    if newest is None:
        print("Skipped, no photo to fetch.")
    else:
        try:
            url = f"{ap.thumb_url}/{newest['id']}"
            # viewBox=W gives a longest side of W; viewBox=W,H fits inside W by H.
            r = ap.client.get(url, params={"ownerId": newest.get("ownerId", ap.root["ownerId"]), "viewBox": "1920,1080"})
            print(f"HTTP {r.status_code}, {len(r.content) / 1024:.0f} KB, {r.headers.get('content-type')}")
            if r.status_code == 200 and r.content:
                out = CACHE / "sample.jpg"
                out.write_bytes(r.content)
                try:
                    from PIL import Image
                    im = Image.open(io.BytesIO(r.content))
                    print(f"{im.size[0]} by {im.size[1]} pixels, saved to {out}")
                except ImportError:
                    print(f"saved to {out}")
        except Exception as e:
            print(f"FAILED: {type(e).__name__}: {e}")

    print("\nDone. Nothing in the account was changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
