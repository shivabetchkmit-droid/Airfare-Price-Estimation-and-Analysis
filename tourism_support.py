import os
import requests
from route_support import normalize_city, CITY_COORDS, haversine_km

# Keep your own Overpass URL (with your key) in an environment variable,
# so the key is never saved in the code or pushed to GitHub.

# OVERPASS_URL = os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

try:
    from local_settings import OVERPASS_URL      # your private file, not pushed to GitHub
except ImportError:
    OVERPASS_URL = os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

print("Overpass host:", OVERPASS_URL.split("/")[2])

HEADERS = {
    "User-Agent": "AirfareTravelPlanner/1.0",
    "Accept": "application/json"
}

RADIUS_M = 5000        # hotels and places: search 5 km around the city
MAX_RESULTS = 8
CORRIDOR_M = 60000     # sights on the way: look 60 km on each side of the flight line


def _run(query):
    """Send one query to Overpass and return the list of results."""
    response = requests.post(
        OVERPASS_URL,
        data={"data": query},
        headers=HEADERS,
        timeout=75
    )
    response.raise_for_status()
    return response.json().get("elements", [])


def _overpass(lat, lon):
    """Fetch hotels and tourist attractions in one request."""

    query = f"""
    [out:json][timeout:60];
    (
        node["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});
        way["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});
    );
    out center 200;
    """
    return _run(query)


def _parse(elements, centre):
    """Convert raw results into sorted tourism records."""

    seen = set()
    items = []

    for el in elements:
        tags = el.get("tags", {})
        name = tags.get("name")

        if not name or name in seen:
            continue

        lat = el.get("lat")
        lon = el.get("lon")

        if lat is None or lon is None:
            center = el.get("center", {})
            lat = center.get("lat")
            lon = center.get("lon")

        if lat is None or lon is None:
            continue

        seen.add(name)

        items.append({
            "name": name,
            "type": tags.get("tourism", "").replace("_", " "),
            "distance_km": round(
                haversine_km(centre, (lat, lon)), 1
            ),
            "lat": lat,
            "lon": lon
        })

    items.sort(key=lambda x: x["distance_km"])

    return items


def get_tourism(city):
    """Return hotels and tourist attractions near a city."""

    name = normalize_city(city)

    if name is None:
        raise ValueError(f"No tourism data for {city} yet.")

    lat, lon = CITY_COORDS[name]

    try:
        elements = _overpass(lat, lon)

    except requests.RequestException as e:
        print("OVERPASS ERROR:", repr(e))
        raise RuntimeError(
            "Tourism service is busy. Please try again in a moment."
        )

    all_items = _parse(elements, (lat, lon))

    hotel_types = {"hotel", "guest house"}

    hotels = [
        item for item in all_items
        if item["type"] in hotel_types
    ][:MAX_RESULTS]

    places = [
        item for item in all_items
        if item["type"] not in hotel_types
    ][:MAX_RESULTS]

    return {
        "city": name,
        "hotels": hotels,
        "places": places
    }


# ---------- NEW: sights along the flight path ----------

def _english_name(tags):
    """Use the English name if the map has one, otherwise the normal name."""
    return tags.get("name:en") or tags.get("name")


def get_route_sights(source, destination):
    """Cities and rivers near the straight line from source to destination."""

    src = normalize_city(source)
    dst = normalize_city(destination)

    if src is None or dst is None:
        raise ValueError("No route information for these cities yet.")

    start = CITY_COORDS[src]
    end = CITY_COORDS[dst]

    # "around" with 2 points means: everything near the line between them
    line = f"{start[0]},{start[1]},{end[0]},{end[1]}"

    cities_query = f"""
    [out:json][timeout:60];
    node["place"="city"]["name"](around:{CORRIDOR_M},{line});
    out 100;
    """

    rivers_query = f"""
    [out:json][timeout:60];
    way["waterway"="river"]["name"](around:{CORRIDOR_M},{line});
    out tags 150;
    """

    try:
        city_elements = _run(cities_query)
        river_elements = _run(rivers_query)
    except requests.RequestException as e:
        print("OVERPASS ERROR:", repr(e))
        raise RuntimeError("Route service is busy. Please try again in a moment.")

    # Cities: skip the start and end cities, keep the order of the journey
    cities = []
    seen = set()
    for el in city_elements:
        name = _english_name(el.get("tags", {}))
        if not name or name in seen or "lat" not in el:
            continue
        seen.add(name)
        spot = (el["lat"], el["lon"])
        from_start = haversine_km(start, spot)
        from_end = haversine_km(end, spot)
        if from_start < 30 or from_end < 30:
            continue
        cities.append({"name": name, "km_from_start": round(from_start)})
    cities.sort(key=lambda c: c["km_from_start"])

    # Rivers: just the names (a river has no single position)
    rivers = sorted({_english_name(el.get("tags", {})) for el in river_elements} - {None})

    return {
        "from": src,
        "to": dst,
        "distance_km": round(haversine_km(start, end)),
        "cities": cities[:MAX_RESULTS],
        "rivers": rivers[:MAX_RESULTS]
    }
