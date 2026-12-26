"""The weather and the news in Settings and on the show page (Ben, 25 Dec 2026). Nothing goes online:
the forecast and the feed are pretend ones."""
import json
import re
from pathlib import Path

import pytest

import config
import settings as settings_mod
import show
import news
import weather
from settings import clean, clean_flat, flat
from show import Api, Feeder
from test_weather import NOON, forecast

UI = Path(__file__).resolve().parent.parent / "ui"
HOVE = {"name": "Hove", "admin1": "England", "country": "United Kingdom", "country_code": "GB", "lat": 50.83, "lon": -0.17}


# ---- the settings

def test_weather_and_news_are_on_by_default_highs_only_on_the_right_and_news_at_the_bottom():
    s = clean_flat({})
    assert s["weather"] and s["news"] and s["rain_chart"]
    assert (s["weather_days"], s["weather_at"], s["news_at"]) == ("highs", "right", "bottom")
    assert (s["town"], s["place"], s["units"]) == ("", None, "")


def test_bad_weather_settings_are_put_right():
    s = clean_flat({"weather": 0, "weather_days": "lows", "weather_at": "middle", "news_at": "left", "units": "kelvin",
                    "town": "  Hove   East  Sussex ", "place": {"name": "Hove", "lat": "50.83088", "lon": -0.1672, "country_code": "gbr"}})
    assert s["weather"] is False and s["weather_days"] == "highs" and s["weather_at"] == "right" and s["news_at"] == "bottom"
    assert s["units"] == "" and s["town"] == "Hove East Sussex"
    assert s["place"] == {"name": "Hove", "admin1": "", "country": "", "country_code": "GB", "lat": 50.83, "lon": -0.17}
    for bad in ({"name": "X", "lat": 200, "lon": 0}, {"name": "", "lat": 1, "lon": 1}, {"lat": "x", "lon": 1, "name": "X"}, "Hove"):
        assert clean_flat({"place": bad})["place"] is None, bad


def test_the_town_and_units_are_shared_and_the_rest_is_per_profile():
    s = clean({"town": "Hove", "place": HOVE, "units": "fahrenheit",
               "profiles": {"Home": {"weather_at": "left", "news": False}, "Nana": {"weather_at": "top", "weather_days": "highs_lows"}}})
    assert s["town"] == "Hove" and s["place"] == HOVE and s["units"] == "fahrenheit"
    assert "town" not in s["profiles"]["Home"] and "place" not in s["profiles"]["Nana"]
    home, nana = flat(s, "Home"), flat(s, "Nana")
    assert (home["weather_at"], home["news"], home["place"]) == ("left", False, HOVE)
    assert (nana["weather_at"], nana["weather_days"], nana["news"], nana["units"]) == ("top", "highs_lows", True, "fahrenheit")


def test_news_from_the_bbc_with_a_fade_and_each_source_keeps_its_own_skip_words():
    # Ben, 26 Dec 2026: "Filters should only apply to each news source", Fade by default, the four plus three US ones
    s = clean_flat({})
    assert (s["news_from"], s["news_shade"], s["news_skips"]) == ("bbc", "fade", {"bbc": ["Quiz*", "Watch*"]})
    assert list(news.SOURCES) == ["bbc", "sky", "aljazeera", "rnz", "nyt", "cbs", "nbc"]
    for k in news.SOURCES:
        assert clean_flat({"news_from": k})["news_from"] == k
    assert clean_flat({"news_from": "cnn", "news_shade": "black"})["news_from"] == "bbc"
    assert clean_flat({"news_shade": "black"})["news_shade"] == "fade"
    assert [clean_flat({"news_shade": v})["news_shade"] for v in ("band", "none")] == ["band", "none"]
    skips = clean_flat({"news_skips": {"bbc": [], "sky": ["  live  ", "Live", "", 7, "*", "x" * 60], "cnn": ["x"]}})["news_skips"]
    assert skips == {"bbc": [], "sky": ["live", "x" * 40]}, "the BBC's both removed stays removed; an unknown source goes"
    assert clean_flat({"news_skips": {"sky": ["Live*"]}})["news_skips"] == {"bbc": ["Quiz*", "Watch*"], "sky": ["Live*"]}
    assert clean_flat({"news_skip": ["Sport"]})["news_skips"] == {"bbc": ["Quiz*", "Watch*"]}, "last night's list goes"
    whole = clean({"news_skips": {"sky": ["Live*"]}, "profiles": {"Home": {"news_from": "sky"}, "Nana": {"news_shade": "band"}}})
    assert "news_skips" not in whole["profiles"]["Home"], "shared, not per profile"
    home, nana = flat(whole, "Home"), flat(whole, "Nana")
    assert (home["news_from"], home["news_skips"]["sky"]) == ("sky", ["Live*"])
    assert (nana["news_from"], nana["news_shade"], nana["news_skips"]["sky"]) == ("bbc", "band", ["Live*"])


