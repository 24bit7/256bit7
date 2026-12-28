r"""The weather beside the photos (Ben, 25 Dec 2026): now, five days, today's chance of rain,
and the wind (28 Dec 2026), in miles an hour where the road signs are in miles.

From Open-Meteo, which is free and needs no key or sign-up. Settings looks the town up once
(`find_place`), and from then on only its rough position, to about a kilometre, goes out, once an
hour while a show runs (kept.py). A forecast more than three hours old isn't shown at all.
Fahrenheit is the default where it's what people use, and Settings can change it either way:
expats in the US may still want Celsius.

The tides (Ben, 28 Dec 2026) come from Open-Meteo's marine service, asked only while Tides is on:
the sea's level hour by hour, from which the highs and lows are worked out here. A town with no sea
near it gets no levels, and so no tides. They're from a model of the world's seas, good enough for a
walk on the beach and not for a boat.
"""
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import kept
from kept import Kept

PLACE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
EVERY = 60 * 60  # fetched again after an hour
STALE = 3 * 60 * 60  # not shown after three
TIDES_EVERY, TIDES_STALE = 6 * 60 * 60, 24 * 60 * 60  # tides are known days ahead, and three days are asked for
APART = 3  # hours: a high or low is the highest or lowest this long either side, so a ripple isn't a tide
DAYS = 5
FIRST_HOUR, LAST_HOUR = 7, 22  # the chance of rain chart runs from 7 am to 10 pm
RAIN_FROM = 50  # "Rain from 1 pm" once an hour ahead has this chance or more
# where Fahrenheit is what people use: the US and its territories, and a few others
FAHRENHEIT = {"US", "PR", "GU", "VI", "AS", "MP", "UM", "BS", "BZ", "KY", "PW", "LR", "MH", "FM"}
# where the wind is in miles an hour: the UK and its islands, the US and its territories
MILES = {"GB", "IM", "JE", "GG", "US", "PR", "GU", "VI", "AS", "MP", "UM"}
POINTS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# WMO weather codes, as Open-Meteo gives them: (words by day, words by night, icon by day, icon by night)
CODES = {
    0: ("Sunny", "Clear", "sun", "moon"),
    1: ("Mostly sunny", "Mostly clear", "spells", "moon"),
    2: ("Sunny spells", "Partly cloudy", "spells", "cloud"),
    3: ("Cloudy", "Cloudy", "cloud", "cloud"),
    45: ("Fog", "Fog", "fog", "fog"), 48: ("Fog", "Fog", "fog", "fog"),
    51: ("Drizzle", "Drizzle", "rain", "rain"), 53: ("Drizzle", "Drizzle", "rain", "rain"),
    55: ("Drizzle", "Drizzle", "rain", "rain"),
    56: ("Freezing drizzle", "Freezing drizzle", "rain", "rain"), 57: ("Freezing drizzle", "Freezing drizzle", "rain", "rain"),
    61: ("Rain", "Rain", "rain", "rain"), 63: ("Rain", "Rain", "rain", "rain"), 65: ("Heavy rain", "Heavy rain", "rain", "rain"),
    66: ("Freezing rain", "Freezing rain", "rain", "rain"), 67: ("Freezing rain", "Freezing rain", "rain", "rain"),
    71: ("Snow", "Snow", "snow", "snow"), 73: ("Snow", "Snow", "snow", "snow"), 75: ("Heavy snow", "Heavy snow", "snow", "snow"),
    77: ("Snow", "Snow", "snow", "snow"),
    80: ("Showers", "Showers", "rain", "rain"), 81: ("Showers", "Showers", "rain", "rain"),
    82: ("Heavy showers", "Heavy showers", "rain", "rain"),
    85: ("Snow showers", "Snow showers", "snow", "snow"), 86: ("Snow showers", "Snow showers", "snow", "snow"),
    95: ("Thunder", "Thunder", "thunder", "thunder"), 96: ("Thunder and hail", "Thunder and hail", "thunder", "thunder"),
    99: ("Thunder and hail", "Thunder and hail", "thunder", "thunder"),
}
WET = {c for c in CODES if c >= 51}
SNOWY = {71, 73, 75, 77, 85, 86}


def units_for(country_code):
    return "fahrenheit" if str(country_code or "").upper() in FAHRENHEIT else "celsius"


def wind_unit(place):
    return "mph" if str(place.get("country_code") or "").upper() in MILES else "km/h"


