"""Weather forecast for a trip's days, from Open-Meteo (free, no key; reachable from PythonAnywhere).

* Open-Meteo forecasts 16 days ahead. Trip days further away get a note instead, with the usual
  weather for that month (dry season / rainy and typhoon season).
* Each day gets a rain warning (likely rain or heavy rain) and a storm warning (winds of tropical-storm
  strength), which usually means boat trips and island hopping are cancelled.
* Active tropical cyclones near the Philippines (GDACS) are looked up by the browser, because
  PythonAnywhere cannot reach GDACS; see drawWeatherAlerts() in planner.js.
"""

import json
import logging
import urllib.error
import urllib.parse
from datetime import date, timedelta

from django.core.cache import cache

from . import places_service

log = logging.getLogger(__name__)

CACHE_VERSION = 'weather-v1'
CACHE_SECONDS = 60 * 60          # forecasts change; fetch again after an hour
RETRY_SECONDS = 10 * 60
FORECAST_DAYS = 16
URL = 'https://api.open-meteo.com/v1/forecast'

# Thresholds (PAGASA): rain of 7.5 mm+ in a day is "moderate", 30 mm+ "heavy";
# winds of 39 km/h+ are Tropical Cyclone Wind Signal No. 1 strength, gusts of 62 km/h+ Signal No. 2.
RAIN_LIKELY_PERCENT = 60
RAIN_MM = 7.5
HEAVY_RAIN_MM = 30
STORM_WIND_KMH = 39
STORM_GUST_KMH = 62

# WMO weather codes -> (short text, emoji)
CODES = {
    0: ('Clear sky', '☀️'), 1: ('Mostly sunny', '\U0001f324️'), 2: ('Partly cloudy', '⛅'),
    3: ('Cloudy', '☁️'), 45: ('Fog', '\U0001f32b️'), 48: ('Fog', '\U0001f32b️'),
    51: ('Light drizzle', '\U0001f326️'), 53: ('Drizzle', '\U0001f326️'), 55: ('Heavy drizzle', '\U0001f327️'),
    61: ('Light rain', '\U0001f326️'), 63: ('Rain', '\U0001f327️'), 65: ('Heavy rain', '\U0001f327️'),
    80: ('Rain showers', '\U0001f326️'), 81: ('Rain showers', '\U0001f327️'), 82: ('Heavy showers', '\U0001f327️'),
    95: ('Thunderstorms', '⛈️'), 96: ('Thunderstorms', '⛈️'), 99: ('Thunderstorms', '⛈️'),
}

# Usual weather by month in most of the Philippines
SEASONS = {
    12: 'December to February is the cool dry season: mostly sunny, cooler nights, some rain on the eastern side.',
    1: 'December to February is the cool dry season: mostly sunny, cooler nights, some rain on the eastern side.',
    2: 'December to February is the cool dry season: mostly sunny, cooler nights, some rain on the eastern side.',
    3: 'March to May is the hot dry season: sunny and hot, the best time for beaches.',
    4: 'March to May is the hot dry season: sunny and hot, the best time for beaches.',
    5: 'March to May is the hot dry season: sunny and hot; the rains start late in May.',
    6: 'June to November is the rainy season: afternoon rain is common and typhoons are possible.',
    7: 'July to October is the peak of the typhoon season: plan a spare day and check PAGASA before boat trips.',
    8: 'July to October is the peak of the typhoon season: plan a spare day and check PAGASA before boat trips.',
    9: 'July to October is the peak of the typhoon season: plan a spare day and check PAGASA before boat trips.',
    10: 'July to October is the peak of the typhoon season: plan a spare day and check PAGASA before boat trips.',
    11: 'November is late in the rainy season: rain and typhoons are still possible, mostly in the east.',
}


def describe(code):
    return CODES.get(code, ('Cloudy', '☁️'))


def _num(values, i):
    try:
        v = values[i]
        return None if v is None else float(v)
    except (IndexError, TypeError, ValueError):
        return None


