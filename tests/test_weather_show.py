"""The weather and the news in Settings and on the show page (Ben, 25 Dec 2026). Nothing goes online:
the forecast and the feed are pretend ones."""
import json
import math
import re
from pathlib import Path

import pytest

import config
import settings as settings_mod
import show
import news
import weather
from settings import FLAT_DEFAULTS, clean, clean_flat, flat
from show import Api, Feeder
from test_weather import NOON, forecast

UI = Path(__file__).resolve().parent.parent / "ui"
HOVE = {"name": "Hove", "admin1": "England", "country": "United Kingdom", "country_code": "GB", "lat": 50.83, "lon": -0.17}


# ---- the settings

def test_weather_and_news_are_on_by_default_highs_only_on_the_right_and_news_at_the_bottom():
    s = clean_flat({})
    assert s["weather"] and s["news"] and s["weather_over"] is False
    assert (s["weather_days"], s["news_at"]) == ("highs", "bottom")
    assert [s[f"{k}_at"] for k in settings_mod.WEATHER_PARTS] == ["right", "right", "right", "off", "off"], "wind and tides off (Ben, 28 Dec 2026)"
    assert {s[f"{k}_back"] for k in settings_mod.WEATHER_PARTS} == {"fade"}
    assert (s["weather_size"], s["news_size"]) == ("large", "large"), "as it was before there was a choice"
    s = clean_flat({"weather_size": "huge", "news_size": "small", "caption_at": "right"})
    assert (s["weather_size"], s["news_size"]) == ("large", "small")
    assert "caption_at" not in s, "the date is always on the left: its left or right, for a few hours, is dropped"
    assert (s["town"], s["place"], s["units"]) == ("", None, "")


def test_bad_weather_settings_are_put_right():
    s = clean_flat({"weather": 0, "weather_days": "lows", "now_at": "middle", "rain_back": "black", "news_at": "left", "units": "kelvin",
                    "town": "  Hove   East  Sussex ", "place": {"name": "Hove", "lat": "50.83088", "lon": -0.1672, "country_code": "gbr"}})
    assert s["weather"] is False and s["weather_days"] == "highs" and s["now_at"] == "right" and s["rain_back"] == "fade" and s["news_at"] == "bottom"
    assert s["units"] == "" and s["town"] == "Hove East Sussex"
    assert s["place"] == {"name": "Hove", "admin1": "", "country": "", "country_code": "GB", "lat": 50.83, "lon": -0.17}
    for bad in ({"name": "X", "lat": 200, "lon": 0}, {"name": "", "lat": 1, "lon": 1}, {"lat": "x", "lon": 1, "name": "X"}, "Hove"):
        assert clean_flat({"place": bad})["place"] is None, bad


def test_the_town_and_units_are_shared_and_the_rest_is_per_profile():
    s = clean({"town": "Hove", "place": HOVE, "units": "fahrenheit",
               "profiles": {"Home": {"tides_at": "left", "news": False}, "Nana": {"now_at": "top", "weather_days": "highs_lows"}}})
    assert s["town"] == "Hove" and s["place"] == HOVE and s["units"] == "fahrenheit"
    assert "town" not in s["profiles"]["Home"] and "place" not in s["profiles"]["Nana"]
    home, nana = flat(s, "Home"), flat(s, "Nana")
    assert (home["tides_at"], home["news"], home["place"]) == ("left", False, HOVE)
    assert (nana["now_at"], nana["weather_days"], nana["news"], nana["units"]) == ("top", "highs_lows", True, "fahrenheit")


def test_the_one_place_and_the_rain_tick_from_before_carry_over():
    # Ben, 28 Dec 2026: each part of the weather has its own place; a file from before keeps its look
    at = lambda raw: [clean_flat(raw)[f"{k}_at"] for k in settings_mod.WEATHER_PARTS]
    assert at({"weather_at": "left", "rain_chart": True}) == ["left", "left", "left", "off", "off"]
    assert at({"weather_at": "bottom", "rain_chart": False}) == ["bottom", "bottom", "off", "off", "off"]
    assert at({"rain_chart": False}) == ["right", "right", "off", "off", "off"]
    assert at({"weather_at": "left", "now_at": "top", "rain_at": "right", "rain_chart": False}) == ["top", "left", "right", "off", "off"], "its own place wins"
    assert not {"weather_at", "rain_chart"} & set(clean_flat({"weather_at": "left", "rain_chart": False}))
    assert clean_flat({"news_at": "centre"})["news_at"] == "centre"


