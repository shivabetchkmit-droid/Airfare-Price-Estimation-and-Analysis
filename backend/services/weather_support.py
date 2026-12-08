"""
weather_support.py
Destination city weather forecast and climate helper for flight dates.
Uses Open-Meteo API (100% free, no API key needed) with caching, archive fallback,
wttr.in backup, and curated seasonal climate baselines for all 22 supported cities.

Features:
- Live Forecast: Travel dates within 15 days (live temperature, weather conditions, rain chance).
- Historical Seasonal Climate: Travel dates beyond 15 days (historical averages from previous year).
- Cloud Resilience: Caching + multi-tier fallback prevents rate-limit/network outages in production.
"""

from datetime import date, datetime, timedelta, timezone
import time
import requests
from route_support import normalize_city, CITY_COORDS

# WMO Weather interpretation codes (WW) nundi human-readable text, icons, travel tips
WMO_CODES = {
    0: ("Clear Sky", "☀️", "Clear and sunny weather. Perfect day for your flight!"),
    1: ("Mainly Clear", "🌤️", "Mostly clear skies, pleasant travel conditions."),
    2: ("Partly Cloudy", "⛅", "Partly cloudy, comfortable weather at destination."),
    3: ("Overcast", "☁️", "Overcast skies, mild travel weather."),
    45: ("Foggy", "🌫️", "Foggy conditions expected. Keep buffer time for airport departures/arrivals."),
    48: ("Dense Fog", "🌫️", "Dense fog possible. Morning flights might face minor delays."),
    51: ("Light Drizzle", "🌦️", "Light drizzle expected. Good idea to carry a compact umbrella."),
    53: ("Moderate Drizzle", "🌦️", "Drizzle expected. Keep rain protection handy."),
    55: ("Dense Drizzle", "🌧️", "Continuous drizzle expected at destination."),
    61: ("Slight Rain", "🌧️", "Light rain expected. Carry an umbrella."),
    63: ("Moderate Rain", "🌧️", "Rain showers expected. Plan local city travel with extra time."),
    65: ("Heavy Rain", "🌧️", "Heavy rain forecast. Check flight status before heading to airport."),
    71: ("Light Snow", "🌨️", "Cold with light snow. Carry warm jackets."),
    73: ("Moderate Snow", "❄️", "Snowfall expected. Dress warmly!"),
    75: ("Heavy Snow", "❄️", "Heavy snow forecast. Flights might be rescheduled."),
    80: ("Rain Showers", "🌦️", "Passing rain showers expected throughout the day."),
    81: ("Moderate Showers", "🌧️", "Rain showers expected at intervals."),
    82: ("Violent Showers", "⛈️", "Intense showers expected. Keep umbrella and raincoats ready."),
    95: ("Thunderstorm", "⛈️", "Thunderstorm predicted. Keep track of airline schedule updates."),
    96: ("Thunderstorm with Hail", "⛈️", "Severe thunderstorm with hail possible. Stay updated with airline."),
    99: ("Heavy Thunderstorm", "⛈️", "Severe weather warning. Check airline delay alerts before leaving."),
}

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
WTTR_URL = "https://wttr.in/{city}"
_HEADERS = {"User-Agent": "AeroX-WeatherClient/1.0"}
_IST = timezone(timedelta(hours=5, minutes=30))

# In-memory TTL cache: (city, date_str) -> (expires_at, payload)
_WEATHER_CACHE = {}
_LIVE_TTL_SEC = 1800
_ARCHIVE_TTL_SEC = 21600

# Seasonal climate baselines (max_c, min_c, wmo_code, rain_chance) per region & season
# Seasons: winter (Dec-Feb), summer (Mar-May), monsoon (Jun-Sep), post_monsoon (Oct-Nov)
_REGION_SEASONAL = {
    "north": {
        "winter": (21.5, 8.5, 45, "Low (10%)"),
        "summer": (38.0, 23.5, 0, "Low (10%)"),
        "monsoon": (33.0, 26.0, 80, "High (65%)"),
        "post_monsoon": (29.5, 16.5, 1, "Low (15%)"),
    },
    "west_coast": {
        "winter": (30.5, 19.5, 0, "Low (5%)"),
        "summer": (33.5, 25.0, 1, "Low (10%)"),
        "monsoon": (29.5, 24.5, 63, "High (80%)"),
        "post_monsoon": (32.5, 23.0, 2, "Moderate (25%)"),
    },
    "west_inland": {
        "winter": (28.0, 13.5, 0, "Low (5%)"),
        "summer": (40.0, 25.5, 0, "Low (5%)"),
        "monsoon": (32.5, 25.0, 61, "High (60%)"),
        "post_monsoon": (33.5, 20.5, 1, "Low (10%)"),
    },
    "deccan": {
        "winter": (29.5, 16.0, 1, "Low (10%)"),
        "summer": (37.5, 24.5, 1, "Low (15%)"),
        "monsoon": (30.0, 22.5, 61, "High (60%)"),
        "post_monsoon": (30.0, 19.5, 2, "Moderate (25%)"),
    },
    "south_inland": {
        "winter": (28.0, 16.0, 1, "Low (10%)"),
        "summer": (34.0, 21.5, 2, "Moderate (25%)"),
        "monsoon": (28.0, 20.0, 80, "High (60%)"),
        "post_monsoon": (28.5, 19.0, 61, "Moderate (45%)"),
    },
    "south_coast": {
        "winter": (30.0, 21.5, 2, "Moderate (25%)"),
        "summer": (35.5, 26.5, 1, "Low (15%)"),
        "monsoon": (33.5, 26.0, 80, "Moderate (50%)"),
        "post_monsoon": (30.5, 24.0, 63, "High (65%)"),
    },
    "east": {
        "winter": (26.5, 14.0, 1, "Low (10%)"),
        "summer": (35.5, 25.0, 2, "Moderate (30%)"),
        "monsoon": (32.0, 26.0, 63, "High (75%)"),
        "post_monsoon": (30.5, 21.5, 2, "Moderate (25%)"),
    },
}

