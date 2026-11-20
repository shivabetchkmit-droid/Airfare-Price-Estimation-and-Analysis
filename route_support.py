"""
route_support.py
Handles cities that are NOT in the training dataset.

Layers:
  1. Both cities known            -> normal prediction, High confidence
  2. Unknown city, has coordinates -> use nearest known city, Medium/Low confidence
  3. City not in our table at all  -> route not supported
"""

from math import radians, sin, cos, asin, sqrt

# The 6 cities your model was trained on (check your dataset and edit if different)
KNOWN_CITIES = ["Delhi", "Mumbai", "Bangalore", "Kolkata", "Hyderabad", "Chennai"]

# Latitude, Longitude. Add more cities here any time.
CITY_COORDS = {
    # --- cities in the dataset ---
    "Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777),
    "Bangalore": (12.9716, 77.5946),
    "Kolkata": (22.5726, 88.3639),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    # --- extra cities (not in dataset) ---
    "Jaipur": (26.9124, 75.7873),
    "Ahmedabad": (23.0225, 72.5714),
    "Pune": (18.5204, 73.8567),
    "Lucknow": (26.8467, 80.9462),
    "Visakhapatnam": (17.6868, 83.2185),
    "Kochi": (9.9312, 76.2673),
    "Goa": (15.2993, 74.1240),
    "Chandigarh": (30.7333, 76.7794),
    "Bhubaneswar": (20.2961, 85.8245),
    "Patna": (25.5941, 85.1376),
    "Nagpur": (21.1458, 79.0882),
    "Coimbatore": (11.0168, 76.9558),
    "Indore": (22.7196, 75.8577),
    "Guwahati": (26.1445, 91.7362),
    "Vijayawada": (16.5062, 80.6480),
    "Tirupati": (13.6288, 79.4192),
}

# Other names people may type
ALIASES = {
    "bengaluru": "Bangalore",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "calcutta": "Kolkata",
    "madras": "Chennai",
    "vizag": "Visakhapatnam",
    "cochin": "Kochi",
    "panaji": "Goa",
}

# Distance limits (km) for confidence when we substitute a nearby city
MEDIUM_LIMIT_KM = 300


def normalize_city(name):
    """Clean the typed city name and return the standard name (or None)."""
    key = name.strip().lower()
    if key in ALIASES:
        return ALIASES[key]
    for city in CITY_COORDS:
        if city.lower() == key:
            return city
    return None


def haversine_km(coord1, coord2):
    """Straight-line distance between two (lat, lon) points in km."""
    lat1, lon1 = map(radians, coord1)
    lat2, lon2 = map(radians, coord2)
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))


def nearest_known_city(city):
    """For an unknown city, find the closest city the model knows."""
    best_city, best_dist = None, float("inf")
    for known in KNOWN_CITIES:
        d = haversine_km(CITY_COORDS[city], CITY_COORDS[known])
        if d < best_dist:
            best_city, best_dist = known, d
    return best_city, round(best_dist)


def route_distance_km(source, destination):
    """Real distance between the two cities the user typed (useful to show on the page)."""
    return round(haversine_km(CITY_COORDS[source], CITY_COORDS[destination]))


def check_route(source_input, destination_input):
    """
    Main function. Call this before model.predict().
    Returns a dict with: supported, used_source, used_destination,
    confidence, message, distance_km
    """
    source = normalize_city(source_input)
    destination = normalize_city(destination_input)

    # Layer 3: city not in our table at all
    unknown_names = []
    if source is None:
        unknown_names.append(source_input)
    if destination is None:
        unknown_names.append(destination_input)
    if unknown_names:
        return {
            "supported": False,
            "confidence": "None",
            "message": "Route not supported yet. No data for: " + ", ".join(unknown_names),
        }

    if source == destination:
        return {
            "supported": False,
            "confidence": "None",
            "message": "Source and destination cannot be the same city.",
        }

    used_source, used_destination = source, destination
    worst_distance = 0
    notes = []

    # Layer 2: replace unknown cities with the nearest known city
    if source not in KNOWN_CITIES:
        used_source, d = nearest_known_city(source)
        worst_distance = max(worst_distance, d)
        notes.append(f"{source} is not in our data, used {used_source} ({d} km away)")
    if destination not in KNOWN_CITIES:
        used_destination, d = nearest_known_city(destination)
        worst_distance = max(worst_distance, d)
        notes.append(f"{destination} is not in our data, used {used_destination} ({d} km away)")

    # Both cities mapped to the same known city -> cannot estimate
    if used_source == used_destination:
        return {
            "supported": False,
            "confidence": "None",
            "message": "These cities are too close to a single known city to estimate a fare.",
        }

    # Layer 1 or 2: decide the confidence label
    if not notes:
        confidence = "High"
        message = "Prediction based on known route data."
    else:
        confidence = "Medium" if worst_distance <= MEDIUM_LIMIT_KM else "Low"
        message = "Estimated fare. " + "; ".join(notes) + "."

    return {
        "supported": True,
        "used_source": used_source,
        "used_destination": used_destination,
        "confidence": confidence,
        "message": message,
        "distance_km": route_distance_km(source, destination),
    }


if __name__ == "__main__":
    # Quick test: python route_support.py
    tests = [
        ("Delhi", "Mumbai"),
        ("Jaipur", "Mumbai"),
        ("Vizag", "Kochi"),
        ("Jaipur", "Delhi"),
        ("Delhi", "Paris"),
        ("Delhi", "Delhi"),
    ]
    for s, d in tests:
        print(s, "->", d, ":", check_route(s, d))
