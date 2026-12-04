import os
from math import radians, sin, cos, sqrt
import requests
from route_support import normalize_city, CITY_COORDS, haversine_km

# Keep your own Overpass URL (with your key) in an environment variable
# or local_settings.py so the key is never pushed to GitHub.
try:
    from local_settings import OVERPASS_URL
except ImportError:
    OVERPASS_URL = os.getenv("OVERPASS_URL", "").strip()

PUBLIC_OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

OVERPASS_ENDPOINTS = []
for _url in ([OVERPASS_URL] if OVERPASS_URL else []) + PUBLIC_OVERPASS_MIRRORS:
    if _url and _url not in OVERPASS_ENDPOINTS:
        OVERPASS_ENDPOINTS.append(_url)

print("Overpass hosts configured:", len(OVERPASS_ENDPOINTS))

HEADERS = {
    "User-Agent": "AirfareTravelPlanner/1.0",
    "Accept": "application/json",
}

RADIUS_M = 5000        # hotels and places: search 5 km around the city
MAX_RESULTS = 8
CORRIDOR_M = 60000     # sights on the way: look 60 km on each side of the flight line
REQUEST_TIMEOUT = (4, 9)  # fast connect & read timeout per mirror

_TOURISM_CACHE = {}
_SIGHTS_CACHE = {}

