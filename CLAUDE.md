# 256bit7: working notes for Claude Code

256bit7 is a Windows screensaver that shows Ben's photos from Amazon Photos, with effects (slide, fade, zoom-crossfade, a framed print layered on the last), and rules that pick what to show by date and person: Evie on Evie's birthday, the family at Christmas. Later, Alexa requests ("show me Evie") through the same kind of skill and listener as 24bit7's needle drop. Started 26 Nov 2026. The owner is Ben. The sister project is 24bit7 (`Documents\24bit7`), the music recommender; its CLAUDE.md has the longer version of how we work.

## Product direction

- Ben's photos, on Ben's screen, from the library he already has. Prime gives unlimited photo storage, so Amazon Photos is the store of record and nothing is copied in full: the screensaver keeps only screen-sized copies in `cache\`.
- Honest about the source: Amazon Photos has no public API. We ride the unofficial `amazon-photos` library (cookies from the browser, undocumented endpoints). It may break without notice. Say so in the UI when it does, don't fail silently.
- Few settings. Rules live in one small file the app edits, not a settings maze.
- No AI needed for the core: dates come from EXIF, people from Amazon's own face tags. AI is for later ideas only (the photo clean-up, which Ben parked on 26 Nov after deleting a thousand photos by hand).
- Nothing in the account is changed by the screensaver. Anything that trashes or moves is a separate tool, opt-in, with a review step.

## How we work

- **Plan first.** Describe the design or fix and wait for Ben's go-ahead before writing code. Don't design and build in the same turn.
- **Pictures before code.** For anything on screen, mock it up (an artifact or a short real-window script) and show Ben before building. Prose is not a screen.
- **One task at a time.** Short updates. Wait for Ben to confirm a step is done.
- **Check the code, don't assume.** Read the library source before saying what it does.
- **Every fix gets a guard test** in `tests\` that fails without the fix. Tests run against a fake world, never the real account.
- Don't commit or push without Ben's say-so.
- **Colleagues at the next desk.** Plain, friendly, first names, no ceremony. Lead with the answer. Dry humour fine. Good ideas get a yes, once. Push back properly once on settings nobody needs, problems nobody has or a lot of code for a small gain; if Ben still says go, "for the record" once and build it well. Don't push back on taste. Ben calls Claude "Claude" in every project; no persona.
- **Worth remembering.** When something works well or badly, either of us says so and Claude writes it here with the why.
- **The clock.** `.claude\hooks\clock.py` (wired in the gitignored `.claude\settings.local.json`, this PC only) prints one line per message: the time, first message or not, how long since Ben's last message, how long since the last commit. Under thirty minutes: carry on. Thirty minutes to three hours: one joke to reconnect, then back to it. Over three hours: a greeting that fits the time of day, ask what he's been up to. First message after a day or more: also say where we left off and the state of the folder before touching anything.

## Working remotely

Ben often drives from his phone and can't see the screen, use the mouse or read the terminal. Do the hands-on steps yourself, keep replies phone-length, one question at a time. Ask before opening real windows. The Amazon cookies are his to paste into `.env` at the PC: never ask him to send them in chat.

## What we know about the library (26 Nov 2026, probe run against Ben's account)

`amazon-photos` 0.0.97 (github.com/trevorhobenshield/amazon_photos), endpoints last confirmed by its author December 2023. Still answers in November 2026, with two fixes of our own:

- **Cookies rotate.** The pasted Cookie header worked for about half an hour on 26 Nov, then every call was 401 while the browser stayed signed in. Amazon issues new session tokens as you go, and a static copy falls behind. `amazon.Amazon` saves its jar to `cache\cookies.json` after every session and prefers it to `.env` when newer; the app must sign in through its own browser profile (stage four) rather than share Ben's Chrome session.
- **Cookies: the three named in its README are no longer enough.** Amazon answers 401 "Get error during session authentication" with only `session-id`, `ubid-acbuk` and `at-acbuk`. The whole Cookie header from one `drive/v1` request in the browser's Network tab works (seventeen cookies, among them `x-acbuk`, `sess-at-acbuk`, `session-token`). `.env` holds it on one `COOKIE=` line; `probe.read_env` parses it. Which extra ones matter hasn't been narrowed down and needn't be.
- **The UK address is wrong in the library:** `at-acbuk` makes it build `www.amazon.uk`, which doesn't resolve, and its backoff spins for four minutes on DNS. `probe.UKAmazonPhotos` subclasses it to use `co.uk`. Its `cdproxy` (uploads only) is then unset; we don't upload.
- The constructor scans the whole library into a parquet file unless one exists. Keep one in `cachep.parquet`.
- `GET {drive_url}/search` with `filters=type:(PHOTOS)`, `sort=['contentProperties.contentDate DESC']`, `limit` up to 200 and `offset` pages the library newest first; `searchContext=customer` is Ben's own, `all` includes the Family Vault (two members: 3696 photos and 142 videos together against Ben's own 2300 and 85). Each node has `ownerId` (differs for family members), `contentProperties.contentDate`, `contentProperties.image.{dateTime,dateTimeOriginal,width,height,orientation,make,model}`, `name`, `id`.
- Aggregations come back on that same search with `searchContext=all&groupByForTime=year&limit=1`: `time` (years, with 34 photos in year 1000, meaning no date), `familyMembers`, `type`, `favorite`, `things` (85 on 26 Nov, `plant` 734 down to `tricycle`), `location` (10 places), `clusterId` and `allPeople` (the unnamed face groups, the same list), `people` (the groups Ben has named in Amazon Photos > People: `match` is the cluster id, `searchData.clusterName` the name; eleven on 26 Nov, Bear 600, Tori 512, Evie 467). Naming merges groups and gives the merged one a new id, so cluster ids aren't stable; names are what the index keeps. They were all empty until Ben turned on Image Recognition on 26 Nov; things filled within a quarter of an hour, faces within two hours. The library's `aggregations("people")` hits a `/search/aggregation` endpoint that now returns 400.
- **A node carries no tags or faces.** `keywords` and `labels` are empty lists, and a `/nodes/{id}` view has nothing more. Amazon only answers them through the search filters: `things:(plant)`, `people:(<cluster id>)` (quoted or not; `clusterId:(...)` takes the same ids, `allPeople:` is not a field), and filters combine with `AND`. So `Library._label` walks every thing and every named person after the main walk, about a hundred requests; unnamed groups are skipped. `location:(...)` returns 0 whatever the quoting, so places aren't indexed yet.
- **Sign In lands on the shop, not the app.** A signed-out visit to `/photos` goes to `/b/?node=12153286031` (the Photos landing page), then `/ap/signin`, `/ax/claim`, `/ap/mfa` (the code), then a passkey nudge at `/ax/claim/webauthn/nudge`, and back to `/b/`. The sign-in cookies are set before the nudge, so `signin.run` reads the cookies every two seconds wherever the browser is and saves as soon as the three are there. WebView2's `get_cookies` does return HttpOnly cookies: twenty saved on 26 Nov, `at-acbuk` among them. The profile under `cache\webview` keeps the session, so a second run saved and closed in four seconds.
- **Screen-sized copies:** `https://thumbnails-photos.amazon.co.uk/v1/thumbnail/{node_id}?ownerId={node's ownerId}&viewBox=1920` gives a longest side of 1920 (a portrait came back 1440 by 1920, 652 KB); `viewBox=1920,1080` fits inside that box (810 by 1080, 244 KB). No originals needed. The web app itself uses `viewBox=W,H&fit=clip`.
- `trash`, `restore`, `delete`, albums and hide exist in the library. Not used by the screensaver.

