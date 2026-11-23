"""
weather_support.py
Destination city weather forecast and climate helper for flight dates.
Uses Open-Meteo API (100% free, no API key needed).

Features:
- Live Forecast: Travel dates within 16 days (live temperature, weather conditions, rain chance).
- Historical Seasonal Climate: Travel dates beyond 16 days (historical averages from previous year).
"""

from datetime import date, timedelta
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


def _interpret_wmo(code: int):
    """WMO weather code ni user-friendly format lo convert chestundi."""
    return WMO_CODES.get(code, ("Pleasant", "🌤️", "Normal seasonal weather conditions."))


def get_destination_weather(city: str, travel_date: date):
    """
    Flight travel date roju destination city weather report isthundi.
    - city: Destination city peru (e.g., 'Mumbai', 'Delhi')
    - travel_date: Travel date (datetime.date format)
    """
    # 1. City peru ni validate & normalize cheyadam (route_support.py lo unna aliases tho match chestundi)
    norm_city = normalize_city(city)
    if not norm_city or norm_city not in CITY_COORDS:
        return {
            "status": "error",
            "message": f"Weather data not available for '{city}'."
        }

    lat, lon = CITY_COORDS[norm_city]
    today = date.today()
    days_ahead = (travel_date - today).days

    # Date range check: past dates or too far in the future
    if days_ahead < 0:
        return {
            "status": "error",
            "message": "Travel date cannot be in the past."
        }

    travel_date_str = travel_date.isoformat()

    try:
        # CASE 1: Travel date 0 nundi 15 days lopu unte -> LIVE METEOROLOGICAL FORECAST
        if days_ahead <= 15:
            params = {
                "latitude": lat,
                "longitude": lon,
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": 16
            }
            res = requests.get(FORECAST_URL, params=params, timeout=8)
            res.raise_for_status()
            data = res.json().get("daily", {})

            times = data.get("time", [])
            if travel_date_str in times:
                idx = times.index(travel_date_str)
                w_code = data["weather_code"][idx]
                condition, icon, tip = _interpret_wmo(w_code)
                temp_max = round(data["temperature_2m_max"][idx], 1)
                temp_min = round(data["temperature_2m_min"][idx], 1)
                rain_prob = data.get("precipitation_probability_max", [None])[idx]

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
                    "advice": tip
                }

        # CASE 2: Travel date 16 nundi 49 days madhyalo unte -> HISTORICAL SEASONAL ESTIMATE
        # (Same calendar date of previous year archive data nundi read chestundi)
        last_year_date = date(travel_date.year - 1, travel_date.month, travel_date.day)
        last_year_str = last_year_date.isoformat()

        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": last_year_str,
            "end_date": last_year_str,
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": "auto"
        }
        res = requests.get(ARCHIVE_URL, params=params, timeout=8)
        res.raise_for_status()
        data = res.json().get("daily", {})

        if data.get("time"):
            w_code = data["weather_code"][0]
            condition, icon, _ = _interpret_wmo(w_code)
            temp_max = round(data["temperature_2m_max"][0], 1)
            temp_min = round(data["temperature_2m_min"][0], 1)
            rain_sum = data.get("precipitation_sum", [0.0])[0]
            rain_chance = "Low" if (rain_sum or 0) < 1.0 else "Likely rain"

            tip = (f"Historical climate for this date: usually around {temp_max}°C. "
                   "Exact live forecast will be available 15 days before departure.")

            return {
                "status": "success",
                "city": norm_city,
                "date": travel_date_str,
                "days_ahead": days_ahead,
                "forecast_type": "Seasonal Benchmark (Typical Climate)",
                "icon": icon,
                "condition": condition,
                "temp_max": temp_max,
                "temp_min": temp_min,
                "rain_chance": rain_chance,
                "advice": tip
            }

        # Fallback if specific day archive not returned
        return {
            "status": "success",
            "city": norm_city,
            "date": travel_date_str,
            "days_ahead": days_ahead,
            "forecast_type": "Estimate",
            "icon": "🌤️",
            "condition": "Pleasant",
            "temp_max": "N/A",
            "temp_min": "N/A",
            "rain_chance": "Normal",
            "advice": "Live daily forecast will unlock 15 days before your travel date."
        }

    except Exception as e:
        # Network or API issue vachina app crash avvakunda safe fallback
        print("Weather API error:", repr(e))
        return {
            "status": "error",
            "message": "Could not fetch weather forecast at this moment. Please check back later."
        }