def test_news_from_the_bbc_with_a_fade_and_each_source_keeps_its_own_skip_words():
    # Ben, 26 Dec 2026: "Filters should only apply to each news source", Fade by default, the four plus three US ones
    s = clean_flat({})
    assert (s["news_from"], s["news_shade"], s["news_skips"]) == (["bbc"], "fade", {"bbc": ["Quiz*", "Watch*"]})
    assert list(news.SOURCES) == ["bbc", "sky", "aljazeera", "rnz", "nyt", "cbs", "nbc"]
    for k in news.SOURCES:
        assert clean_flat({"news_from": k})["news_from"] == [k], "one source, as before, carries over"
    assert clean_flat({"news_from": "cnn", "news_shade": "black"})["news_from"] == ["bbc"]
    assert clean_flat({"news_from": ["rnz", "bbc", "cnn"]})["news_from"] == ["bbc", "rnz"], "several (Ben, 26 Dec 2026)"
    assert clean_flat({"news_from": []})["news_from"] == ["bbc"], "never none"
    a, b = clean_flat({}), clean_flat({}); a["news_from"].append("sky")
    assert b["news_from"] == ["bbc"] and FLAT_DEFAULTS["news_from"] == ["bbc"], "each gets its own list"
    assert clean_flat({"news_shade": "black"})["news_shade"] == "fade"
    assert [clean_flat({"news_shade": v})["news_shade"] for v in ("band", "none")] == ["band", "none"]
    skips = clean_flat({"news_skips": {"bbc": [], "sky": ["  live  ", "Live", "", 7, "*", "x" * 60], "cnn": ["x"]}})["news_skips"]
    assert skips == {"bbc": [], "sky": ["live", "x" * 40]}, "the BBC's both removed stays removed; an unknown source goes"
    assert clean_flat({"news_skips": {"sky": ["Live*"]}})["news_skips"] == {"bbc": ["Quiz*", "Watch*"], "sky": ["Live*"]}
    assert clean_flat({"news_skip": ["Sport"]})["news_skips"] == {"bbc": ["Quiz*", "Watch*"]}, "last night's list goes"
    whole = clean({"news_skips": {"sky": ["Live*"]}, "profiles": {"Home": {"news_from": "sky"}, "Nana": {"news_shade": "band"}}})
    assert "news_skips" not in whole["profiles"]["Home"], "shared, not per profile"
    home, nana = flat(whole, "Home"), flat(whole, "Nana")
    assert (home["news_from"], home["news_skips"]["sky"]) == (["sky"], ["Live*"])
    assert (nana["news_from"], nana["news_shade"], nana["news_skips"]["sky"]) == (["bbc"], "band", ["Live*"])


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
    assert made(place=HOVE)[0].sea is None, "tides off: the sea is never asked about"
    assert made(place=HOVE, tides_at="right")[0].sea.path == tmp_path / "tides.json"
    assert made(place=HOVE, now_at="off", days_at="off", rain_at="off")[0] is None, "every part off: nothing to fetch"
    bbc, = made()[1].desks
    assert (bbc.source, bbc.name, bbc.skip) == ("bbc", "BBC News", ["Quiz*", "Watch*"])
    sky, = made(news_from="sky", news_skips={"bbc": ["Quiz*"], "sky": ["Live*"]})[1].desks
    assert (sky.source, sky.name, sky.skip, sky.kept.key) == ("sky", "Sky News", ["Live*"], news.SOURCES["sky"][1])
    assert made(news_from="rnz")[1].desks[0].skip == [], "a source with no words skips nothing"
    both = made(news_from=["sky", "bbc"], news_skips={"bbc": ["Quiz*"], "sky": ["Live*"]})[1].desks
    assert [(d.source, d.skip) for d in both] == [("bbc", ["Quiz*"]), ("sky", ["Live*"])], "several, each with its own words"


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
    assert (v["weather"], v["weather_days"], v["weather_over"], v["news"], v["news_at"]) == (True, "highs", False, True, "bottom")
    assert [v[f"{k}_at"] for k in settings_mod.WEATHER_PARTS] == ["right", "right", "right", "off", "off"]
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
    p.eval("""window.pick = (id, v) => { const x = document.getElementById(id); x.value = v; x.dispatchEvent(new Event('change')); };
              pick('daysAt', 'top'); pick('daysBack', 'panel'); pick('rainAt', 'off'); pick('windAt', 'right'); pick('tidesAt', 'left'); document.querySelector('#weatherOver [data-over=show]').click();
              for (const b of ['#weatherSize [data-size=small]', '#newsSize [data-size=medium]']) document.querySelector(b).click();
              document.querySelector('#weatherDays [data-days=highs_lows]').click();
              document.querySelector('#newsAt [data-at=centre]').click(); true""")
    v = p.eval("flatValues()")
    assert (v["weather_days"], v["news_at"], v["weather_over"]) == ("highs_lows", "centre", True)
    assert (v["weather_size"], v["news_size"]) == ("small", "medium")
    assert [v[f"{k}_at"] for k in settings_mod.WEATHER_PARTS] == ["right", "top", "off", "right", "left"]
    assert [v[f"{k}_back"] for k in settings_mod.WEATHER_PARTS] == ["fade", "panel", "fade", "fade", "fade"]
    assert clean_flat(v) == {**clean_flat({}), **v}, "every choice on the page is one settings.py keeps"
    tv = "['left', 'right', 'top', 'bottom'].map(at => [...document.querySelectorAll('#weatherTv .' + at + ' b')].map(b => b.textContent).join())"
    assert p.eval(tv) == ["Tides", "Now,Wind", "Days", ""], "the small TV shows it"
    assert p.eval("[document.getElementById('rainBack').disabled, document.getElementById('nowBack').disabled]") == [True, False]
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
  countdowns: async () => (__COUNTDOWNS__),
  showing: async () => true, turn: async () => null,
  quit: async () => { calls.quit++; }, log: async () => null, hide_cursor: async () => null,
} };
addEventListener('load', () => dispatchEvent(new Event('pywebviewready')));
</script>"""


COUNTDOWNS = [[0, "New Year's Eve"], [1, "Sam's birthday"], [17, "Alex & Lee's birthdays"], [32, "Pat's birthday"], [42, "Pancake Day"]]
# high water at 1:30 and every 12.4 hours, at noon: today and tomorrow (weather.shape_tides)
TIDES = {"now": 12, "levels": [[h, round(2.5 * math.cos(2 * math.pi * (h - 1.5) / 12.4), 2)] for h in range(49)],
         "turns": [[1.5, "High", "01:30"], [7.7, "Low", "07:42"], [13.9, "High", "13:54"], [20.1, "Low", "20:06"], [26.3, "High", "02:18"],
                   [32.5, "Low", "08:30"], [38.7, "High", "14:42"], [44.9, "Low", "20:54"]]}


def everywhere(at):
    return {f"{k}_at": at for k in ("now", "days", "rain")}


def show_page(tmp_path, photo_size, item=None, **settings):
    import edge
    if not edge.available():
        pytest.skip("needs Microsoft Edge")
    from PIL import Image
    Image.new("RGB", photo_size, (40, 90, 160)).save(tmp_path / "photo.jpg")
    s = {**clean_flat({}), "effects": ["fade"], "hold": 30, "caption": False, "place": HOVE, **settings}
    fake = (SHOW_API.replace("__SETTINGS__", json.dumps(s)).replace("__PHOTO__", (tmp_path / "photo.jpg").as_uri()).replace("__ITEM__", json.dumps(item or {}))
            .replace("__WEATHER__", json.dumps(weather.shape(forecast(chance={13: 70, 14: 85}), "celsius", NOON) | {"tides": TIDES})))
    fake = fake.replace("__COUNTDOWNS__", json.dumps(COUNTDOWNS))
    page = (UI / "effects.html").read_text(encoding="utf-8")
    (tmp_path / "show.html").write_text(page.replace("<head>", f'<head><base href="{UI.as_uri()}/">' + fake, 1), encoding="utf-8")
    p = edge.Page("about:blank")
    p._call("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
    p._call("Page.navigate", url=(tmp_path / "show.html").as_uri())
    p.wait_for("typeof out !== 'undefined' && !!out.weather && !!out.news && !!last", 20)
    return p


KEY = "document.dispatchEvent(new KeyboardEvent('keydown', {key: '%s'}))"
ON = "document.getElementById('%s').classList.contains('on')"
SHOWN = "Object.keys(places).filter(shownAt)"
PARTS_AT = "partsAt('%s').map(p => p.dataset.part)"
RECT = "(() => { const r = %s.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()"


def test_the_column_sits_beside_a_photo_with_room_and_w_and_n_dont_end_the_show(tmp_path):
    p = show_page(tmp_path, (400, 300))  # four by three: a 240 pixel border each side on a 1920 by 1080 screen
    try:
        p.wait_for(ON % "weather", 5)
        assert p.eval("places.right.className") == "wx col right on" and p.eval(SHOWN) == ["right"]
        assert p.eval("weatherBox.querySelector('.now').textContent") == "8°"
        assert p.eval("weatherBox.querySelector('.words').textContent") == "Rain from 1 pm"
        assert p.eval("[...weatherBox.querySelectorAll('.day > span:first-child')].map(s => s.textContent)") == ["Today", "Sat", "Sun", "Mon", "Tue"]
        assert p.eval("[weatherBox.querySelectorAll('.hi').length, weatherBox.querySelectorAll('.dim').length]") == [5, 0], "highs only"
        assert p.eval("getComputedStyle(weatherBox.querySelector('.hi')).color") == "rgb(124, 196, 255)", "highs in the chart's blue"
        assert p.eval("[weatherBox.querySelectorAll('.bars i').length, weatherBox.querySelectorAll('.bars i.past').length, "
                      "weatherBox.querySelector('.bars i.now') && weatherBox.querySelector('.bars i.now').style.height]") == [16, 5, "5%"]
        assert p.eval(PARTS_AT % "right") == ["now", "days", "rain"], "wind and tides are off until asked for"
        assert p.eval(RECT % "places.right")[0] >= 1680, "inside the right border"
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
        items = "[...newsBox.querySelectorAll('.item')].map(i => i.textContent)"
        first = p.eval(items)
        p.eval(KEY % "ArrowRight")
        p.eval("new Promise(r => setTimeout(r, 300))")
        assert p.eval(items) == first and first, "the crawl carries on over a new photo"
        p.eval(KEY % "x")
        p.wait_for("calls.quit === 1", 5)
    finally:
        p.close()


def test_a_photo_that_fills_the_side_hides_the_column_unless_told_to_show_over_it(tmp_path):
    p = show_page(tmp_path, (1600, 900), **everywhere("left"))  # sixteen by nine: no border
    try:
        p.wait_for("partsAt('left').length === 3 && !out.fits.left", 5)
        assert p.eval(SHOWN) == []
        p.eval("fitOutside(400, 300)")
        assert p.eval(SHOWN) == ["left"], "a four by three photo leaves room"
        p.eval("fitOutside(1000, 700)")  # a 240 pixel border would need four by three or narrower
        assert p.eval(SHOWN) == []
        p.eval("out.settings.weather_over = true; drawWeather()")
        assert p.eval(SHOWN) == ["left"], "Show over it (Ben, 28 Dec 2026)"
        p.eval("out.settings.weather_over = false; fitOutside(0, 0)")
        assert p.eval(SHOWN) == ["left"], "Prints: the photos lie on a table"
    finally:
        p.close()


def test_top_and_bottom_strips_always_show_and_the_headline_sits_inside_the_weather(tmp_path):
    p = show_page(tmp_path, (1600, 900), **{**everywhere("bottom"), "rain_at": "off"}, weather_days="highs_lows")
    try:
        p.wait_for(ON % "weather", 5)
        assert p.eval(SHOWN) == ["bottom"], "over the photo, whatever its shape"
        assert p.eval("[weatherBox.querySelectorAll('.hi').length, weatherBox.querySelectorAll('.dim').length]") == [5, 5], "highs and lows"
        assert p.eval("weatherBox.querySelectorAll('.bars').length") == 0, "no rain chart"
        assert p.eval(RECT % "newsBox")[3] <= p.eval(RECT % "places.bottom")[1], "the headline sits just above the weather"
        p.eval("out.settings.news_at = 'top'; placeNews()")
        assert p.eval(RECT % "newsBox")[1] < 60
        p.eval("out.settings.now_at = out.settings.days_at = 'top'; drawWeather()")
        news, wx = p.eval(RECT % "newsBox"), p.eval(RECT % "places.top")
        assert wx[1] < 60 and news[1] >= wx[3], "both at the top: the headline just below the weather"
    finally:
        p.close()


def test_each_part_goes_in_its_own_place_with_its_own_background(tmp_path):
    # Ben, 28 Dec 2026: "we need to be able to offer some decent organisation options", "each element needs the option of a background"
    p = show_page(tmp_path, (400, 300), now_at="left", days_at="right", rain_at="top", tides_at="left",
                  now_back="panel", days_back="fade", rain_back="none", tides_back="panel")
    try:
        p.wait_for(ON % "weather", 5)
        assert [p.eval(PARTS_AT % at) for at in ("left", "right", "top", "bottom")] == [["now", "tides"], ["days"], ["rain"], []]
        assert p.eval(SHOWN) == ["left", "right", "top"]
        assert p.eval("Object.keys(edges).filter(at => edges[at].classList.contains('on'))") == ["right"], "a fade only where a part has one"
        assert p.eval("weatherBox.querySelectorAll('.part.panel').length") == 2
        assert p.eval("getComputedStyle(weatherBox.querySelector('[data-part=rain]')).backgroundColor") == "rgba(0, 0, 0, 0)"
        assert p.eval("weatherBox.querySelector('[data-part=tides]').textContent") == "Tides01:3007:4213:5420:0602:1808:3014:4220:54TodayTomorrow"
        p.eval(KEY % "w")
        assert p.eval(SHOWN) == [] and p.eval("document.querySelectorAll('#edges .on').length") == 0, "W takes the fades too"
        p.eval(KEY % "w")
        p.eval("out.weather.tides = null; drawWeather(); true")
        assert p.eval(PARTS_AT % "left") == ["now"], "no tides away from the sea"
        order = p.eval("[...document.body.children].map(e => e.id).filter(i => ['edges', 'shade', 'frame', 'caption', 'weather'].includes(i))")
        assert order == ["edges", "shade", "frame", "caption", "weather"], "the fades go under the border and the date"
    finally:
        p.close()


@pytest.mark.parametrize("band", (False, True))
def test_nothing_runs_off_the_screen_or_over_the_date_at_the_tvs_size(tmp_path, band):
    # the TV's page is 1280 by 720: five parts in a column or a strip only just go in
    item = {"taken": "2022-09-25T12:00:00Z", **({"border": "christmas"} if band else {})}
    p = show_page(tmp_path, (300, 400), item=item, **everywhere("left"), wind_at="left", tides_at="left", weather_days="highs_lows", caption=True, borders=band)
    inner = RECT % "places.%s.querySelector('.in')"
    try:
        p._call("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
        edge_ = 31 if band else 0
        p.eval("if (border.kind) { const k = border.kind; setBorder(''); setBorder(k); } fitOutside(300, 400); true")
        left, top, right, bottom = p.eval(inner % "left")
        date = p.eval(RECT % "caption")
        assert top >= edge_ and bottom <= date[1], "the column stops above the date"
        for at in ("top", "bottom"):
            p.eval(f"for (const k of PARTS) out.settings[k + '_at'] = '{at}'; drawWeather(); true")
            left, top, right, bottom = p.eval(inner % at)
            assert left >= 20 and right <= 1260 and top >= edge_ and bottom <= 720 - edge_, at
        date, news_ = p.eval(RECT % "caption"), p.eval(RECT % "newsBox")
        assert date[3] <= top and news_[3] <= top, "the date and the headline step above a wide strip"
        # a strip wide enough to reach a column pushes it down
        p.eval("for (const k of PARTS) out.settings[k + '_at'] = 'top'; out.settings.tides_at = 'right'; drawWeather(); true")
        assert p.eval(inner % "right")[1] >= p.eval(inner % "top")[3]
    finally:
        p.close()


def at_the_tvs_size(p):
    p._call("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
    p.eval("if (border.kind) { const k = border.kind; setBorder(''); setBorder(k); } fitOutside(400, 300); true")


@pytest.mark.parametrize("band", (False, True))
def test_small_fits_everything_on_the_right_of_a_landscape_photo_and_the_date_on_the_left(tmp_path, band):
    # Ben, 28 Dec 2026: "a version of this where I can have everything on the right hand side (excluding the news)",
    # then "date of photo needs to be separate, it's not particularly of weather"
    item = {"taken": "2022-09-28T12:00:00Z", **({"border": "christmas"} if band else {})}
    p = show_page(tmp_path, (400, 300), item=item, **everywhere("right"), wind_at="right", tides_at="right", weather_size="small",
                  caption=True, borders=band)
    try:
        at_the_tvs_size(p)  # 1280 by 720: a four by three photo ends at 1120
        assert p.eval(SHOWN) == ["right"] and p.eval(PARTS_AT % "right") == ["now", "days", "rain", "wind", "tides"]
        edge_ = 31 if band else 0
        left, top, right, bottom = p.eval(RECT % "places.right.querySelector('.bars')")
        assert left >= 1120 and right <= 1280 - edge_, "its words touch neither the photo nor the border"
        date = p.eval(RECT % "caption")
        column = p.eval(RECT % "places.right.querySelector('.in')")
        assert column[1] >= edge_ and column[3] <= 720 - edge_
        assert date[0] == (31 + 44 if band else 28) and date[2] < 640, "in the left corner, nowhere near the weather"
        for size in ("medium", "large"):
            p.eval(f"out.settings.weather_size = '{size}'; fitOutside(400, 300); true")
            assert p.eval(SHOWN) == [], "too wide to sit beside it"
            p.eval("fitOutside(300, 400); true")
            assert p.eval(SHOWN) == ["right"] and p.eval(RECT % "places.right.querySelector('.in')")[2] <= 1280
            assert p.eval(RECT % "places.right.querySelector('.bars')")[2] <= 1280 - edge_
    finally:
        p.close()


def test_the_compass_points_the_way_the_wind_blows(tmp_path):
    # Ben, 28 Dec 2026, his pick of three mock-ups; and "Five days can go, it's apparent it's five days"
    p = show_page(tmp_path, (400, 300), **everywhere("right"), wind_at="right")
    try:
        p.wait_for(ON % "weather", 5)
        words = "weatherBox.querySelector('[data-part=wind]').textContent"
        assert p.eval(words) == "WindNESW33km/h", "no words under it: the arrow says where from (Ben, 28 Dec 2026)"
        tip = "(() => { const c = weatherBox.querySelector('.compass').getBoundingClientRect(), n = weatherBox.querySelector('.needle path').getBoundingClientRect(); return [n.left + n.width / 2 - c.left - c.width / 2, n.top + n.height / 2 - c.top - c.height / 2]; })()"
        p.eval("flair.wind.at = Date.now() - 5000; drawWeather(); true")  # once it has swung round and settled
        x, y = p.eval(tip)
        assert x < -15 and y > 15, "from the north-east, so the arrow's head is at the south-west"
        assert "five days" not in p.eval("weatherBox.textContent").lower()
        p.eval("Object.assign(out.weather.wind, { speed: 0 }); drawWeather(); true")
        assert p.eval(words) == "WindNESW0km/h" and p.eval("weatherBox.querySelectorAll('.needle').length") == 0
        p.eval("out.weather.wind = null; drawWeather(); true")
        assert p.eval(PARTS_AT % "right") == ["now", "days", "rain"]
    finally:
        p.close()


def test_the_tides_are_one_curve_for_today_and_tomorrow_with_a_dot_for_now(tmp_path):
    # Ben, 31 Dec 2026: "can you mock up tides with today and tomorrow?", then "I like B"
    p = show_page(tmp_path, (300, 400), tides_at="right", rain_at="right")
    try:
        texts = """[...weatherBox.querySelectorAll('.tide text')].map(t => { const r = t.getBoundingClientRect(), c = weatherBox.querySelector('.tide').getBoundingClientRect();
                   return [t.textContent, +t.getAttribute('opacity'), r.left - c.left, r.right - c.left, r.top - c.top]; })"""
        got = p.eval(texts)
        assert [t[0] for t in got if t[1] < 1] == ["01:30", "07:42"], "the ones gone by are dimmed"
        highs, lows = [t for t in got if t[4] < 20], [t for t in got if t[4] > 60]
        assert [t[0] for t in highs] == ["01:30", "13:54", "02:18", "14:42"] and [t[0] for t in lows] == ["07:42", "20:06", "08:30", "20:54"]
        for row in (highs, lows):
            assert all(a[3] < b[2] for a, b in zip(row, row[1:])), "no two times touch"
            assert row[0][2] >= -1 and row[-1][3] <= 185, "and none runs off the end"
        curve, bars = p.eval(RECT % "weatherBox.querySelector('.tide')"), p.eval(RECT % "places.right.querySelector('.bars')")
        assert abs(curve[0] - bars[0]) < 1 and abs(curve[2] - bars[2]) < 1, "as wide as the chance of rain, so clear of the edge and a border"
        dot = "['cx', 'cy'].map(a => +weatherBox.querySelector('.tide circle').getAttribute(a))"
        x, y = p.eval(dot)
        assert abs(x - 46) < .5 and 22 <= y <= 40, "noon today, a quarter of the way along and nearly at the top of the tide"
        p.eval("out.weather.tides.now = 20.1; drawWeather(); true")
        x, y = p.eval(dot)
        assert abs(x - 77.05) < .5 and y > 74, "low water, just after eight"
        # tides that come close together, as some seas have, and right on the ends: no times on top of each other
        p.eval("""out.weather.tides.turns = [[0, 'High', '00:00'], [3.5, 'Low', '03:30'], [7, 'High', '07:00'], [15, 'Low', '15:00'], [47.9, 'High', '23:54']]; drawWeather(); true""")
        got = p.eval(texts)
        assert [t[0] for t in got] == ["00:00", "03:30", "15:00", "23:54"] and got[0][2] >= -2 and got[-1][3] <= 186
    finally:
        p.close()


def test_the_needle_wobbles_a_degree_unevenly_and_carries_on_over_a_redraw(tmp_path):
    # Ben, 31 Dec 2026: three positions, the next one at random, half a second to a second apart, recoiling by less than a
    # quarter of a degree; then "1 degree looks better, but it's a little jerky", and "smoother and slower"
    p = show_page(tmp_path, (300, 400), **everywhere("right"), wind_at="right")
    try:
        p.wait_for("!!sway.anim", 5)
        moves = p.eval("""(() => { const run = swayRun, out = []; swayRun = () => {}; Object.assign(sway, { x: 0, v: 0, at: 0 });
            for (let i = 0; i < 2000; i++) { swayNext(); out.push([sway.at, sway.frames]); } swayRun = run; swayNext(); return out; })()""")
        spots, waits = [m[0] for m in moves], [(len(m[1]) - 1) * 25 for m in moves]
        assert set(spots) == {-1, 0, 1} and all(a != b for a, b in zip(spots, spots[1:])), "always on to one of the other two"
        assert all(min(spots[i + 1] for i in range(1999) if spots[i] == s) < max(spots[i + 1] for i in range(1999) if spots[i] == s) for s in (-1, 0, 1))
        assert min(waits) >= 500 and max(waits) <= 1000 and len(set(waits)) > 10, "never an even beat"
        path = [a for m in moves for a in m[1][1:]]
        assert 1 < max(map(abs, path)) <= 1.25, "a little too far, never by more than a quarter"
        steps = [b - a for a, b in zip(path, path[1:])]
        assert max(map(abs, steps)) < .2, "a glide, not a jump"
        assert max(abs(b - a) for a, b in zip(steps, steps[1:])) < .06, "and it sets off gently, from one move to the next as well"
        # a redraw, which comes every minute and with every photo, neither stops it nor makes it jump
        now = "+(new DOMMatrix(getComputedStyle(weatherBox.querySelector('.sway')).transform).b * 180 / Math.PI).toFixed(3)"
        was, then = p.eval(f"(() => {{ const a = {now}; drawWeather(); return [a, {now}]; }})()")
        assert abs(was - then) < .05 and p.eval("document.getAnimations().filter(a => a === sway.anim).length") == 1
        p.eval("window.first = sway.anim; true")
        p.wait_for("sway.anim !== first && sway.anim.playState === 'running'", 3)
        p.eval(KEY % "w")
        assert p.eval("sway.anim === null && sway.el === null"), "out of sight, it does nothing"
        p.eval(KEY % "w")
        assert p.eval("!!sway.anim")
        p.eval("Object.assign(out.weather.wind, { speed: 0 }); drawWeather(); true")
        assert p.eval("sway.anim === null"), "no wind, no needle"
    finally:
        p.close()


def test_the_rain_the_needle_and_the_tide_come_to_life_in_sight_and_not_again_for_ten_minutes(tmp_path):
    # Ben, 31 Dec 2026: "Build all four"
    p = show_page(tmp_path, (300, 400), **everywhere("right"), wind_at="right", tides_at="right", weather_size="small", hold=600)
    look = """(() => { const m = e => new DOMMatrix(getComputedStyle(e).transform), q = s => weatherBox.querySelector(s);
        return { bars: [...weatherBox.querySelectorAll('.bars i')].map(b => m(b).d), needle: parseFloat(getComputedStyle(q('.sway')).rotate) || 0,
                 wave: getComputedStyle(q('.wave')).clipPath, times: [...weatherBox.querySelectorAll('.tide text')].map(t => +getComputedStyle(t).opacity), dot: m(q('.tide circle')).a }; })()"""
    then = lambda ms: p.eval(f"(() => {{ const t = Date.now(); for (const k in flair) flair[k].at = t - {ms}; drawWeather(); weatherBox.getAnimations({{subtree: true}}).forEach(a => a !== sway.anim && a.pause()); return {look}; }})()")
    try:
        p.wait_for("flair.rain.at > 0 && flair.wind.at > 0 && flair.tides.at > 0", 5)
        assert p.eval("Object.values(flair).every(f => f.seen)"), "they play as the show starts"
        first = then(0)
        assert max(first["bars"]) == 0 and first["needle"] == -300 and max(first["times"]) == 0 and first["dot"] == 0, "nothing drawn yet"
        part = then(1000)
        assert part["bars"][0] > .9 and part["bars"][0] > part["bars"][8] > part["bars"][-1] == 0, "from the left"
        part = then(1300)
        assert -100 < part["needle"] < 45 and part["times"][0] > 0 and part["times"][-1] == 0 and "100%" not in part["wave"]
        turns = [then(400 + ms)["needle"] for ms in range(0, 3600, 100)]
        assert 10 < max(turns) < 45, "it goes a little too far"
        assert abs(turns[1] + 300) < 25 and abs(turns[-1]) < 1, "it sets off gently, and settles"
        done = then(5000)
        assert done["bars"] == [1] * 16 and done["needle"] == 0 and done["wave"] == "none" and done["dot"] == 1 and done["times"][0] == .5
        # out of sight and back: still, until ten minutes have gone by
        state = "Object.values(flair).map(f => Date.now() - f.at < 3000)"
        p.eval("for (const k in flair) flair[k].at = Date.now() - 9 * 60000; true")
        for _ in range(2):
            p.eval(KEY % "w")
        assert p.eval(state) == [False] * 3
        p.eval("for (const k in flair) flair[k].at = Date.now() - 11 * 60000; drawWeather(); true")
        assert p.eval(state) == [False] * 3, "nor under your nose: only as it comes into sight"
        for _ in range(2):
            p.eval(KEY % "w")
        assert p.eval(state) == [True] * 3
        # no wind, or no tides to hand: nothing to play, and nothing breaks
        p.eval("out.weather.wind.speed = 0; delete out.weather.tides; for (const k in flair) flair[k].at = Date.now(); drawWeather(); true")
        assert p.eval("[!!weatherBox.querySelector('.sway'), !!weatherBox.querySelector('.tide'), weatherBox.querySelectorAll('.bars i').length]") == [False, False, 16]
    finally:
        p.close()


@pytest.mark.parametrize("at", ("left", "bottom"))
def test_at_midnight_the_countdowns_close_up_and_roll_down_by_one(tmp_path, at):
    p = show_page(tmp_path, (300, 400), weather=True, countdowns_at=at, weather_size="small", hold=600)
    texts = "[...weatherBox.querySelectorAll('.cd')].map(c => c.textContent)"
    spots = "[...weatherBox.querySelectorAll('.cd:not(.gone)')].map(c => { const r = c.getBoundingClientRect(); return [(r.left + r.right) / 2, r.top]; })"
    into = lambda ms: p.eval(f"(() => {{ rolling.at = Date.now() - {ms}; drawWeather(); weatherBox.getAnimations({{subtree: true}}).forEach(a => a !== sway.anim && a.pause()); return {spots}; }})()")
    new = [[0, "Sam's birthday"], [16, "Alex & Lee's birthdays"], [31, "Pat's birthday"], [41, "Pancake Day"], [67, "Mother's Day"]]
    after = ["TodaySam's birthday", "16daysAlex & Lee's birthdays", "31daysPat's birthday", "41daysPancake Day", "67daysMother's Day"]
    try:
        p.wait_for("weatherBox.querySelectorAll('.wx.on .cd').length === 5", 5)
        before = p.eval(spots)
        p.eval(f"newCountdowns({json.dumps(COUNTDOWNS)}); true")
        assert p.eval("rolling === null"), "the same list, as every other minute: nothing moves"
        p.eval(f"newCountdowns({json.dumps(new)}); true")
        near = lambda a, b: all(abs(x - y) < 1.5 for p_, q in zip(a, b) for x, y in zip(p_, q))
        # it starts from where they were, New Year's Eve still there and fading, the new one unseen
        start = into(1)
        if at == "left":  # a strip is as wide as its words, so it centres itself again
            assert near(start[:4], before[1:]), (start, before)
        assert p.eval("[weatherBox.querySelector('.cd.gone .name').textContent, +getComputedStyle(weatherBox.querySelectorAll('.cd:not(.gone)')[4]).opacity]") == ["New Year's Eve", 0]
        rolls = "[...weatherBox.querySelectorAll('.roll')].map(r => [r.firstChild.textContent, r.lastChild.textContent])"
        assert p.eval(rolls) == [["Today", "1day"], ["16", "17"], ["31", "32"], ["41", "42"]], "the whole of it when it comes to Today"
        into(1550)
        assert p.eval("getComputedStyle(weatherBox.querySelector('.roll .was')).transform") == "matrix(1, 0, 0, 1, 0, 0)", "they close up first, then roll"
        p.eval("rolling.at = Date.now() - 1500; drawWeather(); true")  # and left to run, it ends as if it had been drawn that way
        p.wait_for("!weatherBox.querySelector('.roll') && !weatherBox.querySelector('.gone')", 6)
        assert p.eval(texts) == after
        end = p.eval(spots)
        p.eval("rolling = null; drawWeather(); true")
        assert near(end, p.eval(spots)) and p.eval(texts) == after
        # nothing to hand halfway through: no error
        p.eval(f"newCountdowns({json.dumps(COUNTDOWNS)}); out.countdowns = null; drawWeather(); drawWeather(); true")
        p.eval(f"rolling = null; out.countdowns = {json.dumps(new)}; drawWeather(); true")
        # out of sight there's nothing to see, so it just changes
        p.eval(KEY % "w")
        p.eval(f"newCountdowns({json.dumps(COUNTDOWNS)}); true")
        assert p.eval("rolling === null") and p.eval("out.countdowns.length") == 5
    finally:
        p.close()


def test_the_sizes_scale_the_weather_and_the_news_apart_and_keep_the_date_level(tmp_path):
    p = show_page(tmp_path, (400, 300), item={"taken": "2022-09-28T12:00:00Z"}, caption=True)
    tall = "places.right.querySelector('.bars').getBoundingClientRect().height"
    try:
        p.wait_for("!!newsBox.querySelector('.item')", 5)
        big = p.eval(tall)
        for size, by in (("small", .67), ("medium", .84), ("large", 1)):
            p.eval(f"out.settings.weather_size = '{size}'; drawWeather(); true")
            assert abs(p.eval(tall) - big * by) < .6
            assert p.eval("getComputedStyle(newsBox).fontSize") == "22px", "the news has its own"
        pace = "(() => { stopCrawl(); startCrawl(); const l = newsBox.querySelector('.line'), i = l.querySelector('.item'); return (l.clientWidth + i.offsetWidth) / i.getAnimations()[0].effect.getTiming().duration * 1000; })()"
        assert abs(p.eval(pace) - 75) < .1
        p.eval("out.settings.news_size = 'small'; placeNews(); true")
        assert abs(p.eval(pace) - 75 * .67) < .1, "smaller words crawl slower, to read at the same pace"
        for size, font in (("small", 14.74), ("medium", 18.48), ("large", 22)):
            p.eval(f"Object.assign(out.settings, {{news_size: '{size}', weather_size: '{size}'}}); drawWeather(); true")
            assert abs(float(p.eval("getComputedStyle(newsBox).fontSize")[:-2]) - font) < .1
            date, line = p.eval(f"{BASELINE}(caption)"), p.eval(f"{BASELINE}(newsBox.querySelector('.item'))")
            assert abs(date - line) < 1, (size, date, line)
        p.eval("for (const k of PARTS) out.settings[k + '_at'] = 'bottom'; out.settings.weather_size = 'small'; drawWeather(); true")
        strip = p.eval(RECT % "places.bottom.querySelector('.in')")
        assert abs(strip[3] - (1080 - 24)) < 2 and abs((strip[0] + strip[2]) / 2 - 960) < 2, "a smaller strip stays centred at the bottom"
        assert p.eval(RECT % "newsBox")[3] <= strip[1]
    finally:
        p.close()


def test_news_in_the_centre_with_its_shade_behind_it(tmp_path):
    p = show_page(tmp_path, (400, 300), news_at="centre")
    try:
        p.wait_for(ON % "news", 5)
        for kind in ("fade", "band"):
            p.eval(f"out.settings.news_shade = '{kind}'; placeNews(); true")
            n, s = p.eval(RECT % "newsBox"), p.eval(RECT % "shadeBox")
            assert p.eval("shadeBox.className") == f"{kind} centre on"
            assert abs((n[1] + n[3]) / 2 - 540) < 4 and abs((s[1] + s[3]) / 2 - 540) < 4 and s[1] < n[1] and s[3] > n[3]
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


CRAWL = """(() => { const l = newsBox.querySelector('.line').getBoundingClientRect();
    return [...newsBox.querySelectorAll('.item')].map(i => { const r = i.getBoundingClientRect(); return [i.textContent, r.left, r.right, l.left, l.right]; }); })()"""


def test_headlines_crawl_in_from_the_right_one_at_a_time_and_leave_under_the_name(tmp_path):
    # Ben, 26 Dec 2026: "they need to come in from off screen, pan left to right and disappear off screen",
    # then "the next headline can only come on when the last one is just disappearing"
    p = show_page(tmp_path, (400, 300))
    name = "newsBox.querySelector('.src').getBoundingClientRect().left"
    try:
        feed = json.dumps({"source": "Sky News", "headlines": ["First story here", "Second story"]})
        p.eval(f"pywebview.api.news = async () => ({feed}); stopCrawl(); CRAWL.speed = 300; out.news = {feed}; out.headline = -1; showHeadline(); true")
        (text, left, right, line_left, line_right), = p.eval(CRAWL)
        assert text == "First story here" and left >= line_right - 20, "comes in from off the right-hand end"
        assert p.eval("newsBox.querySelector('.src').textContent") == "Sky News"
        at = p.eval(name)
        # where it is against the animation's own clock: a busy PC starts it late or reads it late (28 Dec 2026)
        where = "(() => { const i = newsBox.querySelector('.item'), a = i.getAnimations()[0]; return [i.getBoundingClientRect().left, a.currentTime]; })()"
        seen = []
        for _ in range(3):
            seen.append(p.eval(where)); p.eval("new Promise(r => setTimeout(r, 500))")
        for (x1, t1), (x2, t2) in zip(seen, seen[1:]):
            assert t2 > t1 and abs((x1 - x2) - (t2 - t1) * .3) < 6, ("a steady pace, leftwards: three hundred pixels a second", seen)
        p.eval("nextHeadline(); nextHeadline(); true")
        assert len(p.eval(CRAWL)) == 1 and p.eval(CRAWL)[0][0] == "First story here", "a new photo doesn't restart it"
        def arrives(text):
            p.wait_for(f"[...newsBox.querySelectorAll('.item')].some(i => i.textContent === {json.dumps(text)})", 15)
            now = p.eval(CRAWL)
            new = [i for i in now if i[0] == text][0]
            assert new[1] >= new[4] - 60, "from off the right-hand end (it moves three hundred a second here)"
            for old in now:
                if old[0] != text:  # the one before, if it's still there, is just going under the name
                    assert old[2] <= old[3] + 28 + 75, ("the next only comes on as the last is leaving", old)  # a quarter of a second: a busy PC starts the movement late (29 Dec 2026)
        arrives("Second story")
        assert abs(p.eval(name) - at) < 1, "the name never moves"
        p.wait_for("[...newsBox.querySelectorAll('.item')].every(i => i.textContent !== 'First story here')", 5)
        arrives("First story here")  # round again
    finally:
        p.close()


def test_several_sources_take_turns_and_the_name_swaps_without_moving_the_crawl(tmp_path):
    # Ben, 26 Dec 2026: several sources, "A, fixed": the name stays on the left and changes with each headline
    p = show_page(tmp_path, (500, 300))
    try:
        feed = json.dumps({"names": ["BBC News", "New York Times"], "headlines": [
            {"source": "BBC News", "text": "First from the BBC"}, {"source": "New York Times", "text": "First from the Times"}]})
        p.eval(f"pywebview.api.news = async () => ({feed}); stopCrawl(); CRAWL.speed = 300; out.news = {feed}; out.headline = -1; showHeadline(); true")
        src = "(() => { const r = newsBox.querySelector('.src').getBoundingClientRect(), l = newsBox.querySelector('.line').getBoundingClientRect(); return [newsBox.querySelector('.src').textContent, r.width, l.left]; })()"
        name, width, start = p.eval(src)
        assert name == "BBC News"
        wide = p.eval("(() => { const s = document.createElement('span'); s.className = 'src'; s.textContent = 'New York Times'; newsBox.appendChild(s); const w = s.scrollWidth; s.remove(); return w; })()")
        assert abs(width - wide) <= 1, "room for the longest name from the start"
        p.wait_for("newsBox.querySelector('.src').textContent === 'New York Times'", 15)
        name, width2, start2 = p.eval(src)
        assert (width2, start2) == (width, start), "the crawl starts in the same place whoever's headline it is"
        assert p.eval("[...newsBox.querySelectorAll('.item')].pop().textContent") == "First from the Times"
        p.wait_for("newsBox.querySelector('.src').textContent === 'BBC News'", 15)
        assert p.eval(src)[1:] == [width, start], "and back"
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
            date = p.eval(f"{BASELINE}(document.getElementById('caption'))")
            p.wait_for("!!newsBox.querySelector('.item')", 5)
            line = p.eval(f"{BASELINE}(newsBox.querySelector('.item'))")
            assert abs(date - line) < 1, (framed, date, line)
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


def test_settings_ticks_the_sources_and_shade_and_each_source_keeps_its_own_skip_words(settings_page):
    # Ben, 26 Dec 2026: "can we not have multiple news sources?" Ticks, and the Skip row picks whose words
    p = settings_page
    p.eval(f"fill({json.dumps(settings_mod.flat(settings_mod.DEFAULTS))}); true")
    chips = "[...document.querySelectorAll('#skipWords .chip')].map(c => c.firstChild.textContent.trim())"
    tick = "document.querySelector('#newsFrom [data-source=%s]').click(); true"
    pick = "document.getElementById('skipFrom').value = '%s'; document.getElementById('skipFrom').dispatchEvent(new Event('change')); true"
    assert p.eval("[...document.querySelectorAll('#newsFrom .chip')].map(o => [o.dataset.source, o.textContent])") == [[k, n] for k, (n, _) in news.SOURCES.items()]
    v = p.eval("flatValues()")
    assert (v["news_from"], v["news_shade"], v["news_skips"]) == (["bbc"], "fade", {"bbc": ["Quiz*", "Watch*"]})
    assert p.eval("document.getElementById('skipFrom').hidden"), "one source: nothing to pick"
    p.eval(tick % "bbc")
    assert p.eval("flatValues().news_from") == ["bbc"], "the last one ticked stays ticked"
    assert p.eval(chips) == ["Quiz*", "Watch*"]
    p.eval("const a = document.getElementById('skipAdd'); a.value = '  Live*  '; a.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'})); true")
    p.eval("a.value = 'live*'; a.dispatchEvent(new Event('change')); true")
    p.eval("a.value = '*'; a.dispatchEvent(new Event('change')); true")
    assert p.eval(chips) == ["Quiz*", "Watch*", "Live*"], "added once, and a star alone isn't a word"
    p.eval(tick % "sky")
    assert not p.eval("document.getElementById('skipFrom').hidden")
    assert p.eval("[...document.querySelectorAll('#skipFrom option')].map(o => o.value)") == ["bbc", "sky"]
    assert p.eval(chips) == ["Quiz*", "Watch*", "Live*"], "still the BBC's words until Sky is picked"
    p.eval(pick % "sky")
    assert p.eval(chips) == [], "Sky has its own list"
    p.eval("a.value = 'Sport'; a.dispatchEvent(new Event('change')); true")
    p.eval(pick % "bbc")
    p.eval("document.querySelectorAll('#skipWords .chip')[0].click(); true")
    p.eval("document.querySelector('#newsShade [data-shade=band]').click(); true")
    p.eval(pick % "sky")
    v = p.eval("flatValues()")
    assert (v["news_from"], v["news_shade"]) == (["bbc", "sky"], "band")
    p.eval(tick % "bbc")
    assert p.eval("flatValues().news_from") == ["sky"] and p.eval(chips) == ["Sport"], "unticked: Sky's words show"
    assert v["news_skips"] == {"bbc": ["Watch*", "Live*"], "sky": ["Sport"]}
    assert "news_skips" not in p.eval("profileValue()") and p.eval("values().news_skips") == v["news_skips"], "shared"
    # a profile's own settings carry no skip words, so switching profiles keeps them
    p.eval(f"fill({json.dumps({k: v for k, v in settings_mod.DEFAULTS['profiles']['Home'].items()})}); true")
    assert p.eval("flatValues().news_skips") == v["news_skips"] and p.eval("flatValues().news_from") == ["bbc"]
    p.eval("setNewsFrom('rnz'); true")
    assert p.eval("flatValues().news_from") == ["rnz"], "one source, as settings held it before"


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
        p.eval("out.settings.now_at = 'left'; prints.push({rect: {l: 240, t: 0, r: 500, b: 200}}); printsFit(); true")
        assert p.eval(SHOWN) == ["right"], "each side by itself"
    finally:
        p.close()


# ---- the time and date, and the countdowns (Ben, 29 Dec 2026)

def test_the_time_and_the_countdowns_are_off_to_start_with_and_need_no_town(tmp_path):
    s = clean_flat({})
    assert [s[f"{k}_{x}"] for k in settings_mod.DATE_PARTS for x in ("at", "back")] == ["off", "fade", "off", "fade"]
    s = clean_flat({"time_at": "right", "countdowns_at": "left", "time_back": "black", "countdowns_back": "panel"})
    assert [s[f"{k}_{x}"] for k in settings_mod.DATE_PARTS for x in ("at", "back")] == ["right", "fade", "left", "panel"]
    from rules import Birthday
    assert show.countdowns(clean_flat({}), []) is None and show.countdowns({**s, "weather": False}, []) is None
    dates = show.countdowns(s, [Birthday("Sam", 1, 7)])
    api = Api(Feeder(None, lambda: None), {}, countdowns=dates)
    assert len(api.countdowns()) == 6 and len(show.countdowns({**s, "countdowns_many": 3}, []).now()) == 3
    ours = clean_flat({**s, "countdowns_many": 99, "dates": [{"name": "Our day", "month": 5, "nth": 2, "weekday": 6}], "dates_off": ["Easter"]})
    dates8 = show.countdowns(ours, [])
    assert ours["countdowns_many"] == 8 and dates8.own == [{"name": "Our day", "month": 5, "nth": 2, "weekday": 6}] and dates8.off == ["Easter"]
    assert [b.name for b in dates.birthdays] == ["Sam"]
    assert Api(Feeder(None, lambda: None), {}).countdowns() is None
    off = {f"{k}_at": "off" for k in settings_mod.WEATHER_PARTS}
    assert show.outside({**s, **off, "place": HOVE}, weather_path=tmp_path / "w.json", news_path=tmp_path / "n.json")[0] is None, \
        "the time and the countdowns alone fetch no forecast"


def test_the_clock_ticks_and_the_countdowns_show_with_no_forecast(tmp_path):
    p = show_page(tmp_path, (400, 300), time_at="right", countdowns_at="left")
    words = "[...weatherBox.querySelectorAll('[data-part=%s] %s')].map(e => e.textContent)"
    try:
        p.wait_for("partsAt('left').length === 1", 5)
        assert p.eval(PARTS_AT % "right") == ["time", "now", "days", "rain"] and p.eval(PARTS_AT % "left") == ["countdowns"]
        assert p.eval(words % ("countdowns", ".num")) == ["Today", "1day", "17days", "32days", "42days"]
        assert p.eval(words % ("countdowns", ".name"))[:3] == ["New Year's Eve", "Sam's birthday", "Alex & Lee's birthdays"]
        for h, m, clock in ((0, 5, "12:05am"), (7, 45, "7:45am"), (12, 0, "12:00pm"), (23, 59, "11:59pm")):
            p.eval(f"rightNow = () => new Date(2026, 11, 29, {h}, {m}); drawWeather(); true")
            assert p.eval(words % ("time", ".time")) == [clock]
        assert p.eval(words % ("time", ".date")) == ["Tue, 29 Dec"]
        # no forecast, or no town: both still show, and W takes them
        p.eval("out.weather = null; drawWeather(); true")
        assert p.eval(PARTS_AT % "right") == ["time"] and p.eval(SHOWN) == ["left", "right"]
        p.eval(KEY % "w")
        assert p.eval(SHOWN) == []
        p.eval(KEY % "w")
        # the minute turns, and midnight with it: the clock, the date and the days all move by themselves
        p.eval("""rightNow = () => new Date(2026, 11, 30, 0, 0); window.pywebview.api.countdowns = async () => [[1, "New Year's Eve"]];
                  window.realNow = Date.now; window.realTimeout = window.setTimeout.bind(window); window.waits = [];
                  window.setTimeout = (f, ms) => { if (f === tick) { waits.push(ms); return 0; } return realTimeout(f, ms); };
                  Date.now = () => 90000; tick().finally(() => { Date.now = realNow; window.setTimeout = realTimeout; window.ticked = true; }); true""")
        p.wait_for("window.ticked", 5)
        assert p.eval("waits") == [30020], "again as the next minute starts"
        assert p.eval(words % ("time", ".time")) == ["12:00am"] and p.eval(words % ("time", ".date")) == ["Wed, 30 Dec"]
        p.wait_for("!weatherBox.querySelector('.gone, .roll')", 6)
        assert p.eval(words % ("countdowns", ".cd")) == ["1dayNew Year's Eve"]
        p.eval("out.settings.time_at = 'off'; out.countdowns = null; drawWeather(); true")
        assert p.eval(SHOWN) == [], "nothing to hand, nothing shown"
    finally:
        p.close()


@pytest.mark.parametrize("band", (False, True))
def test_both_columns_fit_beside_a_landscape_photo_at_the_tvs_size(tmp_path, band):
    # Ben's own layout: everything on the right, the countdowns on the left above the photo's date, eight at the most
    item = {"taken": "2022-09-28T12:00:00Z", **({"border": "christmas"} if band else {})}
    p = show_page(tmp_path, (400, 300), item=item, **everywhere("right"), time_at="right", wind_at="right", tides_at="right", countdowns_at="left",
                  weather_size="small", weather_days="highs_lows", caption=True, borders=band)
    try:
        p.wait_for("partsAt('left').length === 1", 5)
        at_the_tvs_size(p)
        edge_ = 31 if band else 0
        assert p.eval(SHOWN) == ["left", "right"]
        p.eval("out.countdowns = [...out.countdowns, [71, \"Bartholomew's birthday\"], [87, 'Easter'], [123, 'May bank holiday']]; drawWeather(); true")
        assert p.eval("places.left.querySelectorAll('.cd').length") == 8
        left, right = p.eval(RECT % "places.left.querySelector('.in')"), p.eval(RECT % "places.right.querySelector('.in')")
        assert right[1] >= edge_ and right[3] <= 720 - edge_, "the full column"
        assert left[1] >= edge_ and left[3] <= p.eval(RECT % "caption")[1], "the countdowns stop above the date"
        wide = "Math.%s(...[...places.%s.querySelectorAll('.num, .name, .time, .date')].flatMap(e => { const r = document.createRange(); r.selectNodeContents(e); return [...r.getClientRects()].map(b => b.%s); }))"
        assert p.eval(wide % ("max", "left", "right")) <= 160 and p.eval(wide % ("min", "left", "left")) >= edge_
        assert p.eval(wide % ("min", "right", "left")) >= 1120 and p.eval(wide % ("max", "right", "right")) <= 1280 - edge_
    finally:
        p.close()


@pytest.mark.parametrize("band", (False, True))
def test_the_time_is_centred_in_its_column_without_the_am_or_pm(tmp_path, band):
    # Ben, 29 Dec 2026: "centre the time in the column excluding am/pm and then add am/pm"
    item = {"border": "christmas"} if band else None
    p = show_page(tmp_path, (300, 400), item=item, time_at="right", weather_size="small", borders=band)
    # the ink itself: the digits, the am or pm, and the date under them, each as [left, right, bottom]
    ink = """(() => { const at = n => { const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); return [b.left, b.right, b.bottom]; };
              const t = weatherBox.querySelector('.time'); return [at(t.firstChild), at(t.querySelector('small')), at(weatherBox.querySelector('.date'))]; })()"""
    try:
        at_the_tvs_size(p)
        edge_ = 31 if band else 0
        for size in ("small", "medium", "large"):
            for h, m in ((1, 11), (12, 58)):  # the narrowest and about the widest
                p.eval(f"out.settings.weather_size = '{size}'; rightNow = () => new Date(2026, 11, 29, {h}, {m}); fitOutside(300, 400); drawWeather(); true")
                digits, half, date = p.eval(ink)
                assert abs((digits[0] + digits[1]) / 2 - (date[0] + date[1]) / 2) <= 1, "centred over the date, as if the am or pm weren't there"
                assert digits[1] < half[0] <= digits[1] + 10, "which follows straight after"
                assert half[1] <= 1280 - edge_, "and stays on the screen, clear of a border"
        # along the top or bottom it still takes its own room, or it would crowd the part beside it
        p.eval("out.settings.time_at = 'top'; out.settings.now_at = 'top'; drawWeather(); true")
        assert p.eval(ink)[1][1] <= p.eval(RECT % "weatherBox.querySelector('[data-part=time]')")[2]
    finally:
        p.close()


def test_settings_places_the_time_and_the_countdowns(settings_page):
    p = settings_page
    p.eval(f"fill({json.dumps(settings_mod.flat(settings_mod.DEFAULTS))}); fillTown({{}}); true")
    assert p.eval("[flatValues().time_at, flatValues().countdowns_at]") == ["off", "off"]
    p.eval("""for (const [id, v] of [['timeAt', 'right'], ['countdownsAt', 'left'], ['countdownsBack', 'panel']]) {
                const x = document.getElementById(id); x.value = v; x.dispatchEvent(new Event('change')); } true""")
    v = p.eval("flatValues()")
    assert (v["time_at"], v["time_back"], v["countdowns_at"], v["countdowns_back"]) == ("right", "fade", "left", "panel")
    assert clean_flat(v) == {**clean_flat({}), **v}, "kept by settings.py"
    assert p.eval("[...document.querySelectorAll('#weatherTv .right b')].map(b => b.textContent)") == ["Time", "Now", "Days", "Rain"]
    assert p.eval("document.querySelector('#weatherTv .left b').textContent") == "Dates"


def test_settings_picks_how_many_countdowns_and_which_dates(settings_page):
    import occasions
    p = settings_page
    p.eval(f"fill({json.dumps(settings_mod.flat(settings_mod.DEFAULTS))}); fillTown({{}}); fillDates({{}}); true")
    assert p.eval("DATES") == list(occasions.NAMES), "the page and occasions.py agree"
    assert p.eval("flatValues().countdowns_many") == 6 and p.eval("[...document.querySelectorAll('#countdownsMany option')].map(o => +o.value)") == list(range(1, 9))
    p.eval("""document.getElementById('countdownsMany').value = '8'; document.querySelector('[data-date="Guy Fawkes"]').click();
              const own = (o) => { document.getElementById('addDate').click(); const r = [...document.querySelectorAll('.own')].pop();
                for (const c in o) { const x = r.querySelector('.' + c); x.value = o[c]; x.dispatchEvent(new Event('change')); } return r; };
              own({ oname: "Mother's Day", nth: '2', month: '5' }); own({ oname: 'Waitangi Day', day: '6', month: '2' }); own({ oname: 'No day' }); own({ day: '3' });
              own({ oname: 'Gone', day: '3' }).querySelector('.x').click(); true""")
    seen = "[...document.querySelectorAll('.own')].slice(0, 2).map(r => ['.day', '.weekday'].map(c => getComputedStyle(r.querySelector(c)).display !== 'none'))"
    assert p.eval(seen) == [[False, True], [True, False]], "a day, or a weekday, never both"
    v = p.eval("values()")
    want = [{"name": "Mother's Day", "month": 5, "nth": 2, "weekday": 6}, {"name": "Waitangi Day", "month": 2, "day": 6}]
    assert v["dates"] == want and v["dates_off"] == ["Guy Fawkes"], "shared, as birthdays are"
    home = v["profiles"][v["current"]]
    assert home["countdowns_many"] == 8 and not {"dates", "dates_off"} & set(home)
    kept = settings_mod.clean(v)
    assert kept["dates"] == want and kept["dates_off"] == ["Guy Fawkes"] and settings_mod.flat(kept)["countdowns_many"] == 8
    p.eval(f"fillDates({json.dumps(kept)}); true")
    assert p.eval("[datesValue().dates, datesValue().dates_off]") == [want, ["Guy Fawkes"]], "and back again"