## Code layout

- `amazon.py`: the thin client for Amazon's private web API (search, walk, groups, thumbnail), with the cookie jar that saves itself after each session. The unofficial library is no longer imported: it dragged in pandas and pyarrow, retried 401s for four minutes and built the wrong UK address. Its endpoints are what `amazon.py` calls.
- `photos.py`: `Library` (SQLite index in `cache®bit7.db`, screen-sized JPEGs in `cache\photos\`, a hundred megabyte cap (about four hundred copies), least recently shown evicted), `Rule` (a span of the year, people, tags) and `pick` (random, leaning away from photos shown in the last three days).
- `signin.py`: the Sign In window (pywebview over WebView2, own profile in `cache\webview`); saves every amazon.co.uk cookie to `cache\cookies.json` and the browser's user agent to `cache\user_agent.txt` the moment the page comes back signed in, then closes. Ben types his password and any code himself; the app never sees them. `py cli.py signin`.
- `settings.py`: the settings in `settings.json` beside the app (effects ticked, hold, backdrop, caption, `show`: everything, people, people_and_scenery; `source` and `sources` {owner id: name}; `on_this_day`, `otd_every`, `otd_linger`), with defaults and bad values put right. `Library.owners()`, `me()` and `learn_me()` back the Source name boxes; `Library.on_this_day()` and `Feeder.next_on_this_day()` the slot every N photos, with `years_ago` and `linger` on the item for the page. `show.rule_from` turns `show` into a `Rule(faces=, scenery=)`; `photos.SCENERY` is the outdoor tag list; the index's `faces` flag comes from every face group, named or not (`_migrate` adds the column to an older index).
- `show.py`: the screensaver. `ui\effects.html` full screen in a frameless WebView2 window, loaded straight from disk (no server; photos are `file://` paths too). `Feeder` picks and fetches a couple of photos ahead on its own thread, falling back to cached photos when Amazon can't be reached; `Api` is what the page calls (`settings`, `next`, `quit`, `log`); a refresh runs in the background if the index is a day old. The page's live mode: no bar, no cursor, a new effect every eight photos when several are ticked, quit on a key, a click or the mouse moving more than a nudge. `py cli.py show`, or `show window` for a look while working. A window grab of WebView2 comes back black (it draws on the GPU), so the show is checked through `cache\show.log` (the page notes what it shows and any image that fails) and by eye on the TV.
- `config.py`: the settings window, `ui\settings.html` made live (`ConfigApi`: load, save, refresh with progress, sign_in as a second window in the same loop, sign_out clears the jar and the profile's cookies, preview runs the show in its own process, close). `py cli.py settings`.
- `cli.py`: signin, refresh, stats, fetch, groups, show, settings.
- `paths.py`: where the data lives. Beside the program (the repo folder for the scripts, the `.scr`'s own folder when packaged), falling back to `%LOCALAPPDATA%\256bit7` only when that folder can't be written. `main.py`: what `256bit7.scr` runs; reads Windows' switch (`/s` show, `/c` settings, `/p` ignored, none means settings). `build.bat`: tests, then PyInstaller into one exe (`--onefile --windowed --add-data "ui;ui"`), renamed `dist\256bit7.scr`. Publishes nothing. The `.scr` starts in under two seconds; its data sits in `dist\` beside it, so the dev folder and the `.scr` each have their own sign-in and index, which is fine (two sessions, not one shared).
- `tests\`: `fakes.FakeAmazon` and `fakes.fake_transport` stand in for Amazon; nothing touches the account. `py -m pytest -q tests`.
- `probe.py`: read-only check that the library still answers. Run first on any day the screensaver misbehaves. `probe.read_env` and `probe.UKAmazonPhotos` are the sign-in pieces until the app has its own module.
- `ui\effects.html`: the effects page, mock-up and renderer in one (no photos in it; `ui\build_effects.py` bakes `cache\mock\*.jpg` into `cache\effects_mock.html` for the mock-up, and live it asks Python). `ui\settings.html`: the settings window, mock-up and live page in one (the Rules box is a sketch, hidden live until stage three). Approved by Ben 26 Nov 2026.
- `DECISIONS.md`: dated log of design calls and why. Add an entry for any real design decision.
- `.env` (gitignored, from `.env.example`): a pasted Cookie line, only needed if Sign In can't be used. `cache\` (gitignored): `cookies.json` and `user_agent.txt` from Sign In, `webview\` (the browser profile), `256bit7.db`, `photos\`, `signin.log` (cookie names and pages, never values).
- A Windows screensaver is an exe that takes `/s` (run), `/c` or `/c:hwnd` (configure), `/p hwnd` (preview, which we ignore). Right-click a `.scr` and Install, or pick it in Screen Saver Settings, and Windows runs it from where it is. The `.scr` file type's default action is to run the show with `/S`, so double-clicking, `Start-Process` and anything else that goes through the shell starts the screensaver whatever switch you pass (26 Nov 2026: six "settings windows" opened from here were shows on Ben's TV). Right-click > Configure, Windows' Settings button, or a direct process start (`subprocess.Popen`, `ProcessStartInfo` with `UseShellExecute=false`) pass `/c` properly. Windows kills a running screensaver on the first input itself; the page's own quit-on-input matters for Preview.

## Quirks of developing from the Claude app

- **The Claude desktop app is a packaged (MSIX) app, and every process a session starts sees a private copy of AppData** (26 Nov 2026). Python, the `py` launcher and the built `.scr` run from here all read and write `AppData\Local\...` through an overlay under `AppData\Local\Packages\Claude_...\LocalCache\Local\`; `py` (itself a packaged app alias) has yet another view. What Windows and Ben see at the real path is different. Files moved into AppData from here landed in the overlay, and a tidy-up of the overlay deleted a sign-in and the index. So: no working data under AppData, which is why `paths.py` keeps it beside the program; and when a path under AppData looks wrong, check the overlay before concluding anything.
- A window grab of a WebView2 window comes back black (it draws on the GPU). Check the show through `cache\show.log` and by eye.

## Conventions

- User-facing text is plain British English, short sentences, numbers in words. No em dashes anywhere.
- Titles in proper case.
- Windows only. Ben's PowerShell is Windows PowerShell 5.1.

## Open items

- Probe ran green 26 Nov 2026 (see above). Next: mock up the effects and the rules screen. Ask Ben to check whether Amazon Photos > Settings offers image recognition or people tagging for his account; if not, local face matching is the route for Evie.
- Stage four (Sign In) was pulled forward on 26 Nov and built as `signin.py`; the settings window will call the same `signin.run`.
- Decide the renderer with a mock-up: WebView2 against pygame.
- Alexa comes after the screensaver works.
- Photo clean-up (screenshots, eczema shots) parked, 26 Nov 2026.