# ---- the show's side

def test_no_weather_without_a_town_and_the_units_follow_the_country_unless_chosen(tmp_path):
    def made(**kw):
        s = {**clean_flat({}), **kw}
        return show.outside(s, weather_path=tmp_path / "w.json", news_path=tmp_path / "n.json")
    forecast_, news_ = made()
    assert forecast_ is None and news_ is not None, "no town: no weather, but the news"
    assert made(place=HOVE)[0].unit == "celsius"
    assert made(place={**HOVE, "country_code": "US"})[0].unit == "fahrenheit"
    assert made(place={**HOVE, "country_code": "US"}, units="celsius")[0].unit == "celsius", "the expat in Texas"
    assert made(place=HOVE, units="fahrenheit")[0].unit == "fahrenheit"
    assert made(place=HOVE, weather=False, news=False) == (None, None)
    bbc = made()[1]
    assert (bbc.source, bbc.name, bbc.skip) == ("bbc", "BBC News", ["Quiz*", "Watch*"])
    sky = made(news_from="sky", news_skips={"bbc": ["Quiz*"], "sky": ["Live*"]})[1]
    assert (sky.source, sky.name, sky.skip, sky.kept.key) == ("sky", "Sky News", ["Live*"], news.SOURCES["sky"][1])
    assert made(news_from="rnz")[1].skip == [], "a source with no words skips nothing"


def test_the_page_gets_the_weather_and_news_or_none_and_never_an_error(tmp_path):
    class Boom:
        def now(self):
            raise RuntimeError("bad")

    class Fine:
        def now(self):
            return {"source": "BBC News", "headlines": ["One"]}
    logged = []
    feeder = Feeder(None, lambda: None, log=logged.append)
    api = Api(feeder, {}, weather=Boom(), news=Fine())
    assert api.weather() is None and logged and "weather" in logged[0]
    assert api.news() == {"source": "BBC News", "headlines": ["One"]}
    assert Api(feeder, {}).weather() is None and Api(feeder, {}).news() is None
    assert [a for a in vars(api) if not a.startswith("_")] == [], "pywebview walks public attributes"


def test_settings_looks_the_town_up_and_says_so(monkeypatch):
    api = config.ConfigApi({})
    monkeypatch.setattr(weather, "find_place", lambda text: dict(HOVE) if text == "Hove" else None)
    assert api.find_town("Hove") == {"place": HOVE, "line": "Hove, England, United Kingdom", "units": "celsius"}
    assert api.find_town("Nowhere") == {"place": None, "error": "Not found. Try the nearest big town."}

    def offline(text):
        raise OSError("no internet")
    monkeypatch.setattr(weather, "find_place", offline)
    assert "Couldn't reach Open-Meteo" in api.find_town("Hove")["error"]


def test_the_page_and_python_agree_where_fahrenheit_is_used():
    html = (UI / "settings.html").read_text(encoding="utf-8")
    listed = re.search(r"const FAHRENHEIT = \[([^\]]*)\]", html).group(1)
    assert set(re.findall(r"'([A-Z]{2})'", listed)) == weather.FAHRENHEIT


# ---- the settings page, with a stand-in for pywebview.api

@pytest.fixture
def settings_page():
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    with edge.Page((UI / "settings.html").as_uri()) as p:
        p.wait_for("typeof fillTown === 'function'")
        p.eval("""window.calls = []; window.reply = {}; window.pywebview = {api: new Proxy({}, {get: (_, name) =>
                    async (...args) => { calls.push([name, ...args]); return reply[name]; }})}; true""")
        yield p