# Curated fallback hotels & attractions (real landmarks with coordinates) used only if
# all public OpenStreetMap Overpass mirrors are temporarily rate-limited or busy.
_FALLBACK_TOURISM = {
    "Delhi": {
        "hotels": [
            ("The Imperial New Delhi", "hotel", 28.6256, 77.2185),
            ("Taj Mahal Hotel New Delhi", "hotel", 28.6047, 77.2236),
            ("Shangri-La Eros New Delhi", "hotel", 28.6209, 77.2180),
            ("Hotel Broadway", "hotel", 28.6401, 77.2400),
            ("Bloomrooms @ New Delhi Railway Station", "hotel", 28.6425, 77.2177),
        ],
        "places": [
            ("India Gate", "attraction", 28.6129, 77.2295),
            ("Connaught Place", "attraction", 28.6315, 77.2167),
            ("Rashtrapati Bhavan", "attraction", 28.6143, 77.1994),
            ("National Museum", "museum", 28.6119, 77.2193),
            ("Jantar Mantar", "attraction", 28.6271, 77.2166),
            ("Red Fort", "attraction", 28.6562, 77.2410),
        ],
    },
    "Mumbai": {
        "hotels": [
            ("The Taj Mahal Palace", "hotel", 18.9217, 72.8332),
            ("Trident Bandra Kurla", "hotel", 19.0674, 72.8676),
            ("Sofitel Mumbai BKC", "hotel", 19.0672, 72.8689),
            ("The St. Regis Mumbai", "hotel", 18.9942, 72.8247),
            ("ITC Grand Central", "hotel", 18.9990, 72.8371),
        ],
        "places": [
            ("Bandra-Worli Sea Link Viewpoint", "viewpoint", 19.0378, 72.8172),
            ("Siddhivinayak Temple", "attraction", 19.0169, 72.8304),
            ("Shivaji Park", "attraction", 19.0270, 72.8385),
            ("Gateway of India", "attraction", 18.9220, 72.8347),
            ("Chhatrapati Shivaji Maharaj Vastu Sangrahalaya", "museum", 18.9269, 72.8326),
        ],
    },
    "Bangalore": {
        "hotels": [
            ("ITC Gardenia", "hotel", 12.9670, 77.5955),
            ("JW Marriott Hotel Bengaluru", "hotel", 12.9721, 77.5950),
            ("The Oberoi Bengaluru", "hotel", 12.9736, 77.6203),
            ("Taj MG Road", "hotel", 12.9733, 77.6194),
            ("Ibis Bengaluru City Centre", "hotel", 12.9648, 77.5906),
        ],
        "places": [
            ("Cubbon Park", "attraction", 12.9764, 77.5929),
            ("Lalbagh Botanical Garden", "attraction", 12.9507, 77.5848),
            ("Bangalore Palace", "attraction", 12.9988, 77.5921),
            ("Visvesvaraya Industrial & Technological Museum", "museum", 12.9752, 77.5963),
            ("Tipu Sultan's Summer Palace", "attraction", 12.9593, 77.5736),
        ],
    },
    "Kolkata": {
        "hotels": [
            ("The Oberoi Grand", "hotel", 22.5627, 88.3526),
            ("The Park Kolkata", "hotel", 22.5535, 88.3520),
            ("Taj Bengal", "hotel", 22.5367, 88.3328),
            ("Kenilworth Hotel", "hotel", 22.5484, 88.3524),
            ("Peerless Hotel Kolkata", "hotel", 22.5637, 88.3529),
        ],
        "places": [
            ("Victoria Memorial", "museum", 22.5448, 88.3426),
            ("Indian Museum", "museum", 22.5579, 88.3511),
            ("Howrah Bridge", "attraction", 22.5851, 88.3468),
            ("St. Paul's Cathedral", "attraction", 22.5443, 88.3471),
            ("Princep Ghat", "viewpoint", 22.5573, 88.3309),
        ],
    },
    "Hyderabad": {
        "hotels": [
            ("Taj Krishna", "hotel", 17.4167, 78.4497),
            ("Park Hyatt Hyderabad", "hotel", 17.4239, 78.4281),
            ("ITC Kakatiya", "hotel", 17.4316, 78.4566),
            ("Taj Deccan", "hotel", 17.4184, 78.4526),
            ("Hotel Plaza", "hotel", 17.4417, 78.4876),
        ],
        "places": [
            ("Charminar", "attraction", 17.3616, 78.4747),
            ("Salar Jung Museum", "museum", 17.3714, 78.4804),
            ("Hussain Sagar Buddha Statue", "attraction", 17.4156, 78.4750),
            ("Birla Mandir", "attraction", 17.4062, 78.4691),
            ("Chowmahalla Palace", "museum", 17.3578, 78.4717),
        ],
    },
    "Chennai": {
        "hotels": [
            ("Taj Coromandel", "hotel", 13.0588, 80.2474),
            ("The Park Chennai", "hotel", 13.0528, 80.2508),
            ("Taj Club House", "hotel", 13.0630, 80.2614),
            ("Savoy Hotel", "hotel", 13.0510, 80.2647),
            ("Radisson Blu City Centre", "hotel", 13.0736, 80.2603),
        ],
        "places": [
            ("Marina Beach", "attraction", 13.0500, 80.2824),
            ("Kapaleeshwarar Temple", "attraction", 13.0337, 80.2698),
            ("Government Museum Chennai", "museum", 13.0695, 80.2564),
            ("Fort St. George", "museum", 13.0796, 80.2875),
            ("San Thome Basilica", "attraction", 13.0335, 80.2775),
        ],
    },
    "Jaipur": {
        "hotels": [
            ("Rambagh Palace", "hotel", 26.8982, 75.8082),
            ("Jai Mahal Palace", "hotel", 26.9068, 75.7875),
            ("Samode Haveli", "hotel", 26.9293, 75.8339),
            ("Pearl Palace Heritage", "guest house", 26.9128, 75.7921),
        ],
        "places": [
            ("Hawa Mahal", "attraction", 26.9239, 75.8267),
            ("City Palace Jaipur", "museum", 26.9258, 75.8237),
            ("Jantar Mantar Jaipur", "attraction", 26.9248, 75.8246),
            ("Albert Hall Museum", "museum", 26.9116, 75.8195),
            ("Birla Mandir Jaipur", "attraction", 26.8920, 75.8154),
        ],
    },
    "Ahmedabad": {
        "hotels": [
            ("Hyatt Regency Ahmedabad", "hotel", 23.0402, 72.5698),
            ("House of MG", "hotel", 23.0273, 72.5813),
            ("Fortune Landmark", "hotel", 23.0422, 72.5694),
            ("Lemon Tree Premier The Atrium", "hotel", 23.0308, 72.5784),
        ],
        "places": [
            ("Sabarmati Ashram", "museum", 23.0607, 72.5807),
            ("Sidi Saiyyed Mosque", "attraction", 23.0271, 72.5812),
            ("Kankaria Lake", "attraction", 23.0063, 72.6012),
            ("Bhadra Fort", "attraction", 23.0246, 72.5811),
            ("Sabarmati Riverfront", "viewpoint", 23.0331, 72.5744),
        ],
    },
    "Pune": {
        "hotels": [
            ("JW Marriott Hotel Pune", "hotel", 18.5326, 73.8294),
            ("Conrad Pune", "hotel", 18.5362, 73.8842),
            ("Sheraton Grand Pune Bund Garden", "hotel", 18.5348, 73.8726),
            ("Ramee Grand Hotel", "hotel", 18.5227, 73.8414),
        ],
        "places": [
            ("Shaniwar Wada", "attraction", 18.5195, 73.8553),
            ("Aga Khan Palace", "museum", 18.5525, 73.9015),
            ("Raja Dinkar Kelkar Museum", "museum", 18.5106, 73.8543),
            ("Pataleshwar Cave Temple", "attraction", 18.5270, 73.8501),
            ("Sarasbaug", "attraction", 18.5011, 73.8531),
        ],
    },
    "Lucknow": {
        "hotels": [
            ("Taj Mahal Lucknow", "hotel", 26.8490, 80.9721),
            ("Clarks Avadh", "hotel", 26.8548, 80.9371),
            ("Lebua Lucknow", "hotel", 26.8442, 80.9504),
            ("La Place Sarovar Portico", "hotel", 26.8482, 80.9467),
        ],
        "places": [
            ("Bara Imambara", "attraction", 26.8691, 80.9125),
            ("Rumi Darwaza", "attraction", 26.8712, 80.9114),
            ("The Residency", "museum", 26.8615, 80.9267),
            ("Hazratganj", "attraction", 26.8488, 80.9462),
            ("Ambedkar Memorial Park", "attraction", 26.8473, 80.9762),
        ],
    },
    "Visakhapatnam": {
        "hotels": [
            ("Novotel Visakhapatnam Varun Beach", "hotel", 17.7107, 83.3156),
            ("The Park Visakhapatnam", "hotel", 17.7219, 83.3324),
            ("Welcomhotel Devee Grand Bay", "hotel", 17.7115, 83.3182),
            ("Four Points by Sheraton", "hotel", 17.7209, 83.3106),
        ],
        "places": [
            ("RK Beach", "attraction", 17.7143, 83.3237),
            ("INS Kursura Submarine Museum", "museum", 17.7172, 83.3301),
            ("Kailasagiri Hilltop Park", "viewpoint", 17.7492, 83.3422),
            ("VUDA Park", "attraction", 17.7252, 83.3347),
            ("Ross Hill Church", "viewpoint", 17.6946, 83.2932),
        ],
    },
    "Kochi": {
        "hotels": [
            ("Taj Malabar Resort & Spa", "hotel", 9.9675, 76.2591),
            ("Brunton Boatyard", "hotel", 9.9677, 76.2450),
            ("Grand Hyatt Kochi Bolgatty", "hotel", 9.9854, 76.2662),
            ("Fort House Hotel", "hotel", 9.9672, 76.2468),
        ],
        "places": [
            ("Chinese Fishing Nets", "attraction", 9.9686, 76.2429),
            ("Mattancherry Palace", "museum", 9.9582, 76.2593),
            ("Marine Drive Kochi", "viewpoint", 9.9788, 76.2756),
            ("Paradesi Synagogue", "attraction", 9.9574, 76.2594),
            ("St. Francis Church", "attraction", 9.9660, 76.2414),
        ],
    },
    "Goa": {
        "hotels": [
            ("Taj Cidade de Goa", "hotel", 15.4557, 73.8114),
            ("Vivanta Goa Panaji", "hotel", 15.4959, 73.8221),
            ("Goa Marriott Resort & Spa", "hotel", 15.4793, 73.8091),
            ("Hotel Fidalgo Panaji", "hotel", 15.4951, 73.8256),
        ],
        "places": [
            ("Fontainhas Latin Quarter", "attraction", 15.4959, 73.8299),
            ("Miramar Beach", "attraction", 15.4798, 73.8075),
            ("Dona Paula View Point", "viewpoint", 15.4534, 73.8007),
            ("Reis Magos Fort", "attraction", 15.4951, 73.8087),
            ("Goa State Museum", "museum", 15.4945, 73.8336),
        ],
    },
    "Chandigarh": {
        "hotels": [
            ("JW Marriott Hotel Chandigarh", "hotel", 30.7266, 76.7667),
            ("Taj Chandigarh", "hotel", 30.7458, 76.7850),
            ("Hyatt Centric Sector 17", "hotel", 30.7406, 76.7834),
            ("Hotel Mountview", "hotel", 30.7523, 76.7885),
        ],
        "places": [
            ("Rock Garden of Chandigarh", "attraction", 30.7525, 76.8101),
            ("Sukhna Lake", "viewpoint", 30.7421, 76.8188),
            ("Zakir Hussain Rose Garden", "attraction", 30.7463, 76.7819),
            ("Capitol Complex", "attraction", 30.7611, 76.8053),
            ("Government Museum & Art Gallery", "museum", 30.7489, 76.7875),
        ],
    },
    "Bhubaneswar": {
        "hotels": [
            ("Mayfair Lagoon", "hotel", 20.3002, 85.8183),
            ("Swosti Premium", "hotel", 20.3023, 85.8190),
            ("Trident Bhubaneswar", "hotel", 20.3029, 85.8211),
            ("Hotel Hindustan International", "hotel", 20.2756, 85.8407),
        ],
        "places": [
            ("Lingaraj Temple", "attraction", 20.2382, 85.8338),
            ("Odisha State Museum", "museum", 20.2569, 85.8408),
            ("Udayagiri and Khandagiri Caves", "attraction", 20.2633, 85.7857),
            ("Mukteshwar Temple", "attraction", 20.2427, 85.8404),
            ("Ekamra Kanan Botanical Gardens", "attraction", 20.3019, 85.8091),
        ],
    },
    "Patna": {
        "hotels": [
            ("Hotel Maurya Patna", "hotel", 25.6177, 85.1422),
            ("Lemon Tree Premier Patna", "hotel", 25.6164, 85.1438),
            ("Hotel Patliputra Exotica", "hotel", 25.6132, 85.1408),
            ("Hotel Chanakya", "hotel", 25.6033, 85.1342),
        ],
        "places": [
            ("Golghar", "viewpoint", 25.6200, 85.1394),
            ("Bihar Museum", "museum", 25.6075, 85.1157),
            ("Patna Museum", "museum", 25.6119, 85.1340),
            ("Gandhi Maidan", "attraction", 25.6184, 85.1436),
            ("Buddha Smriti Park", "attraction", 25.6054, 85.1376),
        ],
    },
    "Nagpur": {
        "hotels": [
            ("Radisson Blu Hotel Nagpur", "hotel", 21.1086, 79.0692),
            ("Le Meridien Nagpur", "hotel", 21.0574, 79.0558),
            ("Tuli Imperial", "hotel", 21.1404, 79.0772),
            ("Hotel Centre Point", "hotel", 21.1371, 79.0776),
        ],
        "places": [
            ("Deekshabhoomi", "attraction", 21.1282, 79.0669),
            ("Futala Lake", "viewpoint", 21.1538, 79.0434),
            ("Zero Mile Stone", "attraction", 21.1498, 79.0806),
            ("Sitabuldi Fort", "attraction", 21.1469, 79.0846),
            ("Raman Science Centre", "museum", 21.1432, 79.0937),
        ],
    },
    "Coimbatore": {
        "hotels": [
            ("Vivanta Coimbatore", "hotel", 11.0018, 76.9765),
            ("Le Meridien Coimbatore", "hotel", 11.0628, 77.0811),
            ("Welcomhotel Coimbatore", "hotel", 11.0021, 76.9749),
            ("The Residency Towers", "hotel", 11.0087, 76.9810),
        ],
        "places": [
            ("GD Naidu Car Museum", "museum", 11.0068, 76.9809),
            ("VOC Park & Zoo", "zoo", 11.0056, 76.9718),
            ("Gass Forest Museum", "museum", 11.0156, 76.9482),
            ("Perur Pateeswarar Temple", "attraction", 10.9761, 76.9143),
            ("Race Course Walkway", "attraction", 11.0007, 76.9754),
        ],
    },
    "Indore": {
        "hotels": [
            ("Sayaji Hotel Indore", "hotel", 22.7524, 75.8937),
            ("Radisson Blu Hotel Indore", "hotel", 22.7483, 75.8998),
            ("Indore Marriott Hotel", "hotel", 22.7528, 75.8944),
            ("Lemon Tree Hotel Indore", "hotel", 22.7243, 75.8819),
        ],
        "places": [
            ("Rajwada Palace", "attraction", 22.7186, 75.8546),
            ("Lal Bagh Palace", "museum", 22.7001, 75.8473),
            ("Kanch Mandir", "attraction", 22.7176, 75.8520),
            ("Central Museum Indore", "museum", 22.7086, 75.8780),
            ("Sarafa Bazaar", "attraction", 22.7181, 75.8535),
        ],
    },
    "Guwahati": {
        "hotels": [
            ("Vivanta Guwahati", "hotel", 26.1322, 91.8155),
            ("Radisson Blu Hotel Guwahati", "hotel", 26.1243, 91.6820),
            ("Kiranshree Portico", "hotel", 26.1782, 91.7471),
            ("Hotel Dynasty", "hotel", 26.1859, 91.7429),
        ],
        "places": [
            ("Kamakhya Temple", "attraction", 26.1665, 91.7055),
            ("Umananda Temple", "attraction", 26.1966, 91.7449),
            ("Assam State Museum", "museum", 26.1873, 91.7510),
            ("Brahmaputra Riverfront", "viewpoint", 26.1904, 91.7458),
            ("Assam State Zoo & Botanical Garden", "zoo", 26.1774, 91.7867),
        ],
    },
    "Vijayawada": {
        "hotels": [
            ("Novotel Vijayawada Varun", "hotel", 16.5067, 80.6626),
            ("Vivanta Vijayawada", "hotel", 16.5048, 80.6352),
            ("Lemon Tree Premier Vijayawada", "hotel", 16.5072, 80.6416),
            ("The Gateway Hotel MG Road", "hotel", 16.5041, 80.6345),
        ],
        "places": [
            ("Kanaka Durga Temple", "attraction", 16.5150, 80.6061),
            ("Prakasam Barrage", "viewpoint", 16.5056, 80.6048),
            ("Undavalli Caves", "attraction", 16.4969, 80.5818),
            ("Bhavani Island", "attraction", 16.5142, 80.5917),
            ("Victoria Jubilee Museum", "museum", 16.5058, 80.6301),
        ],
    },
    "Tirupati": {
        "hotels": [
            ("Taj Tirupati", "hotel", 13.6212, 79.4233),
            ("Fortune Select Grand Ridge", "hotel", 13.6197, 79.4310),
            ("Marasa Sarovar Premiere", "hotel", 13.6435, 79.4265),
            ("Pai Viceroy Hotel", "hotel", 13.6352, 79.4197),
        ],
        "places": [
            ("Govindaraja Swamy Temple", "attraction", 13.6305, 79.4188),
            ("Regional Science Centre Tirupati", "museum", 13.6502, 79.4148),
            ("Sri Venkateswara Zoological Park", "zoo", 13.6161, 79.3834),
            ("Kapila Theertham", "attraction", 13.6552, 79.4184),
            ("ISKCON Tirupati", "attraction", 13.6461, 79.4216),
        ],
    },
}

