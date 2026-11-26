# 256bit7

A Windows screensaver for your Amazon Photos. Free and open source, from the people behind [24bit7](https://github.com/24bit7/24bit7).

Early days. What works today, from the command line:

- Sign in to Amazon Photos in a window of the app's own. You type your password and any code yourself; the app never sees them.
- Index the whole library, Family Vault included, with the tags and face groups Amazon has worked out.
- Keep screen-sized copies only, under a gigabyte for thousands of photos, so a small disk is fine.
- Pick photos at random, leaning away from ones shown lately, with rules by date, person and tag.

Coming: the screensaver itself (fade, slide, drift, and prints piling on a table), rules such as Evie on her birthday and the family at Christmas, and Alexa requests.

## How it works

Amazon Photos has no public API, so 256bit7 talks to the same web endpoints the Amazon Photos site uses, signed in with your own session. Nothing in your account is ever changed: it searches and fetches screen-sized copies, that's all. If Amazon changes those endpoints, 256bit7 stops until it's updated.

## Trying it

Needs Python 3.12 or later on Windows, with the WebView2 runtime (it comes with Edge).

```
py -m pip install httpx Pillow pywebview
py cli.py signin
py cli.py refresh
py cli.py stats
py cli.py fetch 5
```

Cookies are saved in `cache\cookies.json` and never leave your PC. `cache\` and `.env` are ignored by git.

## Developing

```
py -m pip install -r tests\requirements.txt
py -m pytest -q tests
```

The tests run against a fake Amazon; nothing touches your account or the internet. `DECISIONS.md` records the design calls and why.

## Licence

MIT. See `LICENSE`.
