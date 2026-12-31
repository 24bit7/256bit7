"""weather.py, news.py and kept.py, against pretend answers: nothing here goes online."""
import json
from datetime import datetime, timedelta

import pytest

import news
import weather
from kept import Kept


def forecast(start="2026-12-25", days=6, chance=None, codes=None, daily_codes=None, is_day=None, temp=8.4):
    """Open-Meteo's answer, made up: hourly from midnight on `start`, `days` days of it."""
    first = datetime.fromisoformat(start)
    n = 24 * days
    chance = chance or {}
    return {
        "utc_offset_seconds": 0,
        "hourly": {"time": [(first + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(n)],
                   "temperature_2m": [temp] * n,
                   "weather_code": [(codes or {}).get(h, 3) for h in range(n)],
                   "precipitation_probability": [chance.get(h, 5) for h in range(n)],
                   "wind_speed_10m": [32.6] * n, "wind_direction_10m": [48] * n,
                   "is_day": [(is_day or (lambda h: 1 if 8 <= h % 24 < 16 else 0))(h) for h in range(n)]},
        "daily": {"time": [(first + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(days)],
                  "weather_code": (daily_codes or [61, 2, 0, 3, 61, 3])[:days],
                  "temperature_2m_max": [9.4, 10.2, 11, 8, 7, -0.3][:days],
                  "temperature_2m_min": [4, 3, 2, 5, 4, -2][:days]},
    }


NOON = datetime(2026, 12, 25, 12, 20)


def test_now_five_days_and_the_chance_of_rain():
    got = weather.shape(forecast(chance={13: 70, 14: 85}), "celsius", NOON)
    assert got["unit"] == "celsius"
    assert got["now"] == {"temp": 8, "icon": "cloud", "words": "Rain from 1 pm"}
    assert [d["name"] for d in got["days"]] == ["Today", "Sat", "Sun", "Mon", "Tue"]
    assert [(d["icon"], d["high"], d["low"]) for d in got["days"]][:3] == [("rain", 9, 4), ("spells", 10, 3), ("sun", 11, 2)]
    rain = got["rain"]
    assert rain["label"] == "Chance of rain" and rain["now"] == 12
    assert [h for h, _ in rain["hours"]] == list(range(7, 23))
    assert dict(rain["hours"])[14] == 85 and dict(rain["hours"])[7] == 5


def test_dry_all_day_says_what_it_is_and_raining_now_says_rain():
    assert weather.shape(forecast(), "celsius", NOON)["now"]["words"] == "Cloudy"
    wet = weather.shape(forecast(codes={12: 63}, chance={13: 90}), "celsius", NOON)["now"]
    assert wet["words"] == "Rain" and wet["icon"] == "rain"
    assert weather.shape(forecast(chance={12: 90}), "celsius", NOON)["now"]["words"] == "Cloudy", "this hour is now, not later"
    assert weather.shape(forecast(chance={13: 49}), "celsius", NOON)["now"]["words"] == "Cloudy", "under even odds isn't rain"
    snow = weather.shape(forecast(chance={15: 60}, daily_codes=[71, 2, 0, 3, 61, 3]), "celsius", NOON)
    assert snow["now"]["words"] == "Snow from 3 pm"


def test_at_night_the_sky_is_clear_not_sunny():
    clear = forecast(codes={h: 0 for h in range(24)})
    assert weather.shape(clear, "celsius", NOON.replace(hour=11))["now"][("icon")] == "sun"
    late = weather.shape(clear, "celsius", NOON.replace(hour=20))["now"]
    assert late["words"] == "Clear" and late["icon"] == "moon"


def test_after_ten_at_night_the_chart_is_tomorrows():
    got = weather.shape(forecast(chance={24 + 9: 77}), "celsius", NOON.replace(hour=23))
    assert got["rain"]["label"] == "Chance of rain tomorrow" and got["rain"]["now"] is None
    assert dict(got["rain"]["hours"])[9] == 77
    assert got["days"][0]["name"] == "Today", "still today until midnight"


def test_a_forecast_from_yesterday_starts_at_today_and_never_says_minus_nought():
    got = weather.shape(forecast(start="2026-12-24", days=7), "celsius", NOON)
    assert got["days"][0]["name"] == "Today" and len(got["days"]) == 5
    assert weather.shape(forecast(start="2026-12-20", days=6), "celsius", NOON.replace(day=25)) is not None
    assert weather.shape(forecast(start="2026-12-10", days=6), "celsius", NOON) is None, "it doesn't cover now"
    low = weather.shape(forecast(temp=-0.4), "celsius", NOON)["now"]["temp"]
    assert low == 0 and str(low) == "0"


def test_fahrenheit_where_people_use_it_and_the_choice_goes_in_the_request():
    assert weather.units_for("US") == "fahrenheit" and weather.units_for("pr") == "fahrenheit"
    assert weather.units_for("GB") == "celsius" and weather.units_for("NZ") == "celsius" and weather.units_for("") == "celsius"
    asked = []

    def get(url, params):
        asked.append((url, params))
        return json.dumps(forecast()).encode()
    weather.fetch({"lat": 50.83, "lon": -0.17}, "fahrenheit", get)
    weather.fetch({"lat": 50.83, "lon": -0.17}, "celsius", get)
    assert asked[0][1]["temperature_unit"] == "fahrenheit" and "temperature_unit" not in asked[1][1]
    assert asked[0][1]["latitude"] == 50.83 and set(asked[0][1]) >= {"hourly", "daily", "timezone"}


def test_the_wind_in_miles_where_the_signs_are_and_without_it_the_weather_still_shows():
    # Ben, 28 Dec 2026
    got = weather.shape(forecast(), "celsius", NOON)
    assert got["wind"] == {"speed": 33, "unit": "km/h", "deg": 48}
    raw = forecast()
    raw["hourly_units"] = {"wind_speed_10m": "mp/h"}  # as Open-Meteo spells it
    raw["hourly"]["wind_direction_10m"][12] = 359
    assert [weather.shape(raw, "celsius", NOON)["wind"][k] for k in ("unit", "deg")] == ["mph", 359]
    for spoil in (lambda h: h.pop("wind_speed_10m"), lambda h: h["wind_direction_10m"].__setitem__(12, None)):
        raw = forecast()
        spoil(raw["hourly"])
        got = weather.shape(raw, "celsius", NOON)
        assert got["wind"] is None and got["now"]["temp"] == 8
    asked = []
    for code in ("GB", "US", "NZ", ""):
        weather.fetch({"lat": 1, "lon": 2, "country_code": code}, "celsius", lambda url, params: asked.append(params) or "{}")
    assert [a.get("wind_speed_unit") for a in asked] == ["mph", "mph", None, None], "whatever the temperature is in"
    assert not any("gusts" in a["hourly"] for a in asked), "not shown (Ben, 28 Dec 2026), so not asked for"


def test_finding_the_town_keeps_only_a_rough_position():
    def get(url, params):
        assert url == weather.PLACE_URL and params["name"] == "Hove"
        return json.dumps({"results": [{"name": "Hove", "latitude": 50.83088, "longitude": -0.1672, "country_code": "GB",
                                        "country": "United Kingdom", "admin1": "England"}]}).encode()
    place = weather.find_place(" Hove, East Sussex ", get)
    assert place == {"name": "Hove", "admin1": "England", "country": "United Kingdom", "country_code": "GB",
                     "lat": 50.83, "lon": -0.17}
    assert weather.place_line(place) == "Hove, England, United Kingdom"
    assert weather.place_line({"name": "Singapore", "admin1": "", "country": "Singapore"}) == "Singapore"
    assert weather.find_place("Nowhere", lambda url, params: b'{"generationtime_ms": 0.5}') is None
    assert weather.find_place("  ", get) is None


def sea(high=2.25, period=12.4, start="2026-12-25", days=3, size=2.5):
    """Open-Meteo's marine answer, made up: high water at `high` hours, then every `period`."""
    import math
    first = datetime.fromisoformat(start)
    return {"utc_offset_seconds": 0, "hourly": {"time": [(first + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(24 * days)],
            "sea_level_height_msl": [round(size * math.cos(2 * math.pi * (h - high) / period), 2) for h in range(24 * days)]}}


def test_today_and_tomorrows_tides_come_from_the_hourly_levels():
    # Ben, 31 Dec 2026. High water at 1:30 and every 12.4 hours; what's fetched starts the day before, or 1:30 would be
    # missed, a tide being the highest or lowest for three hours either side
    raw = sea(high=25.5 - 2 * 12.4, start="2026-12-24", days=5)
    got = weather.shape_tides(raw, NOON)
    want = [(1.5, "High"), (7.7, "Low"), (13.9, "High"), (20.1, "Low"), (26.3, "High"), (32.5, "Low"), (38.7, "High"), (44.9, "Low")]
    assert [k for _, k, _ in got["turns"]] == [k for _, k in want]
    assert all(abs(h - w) < .1 for (h, _, _), (w, _) in zip(got["turns"], want))
    assert got["turns"][2][2] in ("13:52", "13:53", "13:54", "13:55", "13:56"), "on the 24 hour clock (Ben, 31 Dec 2026)"
    assert got["turns"][0][2].startswith("01:")
    assert got["now"] == 12.33 and [h for h, _ in got["levels"]] == list(range(49)), "from last midnight to the end of tomorrow"
    # midnight goes by: tomorrow is today, and its first tide is where today's fifth was
    after = weather.shape_tides(raw, NOON.replace(day=NOON.day + 1, hour=0, minute=5))
    assert after["now"] == .08 and abs(after["turns"][0][0] - 2.3) < .1
    # a copy fetched before midnight by a version that asked for three days from the day itself still does
    assert len(weather.shape_tides(sea(start="2026-12-24"), NOON)["levels"]) == 48


def test_no_tides_inland_and_a_ripple_is_not_a_tide():
    inland = sea()
    inland["hourly"]["sea_level_height_msl"] = [None] * 72
    assert weather.shape_tides(inland, NOON) is None
    ripple = sea()
    plain = [k for _, k, _ in weather.shape_tides(ripple, NOON)["turns"]]
    ripple["hourly"]["sea_level_height_msl"][13] -= 0.6  # a dip on the way up
    assert [k for _, k, _ in weather.shape_tides(ripple, NOON)["turns"]] == plain


def test_the_sea_is_asked_only_for_tides_and_failing_leaves_the_weather(tmp_path):
    place, asked = {"lat": 1.0, "lon": 2.0}, []

    def get(url, params):
        asked.append(url)
        assert url != weather.MARINE_URL or (params["past_days"], params["forecast_days"]) == (1, 4)
        if url == weather.MARINE_URL and len(asked) > 3:
            raise OSError("offline")
        return json.dumps(sea() if url == weather.MARINE_URL else forecast()).encode()
    off = weather.Forecast(tmp_path / "a" / "weather.json", place, "celsius", get=get, background=False)
    assert off.now(NOON)["tides"] is None and asked == [weather.FORECAST_URL]
    on = weather.Forecast(tmp_path / "b" / "weather.json", place, "celsius", get=get, background=False, tides=True)
    assert on.now(NOON)["tides"]["now"] == 12.33
    down = weather.Forecast(tmp_path / "c" / "weather.json", place, "celsius", get=get, background=False, tides=True)
    got = down.now(NOON)
    assert got["now"]["temp"] == 8 and got["tides"] is None


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def test_kept_fetches_when_due_keeps_the_old_answer_through_a_failure_and_drops_it_when_stale(tmp_path):
    clock, answers, calls = Clock(), ["one", "two"], []

    def fetch():
        calls.append(clock.t)
        if not answers:
            raise OSError("offline")
        return answers.pop(0)
    k = Kept(tmp_path / "thing.json", fetch, "key", every=60, stale=300, clock=clock, background=False)
    assert k.get() == "one" and len(calls) == 1
    clock.t += 30
    assert k.get() == "one" and len(calls) == 1, "not due yet"
    clock.t += 40
    assert k.get() == "two" and len(calls) == 2
    clock.t += 100
    assert k.get() == "two" and len(calls) == 3, "the fetch failed: the old answer stays"
    clock.t += 300
    assert k.get() is None, "too old to show"
    other = Kept(tmp_path / "thing.json", lambda: "three", "another town", every=60, stale=300, clock=clock, background=False)
    assert other.get() == "three", "an answer for another key is never used"


def test_forecast_and_news_answer_none_rather_than_wait_or_fail(tmp_path):
    def down(*a):
        raise OSError("offline")
    f = weather.Forecast(tmp_path / "weather.json", {"lat": 1.0, "lon": 2.0}, "celsius", get=down, background=False)
    assert f.now() is None
    n = news.News(tmp_path / "news.json", get=down, background=False)
    assert n.now() is None
    good = weather.Forecast(tmp_path / "weather.json", {"lat": 1.0, "lon": 2.0}, "celsius",
                            get=lambda url, params: json.dumps(forecast()).encode(), background=False)
    assert good.now(NOON)["now"]["temp"] == 8
    broken = weather.Forecast(tmp_path / "broken.json", {"lat": 1.0, "lon": 2.0}, "celsius",
                              get=lambda url, params: b'{"hourly": {}}', background=False)
    assert broken.now(NOON) is None


FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title><![CDATA[BBC News]]></title>
<item><title><![CDATA[First   story]]></title></item>
<item><title><![CDATA[Second story]]></title></item>
<item><title><![CDATA[First story]]></title></item>
""" + b"".join(b"<item><title>Story %d</title></item>" % i for i in range(3, 20)) + b"</channel></rss>"


def test_the_top_ten_headlines_in_order(tmp_path):
    got = news.headlines(FEED)
    assert got[:3] == ["First story", "Second story", "Story 3"] and len(got) == 19, "up to thirty kept, for skipping"
    with pytest.raises(ValueError):
        news.headlines(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss></rss>')
    n = news.News(tmp_path / "news.json", get=lambda url: FEED, background=False)
    assert n.now() == {"source": "BBC News", "headlines": got[:10]}


SKIPPY = ["Watch: The King's Christmas message in full", "Christmas truce ends", "Watchdog fines bank",
          "Quiz of the Year 2026, Part 1: Why did this boxer lose his hair?", "Storm WATCH for the north"] + [f"Story {i}" for i in range(10)]


def test_headlines_with_a_skip_word_are_left_out_and_ten_still_shown(tmp_path):
    # Ben, 25 Dec 2026: "remove quiz and watch ... neither are useful"
    assert news.shown(SKIPPY, ["Quiz", "Watch"]) == ["Christmas truce ends", "Watchdog fines bank"] + [f"Story {i}" for i in range(8)]
    assert news.shown(SKIPPY, []) == SKIPPY[:10], "no words: nothing skipped"
    assert news.shown(SKIPPY, ["  christmas   truce "]) [0] == "Watch: The King's Christmas message in full", "a phrase, spaces tidied"
    assert "Christmas truce ends" not in news.shown(SKIPPY, ["christmas truce"])
    feed = b"<rss><channel>" + b"".join(b"<item><title>%s</title></item>" % t.encode() for t in SKIPPY) + b"</channel></rss>"
    n = news.News(tmp_path / "news.json", get=lambda url: feed, background=False, skip=["Quiz", "Watch"])
    assert n.now()["headlines"][:2] == ["Christmas truce ends", "Watchdog fines bank"] and len(n.now()["headlines"]) == 10
    n.skip = []  # the words are checked each time, so a change needs no new fetch
    assert n.now()["headlines"][0] == SKIPPY[0]


STARRY = ["Quiz of the Year 2026", "Quizmas cheer: our annual showdown returns", "Another Money Talks Christmas quiz",
          "A quizzical look at the year", "Watch: Thousands swim", "Watchdog fines bank", "What to watch this week"]


def test_a_star_matches_the_start_the_end_or_anywhere(tmp_path):
    # Ben, 26 Dec 2026: "you might have the star before or at the end the word, or on both sides of the word and get different effects"
    def left(*words):
        return [t for t in STARRY if t not in news.shown(STARRY, list(words))]
    assert left("Quiz*") == ["Quiz of the Year 2026", "Quizmas cheer: our annual showdown returns"], "starts with"
    assert left("*quiz") == ["Another Money Talks Christmas quiz"], "ends with"
    assert left("*quiz*") == STARRY[:4], "anywhere, even inside a word"
    assert left("quiz") == ["Quiz of the Year 2026", "Another Money Talks Christmas quiz"], "the whole word anywhere"
    assert left("Watch*") == ["Watch: Thousands swim", "Watchdog fines bank"]
    assert left("*the*year*") == ["Quiz of the Year 2026", "A quizzical look at the year"], "stars between words too"
    assert left("*", "  ") == [], "a star alone skips nothing"


def test_seven_sources_each_read_from_its_own_feed_under_its_own_name(tmp_path):
    asked = []
    feed = b"<rss><channel><item><title>Russian \xe2\x80\x8bmilitary aircraft\xe2\x80\x8c suspected</title></item></channel></rss>"
    n = news.News(tmp_path / "news.json", get=lambda url: asked.append(url) or feed, background=False, source="sky")
    assert n.now() == {"source": "Sky News", "headlines": ["Russian military aircraft suspected"]}, "Sky's invisible spaces gone"
    assert asked == ["https://feeds.skynews.com/feeds/rss/home.xml"]
    rnz = news.News(tmp_path / "news.json", get=lambda url: asked.append(url) or FEED, background=False, source="rnz")
    assert rnz.now()["source"] == "RNZ" and asked[-1] == news.SOURCES["rnz"][1], "another source: Sky's cache isn't used"
    assert news.News(tmp_path / "n2.json", get=lambda url: FEED, background=False, source="cnn").name == "BBC News"
    assert {k: v[0] for k, v in news.SOURCES.items()} == {"bbc": "BBC News", "sky": "Sky News", "aljazeera": "Al Jazeera", "rnz": "RNZ",
                                                          "nyt": "New York Times", "cbs": "CBS News", "nbc": "NBC News"}


def feed_of(*titles):
    return ("<rss><channel>" + "".join(f"<item><title>{t}</title></item>" for t in titles) + "</channel></rss>").encode()


def test_several_sources_take_turns_each_with_its_own_skips_and_its_own_cache(tmp_path):
    # Ben, 26 Dec 2026: "can we not have multiple news sources?"
    feeds = {news.SOURCES["bbc"][1]: feed_of("Quiz: the year", "B1", "B2", "B3"),
             news.SOURCES["sky"][1]: feed_of("S1", "Live: S2"),
             news.SOURCES["rnz"][1]: feed_of("R1")}
    room = news.Newsroom(tmp_path / "news.json", get=lambda url: feeds[url], background=False,
                         sources=["rnz", "bbc", "sky"], skips={"bbc": ["Quiz*"], "sky": ["Live*"]})
    got = room.now()
    assert got["names"] == ["BBC News", "Sky News", "RNZ"], "in the list's order, whatever order they were ticked"
    assert [(h["source"], h["text"]) for h in got["headlines"]] == [
        ("BBC News", "B1"), ("Sky News", "S1"), ("RNZ", "R1"), ("BBC News", "B2"), ("BBC News", "B3")]
    assert sorted(f.name for f in tmp_path.glob("*.json")) == ["news_bbc.json", "news_rnz.json", "news_sky.json"]


def test_a_feed_that_is_down_drops_out_and_the_others_carry_on(tmp_path):
    def get(url):
        if url == news.SOURCES["sky"][1]:
            raise OSError("down")
        return feed_of("B1", "B2")
    room = news.Newsroom(tmp_path / "news.json", get=get, background=False, sources=["bbc", "sky"])
    got = room.now()
    assert got["names"] == ["BBC News", "Sky News"] and [h["text"] for h in got["headlines"]] == ["B1", "B2"]
    assert news.Newsroom(tmp_path / "x.json", get=lambda url: (_ for _ in ()).throw(OSError()), background=False,
                         sources=["bbc", "sky"]).now() is None, "all down: no line at all"


def test_the_sources_ticked_read_from_old_and_odd_settings():
    assert news.sources_from("sky") == ["sky"], "one source, as settings held it before, carries over"
    assert news.sources_from(["nbc", "bbc", "cnn"]) == ["bbc", "nbc"]
    assert news.sources_from([]) == news.sources_from(None) == news.sources_from("cnn") == ["bbc"]
