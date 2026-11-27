# 256bit7

A Windows screensaver for your Amazon Photos. Free and open source, from the people behind [24bit7](https://github.com/24bit7/24bit7).

Early days. What works today, from the command line:

- Sign in to Amazon Photos in a window of the app's own. You type your password and any code yourself; the app never sees them.
- Index the whole library, Family Vault included, with the tags and face groups Amazon has worked out.
- Keep only a rolling hundred megabytes of screen-sized copies, about four hundred photos, so a small disk is fine and there's an hour of show if Amazon is down.
- Pick photos at random, leaning away from ones shown lately, with rules by date, person and tag.
- Run the show full screen: fade, slide, drift, and prints piling on a table, with a blurred backdrop and the date. Any key, click or real mouse move ends it.
- A settings window: tick the effects you want from thirteen (several shuffle, a different one on every photo), the hold time, backdrop and date, whose account a photo came from before the date ("Jo: 25 December 2023"), On This Day (a photo from today's date in an earlier year every so many photos, held a little longer, "Three years ago today"), whether to show everything, only photos with people in them, or people and scenery, Refresh Now, Sign In and Out, Preview.

- Birthdays: a date against each person Amazon knows, and on the day it's their photos. Rules for Christmas, Halloween, Guy Fawkes Night and Easter weekend come built in, each editable: photos from those days in earlier years, mixed in or on their own.
- Profiles: save the show's settings under a name (Home, Nana Special, Christmas Party) and switch between them. One is the everyday profile, the one Windows runs; Preview runs the one on screen. Birthdays, the Source names and the Amazon account are shared by every profile. A rule can run every day, and only between certain hours ("only from 00:00 to 01:00", which may run past midnight).

Coming: Alexa requests.

## How it works

Amazon Photos has no public API, so 256bit7 talks to the same web endpoints the Amazon Photos site uses, signed in with your own session. Nothing in your account is ever changed: it searches and fetches screen-sized copies, that's all. If Amazon changes those endpoints, 256bit7 stops until it's updated.

## Installing the screensaver

`build.bat` makes `dist\256bit7.scr` (tests first, then PyInstaller). Put the file in a folder of your own, right-click it and choose Install, or pick 256bit7 in Windows' Screen Saver Settings. Its settings, index and cache live beside it in that folder. To sign in to Amazon Photos and choose your effects, right-click the file and choose Configure, or press Settings in the Windows dialog (double-clicking a .scr runs the screensaver, as Windows has always done); the first sign-in indexes your library.

## Trying it from the folder

Needs Python 3.12 or later on Windows, with the WebView2 runtime (it comes with Edge).

```
py -m pip install httpx Pillow pywebview
py cli.py signin
py cli.py refresh
py cli.py stats
py cli.py fetch 5
py cli.py show
py cli.py show Nana Special
py cli.py settings
```

Cookies are saved in `cache\cookies.json` beside the program and never leave your PC. `cache\`, `settings.json` and `.env` are ignored by git.

## Developing

```
py -m pip install -r tests\requirements.txt
py -m pytest -q tests
```

The tests run against a fake Amazon; nothing touches your account or the internet. `DECISIONS.md` records the design calls and why.

## Licence

MIT. See `LICENSE`.
