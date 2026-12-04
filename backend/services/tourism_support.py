"""Tourism & flight-corridor sights lookup via OpenStreetMap Overpass with curated JSON fallback."""

import json
from math import cos, radians, sqrt
import os
import requests

from route_support import CITY_COORDS, haversine_km, normalize_city

try:
    from local_settings import OVERPASS_URL
except ImportError:
    OVERPASS_URL = os.getenv("OVERPASS_URL", "").strip()

PUBLIC_OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
OVERPASS_ENDPOINTS = list(dict.fromkeys(([OVERPASS_URL] if OVERPASS_URL else []) + PUBLIC_OVERPASS_MIRRORS))
print("Overpass hosts configured:", len(OVERPASS_ENDPOINTS))

HEADERS = {"User-Agent": "AirfareTravelPlanner/1.0", "Accept": "application/json"}
RADIUS_M = 5000
MAX_RESULTS = 8
CORRIDOR_M = 60000
REQUEST_TIMEOUT = (4, 9)

_TOURISM_CACHE = {}
_SIGHTS_CACHE = {}

_FALLBACK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tourism_fallback.json")
with open(_FALLBACK_PATH, "r", encoding="utf-8") as _f:
    _FALLBACK_DATA = json.load(_f)

_FALLBACK_TOURISM = _FALLBACK_DATA["tourism"]
_MAJOR_RIVERS = [(name, tuple(coords)) for name, coords in _FALLBACK_DATA["rivers"]]
_EXTRA_CORRIDOR_CITIES = {k: tuple(v) for k, v in _FALLBACK_DATA["extra_corridor_cities"].items()}


