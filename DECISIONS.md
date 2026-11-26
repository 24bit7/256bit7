# Decisions

Dated log of design calls and why. Newest at the bottom.

## 26 Nov 2026

- **Name: 256bit7.** Two hundred and fifty-six levels per channel is what every photo is made of; it keeps the family resemblance to 24bit7.
- **Amazon Photos is the source, through the unofficial library.** Prime gives unlimited photo storage, so moving clouds would cost money and a migration with no local disk to stage it on. The library still answers (probe, 26 Nov) with two fixes of ours: the co.uk address and the whole browser Cookie header instead of three named cookies. Google Photos closed its API to third parties in March 2025; iCloud has none; OneDrive and Dropbox stay the fallbacks if Amazon's endpoints die.
- **Only screen-sized copies are kept locally.** Amazon's thumbnail service resizes on request (`viewBox=1920,1080` gives about 250 KB), so the cache stays well under a gigabyte for the whole library. Ben is short of disk.
- **Face tagging comes from Amazon, not from us.** Ben turned on Tag Photos and Tag Specific People in Amazon Photos > Image Recognition; keyword and place groups covered the old photos within a quarter of an hour, faces take longer. Local face matching stays the fallback if the People group never fills.
- **Four effects, chosen by ticks.** Fade, Slide, Drift (zoom and pan under a crossfade; a true morph between unrelated photos looks wrong, so none) and Prints (framed prints piling on a dark table with the date in the margin). Ben: all four stay. Each gets a tick: one ticked runs it, several shuffle, all four is the default. No separate shuffle switch.
- **Blurred backdrop and the date caption are on by default.** Both toggles were in the mock-up; Ben had no objection.
- **Photo clean-up is parked.** Ben deleted over a thousand photos by hand on 26 Nov; the screensaver leads.
- **Our own client, not the unofficial library.** `amazon.py` calls the same endpoints with httpx and nothing else: the library needs pandas and pyarrow, retries a 401 for four minutes, and builds amazon.uk for UK cookies. Its source stays the reference for what the endpoints take.
- **Cookies are kept in a jar that saves itself.** The pasted cookies died within the hour because Amazon rotates session tokens. The jar is written back after every session; the proper fix is the app signing in through its own browser profile so the rotation happens in a jar only it uses.
- **Sign In is a WebView2 window of our own, built first.** Pulled forward from stage four on 26 Nov after the pasted cookies died. The app gets a session separate from Chrome's; only `amazon.Amazon` uses it afterwards, so nothing rotates it from under us. pywebview over the WebView2 runtime that ships with Edge, no Playwright, no browser download.
- **Tags and faces are indexed by walking Amazon's groups, not read off the photos.** A node from the search carries neither (26 Nov, after Image Recognition had filled); only the filters `things:(plant)` and `clusterId:(...)` know. One short walk per group, about a hundred and seventy five requests, puts a refresh at under two minutes for the whole library, which is fine for something that runs once a day. A face group is kept by its cluster id until Ben names it in Amazon Photos > People.
- **Sign In saves on cookies, not on the page.** Amazon sends a signed-in visitor to its Photos shop page and then a passkey nudge, never to the app, so waiting for the app's address lost Ben's first sign-in. The window now saves the moment the three sign-in cookies exist, whatever page it is on.