_CITY_REGION = {
    "Delhi": "north",
    "Jaipur": "north",
    "Lucknow": "north",
    "Chandigarh": "north",
    "Patna": "north",
    "Mumbai": "west_coast",
    "Goa": "west_coast",
    "Kochi": "west_coast",
    "Ahmedabad": "west_inland",
    "Indore": "west_inland",
    "Nagpur": "west_inland",
    "Hyderabad": "deccan",
    "Pune": "deccan",
    "Vijayawada": "deccan",
    "Bangalore": "south_inland",
    "Coimbatore": "south_inland",
    "Tirupati": "south_inland",
    "Chennai": "south_coast",
    "Visakhapatnam": "south_coast",
    "Kolkata": "east",
    "Bhubaneswar": "east",
    "Guwahati": "east",
}


def _interpret_wmo(code):
    """WMO weather code ni user-friendly format lo convert chestundi."""
    if code is None:
        return ("Pleasant", "🌤️", "Normal seasonal weather conditions.")
    return WMO_CODES.get(int(code), ("Pleasant", "🌤️", "Normal seasonal weather conditions."))


def _safe_round(val, digits=1):
    return round(float(val), digits) if val is not None else "N/A"


def _prev_year_date(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return date(d.year - 1, d.month, 28)


def _season_key(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "summer"
    if month in (6, 7, 8, 9):
        return "monsoon"
    return "post_monsoon"


def _fetch_json(url: str, params: dict, timeout: int = 8) -> dict:
    """Fetch JSON with User-Agent and one quick retry on transient failures."""
    last_err = None
    for attempt in range(2):
        try:
            res = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
            res.raise_for_status()
            return res.json()
        except Exception as err:
            last_err = err
            if attempt == 0:
                time.sleep(0.3)
    raise last_err


def _fetch_open_meteo_forecast(lat: float, lon: float, travel_date_str: str, norm_city: str, days_ahead: int):
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "forecast_days": 16,
    }
    data = _fetch_json(FORECAST_URL, params=params, timeout=8).get("daily", {})
    times = data.get("time", [])
    if travel_date_str not in times:
        return None

    idx = times.index(travel_date_str)
    w_code = data.get("weather_code", [None])[idx]
    condition, icon, tip = _interpret_wmo(w_code)
    temp_max = _safe_round(data.get("temperature_2m_max", [None])[idx])
    temp_min = _safe_round(data.get("temperature_2m_min", [None])[idx])
    rain_probs = data.get("precipitation_probability_max", [])
    rain_prob = rain_probs[idx] if idx < len(rain_probs) else None

    return {
        "status": "success",
        "city": norm_city,
        "date": travel_date_str,
        "days_ahead": days_ahead,
        "forecast_type": "Live Forecast",
        "icon": icon,
        "condition": condition,
        "temp_max": temp_max,
        "temp_min": temp_min,
        "rain_chance": f"{rain_prob}%" if rain_prob is not None else "N/A",
        "advice": tip,
    }


def _fetch_open_meteo_archive(lat: float, lon: float, travel_date: date, norm_city: str, days_ahead: int):
    last_year_str = _prev_year_date(travel_date).isoformat()
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": last_year_str,
        "end_date": last_year_str,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
        "timezone": "auto",
    }
    data = _fetch_json(ARCHIVE_URL, params=params, timeout=8).get("daily", {})
    if not data.get("time"):
        return None

    w_code = data.get("weather_code", [None])[0]
    condition, icon, _ = _interpret_wmo(w_code)
    temp_max = _safe_round(data.get("temperature_2m_max", [None])[0])
    temp_min = _safe_round(data.get("temperature_2m_min", [None])[0])
    rain_sums = data.get("precipitation_sum", [0.0])
    rain_sum = rain_sums[0] if rain_sums else 0.0
    rain_chance = "Low" if (rain_sum or 0) < 1.0 else "Likely rain"

    temp_phrase = f"usually around {temp_max}°C" if temp_max != "N/A" else "typical seasonal temperatures"
    tip = (
        f"Historical climate for this date: {temp_phrase}. "
        "Exact live forecast will be available 15 days before departure."
    )

    return {
        "status": "success",
        "city": norm_city,
        "date": travel_date.isoformat(),
        "days_ahead": days_ahead,
        "forecast_type": "Seasonal Benchmark (Typical Climate)",
        "icon": icon,
        "condition": condition,
        "temp_max": temp_max,
        "temp_min": temp_min,
        "rain_chance": rain_chance,
        "advice": tip,
    }


