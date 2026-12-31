# 256bit7

A Windows screensaver for your Amazon Photos. Free and open source, from the people behind [24bit7](https://github.com/24bit7/24bit7).

Early days. What works today, from the command line:

- Sign in to Amazon Photos in a window of the app's own. You type your password and any code yourself; the app never sees them.
- Index the whole library, Family Vault included, with the tags and face groups Amazon has worked out.
- Keep someone off the screen: name their face group in Amazon Photos with "skip" in it (skip1, skip2 and so on). A photo is skipped when its only named faces are Skip ones; with one of your people named in it too, it still shows.
- Keep only a rolling hundred megabytes of screen-sized copies, about four hundred photos, so a small disk is fine and there's an hour of show if Amazon is down.
- Pick photos at random, new ones first and leaning away from ones shown lately, with rules by date, person and tag.
- Run the show full screen: fade, slide, drift, and prints piling on a table, with a blurred backdrop and the date in the bottom left corner. On a screen that runs under fifty frames a second at its own size, such as a 4K TV on an older graphics card, the show runs at 1080p at sixty for smooth motion and puts the screen back after. Any key, click or real mouse move ends it, except R, which turns a sideways photo, Delete, which marks a photo to remove, the left and right arrows, which step back through the last twenty photos and on again, and W and N, which hide or show the weather, time and countdowns, and the news.
- Delete, during the show, marks the photo on screen to remove from Amazon, and pressed again takes the mark off. Marked photos stay out of the show and go in `Photos to Remove.csv` in your Documents folder, with the date taken, file name, account, people and a link. 256bit7 never deletes anything from Amazon: that part is yours. Delete a row to put its photo back. Photos you've removed drop off the list after the next daily refresh.
- The weather from Open-Meteo, in five parts: now, the next five days, today's chance of rain hour by hour, the wind on a compass, and near the sea the tides, today and tomorrow in one curve (wind and tides are off to start with). As they come into sight the rain bars grow, the needle swings round and the tide draws itself, once in ten minutes at most, and at midnight the countdowns roll down by a day. The wind is in miles an hour in the UK and the US, and kilometres an hour elsewhere. Each part goes left, right, top or bottom, or off, with a fade, a panel or nothing behind it. Left and right sit in the photo's border and hide when a photo fills that side, or show over it if you'd rather; top and bottom sit over the photo. Small, medium or large: small fits beside an ordinary landscape photo. The tides come from a model of the world's seas: fine for a walk on the beach, not for a boat. The time and date, and countdowns to the next one to eight dates (six unless you change it), are placed the same way and are off to start with: birthdays from Settings, Pancake Day, Mother's Day, Easter, Father's Day, the May, spring and August bank holidays, Halloween, Guy Fawkes, Christmas and New Year's Eve, any of which can be left out, and dates of your own, on a day or on a weekday such as the second Sunday in May, whichever come next. They need no town and no internet. Headlines along the bottom, top or centre from any of BBC News, Sky News, Al Jazeera, RNZ, the New York Times, CBS News and NBC News, taking turns, crawling along one line over a soft fade, one at a time, skipping any with words you list for that source (Quiz* and Watch* for the BBC to start with). Both on by default; the weather needs your town in Settings.
- Borders round the screen on special days, under the weather and the news: fairy lights at Christmas, cobwebs and pumpkins at Halloween, fireworks on Guy Fawkes Night, daffodils and eggs at Easter, bunting and balloons on a birthday. Off by default; each rule picks its own.
- A photo on its side? Press R while it's showing and it turns a quarter turn. Your PC remembers, so it's the right way up from then on. Amazon itself isn't touched.
- A settings window: tick the effects you want from thirteen (several shuffle, a different one on every photo), the hold time, backdrop and date, whose account a photo came from before the date ("Jo: 25 December 2023"), On This Day (a photo from today's date in an earlier year every so many photos, held a little longer, "Three years ago today"), whether to show everything, only photos with people in them, or people and scenery, the weather (town, Celsius or Fahrenheit, highs or highs and lows, where each part sits, what's behind it, and the size) the news (the sources, where it sits, the size, the background, and words to skip), borders, Refresh Now, Sign In and Out, Preview.

- Birthdays: a date against each person Amazon knows, and on the day it's their photos. Rules for Christmas, Halloween Faces, Halloween, Guy Fawkes Night, Easter weekend and April Fools come built in, each editable: photos from those days in earlier years, mixed in or on their own.
- Silly Faces: tick it on a rule and, while that rule runs, every face in a photo gets the same look: sunglasses, a moustache, a party hat, a dog's ears and nose, googly eyes, a Santa hat, cat's eyes, a funny face (big eyes, a tiny mouth, a big head, squashed) or a face swap. Or a Cut Out: the face is cut out, roughly on purpose, and pasted into a mugshot or a Wild West Wanted poster, charged with farting in the car or another silly crime, named when the photo has one face and one named person. A Cut Out needs a big face looking at the camera. Or a Speech Bubble: the biggest face says something daft in a comic bubble ("I've done a little burp"), and two faces about as big have a little chat; a photo Amazon has tagged with pizza, a hat or a cup gets a line about it half the time. The next photo gets a different one.
- A photo taken on today's date in an earlier year says so instead of the date: "Three years ago today". Only photos with faces in are shown. April Fools has it ticked. Zombies and demons only come out on Halloween: Halloween Faces turns every face into one or the other on 31 October, as does any Silly Faces rule whose days take in the 31st. The faces are found on your PC by Google's MediaPipe face tracker, which comes with 256bit7; no photo leaves the PC.
- Profiles: save the show's settings under a name (Home, Nana Special, Christmas Party) and switch between them. One is the everyday profile, the one Windows runs; Preview runs the one on screen. Birthdays, the Source names and the Amazon account are shared by every profile. A rule can run every day, and only between certain hours ("only from 00:00 to 01:00", which may run past midnight).

- Alexa: "Alexa, ask photo box to show Evie", "play Nana Special", "who's this", "stop". See below.

## Alexa

Say "Alexa, open photo box" for the show, or "Alexa, ask photo box to…":

- "show Evie", or "show Evie and Bear": their photos from any year.
- "show Christmas": one of your rules, out of season too.
- "play Nana Special": the show with one of your profiles.
- "who's this": who's on screen, and when it was taken.
- "stop": ends the show.

A show you ask for lasts three hours, or as long as you say ("show Evie for a day", "for an hour", "for two days"). Until then every show is that one, Windows' screensaver too, and the screen stays on; then it's the everyday show again. A new request replaces it, and stop or End Now in Settings ends it. A rule for certain dates, such as Christmas, is one show instead. Names are matched on your PC, so nobody's name is in the skill.

Setting it up takes about twenty minutes, once:

1. Install [Tailscale](https://tailscale.com) on the PC and sign in. In PowerShell, run `tailscale funnel --bg --set-path /256bit7 http://127.0.0.1:52190`. (Git Bash turns `/256bit7` into a Windows folder name, so use PowerShell.) It sits beside any other Funnel path, 24bit7's included.
2. In 256bit7's Settings, tick Listen for Alexa under Voice and press OK. The listener starts now and with Windows from then on. The card shows the Address and the Key to copy.
3. At developer.amazon.com, open the Alexa console and Create Skill: name it photo box, Custom, Alexa-hosted (Python).
4. Build tab, Interaction Model, JSON Editor: paste `alexa\interaction_model.json`, then Save and Build.
5. Code tab: make a file called `skill_settings.py` beside `lambda_function.py` and paste in `alexa\skill_settings.py` with your Address and Key filled in. Paste `alexa\lambda_function.py` over `lambda_function.py`. Deploy.
6. Test tab: set testing to Development. Every Echo on your Amazon account can use it from then on.

Your Address and Key live only in the skill's `skill_settings.py` and on your PC. Without the key the listener answers nothing.

## How it works

Amazon Photos has no public API, so 256bit7 talks to the same web endpoints the Amazon Photos site uses, signed in with your own session. Nothing in your account is ever changed: it searches and fetches screen-sized copies, that's all. If Amazon changes those endpoints, 256bit7 stops until it's updated.

## Installing the screensaver

`build.bat` makes `dist\256bit7.scr` and `dist\256bit7.exe` (tests first, then PyInstaller). Keep the two together: the .exe is what listens for Alexa, since Windows runs anything ending .scr as the screensaver. Put the file in a folder of your own, right-click it and choose Install, or pick 256bit7 in Windows' Screen Saver Settings. Its settings, index and cache live beside it in that folder. To sign in to Amazon Photos and choose your effects, right-click the file and choose Configure, or press Settings in the Windows dialog (double-clicking a .scr runs the screensaver, as Windows has always done); the first sign-in indexes your library.

## Trying it from the folder

Needs Python 3.12 or later on Windows, with the WebView2 runtime (it comes with Edge).

```
py -m pip install httpx Pillow pywebview segno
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