def parse_daily(data):
    """Open-Meteo 'daily' block -> {iso date: day dict}."""
    daily = (data or {}).get('daily') or {}
    out = {}
    for i, day in enumerate(daily.get('time') or []):
        code = int(_num(daily.get('weather_code'), i) or 0)
        text, icon = describe(code)
        rain_pct = _num(daily.get('precipitation_probability_max'), i)
        rain_mm = _num(daily.get('precipitation_sum'), i)
        wind = _num(daily.get('wind_speed_10m_max'), i)
        gust = _num(daily.get('wind_gusts_10m_max'), i)
        tmax, tmin = _num(daily.get('temperature_2m_max'), i), _num(daily.get('temperature_2m_min'), i)
        warnings = []
        if (wind or 0) >= STORM_WIND_KMH or (gust or 0) >= STORM_GUST_KMH:
            warnings.append({'level': 'storm', 'text': f'Storm-strength winds (gusts up to {round(gust or wind)} km/h). '
                                                     'Boat trips and island hopping are often cancelled.'})
        if (rain_mm or 0) >= HEAVY_RAIN_MM or code in (65, 82, 95, 96, 99):
            warnings.append({'level': 'rain', 'text': 'Heavy rain or thunderstorms expected. '
                                                    'Plan indoor activities and watch for flooding.'})
        elif (rain_pct or 0) >= RAIN_LIKELY_PERCENT or (rain_mm or 0) >= RAIN_MM:
            warnings.append({'level': 'rain', 'text': 'Rain is likely. Bring an umbrella or rain jacket.'})
        out[day] = {
            'date': day, 'code': code, 'text': text, 'icon': icon,
            'max': None if tmax is None else round(tmax), 'min': None if tmin is None else round(tmin),
            'rain_chance': None if rain_pct is None else round(rain_pct),
            'rain_mm': None if rain_mm is None else round(rain_mm, 1),
            'wind': None if wind is None else round(wind), 'gust': None if gust is None else round(gust),
            'warnings': warnings,
        }
    return out


def fetch_forecast(lat, lng):
    """Returns ({iso date: day}, ok)."""
    params = {
        'latitude': round(lat, 3), 'longitude': round(lng, 3), 'timezone': 'Asia/Manila',
        'forecast_days': FORECAST_DAYS, 'wind_speed_unit': 'kmh',
        'daily': ','.join(['weather_code', 'temperature_2m_max', 'temperature_2m_min',
                           'precipitation_probability_max', 'precipitation_sum',
                           'wind_speed_10m_max', 'wind_gusts_10m_max']),
    }
    try:
        data = places_service._get_json(f'{URL}?{urllib.parse.urlencode(params)}',
                                        {'User-Agent': places_service.USER_AGENT, 'Accept': 'application/json'})
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as exc:
        log.warning('Open-Meteo forecast failed: %s', exc)
        return {}, False
    return parse_daily(data), True


def get_forecast(lat, lng):
    key = f'{CACHE_VERSION}:{round(lat, 2)}:{round(lng, 2)}'
    days = cache.get(key)
    if days is None:
        days, ok = fetch_forecast(lat, lng)
        cache.set(key, days, CACHE_SECONDS if ok else RETRY_SECONDS)
    return days


def trip_weather(lat, lng, start, end, today=None):
    """The forecast for each trip day that has one, plus notes for the days that do not yet.

    start/end/today are dates. Returns a dict for the API and the printable itinerary."""
    today = today or date.today()
    days, d = [], start
    while d <= end:
        days.append(d)
        d += timedelta(days=1)
    result = {'days': {}, 'available': False, 'note': '', 'season': SEASONS[start.month],
              'forecast_from': None, 'error': False}
    if end < today:
        result['note'] = 'This trip is over, so there is no forecast.'
        return result
    last_forecast_day = today + timedelta(days=FORECAST_DAYS - 1)
    in_range = [d for d in days if today <= d <= last_forecast_day]
    if not in_range:
        first = start - timedelta(days=FORECAST_DAYS - 1)
        result['forecast_from'] = first.isoformat()
        result['note'] = f'The forecast appears {FORECAST_DAYS} days before the trip (from {first:%b} {first.day}).'
        return result
    forecast = get_forecast(lat, lng)
    if not forecast:
        result['error'] = True
        result['note'] = 'The weather forecast could not be loaded right now. Try again later.'
        return result
    for d in in_range:
        day = forecast.get(d.isoformat())
        if day:
            result['days'][d.isoformat()] = day
    result['available'] = bool(result['days'])
    later = [d for d in days if d > last_forecast_day]
    if later:
        result['note'] = f'Days after {last_forecast_day:%b} {last_forecast_day.day} get their forecast closer to the date.'
    return result