def _run(query):
    """Try configured Overpass endpoint and public mirrors until one returns valid JSON."""
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            res = requests.post(endpoint, data={"data": query}, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            res.raise_for_status()
            data = res.json()
            if isinstance(data, dict) and "elements" in data:
                return data["elements"]
        except (requests.RequestException, ValueError) as e:
            last_err = e
    raise last_err or RuntimeError("All Overpass endpoints failed.")


def _make_record(name, item_type, lat, lon, centre):
    return {
        "name": name,
        "type": item_type,
        "distance_km": round(haversine_km(centre, (lat, lon)), 1),
        "lat": lat,
        "lon": lon,
    }


def _parse(elements, centre):
    """Convert raw Overpass results into sorted tourism records."""
    seen = set()
    items = []
    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name or name in seen:
            continue
        center = el.get("center", {})
        lat = el.get("lat") if el.get("lat") is not None else center.get("lat")
        lon = el.get("lon") if el.get("lon") is not None else center.get("lon")
        if lat is None or lon is None:
            continue
        seen.add(name)
        items.append(_make_record(name, tags.get("tourism", "").replace("_", " "), lat, lon, centre))
    items.sort(key=lambda x: x["distance_km"])
    return items


def _fallback_tourism_for(city_name, centre):
    """Build API-compatible hotel and attraction lists from curated city records."""
    entry = _FALLBACK_TOURISM.get(city_name, {"hotels": [], "places": []})

    def top_records(raw_list):
        items = [_make_record(n, t, lat, lon, centre) for n, t, lat, lon in raw_list]
        items.sort(key=lambda x: x["distance_km"])
        return items[:MAX_RESULTS]

    return {
        "city": city_name,
        "hotels": top_records(entry["hotels"]),
        "places": top_records(entry["places"]),
        "source": "curated_fallback",
    }


def get_tourism(city):
    """Return hotels and tourist attractions near a city."""
    name = normalize_city(city)
    if name is None:
        raise ValueError(f"No tourism data for {city} yet.")
    if name in _TOURISM_CACHE:
        return _TOURISM_CACHE[name]

    lat, lon = CITY_COORDS[name]
    query = (
        f"[out:json][timeout:10];("
        f'node["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});'
        f'way["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});'
        f");out center 120;"
    )
    try:
        all_items = _parse(_run(query), (lat, lon))
        hotel_types = {"hotel", "guest house"}
        hotels = [i for i in all_items if i["type"] in hotel_types][:MAX_RESULTS]
        places = [i for i in all_items if i["type"] not in hotel_types][:MAX_RESULTS]
        if hotels or places:
            result = {"city": name, "hotels": hotels, "places": places, "source": "openstreetmap"}
            _TOURISM_CACHE[name] = result
            return result
    except Exception as e:
        print("OVERPASS ERROR:", repr(e))

    fallback = _fallback_tourism_for(name, (lat, lon))
    if fallback["hotels"] or fallback["places"]:
        return fallback
    raise RuntimeError("Tourism service is busy. Please try again in a moment.")


def _english_name(tags):
    return tags.get("name:en") or tags.get("name")


def _distance_to_segment_km(start, end, point):
    """Approximate cross-track distance in km from point to segment [start, end]."""
    mid_lat = radians((start[0] + end[0]) / 2.0)
    kx, ky = 111.32 * cos(mid_lat), 111.0
    ax, ay = start[1] * kx, start[0] * ky
    bx, by = end[1] * kx, end[0] * ky
    px, py = point[1] * kx, point[0] * ky
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return sqrt((px - ax) ** 2 + (py - ay) ** 2)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    return sqrt((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2)


def _fallback_route_sights(src, dst, start, end):
    """Compute cities and major rivers along the straight flight line if Overpass is busy."""
    corridor_km = CORRIDOR_M / 1000.0
    all_cities = {**CITY_COORDS, **_EXTRA_CORRIDOR_CITIES}
    cities = []
    for city_name, coords in all_cities.items():
        if city_name not in (src, dst) and _distance_to_segment_km(start, end, coords) <= corridor_km * 1.5:
            from_start = haversine_km(start, coords)
            if from_start >= 30 and haversine_km(end, coords) >= 30:
                cities.append({"name": city_name, "km_from_start": round(from_start)})
    cities.sort(key=lambda c: c["km_from_start"])

    rivers = [
        river_name for river_name, coords in _MAJOR_RIVERS
        if _distance_to_segment_km(start, end, coords) <= corridor_km * 2.0
    ]
    return {
        "from": src,
        "to": dst,
        "distance_km": round(haversine_km(start, end)),
        "cities": cities[:MAX_RESULTS],
        "rivers": sorted(rivers)[:MAX_RESULTS],
    }


def get_route_sights(source, destination):
    """Cities and rivers near the straight line from source to destination."""
    src, dst = normalize_city(source), normalize_city(destination)
    if src is None or dst is None:
        raise ValueError("No route information for these cities yet.")

    cache_key = (src, dst)
    if cache_key in _SIGHTS_CACHE:
        return _SIGHTS_CACHE[cache_key]

    start, end = CITY_COORDS[src], CITY_COORDS[dst]
    line = f"{start[0]},{start[1]},{end[0]},{end[1]}"
    cities_query = f'[out:json][timeout:10];node["place"="city"]["name"](around:{CORRIDOR_M},{line});out 80;'
    rivers_query = f'[out:json][timeout:10];way["waterway"="river"]["name"](around:{CORRIDOR_M},{line});out tags 100;'

    try:
        city_elements = _run(cities_query)
        river_elements = _run(rivers_query)

        seen, cities = set(), []
        for el in city_elements:
            name = _english_name(el.get("tags", {}))
            if not name or name in seen or "lat" not in el:
                continue
            seen.add(name)
            spot = (el["lat"], el["lon"])
            from_start = haversine_km(start, spot)
            if from_start >= 30 and haversine_km(end, spot) >= 30:
                cities.append({"name": name, "km_from_start": round(from_start)})
        cities.sort(key=lambda c: c["km_from_start"])

        rivers = sorted({_english_name(el.get("tags", {})) for el in river_elements} - {None})
        result = {
            "from": src,
            "to": dst,
            "distance_km": round(haversine_km(start, end)),
            "cities": cities[:MAX_RESULTS],
            "rivers": rivers[:MAX_RESULTS],
        }
        _SIGHTS_CACHE[cache_key] = result
        return result
    except Exception as e:
        print("OVERPASS ERROR:", repr(e))
        return _fallback_route_sights(src, dst, start, end)