def test_the_settings_page_saves_the_weather_and_news_and_finds_the_town(settings_page):
    p = settings_page
    p.eval(f"fill({json.dumps(settings_mod.flat(settings_mod.DEFAULTS))}); fillTown({{}}); true")
    v = p.eval("flatValues()")
    assert (v["weather"], v["weather_days"], v["rain_chart"], v["weather_at"], v["news"], v["news_at"]) == (
        True, "highs", True, "right", True, "bottom")
    assert (v["town"], v["place"], v["units"]) == ("", None, "")
    assert p.eval("segValue('#units', 'units')") == "celsius", "no town yet: Celsius shown"
    # typing a town: looked up, found, and an American town shows Fahrenheit without fixing it
    p.eval(f"reply.find_town = {json.dumps({'place': {**HOVE, 'name': 'Austin', 'country_code': 'US', 'country': 'United States', 'admin1': 'Texas'}, 'line': 'x', 'units': 'fahrenheit'})}; true")
    p.eval("window.t = document.getElementById('town'); t.value = 'Austin'; t.dispatchEvent(new Event('change')); true")
    p.eval("townDone()")
    assert p.eval("document.getElementById('townFound').textContent") == "Found: Austin, Texas, United States."
    assert p.eval("calls.find(c => c[0] === 'find_town')") == ["find_town", "Austin"]
    v = p.eval("flatValues()")
    assert v["place"]["name"] == "Austin" and v["units"] == "" and p.eval("segValue('#units', 'units')") == "fahrenheit"
    p.eval("document.querySelector('#units [data-units=celsius]').click(); true")
    assert p.eval("flatValues().units") == "celsius", "clicked: kept"
    # the other choices
    p.eval("""document.querySelector('#weatherAt [data-at=top]').click(); document.querySelector('#weatherDays [data-days=highs_lows]').click();
              document.querySelector('#newsAt [data-at=top]').click(); document.querySelector('[data-switch=rain_chart]').click(); true""")
    v = p.eval("flatValues()")
    assert (v["weather_at"], v["weather_days"], v["news_at"], v["rain_chart"]) == ("top", "highs_lows", "top", False)
    # not found: said so, nothing kept
    p.eval("reply.find_town = {place: null, error: 'Not found. Try the nearest big town.'}; t.value = 'Qqq'; t.dispatchEvent(new Event('change')); true")
    p.eval("townDone()")
    assert p.eval("[document.getElementById('townFound').textContent, flatValues().place]") == ["Not found. Try the nearest big town.", None]
    # Weather off hides its rows; News off hides its one
    p.eval("document.querySelector('[data-switch=weather]').click(); document.querySelector('[data-switch=news]').click(); true")
    assert p.eval("[document.getElementById('weatherSub').classList.contains('on'), document.getElementById('newsSub').classList.contains('on')]") == [False, False]
    # the town and units go with the shared parts, not a profile
    out = p.eval("values()")
    assert out["town"] == "Qqq" and out["units"] == "celsius" and "town" not in out["profiles"][out["current"]]


# ---- the show page, with a stand-in for pywebview.api

SHOW_API = """<script>
window.calls = { quit: 0 };
window.pywebview = { api: {
  settings: async () => (__SETTINGS__),
  next: async () => ({ src: '__PHOTO__', id: 'p' + Math.random(), taken: null, people: [], ...(__ITEM__) }),
  weather: async () => (__WEATHER__),
  news: async () => ({ source: 'BBC News', headlines: ['First story', 'Second story', 'Third story'] }),
  showing: async () => true, turn: async () => null,
  quit: async () => { calls.quit++; }, log: async () => null, hide_cursor: async () => null,
} };
addEventListener('load', () => dispatchEvent(new Event('pywebviewready')));
</script>"""