def place_line(place):
    """'Found: Hove, England, United Kingdom' for Settings."""
    if not place:
        return ""
    parts = [place.get("name"), place.get("admin1"), place.get("country")]
    seen, out = set(), []
    for p in parts:
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return ", ".join(out)


def find_place(text, get=None):
    """The town typed in Settings, as Open-Meteo knows it, or None. Its position is kept to two
    decimal places, about a kilometre."""
    get = get or kept.http_get
    name = str(text or "").split(",")[0].strip()
    if not name:
        return None
    data = json.loads(get(PLACE_URL, {"name": name, "count": 1, "language": "en", "format": "json"}))
    found = (data.get("results") or [None])[0]
    if not found:
        return None
    return {"name": str(found.get("name") or name), "admin1": str(found.get("admin1") or ""),
            "country": str(found.get("country") or ""), "country_code": str(found.get("country_code") or "").upper(),
            "lat": round(float(found["latitude"]), 2), "lon": round(float(found["longitude"]), 2)}


def fetch(place, unit, get=None):
    get = get or kept.http_get
    params = {"latitude": place["lat"], "longitude": place["lon"], "timezone": "auto", "forecast_days": DAYS + 1,
              "hourly": "temperature_2m,weather_code,precipitation_probability,is_day,wind_speed_10m,wind_gusts_10m,wind_direction_10m",
              "daily": "weather_code,temperature_2m_max,temperature_2m_min"}
    if unit == "fahrenheit":
        params["temperature_unit"] = "fahrenheit"
    if wind_unit(place) == "mph":
        params["wind_speed_unit"] = "mph"
    return json.loads(get(FORECAST_URL, params))


def clock(h):
    """'7 am', 'midday', '1 pm', 'midnight'."""
    h %= 24
    if h == 0:
        return "midnight"
    if h == 12:
        return "midday"
    return f"{h} am" if h < 12 else f"{h - 12} pm"


def _deg(t):
    return int(round(float(t))) or 0  # never "-0"


def _code(c):
    try:
        c = int(c)
    except (TypeError, ValueError):
        return 3
    return c if c in CODES else 3


def local_now(raw):
    """The time where the town is, from the forecast's own offset."""
    return (datetime.now(timezone.utc) + timedelta(seconds=int(raw.get("utc_offset_seconds") or 0))).replace(tzinfo=None)


def shape(raw, unit, now=None):
    """The forecast as the page draws it, at `now` (the town's time):
    {unit, now: {temp, icon, words}, days: [{name, icon, high, low}], rain: {label, hours: [[hour, chance]], now},
    wind: {speed, gusts, unit, from, deg}, or None}.
    None when the forecast doesn't cover now."""
    now = now or local_now(raw)
    hourly, daily = raw["hourly"], raw["daily"]
    at = {datetime.fromisoformat(t): i for i, t in enumerate(hourly["time"])}
    hour = now.replace(minute=0, second=0, microsecond=0)
    if hour not in at:
        return None
    i = at[hour]
    code = _code(hourly["weather_code"][i])
    night = not hourly.get("is_day", [1] * len(hourly["time"]))[i]
    words = CODES[code][1 if night else 0]
    today = now.date()
    days, today_code = [], None
    for d, t in enumerate(daily["time"]):
        date = datetime.fromisoformat(t).date()
        if date < today or len(days) == DAYS:
            continue
        if date == today:
            today_code = _code(daily["weather_code"][d])
        days.append({"name": "Today" if date == today else DAY_NAMES[date.weekday()],
                     "icon": CODES[_code(daily["weather_code"][d])][2],
                     "high": _deg(daily["temperature_2m_max"][d]), "low": _deg(daily["temperature_2m_min"][d])})
    chance = hourly.get("precipitation_probability") or []

    def chance_at(when):
        j = at.get(when)
        v = chance[j] if j is not None and j < len(chance) else None
        return 0 if v is None else int(v)
    if code not in WET:  # dry now: say when the rain comes, if it's likely later today
        for h in range(hour.hour + 1, 24):
            if chance_at(hour.replace(hour=h)) >= RAIN_FROM:
                words = f"{'Snow' if today_code in SNOWY else 'Rain'} from {clock(h)}"
                break
    if now.hour <= LAST_HOUR:
        base, label, mark = hour.replace(hour=0), "Chance of rain", now.hour
    else:  # after ten at night, tomorrow's
        base, label, mark = hour.replace(hour=0) + timedelta(days=1), "Chance of rain tomorrow", None
    hours = [[h, chance_at(base + timedelta(hours=h))] for h in range(FIRST_HOUR, LAST_HOUR + 1)]
    return {"unit": unit, "now": {"temp": _deg(hourly["temperature_2m"][i]),
                                  "icon": CODES[code][3 if night else 2], "words": words},
            "days": days, "rain": {"label": label, "hours": hours, "now": mark}, "wind": shape_wind(raw, i)}


