r"""Build the effects mock-up with real photos baked in.

Reads cache\mock\*.jpg and meta.json (fetched by the probe scripts), shrinks each
to at most 1400 pixels on the long side, and writes cache\effects_mock.html with
the photos embedded, so the page is one file that opens anywhere. The template
mockups\effects.html holds no photos and is what's committed.
"""
import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

HERE = Path(__file__).parent
ROOT = HERE.parent
MOCK = ROOT / "cache" / "mock"
OUT = ROOT / "cache" / "effects_mock.html"
LONG_SIDE = 1400
QUALITY = 82


def main():
    meta = json.loads((MOCK / "meta.json").read_text())
    photos = []
    for m in meta:
        im = ImageOps.exif_transpose(Image.open(MOCK / m["file"])).convert("RGB")
        im.thumbnail((LONG_SIDE, LONG_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=QUALITY, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        photos.append({"src": f"data:image/jpeg;base64,{b64}", "taken": m["taken"]})
        print(f"  {m['file']} {im.size[0]} by {im.size[1]}, {len(buf.getvalue()) // 1024} KB")
    html = (HERE / "effects.html").read_text(encoding="utf-8")
    html = html.replace("/*PHOTOS*/[]", json.dumps(photos), 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"{len(photos)} photos, {OUT} is {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