_MAJOR_RIVERS = [
    ("Ganga", (25.5, 83.0)),
    ("Yamuna", (27.2, 78.0)),
    ("Godavari", (18.8, 79.5)),
    ("Krishna", (16.4, 79.0)),
    ("Narmada", (22.3, 76.5)),
    ("Tapti", (21.2, 75.5)),
    ("Mahanadi", (20.8, 84.5)),
    ("Kaveri", (11.5, 77.8)),
    ("Tungabhadra", (15.4, 76.8)),
    ("Brahmaputra", (26.2, 91.7)),
    ("Sabarmati", (23.0, 72.6)),
    ("Chambal", (26.5, 77.9)),
]

_EXTRA_CORRIDOR_CITIES = {
    "Agra": (27.1767, 78.0081),
    "Gwalior": (26.2183, 78.1828),
    "Jhansi": (25.4484, 78.5685),
    "Bhopal": (23.2599, 77.4126),
    "Jabalpur": (23.1815, 79.9864),
    "Raipur": (21.2514, 81.6296),
    "Nashik": (19.9975, 73.7898),
    "Aurangabad": (19.8762, 75.3433),
    "Surat": (21.1702, 72.8311),
    "Vadodara": (22.3072, 73.1812),
    "Udaipur": (24.5854, 73.7125),
    "Jodhpur": (26.2389, 73.0243),
    "Kanpur": (26.4499, 80.3319),
    "Prayagraj": (25.4358, 81.8463),
    "Varanasi": (25.3176, 82.9739),
    "Ranchi": (23.3441, 85.3096),
    "Jamshedpur": (22.8046, 86.2029),
    "Warangal": (17.9689, 79.5941),
    "Rajahmundry": (17.0005, 81.8040),
    "Madurai": (9.9252, 78.1198),
    "Mysuru": (12.2958, 76.6394),
    "Mangaluru": (12.9141, 74.8560),
    "Kozhikode": (11.2588, 75.7804),
    "Salem": (11.6643, 78.1460),
}