def show_page(tmp_path, photo_size, item=None, **settings):
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from PIL import Image
    Image.new("RGB", photo_size, (40, 90, 160)).save(tmp_path / "photo.jpg")
    s = {**clean_flat({}), "effects": ["fade"], "hold": 30, "caption": False, "place": HOVE, **settings}
    fake = (SHOW_API.replace("__SETTINGS__", json.dumps(s)).replace("__PHOTO__", (tmp_path / "photo.jpg").as_uri()).replace("__ITEM__", json.dumps(item or {}))
            .replace("__WEATHER__", json.dumps(weather.shape(forecast(chance={13: 70, 14: 85}), "celsius", NOON))))
    page = (UI / "effects.html").read_text(encoding="utf-8")
    (tmp_path / "show.html").write_text(page.replace("<head>", f'<head><base href="{UI.as_uri()}/">' + fake, 1), encoding="utf-8")
    p = edge.Page("about:blank")
    p._call("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
    p._call("Page.navigate", url=(tmp_path / "show.html").as_uri())
    p.wait_for("typeof out !== 'undefined' && !!out.weather && !!out.news && !!last", 20)
    return p


KEY = "document.dispatchEvent(new KeyboardEvent('keydown', {key: '%s'}))"
ON = "document.getElementById('%s').classList.contains('on')"


def test_the_column_sits_beside_a_photo_with_room_and_w_and_n_dont_end_the_show(tmp_path):
    p = show_page(tmp_path, (400, 300))  # four by three: a 240 pixel border each side on a 1920 by 1080 screen
    try:
        p.wait_for(ON % "weather", 5)
        assert p.eval("weatherBox.className") == "col right on"
        assert p.eval("weatherBox.querySelector('.now').textContent") == "8°"
        assert p.eval("weatherBox.querySelector('.words').textContent") == "Rain from 1 pm"
        assert p.eval("[...weatherBox.querySelectorAll('.day > span:first-child')].map(s => s.textContent)") == ["Today", "Sat", "Sun", "Mon", "Tue"]
        assert p.eval("[weatherBox.querySelectorAll('.hi').length, weatherBox.querySelectorAll('.dim').length]") == [5, 0], "highs only"
        assert p.eval("getComputedStyle(weatherBox.querySelector('.hi')).color") == "rgb(124, 196, 255)", "highs in the chart's blue"
        assert p.eval("[weatherBox.querySelectorAll('.bars i').length, weatherBox.querySelectorAll('.bars i.past').length, "
                      "weatherBox.querySelector('.bars i.now') && weatherBox.querySelector('.bars i.now').style.height]") == [16, 5, "5%"]
        box = p.eval("JSON.stringify(weatherBox.getBoundingClientRect())")
        assert json.loads(box)["left"] >= 1680, "inside the right border"
        assert p.eval(ON % "news") and "BBC News" in p.eval("newsBox.textContent")
        p.eval(KEY % "w")
        p.wait_for("!" + ON % "weather", 5)
        p.eval(KEY % "n")
        p.wait_for("!" + ON % "news", 5)
        p.eval(KEY % "W")
        p.wait_for(ON % "weather", 5)
        p.eval(KEY % "n")
        p.wait_for(ON % "news", 5)
        assert p.eval("calls.quit") == 0, "W and N don't end the show"
        first = p.eval("newsBox.textContent")
        p.eval(KEY % "ArrowRight")
        p.wait_for(f"newsBox.textContent !== {json.dumps(first)}", 5)
        assert p.eval("newsBox.textContent").startswith("BBC News"), "a new headline with the new photo"
        p.eval(KEY % "x")
        p.wait_for("calls.quit === 1", 5)
    finally:
        p.close()


def test_a_photo_that_fills_the_side_hides_the_column_and_prints_never_do(tmp_path):
    p = show_page(tmp_path, (1600, 900), weather_at="left")  # sixteen by nine: no border
    try:
        p.wait_for("weatherBox.className === 'col left'", 5)
        assert not p.eval(ON % "weather")
        p.eval("fitOutside(400, 300)")
        assert p.eval(ON % "weather"), "a four by three photo leaves room"
        p.eval("fitOutside(1000, 700)")  # a 240 pixel border would need four by three or narrower
        assert not p.eval(ON % "weather")
        p.eval("fitOutside(0, 0)")
        assert p.eval(ON % "weather"), "Prints: the photos lie on a table"
    finally:
        p.close()


def test_top_and_bottom_strips_always_show_and_the_headline_sits_inside_the_weather(tmp_path):
    p = show_page(tmp_path, (1600, 900), weather_at="bottom", weather_days="highs_lows", rain_chart=False)
    try:
        p.wait_for(ON % "weather", 5)
        assert p.eval("weatherBox.className") == "strip bottom on", "over the photo, whatever its shape"
        assert p.eval("[weatherBox.querySelectorAll('.hi').length, weatherBox.querySelectorAll('.dim').length]") == [5, 5], "highs and lows"
        assert p.eval("weatherBox.querySelectorAll('.bars').length") == 0, "no rain chart"
        news, wx = (json.loads(p.eval(f"JSON.stringify({b}.getBoundingClientRect())")) for b in ("newsBox", "weatherBox"))
        assert news["bottom"] <= wx["top"], "the headline sits just above the weather"
        p.eval("out.settings.news_at = 'top'; placeNews()")
        assert json.loads(p.eval("JSON.stringify(newsBox.getBoundingClientRect())"))["top"] < 60
        p.eval("out.settings.weather_at = 'top'; drawWeather()")
        news, wx = (json.loads(p.eval(f"JSON.stringify({b}.getBoundingClientRect())")) for b in ("newsBox", "weatherBox"))
        assert wx["top"] < 60 and news["top"] >= wx["bottom"], "both at the top: the headline just below the weather"
    finally:
        p.close()


def test_no_weather_to_hand_shows_none(tmp_path):
    p = show_page(tmp_path, (400, 300))
    try:
        p.wait_for(ON % "weather", 5)
        p.eval("out.weather = null; drawWeather()")
        assert not p.eval(ON % "weather")
        p.eval("out.settings.weather = false; out.weather = {}; drawWeather()")
        assert not p.eval(ON % "weather")
    finally:
        p.close()


LONG = ("Watch: Royals attend Christmas Day church service at Sandringham as crowds gather in the cold "
        "to wish the family a happy Christmas and the King reads his message")


def test_a_headline_types_out_and_a_long_one_slides_left_under_the_name(tmp_path):
    # Ben, 25 Dec 2026: "the news headlines don't have the type-out effect, and cut-off before they finish",
    # then 26 Dec: "if the 'BBC News' didn't move, and the line once completed along it's initial length then
    # scrolled left into the 'BBC News' prefix while the remainder of the text typed out"
    p = show_page(tmp_path, (400, 300))
    name = "newsBox.querySelector('.src').getBoundingClientRect().left"
    box = "(() => { const r = newsBox.getBoundingClientRect(); return [r.left, r.right, r.height]; })()"
    shown = "(() => { const l = newsBox.querySelector('.line').getBoundingClientRect(), d = newsBox.querySelector('.done').getBoundingClientRect(); return [d.left < l.left, d.right <= l.right + 1, l.right - d.right]; })()"
    try:
        short = json.dumps({"source": "Sky News", "headlines": ["Short one"]})
        p.eval(f"pywebview.api.news = async () => ({short}); out.news = {short}; out.headline = -1; nextHeadline(); true")
        p.wait_for("!newsBox.classList.contains('typing')", 10)
        at = p.eval(name)
        assert p.eval("newsBox.querySelector('.src').textContent") == "Sky News", "the source's own name"
        assert p.eval("newsBox.querySelector('.line').classList.contains('scrolled')") is False, "a short one doesn't move"
        assert p.eval(shown)[0] is False
        feed = json.dumps({"source": "BBC News", "headlines": [LONG]})
        p.eval(f"pywebview.api.news = async () => ({feed}); out.news = {feed}; out.headline = -1; nextHeadline(); true")
        p.eval("new Promise(r => setTimeout(r, 600))")
        part = p.eval("newsBox.querySelector('.done').textContent")
        assert 0 < len(part) < len(LONG) and LONG.startswith(part), "typing, part way"
        assert p.eval("newsBox.classList.contains('typing')") and not p.eval("newsBox.querySelector('.line').classList.contains('scrolled')")
        assert abs(p.eval(name) - at) < 1, "the name stays put"
        p.wait_for("newsBox.querySelector('.line').classList.contains('scrolled')", 10)
        assert p.eval("newsBox.classList.contains('typing')"), "full, and still typing as it slides"
        p.wait_for("!newsBox.classList.contains('typing')", 10)
        assert p.eval("newsBox.querySelector('.done').textContent") == LONG
        p.eval("new Promise(r => setTimeout(r, 200))")  # the last slide
        start_hidden, end_shown, gap = p.eval(shown)
        assert start_hidden and end_shown and gap < 12, "slid left: the start under the name, the last word showing at the end"
        assert abs(p.eval(name) - at) < 1, "the name still hasn't moved"
        left, right, height = p.eval(box)
        assert left >= 320 and right <= 1600 and height < 35, "one line, clear of the weather's column"
        # the minute's fresh feed brings the same headline: not typed again
        p.eval("showHeadline(); true")
        assert not p.eval("newsBox.classList.contains('typing')")
    finally:
        p.close()


BASELINE = """(el => { const s = document.createElement('span'); s.style.cssText = 'display:inline-block;width:0;height:0';
    el.appendChild(s); const y = s.getBoundingClientRect().bottom; s.remove(); return y; })"""


def test_the_headline_sits_level_with_the_date_with_or_without_a_border(tmp_path):
    # Ben, 26 Dec 2026: "it needs to go up slightly so it's inline with the date"
    for framed in (False, True):
        extra = {"item": {"border": "christmas", "taken": "2022-06-03T10:00:00Z"}, "borders": True} if framed else {"item": {"taken": "2022-06-03T10:00:00Z"}}
        p = show_page(tmp_path, (400, 300), caption=True, **extra)
        try:
            p.wait_for(ON % "news" + " && " + ON % "caption" + (" && document.body.classList.contains('framed')" if framed else ""), 10)
            p.wait_for("!newsBox.classList.contains('typing')", 10)
            date = p.eval(f"{BASELINE}(document.getElementById('caption'))")
            line = p.eval(f"{BASELINE}(newsBox.querySelector('.text'))")
            assert abs(date - line) < 1, (framed, date, line)
        finally:
            p.close()


def test_once_the_line_is_full_it_types_at_half_speed(tmp_path):
    # Ben, 26 Dec 2026: "It also needs to slow down when it hits the end and continues, it looks like it rushes"
    p = show_page(tmp_path, (400, 300))
    try:
        feed = json.dumps({"source": "BBC News", "headlines": [LONG]})
        p.eval(f"pywebview.api.news = async () => ({feed}); out.news = {feed}; out.headline = -1; nextHeadline(); true")
        count = "newsBox.querySelector('.done').textContent.length"
        p.wait_for(f"{count} >= 5", 5)
        a = p.eval(count); p.eval("new Promise(r => setTimeout(r, 600))"); typing = p.eval(count) - a
        p.wait_for("newsBox.querySelector('.line').classList.contains('scrolled')", 10)
        a = p.eval(count); p.eval("new Promise(r => setTimeout(r, 600))"); sliding = p.eval(count) - a
        assert typing >= 12 and sliding <= typing * 0.65 and sliding >= 5, (typing, sliding)
        assert p.eval("getComputedStyle(newsBox.querySelector('.text')).transitionDuration") == "0.066s", "each slide runs into the next"
    finally:
        p.close()


def test_the_shade_is_a_fade_by_default_a_band_or_none_and_follows_the_news(tmp_path):
    # Ben, 26 Dec 2026: "the text would look better behind a background ... a fade to a darker colour",
    # then "I like both, include as an option, A/B/None etc. let's go with A by default"
    p = show_page(tmp_path, (400, 300))
    rect = "(() => { const r = shadeBox.getBoundingClientRect(), n = newsBox.getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right, n.top, n.bottom]; })()"
    try:
        p.wait_for(ON % "news", 5)
        assert p.eval("shadeBox.className") == "fade bottom on"
        top, bottom, left, right, ntop, nbottom = p.eval(rect)
        assert bottom == 1080 and left == 0 and right == 1920 and top < ntop - 60, "from the bottom edge to well above the line"
        order = p.eval("[...document.body.children].map(e => e.id).filter(i => ['shade', 'frame', 'caption', 'news'].includes(i))")
        assert order == ["shade", "frame", "caption", "news"], "under the border, the date and the news"
        p.eval("out.settings.news_shade = 'band'; placeNews(); true")
        top, bottom, left, right, ntop, nbottom = p.eval(rect)
        assert p.eval("shadeBox.className") == "band bottom on"
        assert top < ntop and bottom > nbottom and abs((top + bottom) / 2 - (ntop + nbottom) / 2) < 6, "a band centred on the line"
        assert 240 < left < 320 and 1600 < right < 1680
        p.eval("out.settings.news_at = 'top'; out.settings.news_shade = 'fade'; placeNews(); true")
        top, bottom, left, right, ntop, nbottom = p.eval(rect)
        assert p.eval("shadeBox.className") == "fade top on" and top == 0 and bottom > nbottom + 60, "from the top edge when the news is at the top"
        p.eval("out.settings.news_shade = 'none'; placeNews(); true")
        assert not p.eval(ON % "shade")
        p.eval("out.settings.news_shade = 'fade'; placeNews(); true")
        p.eval(KEY % "n")
        assert not p.eval(ON % "news") and not p.eval(ON % "shade"), "N takes the shade with the news"
    finally:
        p.close()


def test_settings_picks_the_source_and_shade_and_each_source_keeps_its_own_skip_words(settings_page):
    p = settings_page
    p.eval(f"fill({json.dumps(settings_mod.flat(settings_mod.DEFAULTS))}); true")
    chips = "[...document.querySelectorAll('#skipWords .chip')].map(c => c.firstChild.textContent.trim())"
    pick = "document.getElementById('newsFrom').value = '%s'; document.getElementById('newsFrom').dispatchEvent(new Event('change')); true"
    assert p.eval("[...document.querySelectorAll('#newsFrom option')].map(o => [o.value, o.textContent])") == [[k, n] for k, (n, _) in news.SOURCES.items()]
    v = p.eval("flatValues()")
    assert (v["news_from"], v["news_shade"], v["news_skips"]) == ("bbc", "fade", {"bbc": ["Quiz*", "Watch*"]})
    assert p.eval(chips) == ["Quiz*", "Watch*"]
    p.eval("const a = document.getElementById('skipAdd'); a.value = '  Live*  '; a.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'})); true")
    p.eval("a.value = 'live*'; a.dispatchEvent(new Event('change')); true")
    p.eval("a.value = '*'; a.dispatchEvent(new Event('change')); true")
    assert p.eval(chips) == ["Quiz*", "Watch*", "Live*"], "added once, and a star alone isn't a word"
    p.eval(pick % "sky")
    assert p.eval(chips) == [], "Sky has its own list"
    p.eval("a.value = 'Sport'; a.dispatchEvent(new Event('change')); true")
    p.eval(pick % "bbc")
    p.eval("document.querySelectorAll('#skipWords .chip')[0].click(); true")
    p.eval("document.querySelector('#newsShade [data-shade=band]').click(); true")
    p.eval(pick % "sky")
    v = p.eval("flatValues()")
    assert (v["news_from"], v["news_shade"]) == ("sky", "band")
    assert v["news_skips"] == {"bbc": ["Watch*", "Live*"], "sky": ["Sport"]}
    assert "news_skips" not in p.eval("profileValue()") and p.eval("values().news_skips") == v["news_skips"], "shared"
    # a profile's own settings carry no skip words, so switching profiles keeps them
    p.eval(f"fill({json.dumps({k: v for k, v in settings_mod.DEFAULTS['profiles']['Home'].items()})}); true")
    assert p.eval("flatValues().news_skips") == v["news_skips"] and p.eval("flatValues().news_from") == "bbc"


def test_in_prints_the_column_goes_once_a_print_lands_in_it(tmp_path):
    # Ben, 25 Dec 2026: "when the photos overlay ... the weather needs to disappear once it's in the way"
    p = show_page(tmp_path, (400, 300), effects=["prints"])
    try:
        p.wait_for("prints.length === 1 && !!prints[0].rect", 10)
        p.wait_for(ON % "weather", 5)  # the first print lands near the middle, clear of the column
        p.eval("prints.push({rect: {l: 1460, t: 200, r: 1660, b: 400}}); printsFit(); true")  # just short of the strip and the tilt
        assert p.eval(ON % "weather")
        p.eval("prints.push({rect: {l: 1520, t: 600, r: 1720, b: 800}}); printsFit(); true")  # 230 pixels and the tilt
        assert not p.eval(ON % "weather")
        p.eval("prints.pop(); printsFit(); true")  # gone off the table: back
        assert p.eval(ON % "weather")
        p.eval("out.settings.weather_at = 'left'; prints.push({rect: {l: 240, t: 0, r: 500, b: 200}}); printsFit(); true")
        assert not p.eval(ON % "weather"), "on the left too"
    finally:
        p.close()