def _fetch_wttr_backup(norm_city: str, travel_date_str: str, days_ahead: int):
    """Backup live weather lookup via wttr.in for days 0-2 if Open-Meteo fails."""
    if days_ahead > 2:
        return None
    payload = _fetch_json(WTTR_URL.format(city=norm_city), params={"format": "j1"}, timeout=6)
    days = payload.get("weather", [])
    match = next((d for d in days if d.get("date") == travel_date_str), None)
    if not match:
        return None

    temp_max = _safe_round(match.get("maxtempC"))
    temp_min = _safe_round(match.get("mintempC"))
    hourly = match.get("hourly", [])
    mid = hourly[len(hourly) // 2] if hourly else {}
    desc = (mid.get("weatherDesc") or [{}])[0].get("value", "Pleasant")
    rain_chance_val = mid.get("chanceofrain")
    rain_chance = f"{rain_chance_val}%" if rain_chance_val is not None else "N/A"
    icon = "🌧️" if "rain" in desc.lower() or "drizzle" in desc.lower() else ("☁️" if "cloud" in desc.lower() else "🌤️")

    return {
        "status": "success",
        "city": norm_city,
        "date": travel_date_str,
        "days_ahead": days_ahead,
        "forecast_type": "Live Forecast",
        "icon": icon,
        "condition": desc,
        "temp_max": temp_max,
        "temp_min": temp_min,
        "rain_chance": rain_chance,
        "advice": f"Expected conditions for {norm_city}: {desc}. Plan airport transit accordingly.",
    }


def _seasonal_baseline(norm_city: str, travel_date: date, days_ahead: int) -> dict:
    """Guaranteed offline seasonal climate baseline when external APIs are rate-limited or unreachable."""
    region = _CITY_REGION.get(norm_city, "deccan")
    season = _season_key(travel_date.month)
    temp_max, temp_min, w_code, rain_chance = _REGION_SEASONAL[region][season]
    condition, icon, base_tip = _interpret_wmo(w_code)
    return {
        "status": "success",
        "city": norm_city,
        "date": travel_date.isoformat(),
        "days_ahead": days_ahead,
        "forecast_type": "Seasonal Climate Estimate",
        "icon": icon,
        "condition": condition,
        "temp_max": temp_max,
        "temp_min": temp_min,
        "rain_chance": rain_chance,
        "advice": f"Typical {season.replace('_', '-')} climate for {norm_city} (~{temp_max}°C high). {base_tip}",
    }


def get_destination_weather(city: str, travel_date: date):
    """
    Flight travel date roju destination city weather report isthundi.
    - city: Destination city peru (e.g., 'Mumbai', 'Delhi')
    - travel_date: Travel date (datetime.date format)
    """
    norm_city = normalize_city(city)
    if not norm_city or norm_city not in CITY_COORDS:
        return {
            "status": "error",
            "message": f"Weather data not available for '{city}'."
        }

    lat, lon = CITY_COORDS[norm_city]
    today_ist = datetime.now(_IST).date()
    days_ahead = (travel_date - today_ist).days

    if days_ahead < 0:
        return {
            "status": "error",
            "message": "Travel date cannot be in the past."
        }

    travel_date_str = travel_date.isoformat()
    cache_key = (norm_city, travel_date_str)
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and cached[0] > time.time():
        return cached[1]

    result = None
    ttl = _LIVE_TTL_SEC

    # Tier 1: Live Open-Meteo Forecast (days 0..15)
    if days_ahead <= 15:
        try:
            result = _fetch_open_meteo_forecast(lat, lon, travel_date_str, norm_city, days_ahead)
        except Exception as e:
            print("Weather forecast API error:", repr(e))

    # Tier 2: Open-Meteo Historical Archive (days >15, or fallback if live forecast fails)
    if result is None:
        try:
            result = _fetch_open_meteo_archive(lat, lon, travel_date, norm_city, days_ahead)
            ttl = _ARCHIVE_TTL_SEC
        except Exception as e:
            print("Weather archive API error:", repr(e))

    # Tier 3: wttr.in live backup for near-term dates
    if result is None and days_ahead <= 2:
        try:
            result = _fetch_wttr_backup(norm_city, travel_date_str, days_ahead)
        except Exception as e:
            print("Weather wttr.in backup error:", repr(e))

    # Tier 4: Offline seasonal climate baseline (prevents broken UI under cloud IP rate limits)
    if result is None:
        result = _seasonal_baseline(norm_city, travel_date, days_ahead)
        ttl = 300

    _WEATHER_CACHE[cache_key] = (time.time() + ttl, result)
    return result