def _run(query):
    """Try configured Overpass endpoint and public mirrors until one returns valid JSON."""
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            response = requests.post(
                endpoint,
                data={"data": query},
                headers=HEADERS,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict) and "elements" in data:
                return data["elements"]
        except (requests.RequestException, ValueError) as e:
            last_err = e
            continue
    raise last_err or RuntimeError("All Overpass endpoints failed.")


def _overpass(lat, lon):
    """Fetch hotels and tourist attractions in one request."""
    query = f"""
    [out:json][timeout:10];
    (
        node["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});
        way["tourism"~"hotel|guest_house|attraction|museum|viewpoint|zoo|theme_park|gallery"]["name"](around:{RADIUS_M},{lat},{lon});
    );
    out center 120;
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
            "distance_km": round(haversine_km(centre, (lat, lon)), 1),
            "lat": lat,
            "lon": lon,
        })

    items.sort(key=lambda x: x["distance_km"])
    return items


def _fallback_tourism_for(city_name, centre):
    """Build API-compatible hotel and attraction lists from curated city records."""
    entry = _FALLBACK_TOURISM.get(city_name, {"hotels": [], "places": []})

    def to_records(raw_list):
        out = []
        for item_name, item_type, lat, lon in raw_list:
            out.append({
                "name": item_name,
                "type": item_type,
                "distance_km": round(haversine_km(centre, (lat, lon)), 1),
                "lat": lat,
                "lon": lon,
            })
        out.sort(key=lambda x: x["distance_km"])
        return out[:MAX_RESULTS]

    return {
        "city": city_name,
        "hotels": to_records(entry["hotels"]),
        "places": to_records(entry["places"]),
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

    try:
        elements = _overpass(lat, lon)
        all_items = _parse(elements, (lat, lon))
        hotel_types = {"hotel", "guest house"}
        hotels = [item for item in all_items if item["type"] in hotel_types][:MAX_RESULTS]
        places = [item for item in all_items if item["type"] not in hotel_types][:MAX_RESULTS]
        if hotels or places:
            result = {
                "city": name,
                "hotels": hotels,
                "places": places,
                "source": "openstreetmap",
            }
            _TOURISM_CACHE[name] = result
            return result
    except Exception as e:
        print("OVERPASS ERROR:", repr(e))

    fallback = _fallback_tourism_for(name, (lat, lon))
    if fallback["hotels"] or fallback["places"]:
        return fallback
    raise RuntimeError("Tourism service is busy. Please try again in a moment.")


def _english_name(tags):
    """Use the English name if the map has one, otherwise the normal name."""
    return tags.get("name:en") or tags.get("name")


def _distance_to_segment_km(start, end, point):
    """Approximate cross-track distance in km from point to segment [start, end]."""
    # Equirectangular local projection around midpoint for fast corridor geometry
    mid_lat = radians((start[0] + end[0]) / 2.0)
    kx = 111.32 * cos(mid_lat)
    ky = 111.0
    ax, ay = start[1] * kx, start[0] * ky
    bx, by = end[1] * kx, end[0] * ky
    px, py = point[1] * kx, point[0] * ky
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return sqrt((px - ax) ** 2 + (py - ay) ** 2)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return sqrt((px - proj_x) ** 2 + (py - proj_y) ** 2)


def _fallback_route_sights(src, dst, start, end):
    """Compute cities and major rivers along the straight flight line if Overpass is busy."""
    corridor_km = CORRIDOR_M / 1000.0
    all_cities = {**CITY_COORDS, **_EXTRA_CORRIDOR_CITIES}
    cities = []
    for city_name, coords in all_cities.items():
        if city_name in (src, dst):
            continue
        if _distance_to_segment_km(start, end, coords) <= corridor_km * 1.5:
            from_start = haversine_km(start, coords)
            from_end = haversine_km(end, coords)
            if from_start >= 30 and from_end >= 30:
                cities.append({"name": city_name, "km_from_start": round(from_start)})
    cities.sort(key=lambda c: c["km_from_start"])

    rivers = []
    for river_name, coords in _MAJOR_RIVERS:
        if _distance_to_segment_km(start, end, coords) <= corridor_km * 2.0:
            rivers.append(river_name)

    return {
        "from": src,
        "to": dst,
        "distance_km": round(haversine_km(start, end)),
        "cities": cities[:MAX_RESULTS],
        "rivers": sorted(rivers)[:MAX_RESULTS],
    }


def get_route_sights(source, destination):
    """Cities and rivers near the straight line from source to destination."""
    src = normalize_city(source)
    dst = normalize_city(destination)

    if src is None or dst is None:
        raise ValueError("No route information for these cities yet.")

    cache_key = (src, dst)
    if cache_key in _SIGHTS_CACHE:
        return _SIGHTS_CACHE[cache_key]

    start = CITY_COORDS[src]
    end = CITY_COORDS[dst]
    line = f"{start[0]},{start[1]},{end[0]},{end[1]}"

    cities_query = f"""
    [out:json][timeout:10];
    node["place"="city"]["name"](around:{CORRIDOR_M},{line});
    out 80;
    """

    rivers_query = f"""
    [out:json][timeout:10];
    way["waterway"="river"]["name"](around:{CORRIDOR_M},{line});
    out tags 100;
    """

    try:
        city_elements = _run(cities_query)
        river_elements = _run(rivers_query)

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