def shape_wind(raw, i):
    """The wind in hour `i`. `deg` is where it blows from, clockwise from north, as forecasts give it."""
    hourly = raw["hourly"]
    try:
        speed, gusts, deg = (float(hourly[f"wind_{k}_10m"][i]) for k in ("speed", "gusts", "direction"))
    except (KeyError, IndexError, TypeError, ValueError):
        return None  # no wind to hand never costs the rest of the weather
    unit = str((raw.get("hourly_units") or {}).get("wind_speed_10m") or "km/h")
    return {"speed": round(speed), "gusts": round(gusts), "unit": "mph" if unit.startswith("mp") else "km/h",  # it says mp/h
            "from": POINTS[round(deg / 45) % 8], "deg": round(deg) % 360}


def fetch_tides(place, get=None):
    get = get or kept.http_get
    return json.loads(get(MARINE_URL, {"latitude": place["lat"], "longitude": place["lon"], "timezone": "auto",
                                       "forecast_days": 3, "hourly": "sea_level_height_msl"}))


def turns(times, levels):
    """Every high and low in the hourly levels, [(when, "High" or "Low")]. The minute comes from the
    curve through the hour and its two neighbours."""
    out = []
    for i in range(APART, len(levels) - APART):
        near = levels[i - APART:i + APART + 1]
        if any(v is None for v in near):
            continue
        before, here, after = near[:APART], near[APART], near[APART + 1:]
        if here > max(before) and here >= max(after):
            kind = "High"
        elif here < min(before) and here <= min(after):
            kind = "Low"
        else:
            continue
        bend = before[-1] - 2 * here + after[0]
        out.append((times[i] + timedelta(hours=(before[-1] - after[0]) / (2 * bend) if bend else 0), kind))
    return out


def shape_tides(raw, now=None):
    """The next high and low, whichever comes first, as the page draws them:
    {next: [["High", "2:14 pm"], ["Low", "8:40 pm"]], coming_in}. None away from the sea."""
    now = now or local_now(raw)
    times = [datetime.fromisoformat(t) for t in raw["hourly"]["time"]]
    ahead = [t for t in turns(times, raw["hourly"]["sea_level_height_msl"]) if t[0] > now]
    if not ahead:
        return None
    first = ahead[0]
    second = next((t for t in ahead if t[1] != first[1]), None)
    if second is None:
        return None
    return {"next": [[kind, f"{t.hour % 12 or 12}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}"] for t, kind in (first, second)],
            "coming_in": first[1] == "High"}


class Forecast:
    """The show's weather: what the page draws, or None. Never waits on the internet (kept.py).
    With `tides`, `tides` in the answer has the next two, or None when there are none to hand."""

    def __init__(self, path, place, unit, log=None, get=None, clock=time.time, background=True, tides=False):
        self.unit = unit
        path = Path(path)
        self.sea = Kept(path.with_name("tides.json"), lambda: fetch_tides(place, get), [place["lat"], place["lon"]],
                        TIDES_EVERY, TIDES_STALE, log=log, clock=clock, background=background) if tides else None
        self.log = log or (lambda msg: None)
        self.kept = Kept(path, lambda: fetch(place, unit, get), [place["lat"], place["lon"], unit, wind_unit(place)],
                         EVERY, STALE, log=log, clock=clock, background=background)

    def now(self, at=None):
        raw = self.kept.get()
        if raw is None:
            return None
        try:
            got = shape(raw, self.unit, at)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            self.log(f"weather not read: {type(e).__name__}: {e}")
            return None
        return got and {**got, "tides": self._tides(at)}

    def _tides(self, at):
        raw = self.sea and self.sea.get()
        if not raw:
            return None
        try:
            return shape_tides(raw, at)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            self.log(f"tides not read: {type(e).__name__}: {e}")
            return None
