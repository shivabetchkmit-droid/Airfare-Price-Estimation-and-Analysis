#%%writefile main.py

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Services folder ni sys.path loki add chesthunnam so internal modules safely load avuthayi
SERVICES_DIR = os.path.join(BASE_DIR, "services")
if SERVICES_DIR not in sys.path:
    sys.path.insert(0, SERVICES_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import pandas as pd
import joblib
from typing import Literal, Optional
from datetime import date, timedelta
from fastapi.middleware.cors import CORSMiddleware

# Helper modules from services/
from route_support import check_route, CITY_COORDS, KNOWN_CITIES, normalize_city
from festivals import festival_near, describe, COVERED_UNTIL
from tourism_support import get_tourism, get_route_sights
from weather_support import get_destination_weather

# File locator helper: Subfolder lo unna or root lo unna file ni safely load chesthundhi
def get_path(subfolder_rel, fallback_rel):
    p = os.path.join(BASE_DIR, subfolder_rel)
    if os.path.exists(p):
        return p
    return os.path.join(BASE_DIR, fallback_rel)

# Create FastAPI application
app = FastAPI(
    title="Airfare Price Prediction API",                                  #API peru.
    description="Predict flight ticket prices using Machine Learning",     #API emi chestundo short explanation
    version="1.0"
)

app.add_middleware(                                                         #tourism_support
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load trained models from ml_engine/
model_path = get_path("ml_engine/model.pkl", "model.pkl")
try:
    model = joblib.load(model_path)
except FileNotFoundError:
    raise RuntimeError(f"model.pkl not found at {model_path}. Run the notebook to generate it.")

duration_path = get_path("ml_engine/duration.pkl", "duration.pkl")
duration_model = joblib.load(duration_path)

# Load the dataset once from ml_engine/
DATA_FILE = get_path("ml_engine/Dirty_Dataset.csv", "Dirty_Dataset.csv")
flights_df = pd.read_csv(
    DATA_FILE,
    usecols=["airline", "flight", "source_city", "destination_city", "class", "days_left", "price"],
)
flights_df = flights_df.dropna()                  # remove rows with empty cells
for col in ["airline", "flight", "source_city", "destination_city", "class"]:
    flights_df[col] = flights_df[col].astype(str)  # text columns only (price stays a number)

AIRLINES = sorted(flights_df["airline"].unique())

typical_flight = (
    flights_df.groupby(["source_city", "destination_city", "class", "airline"], sort=False)["flight"]
    .agg(lambda flights: flights.value_counts().index[0])
    .to_dict()
)

# Average price in the data for each route, class, airline and days left (historical trend)
avg_price = (
    flights_df.groupby(["source_city", "destination_city", "class", "airline", "days_left"])["price"]
    .mean()
    .to_dict()
)


TimeSlot = Literal["Early_Morning", "Morning", "Afternoon", "Evening", "Night", "Late_Night"]
StopsType = Literal["zero", "one", "two_or_more"]
ClassType = Literal["Economy", "Business"]


# Input data structure                                                      #user ivalsina details
class FlightInput(BaseModel):                                               #API ki vachina data tho match avutunnayo check cheyyadaniki Pydantic help chestundi. example, duration number kakunda text ga vaste, input tappu ani chepthundhi.

    airline: str                                                        #airline: Literal["SpiceJet", "AirAsia", "Vistara", "GO_FIRST", "Indigo", "Air_India"]
    flight: Optional[str] = None                                          # optional: if empty, we use the airline's usual flight on this route
    source_city: str
    departure_time: TimeSlot
    stops: StopsType
    arrival_time: TimeSlot
    destination_city: str
    flight_class: ClassType = Field(alias="class")                        #another name (alias)
    days_left: int = Field(ge=0)                                          # value should greater than and equal to zero 

    model_config = {"populate_by_name": True}


# Home route: Serves 3D web app frontend
@app.get("/")
def home():
    html_file = get_path("frontend/index.html", "index (1).html")
    if os.path.exists(html_file):
        return FileResponse(html_file)
    return {
        "message": "Welcome to Airfare Price Prediction API"
    }


# Health check
@app.get("/health")
def health():
    return {
        "status": "API is running successfully"
    }


# Prediction route
@app.post("/predict")
def predict_price(flight_data: FlightInput):

    route = check_route(flight_data.source_city, flight_data.destination_city)
    if not route["supported"]:
        raise HTTPException(status_code=400, detail=route["message"])

    # The user does not need to know a flight number: use the airline's most common flight
    flight = flight_data.flight or typical_flight.get(
        (route["used_source"], route["used_destination"], flight_data.flight_class, flight_data.airline)
    )
    if flight is None:
        raise HTTPException(
            status_code=404,
            detail=f"{flight_data.airline} has no {flight_data.flight_class} flights on this route in our data.",
        )

    duration_input = pd.DataFrame([{
    "airline": flight_data.airline,
    "flight": flight,
    "source_city": route["used_source"],
    "departure_time": flight_data.departure_time,
    "stops": flight_data.stops,
    "arrival_time": flight_data.arrival_time,
    "destination_city": route["used_destination"],
    "class": flight_data.flight_class,
    "days_left": flight_data.days_left
    }])

    predicted_duration = duration_model.predict(duration_input)[0]

    input_data = pd.DataFrame([{                                           #user input data ni tabular form ki convert chesthundhi
        "airline": flight_data.airline,
        "flight": flight,
        "source_city": route["used_source"],
        "departure_time": flight_data.departure_time,
        "stops": flight_data.stops,
        "arrival_time": flight_data.arrival_time,
        "destination_city": route["used_destination"],
        "class": flight_data.flight_class,
        "duration": float(predicted_duration),
        "days_left": flight_data.days_left
    }])

    prediction = model.predict(input_data)[0]

    return {
        "predicted_price": round(float(prediction), 2),
        "confidence": route["confidence"],
        "duration": round(float(predicted_duration), 2),
        "flight": flight,
        "message": route["message"],
        "distance_km": route["distance_km"],
    }


# Hotels and tourist places in a city
@app.get("/tourism")
def tourism(city: str):
    try:
        return get_tourism(city)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


# Cities and rivers along the flight path
@app.get("/route-sights")
def route_sights(source: str, destination: str):
    try:
        return get_route_sights(source, destination)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


# Flight travel date roju destination city weather report ivvadaniki endpoint
@app.get("/weather")
def weather(city: str, travel_date: date):
    """Destination city lo travel date naati weather report fetch chesthundhi."""
    report = get_destination_weather(city, travel_date)
    if report.get("status") == "error":
        raise HTTPException(status_code=400, detail=report.get("message", "Weather fetch failed"))
    return report


# Input for comparing airlines (no airline or flight number: we try every airline)
class CompareInput(BaseModel):
    source_city: str
    destination_city: str
    departure_time: TimeSlot
    stops: StopsType
    arrival_time: TimeSlot
    flight_class: ClassType = Field(alias="class")
    days_left: int = Field(ge=0)

    model_config = {"populate_by_name": True}


def predict_for(airline, flight, source, destination, dep, stops, arr, travel_class, days_left):
    """Same steps as /predict: first the duration, then the price."""
    duration_row = {
        "airline": airline, "flight": flight, "source_city": source,
        "departure_time": dep, "stops": stops, "arrival_time": arr,
        "destination_city": destination, "class": travel_class, "days_left": days_left,
    }
    duration = float(duration_model.predict(pd.DataFrame([duration_row]))[0])

    price_row = {
        "airline": airline, "flight": flight, "source_city": source,
        "departure_time": dep, "stops": stops, "arrival_time": arr,
        "destination_city": destination, "class": travel_class,
        "duration": duration, "days_left": days_left,
    }
    price = float(model.predict(pd.DataFrame([price_row]))[0])
    return price, duration


# Cheapest airline finder
@app.post("/compare-airlines")
def compare_airlines(compare_data: CompareInput):
    route = check_route(compare_data.source_city, compare_data.destination_city)
    if not route["supported"]:
        raise HTTPException(status_code=400, detail=route["message"])

    results = []
    for airline in AIRLINES:
        flight = typical_flight.get(
            (route["used_source"], route["used_destination"], compare_data.flight_class, airline)
        )
        if flight is None:
            continue    # this airline has no such flights in the data

        price, duration = predict_for(
            airline, flight, route["used_source"], route["used_destination"],
            compare_data.departure_time, compare_data.stops, compare_data.arrival_time,
            compare_data.flight_class, compare_data.days_left,
        )
        results.append({
            "airline": airline,
            "flight": flight,
            "price": round(price, 2),
            "duration": round(duration, 2),
        })

    if not results:
        raise HTTPException(status_code=404, detail="No airlines found for this route and class.")

    results.sort(key=lambda r: r["price"])
    return {
        "cheapest": results[0]["airline"],
        "airlines": results,
        "confidence": route["confidence"],
        "message": route["message"],
    }


# ---------- Price trend and Buy now or Wait advice ----------

# ---------- Price trend and Buy now or Wait advice ----------

# Input for the trend: same details as /predict, but no flight number.
# days_left is the day the user chose; the model knows 1 to 49 days.
class TrendInput(BaseModel):
    airline: str
    source_city: str
    destination_city: str
    departure_time: TimeSlot
    stops: StopsType
    arrival_time: TimeSlot
    flight_class: ClassType = Field(alias="class")
    days_left: int = Field(ge=1, le=49)

    model_config = {"populate_by_name": True}


WAIT_LIMIT = 5      # a later day at least 5% cheaper means: wait
RISE_LIMIT = 10     # a later day at least 10% dearer counts as a price rise
URGENT_DAYS = 7     # a rise within 7 days means: book now


def predict_trend(airline, flight, source, destination, dep, stops, arr, travel_class):
    """Predicted price for every day, from 49 days before departure down to 1 day before."""
    days = list(range(49, 0, -1))
    rows = pd.DataFrame([{
        "airline": airline, "flight": flight, "source_city": source,
        "departure_time": dep, "stops": stops, "arrival_time": arr,
        "destination_city": destination, "class": travel_class, "days_left": d,
    } for d in days])

    rows["duration"] = duration_model.predict(rows)          # first the duration, like /predict
    rows = rows[["airline", "flight", "source_city", "departure_time", "stops",
                 "arrival_time", "destination_city", "class", "duration", "days_left"]]
    prices = model.predict(rows)                              # then the price

    return [{"days_left": d, "price": round(float(p), 2)} for d, p in zip(days, prices)]


def price_on(trend, days_left):
    return next(p["price"] for p in trend if p["days_left"] == days_left)


def days_text(n):
    return f"{n} day{'s' if n != 1 else ''}"


def find_rise(trend, days_left):
    """Walk toward departure and find the first day the price is clearly higher than today."""
    current = price_on(trend, days_left)
    for d in range(days_left - 1, 0, -1):
        price = price_on(trend, d)
        if price >= current * (1 + RISE_LIMIT / 100):
            return {
                "days_left": d,
                "price": price,
                "in_days": days_left - d,
                "rise_percent": round((price - current) / current * 100),
            }
    return None


def model_view(trend, days_left):
    """What the model says: a drop (wait), a rise (book soon or book by a date), or no change."""
    current = price_on(trend, days_left)
    later = [p for p in trend if p["days_left"] < days_left]    # days closer to departure

    drop = None
    if later:
        cheapest = min(later, key=lambda p: p["price"])
        saving = (current - cheapest["price"]) / current * 100
        if saving >= WAIT_LIMIT:
            drop = {"days_left": cheapest["days_left"], "price": cheapest["price"],
                    "saving_percent": round(saving)}

    rise = find_rise(trend, days_left)

    # if the price jumps BEFORE the cheaper day arrives, waiting would not pay off
    if drop and rise and rise["days_left"] > drop["days_left"]:
        drop = None

    return {"current_price": current, "drop": drop, "rise": rise}


def key_numbers(trend, days_left):
    """A few numbers the user can read at a glance."""
    current = price_on(trend, days_left)

    def change(price):
        return round((price - current) / current * 100)

    facts = [{"label": "Today", "price": current, "change": None}]
    if days_left > 8:
        week = price_on(trend, days_left - 7)
        facts.append({"label": "In 7 days", "price": week, "change": change(week)})
    if days_left > 1:
        last = price_on(trend, 1)
        facts.append({"label": "1 day before departure", "price": last, "change": change(last)})
    return facts


def past_average(source, destination, travel_class, airline, first_day, last_day):
    """Average price in the data between two days_left values."""
    values = []
    for d in range(max(first_day, 1), min(last_day, 49) + 1):
        key = (source, destination, travel_class, airline, d)
        if key in avg_price:
            values.append(avg_price[key])
    return sum(values) / len(values) if values else None


def history_change(source, destination, travel_class, airline, days_left, target_day, is_rise):
    """Percent change in the real fares between now and the target day (plus = dearer)."""
    now_avg = past_average(source, destination, travel_class, airline, days_left, days_left + 2)
    if is_rise:
        later_avg = past_average(source, destination, travel_class, airline, target_day - 2, target_day)
    else:
        later_avg = past_average(source, destination, travel_class, airline, target_day - 1, target_day + 1)
    if now_avg is None or later_avg is None:
        return None
    return (later_avg - now_avg) / now_avg * 100


def combine_signals(view, change, festival, travel_date, today, days_left):
    """Put the three signals together. Returns advice, message, signals, book_by."""
    drop, rise = view["drop"], view["rise"]
    urgent = bool(rise) and rise["in_days"] <= URGENT_DAYS
    confirms_drop = bool(drop) and change is not None and change <= -WAIT_LIMIT
    confirms_rise = bool(rise) and not drop and change is not None and change >= RISE_LIMIT

    # Signal 1: the model
    if days_left == 1:
        ml = {"leans": "buy", "text": "Departure is very close, so there is no later day to compare."}
    elif drop:
        ml = {"leans": "wait", "text": f"The model expects a lower price about {days_text(drop['days_left'])} before "
                                       f"departure, around {drop['saving_percent']}% cheaper than today's estimate."}
    elif rise and urgent:
        ml = {"leans": "buy", "text": f"The model expects the price to rise about {rise['rise_percent']}% "
                                      f"in about {days_text(rise['in_days'])}."}
    elif rise:
        ml = {"leans": "wait", "text": f"The model expects the price to stay close to today's for about "
                                       f"{days_text(rise['in_days'] - 1)}, then rise about {rise['rise_percent']}%."}
    else:
        ml = {"leans": "none", "text": "The model expects the price to stay about the same until departure."}

    # Signal 2: real fares in the data
    if not (drop or rise):
        hist = {"leans": "none", "text": "Not checked, because the model sees no later change."}
    elif change is None:
        hist = {"leans": "none", "text": "Not enough past data for this route to check."}
    elif drop:
        if confirms_drop:
            hist = {"leans": "wait", "text": f"In past data for this route, fares around {drop['days_left']} days before "
                                             f"departure averaged {round(-change)}% less than around {days_left} days before."}
        else:
            hist = {"leans": "buy", "text": f"In past data for this route, fares around {drop['days_left']} days before "
                                            f"departure were not clearly lower than around {days_left} days before."}
    elif confirms_rise:
        hist = {"leans": "buy" if urgent else "wait",
                "text": f"In past data for this route, fares around {rise['days_left']} days before departure "
                        f"averaged {round(change)}% more than around {days_left} days before."}
    else:
        hist = {"leans": "none", "text": "Past data for this route does not clearly show that rise."}

    # Signal 3: the festival table
    if festival:
        fest = {"leans": "buy", "text": describe(festival)}
    elif travel_date > COVERED_UNTIL:
        fest = {"leans": "none", "text": "Festival dates are not loaded for this date."}
    else:
        fest = {"leans": "none", "text": "No major festival near your travel date."}

    signals = [
        {"name": "ML prediction", **ml},
        {"name": "Past fare data", **hist},
        {"name": "Festival calendar", **fest},
    ]

    # The final answer
    if days_left == 1:
        return "buy_now", "Departure is very close and there is no later day to wait for. Book now.", signals, None
    if festival:
        return "buy_now", describe(festival), signals, None
    if drop:
        if confirms_drop:
            return "wait", ml["text"] + " Past data points the same way.", signals, None
        return "buy_now", "The model sees a possible drop, but past data does not confirm it, so booking now is safer.", signals, None
    if rise and urgent:
        return "buy_now", (f"Book soon: the model expects the price to rise about {rise['rise_percent']}% "
                           f"in about {days_text(rise['in_days'])}."), signals, None
    if rise:
        if confirms_rise:
            book_by = today + timedelta(days=max(rise["in_days"] - 2, 0))
            when = f"{book_by.day} {book_by.strftime('%b')}"
            return "book_by", (f"The price should stay close to today's for about {days_text(rise['in_days'] - 1)}, "
                               f"then rise about {rise['rise_percent']}%. Book by {when} to be safe."), signals, book_by
        return "buy_now", (f"The model expects a price rise in about {days_text(rise['in_days'])}, but past data does "
                           "not clearly confirm it, so booking now is the safer choice."), signals, None
    return "no_rush", "The model expects the price to stay about the same until departure, so there is no pressure to book today.", signals, None


@app.post("/trend")
def price_trend(trend_data: TrendInput):
    route = check_route(trend_data.source_city, trend_data.destination_city)
    if not route["supported"]:
        raise HTTPException(status_code=400, detail=route["message"])

    flight = typical_flight.get(
        (route["used_source"], route["used_destination"], trend_data.flight_class, trend_data.airline)
    )
    if flight is None:
        raise HTTPException(
            status_code=404,
            detail=f"{trend_data.airline} has no {trend_data.flight_class} flights on this route in our data.",
        )

    trend = predict_trend(
        trend_data.airline, flight, route["used_source"], route["used_destination"],
        trend_data.departure_time, trend_data.stops, trend_data.arrival_time, trend_data.flight_class,
    )

    # Signal 1: the model
    view = model_view(trend, trend_data.days_left)
    drop, rise = view["drop"], view["rise"]

    # Signal 2: real fares in the data (only needed if the model sees a change)
    change = None
    event = drop or rise
    if event:
        change = history_change(
            route["used_source"], route["used_destination"], trend_data.flight_class,
            trend_data.airline, trend_data.days_left, event["days_left"], is_rise=drop is None,
        )

    # Signal 3: the festival table (travel date = today + days left)
    today = date.today()
    travel_date = today + timedelta(days=trend_data.days_left)
    festival = festival_near(travel_date)

    advice, message, signals, book_by = combine_signals(
        view, change, festival, travel_date, today, trend_data.days_left
    )

    current_price = view["current_price"]
    upcoming = [p for p in trend if p["days_left"] <= trend_data.days_left]
    peak = max(upcoming, key=lambda p: p["price"]) if upcoming else None
    peak_days_left = peak["days_left"] if peak else None
    peak_price = peak["price"] if peak else None
    peak_percent = (
        round((peak_price - current_price) / current_price * 100)
        if peak_price is not None and current_price > 0
        else None
    )

    enriched_trend = [
        {
            "days_left": p["days_left"],
            "price": p["price"],
            "date": (travel_date - timedelta(days=p["days_left"])).isoformat(),
            "is_past": p["days_left"] > trend_data.days_left,
            "change_percent": round((p["price"] - current_price) / current_price * 100) if current_price > 0 else 0,
        }
        for p in trend
    ]

    return {
        "advice": advice,
        "message": message,
        "signals": signals,
        "flight": flight,
        "prediction_date": today.isoformat(),
        "travel_date": travel_date.isoformat(),
        "book_by": book_by.isoformat() if book_by else None,
        "current_price": current_price,
        "facts": key_numbers(trend, trend_data.days_left),
        "trend": enriched_trend,
        # green ring on the chart: only when the advice is "wait"
        "best_days_left": drop["days_left"] if (advice == "wait" and drop) else None,
        "best_price": drop["price"] if (advice == "wait" and drop) else None,
        "best_date": (travel_date - timedelta(days=drop["days_left"])).isoformat() if (advice == "wait" and drop) else None,
        # amber ring on the chart: where the price is expected to jump
        "rise_days_left": rise["days_left"] if rise else None,
        "rise_price": rise["price"] if rise else None,
        "rise_date": (travel_date - timedelta(days=rise["days_left"])).isoformat() if rise else None,
        "rise_percent": rise["rise_percent"] if rise else None,
        "rise_in_days": rise["in_days"] if rise else None,
        # highest expected fare between today and departure
        "peak_days_left": peak_days_left,
        "peak_price": peak_price,
        "peak_date": (travel_date - timedelta(days=peak_days_left)).isoformat() if peak_days_left is not None else None,
        "peak_percent": peak_percent,
    }


# Shows a festival note as soon as the user picks a travel date
@app.get("/festival-check")
def festival_check(travel_date: date):
    festival = festival_near(travel_date)
    if festival:
        return {"festival": festival, "message": describe(festival)}
    return {"festival": None, "message": "No major festival near this date."}


# ============================================================================
# PEER-TO-PEER AIR COURIER & PARCEL CARRIER SYSTEM (STEP 1 & 2)
# Ramesh lanti passengers valla luggage space share chesi parcels carry cheyadam,
# and Somesh lanti senders vallani contact cheyadaniki ee endpoints use avthayi.
# ============================================================================

import re
import mysql.connector
from mysql.connector import errorcode
from datetime import datetime

def _load_env_file(env_path):
    """Load key=value pairs from .env into environment variables if present."""
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)

_load_env_file(os.path.join(BASE_DIR, ".env"))

def _db_config(include_database: bool = True) -> dict:
    cfg = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
    }
    if include_database:
        cfg["database"] = os.getenv("MYSQL_DATABASE", "parcel_db")
    return cfg

def get_db_connection():
    return mysql.connector.connect(**_db_config(include_database=True))

def _seed_cities(cursor) -> None:
    """Seed supported cities from route_support.CITY_COORDS into the cities lookup table."""
    rows = [
        (city, float(lat), float(lon), 1 if city in KNOWN_CITIES else 0)
        for city, (lat, lon) in CITY_COORDS.items()
    ]
    cursor.executemany(
        """
        INSERT IGNORE INTO cities (name, latitude, longitude, is_ml_supported)
        VALUES (%s, %s, %s, %s)
        """,
        rows,
    )

def _get_or_create_city_id(cursor, city_name: str) -> int:
    """Resolve a city name to its cities.id, inserting it if not yet in the lookup table."""
    clean = city_name.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="City name cannot be empty.")
    canonical = normalize_city(clean) or clean
    cursor.execute("SELECT id FROM cities WHERE LOWER(name) = LOWER(%s)", (canonical,))
    row = cursor.fetchone()
    if row:
        return row[0] if isinstance(row, tuple) else row["id"]
    cursor.execute(
        "INSERT INTO cities (name, is_ml_supported) VALUES (%s, %s)",
        (canonical, 1 if canonical in KNOWN_CITIES else 0),
    )
    return cursor.lastrowid

def _get_or_create_carrier_id(cursor, name: str, clean_phone: str) -> int:
    """Resolve a carrier by unique 10-digit phone or create a new carriers record."""
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Carrier name cannot be empty.")
    cursor.execute("SELECT id, name FROM carriers WHERE phone = %s", (clean_phone,))
    row = cursor.fetchone()
    if row:
        carrier_id = row[0] if isinstance(row, tuple) else row["id"]
        existing_name = row[1] if isinstance(row, tuple) else row["name"]
        if clean_name != existing_name:
            cursor.execute("UPDATE carriers SET name = %s WHERE id = %s", (clean_name, carrier_id))
        return carrier_id
    cursor.execute("INSERT INTO carriers (name, phone) VALUES (%s, %s)", (clean_name, clean_phone))
    return cursor.lastrowid

def _migrate_legacy_parcel_carriers(cursor) -> None:
    """One-time migration from the old flat parcel_carriers table to normalized 3NF tables."""
    cursor.execute("SHOW TABLES LIKE 'parcel_carriers'")
    if not cursor.fetchone():
        return

    cursor.execute(
        """
        SELECT id, name, phone, source_city, destination_city, travel_date, airline, flight, max_weight, created_at
        FROM parcel_carriers
        ORDER BY id ASC
        """
    )
    legacy_rows = cursor.fetchall()
    for row in legacy_rows:
        old_id, name, phone, src, dst, t_date, airline, flight, max_weight, created_at = row
        digits = "".join(filter(str.isdigit, str(phone or "")))
        if len(digits) != 10:
            continue
        try:
            parsed_date = date.fromisoformat(str(t_date).strip())
        except ValueError:
            continue
        try:
            parsed_created = datetime.fromisoformat(str(created_at).strip()) if created_at else datetime.now()
        except ValueError:
            parsed_created = datetime.now()

        carrier_id = _get_or_create_carrier_id(cursor, name or "Traveler", digits)
        src_id = _get_or_create_city_id(cursor, src)
        dst_id = _get_or_create_city_id(cursor, dst)
        if src_id == dst_id:
            continue

        cursor.execute(
            """
            INSERT IGNORE INTO carrier_listings
            (id, carrier_id, source_city_id, destination_city_id, travel_date, airline, flight, max_weight, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                old_id,
                carrier_id,
                src_id,
                dst_id,
                parsed_date,
                (airline or "N/A").strip(),
                (flight or "N/A").strip(),
                (max_weight or "2 kg").strip(),
                parsed_created,
            ),
        )

    cursor.execute("DROP TABLE parcel_carriers")

def init_parcel_db():
    """Creates normalized MySQL tables (carriers, cities, carrier_listings) with Foreign Keys & Constraints."""
    db_name = os.getenv("MYSQL_DATABASE", "parcel_db")
    if not re.fullmatch(r"[A-Za-z0-9_]+", db_name):
        raise RuntimeError(f"Invalid MYSQL_DATABASE name: {db_name}")

    bootstrap_conn = mysql.connector.connect(**_db_config(include_database=False))
    bootstrap_cur = bootstrap_conn.cursor()
    try:
        bootstrap_cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
        )
        bootstrap_conn.commit()
    finally:
        bootstrap_cur.close()
        bootstrap_conn.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Parent table: unique travelers identified by 10-digit phone
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS carriers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                phone VARCHAR(10) NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_carrier_phone (phone),
                CONSTRAINT chk_carrier_phone_len CHECK (CHAR_LENGTH(phone) = 10)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        # 2. Lookup table: normalized city master list with coordinates
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cities (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                latitude DECIMAL(8, 4) NULL,
                longitude DECIMAL(8, 4) NULL,
                is_ml_supported TINYINT(1) NOT NULL DEFAULT 0,
                UNIQUE KEY uq_city_name (name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        # 3. Child table: baggage listings linked via Foreign Keys to carriers & cities
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS carrier_listings (
                id INT AUTO_INCREMENT PRIMARY KEY,
                carrier_id INT NOT NULL,
                source_city_id INT NOT NULL,
                destination_city_id INT NOT NULL,
                travel_date DATE NOT NULL,
                airline VARCHAR(100) DEFAULT 'N/A',
                flight VARCHAR(50) DEFAULT 'N/A',
                max_weight VARCHAR(50) DEFAULT '2 kg',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_listing_carrier FOREIGN KEY (carrier_id)
                    REFERENCES carriers(id) ON DELETE CASCADE ON UPDATE CASCADE,
                CONSTRAINT fk_listing_source_city FOREIGN KEY (source_city_id)
                    REFERENCES cities(id) ON DELETE RESTRICT,
                CONSTRAINT fk_listing_dest_city FOREIGN KEY (destination_city_id)
                    REFERENCES cities(id) ON DELETE RESTRICT,
                CONSTRAINT chk_diff_cities CHECK (source_city_id <> destination_city_id),
                UNIQUE KEY uq_carrier_trip (carrier_id, source_city_id, destination_city_id, travel_date, flight),
                INDEX idx_route_date (source_city_id, destination_city_id, travel_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        _seed_cities(cursor)
        _migrate_legacy_parcel_carriers(cursor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

# Server start avvagane normalized database tables ready ga untayi
init_parcel_db()


# Ramesh parcel carry cheyadaniki iche details kosam Pydantic model
class ParcelCarrierInput(BaseModel):
    name: str                                       # Passenger peru (e.g. Ramesh)
    phone: str                                      # WhatsApp or Phone number
    source_city: str                                # Ekkada nundi (e.g. Hyderabad)
    destination_city: str                           # Ekkadiki (e.g. Delhi)
    travel_date: str                                # Flight travel date (YYYY-MM-DD)
    airline: Optional[str] = "N/A"                  # Airline peru (e.g. Vistara)
    flight: Optional[str] = "N/A"                   # Flight code (e.g. UK-830)
    max_weight: Optional[str] = "2 kg"              # Luggage lo entha weight carry cheyagalaru


# Helper: Validate 10-digit phone number
def _validate_phone(phone: str) -> str:
    clean_phone = "".join(filter(str.isdigit, phone.strip()))
    if len(clean_phone) != 10:
        raise HTTPException(
            status_code=400,
            detail="Phone number must be exactly 10 digits."
        )
    return clean_phone


# Helper: Validate YYYY-MM-DD travel date and reject past dates on writes
def _validate_travel_date(raw_date: str, allow_past: bool = False) -> date:
    try:
        parsed = date.fromisoformat(raw_date.strip())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid travel_date format. Use YYYY-MM-DD."
        )
    if not allow_past and parsed < date.today():
        raise HTTPException(
            status_code=400,
            detail="Travel date cannot be in the past."
        )
    return parsed


# Helper: Purge expired carrier listings whose travel_date has passed
def _purge_expired_carriers(cursor, today_date: date) -> None:
    cursor.execute("DELETE FROM carrier_listings WHERE travel_date < %s", (today_date,))


# Shared JOIN query returning API-compatible fields across normalized tables
LISTING_SELECT_SQL = """
    SELECT
        cl.id,
        c.name,
        c.phone,
        sc.name AS source_city,
        dc.name AS destination_city,
        cl.travel_date,
        cl.airline,
        cl.flight,
        cl.max_weight,
        cl.created_at,
        cl.carrier_id,
        cl.source_city_id,
        cl.destination_city_id
    FROM carrier_listings cl
    INNER JOIN carriers c ON cl.carrier_id = c.id
    INNER JOIN cities sc ON cl.source_city_id = sc.id
    INNER JOIN cities dc ON cl.destination_city_id = dc.id
"""


def _serialize_listing(row: dict) -> dict:
    item = dict(row)
    if isinstance(item.get("travel_date"), (date, datetime)):
        item["travel_date"] = item["travel_date"].isoformat()[:10]
    if isinstance(item.get("created_at"), datetime):
        item["created_at"] = item["created_at"].isoformat()
    return item


# STEP 1 ENDPOINT: Ramesh lanti travelers parcel carrier ga register avvadaniki
@app.post("/register-carrier")
def register_carrier(carrier: ParcelCarrierInput):
    """
    Ramesh flight lo travel chesthunappudu, chinna parcel carry cheyadaniki
    willing unte athani details ni normalized MySQL tables (carriers + carrier_listings) lo store chesthundhi.
    Store chese mundhu past/completed flight dates ni automatic ga database nundi delete chesthundhi.
    """
    clean_phone = _validate_phone(carrier.phone)
    parsed_date = _validate_travel_date(carrier.travel_date, allow_past=False)
    today_date = date.today()

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # RULE 1: Flight date complete aypoyina paatha records automatic ga permanent ga delete avuthayi
        _purge_expired_carriers(cursor, today_date)

        carrier_id = _get_or_create_carrier_id(cursor, carrier.name, clean_phone)
        source_city_id = _get_or_create_city_id(cursor, carrier.source_city)
        dest_city_id = _get_or_create_city_id(cursor, carrier.destination_city)
        if source_city_id == dest_city_id:
            raise HTTPException(status_code=400, detail="Source and destination cities must be different.")

        cursor.execute("""
            INSERT INTO carrier_listings
            (carrier_id, source_city_id, destination_city_id, travel_date, airline, flight, max_weight, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            carrier_id,
            source_city_id,
            dest_city_id,
            parsed_date,
            (carrier.airline or "N/A").strip(),
            (carrier.flight or "N/A").strip(),
            (carrier.max_weight or "2 kg").strip(),
            datetime.now(),
        ))
        listing_id = cursor.lastrowid
        conn.commit()
        return {
            "status": "success",
            "listing_id": listing_id,
            "carrier_id": carrier_id,
            "message": f"Awesome! {carrier.name.strip()} is now registered as a Parcel Carrier on this route."
        }
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except mysql.connector.Error as e:
        if conn is not None:
            conn.rollback()
        if e.errno == errorcode.ER_DUP_ENTRY:
            raise HTTPException(
                status_code=409,
                detail="You already have an active carrier listing for this exact route, flight, and date."
            )
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# STEP 2 ENDPOINT: Somesh lanti senders same route & date lo velle travelers kosam search cheyadaniki
@app.get("/find-carriers")
def find_carriers(source: str, destination: str, travel_date: Optional[str] = None):
    """
    Somesh source, destination mariyu travel_date enter cheyagane, aa specific date lo velle active travelers list isthundhi.
    1. Past flight travel dates aypoyina entries (< today) automatic ga database nundi permanently delete aypothayi.
    2. Date select cheyakapothe evari names chupinchadhu (Strict validation).
    """
    today_date = date.today()
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # RULE 1: Flight date aypoyina records ni automatic ga permanent ga delete chesthunnam
        _purge_expired_carriers(cursor, today_date)
        conn.commit()

        # RULE 2: Date select cheyakapothe ye names chupinchakudadhu
        if not travel_date or not travel_date.strip():
            return {
                "status": "success",
                "count": 0,
                "carriers": []
            }

        parsed_date = _validate_travel_date(travel_date, allow_past=True)
        norm_src = normalize_city(source) or source.strip()
        norm_dst = normalize_city(destination) or destination.strip()

        # Specific date match ayye travelers ni JOIN dwara thestham
        cursor.execute(f"""
            {LISTING_SELECT_SQL}
            WHERE LOWER(sc.name) = LOWER(%s)
              AND LOWER(dc.name) = LOWER(%s)
              AND cl.travel_date = %s
              AND cl.travel_date >= %s
            ORDER BY cl.id DESC
        """, (norm_src, norm_dst, parsed_date, today_date))

        rows = cursor.fetchall()
        carriers = [_serialize_listing(row) for row in rows]
        return {
            "status": "success",
            "count": len(carriers),
            "carriers": carriers
        }
    except HTTPException:
        raise
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# ============================================================================
# CRUD COMPLETION ENDPOINTS (CARRIER SELF-SERVICE: MY LISTINGS, UPDATE, DELETE)
# ============================================================================

class ParcelCarrierUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    source_city: Optional[str] = None
    destination_city: Optional[str] = None
    travel_date: Optional[str] = None
    airline: Optional[str] = None
    flight: Optional[str] = None
    max_weight: Optional[str] = None


# READ (CARRIER-ONLY): Fetch only the listings registered with this phone number
@app.get("/my-listings")
def get_my_listings(phone: str):
    """Returns active parcel carrier listings belonging to the verified 10-digit phone number."""
    clean_phone = _validate_phone(phone)
    today_date = date.today()
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        _purge_expired_carriers(cursor, today_date)
        conn.commit()

        cursor.execute(f"""
            {LISTING_SELECT_SQL}
            WHERE c.phone = %s AND cl.travel_date >= %s
            ORDER BY cl.id DESC
        """, (clean_phone, today_date))
        rows = cursor.fetchall()
        carriers = [_serialize_listing(row) for row in rows]
        return {
            "status": "success",
            "count": len(carriers),
            "carriers": carriers
        }
    except HTTPException:
        raise
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# UPDATE (OWNER-VERIFIED): Edit an existing carrier's details by listing id + owner_phone
@app.put("/update-carrier/{carrier_id}")
def update_carrier(carrier_id: int, updates: ParcelCarrierUpdate, owner_phone: str):
    """Updates an existing carrier profile/listing across normalized MySQL tables after verifying owner_phone."""
    clean_owner_phone = _validate_phone(owner_phone)
    payload = updates.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No fields provided to update.")

    if "phone" in payload:
        payload["phone"] = _validate_phone(payload["phone"])

    for text_field in ("name", "source_city", "destination_city", "travel_date", "airline", "flight", "max_weight"):
        if text_field in payload:
            payload[text_field] = payload[text_field].strip()
            if text_field in ("name", "source_city", "destination_city", "travel_date") and not payload[text_field]:
                raise HTTPException(status_code=400, detail=f"{text_field} cannot be empty.")

    if "travel_date" in payload:
        payload["travel_date"] = _validate_travel_date(payload["travel_date"], allow_past=False)

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT cl.id, cl.carrier_id, cl.source_city_id, cl.destination_city_id, c.phone
            FROM carrier_listings cl
            INNER JOIN carriers c ON cl.carrier_id = c.id
            WHERE cl.id = %s
        """, (carrier_id,))
        existing = cursor.fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Carrier #{carrier_id} not found.")
        if existing["phone"] != clean_owner_phone:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Phone number does not match this carrier listing."
            )

        # Update parent carriers table if name or phone changed
        carrier_updates = []
        carrier_values = []
        if "name" in payload:
            carrier_updates.append("name = %s")
            carrier_values.append(payload["name"])
        if "phone" in payload:
            carrier_updates.append("phone = %s")
            carrier_values.append(payload["phone"])
        if carrier_updates:
            carrier_values.append(existing["carrier_id"])
            cursor.execute(
                f"UPDATE carriers SET {', '.join(carrier_updates)} WHERE id = %s",
                tuple(carrier_values)
            )

        # Update child carrier_listings table if route/flight/date fields changed
        listing_fields = []
        new_src_id = existing["source_city_id"]
        new_dst_id = existing["destination_city_id"]
        if "source_city" in payload:
            new_src_id = _get_or_create_city_id(cursor, payload["source_city"])
            listing_fields.append(("source_city_id", new_src_id))
        if "destination_city" in payload:
            new_dst_id = _get_or_create_city_id(cursor, payload["destination_city"])
            listing_fields.append(("destination_city_id", new_dst_id))
        if new_src_id == new_dst_id:
            raise HTTPException(status_code=400, detail="Source and destination cities must be different.")

        for col in ("travel_date", "airline", "flight", "max_weight"):
            if col in payload:
                listing_fields.append((col, payload[col]))

        if listing_fields:
            set_clause = ", ".join(f"{col} = %s" for col, _ in listing_fields)
            values = [val for _, val in listing_fields] + [carrier_id]
            cursor.execute(f"UPDATE carrier_listings SET {set_clause} WHERE id = %s", tuple(values))

        conn.commit()

        cursor.execute(f"{LISTING_SELECT_SQL} WHERE cl.id = %s", (carrier_id,))
        updated_carrier = _serialize_listing(cursor.fetchone())
        return {
            "status": "success",
            "message": f"Carrier #{carrier_id} updated successfully.",
            "carrier": updated_carrier
        }
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except mysql.connector.Error as e:
        if conn is not None:
            conn.rollback()
        if e.errno == errorcode.ER_DUP_ENTRY:
            raise HTTPException(
                status_code=409,
                detail="Duplicate phone number or identical carrier trip listing already exists."
            )
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# DELETE (OWNER-VERIFIED): Cancel / remove a carrier listing by id + owner_phone
@app.delete("/delete-carrier/{carrier_id}")
def delete_carrier(carrier_id: int, owner_phone: str):
    """Deletes a parcel carrier listing from MySQL after verifying owner_phone."""
    clean_owner_phone = _validate_phone(owner_phone)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT cl.id, c.phone
            FROM carrier_listings cl
            INNER JOIN carriers c ON cl.carrier_id = c.id
            WHERE cl.id = %s
        """, (carrier_id,))
        existing = cursor.fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Carrier #{carrier_id} not found.")
        if existing["phone"] != clean_owner_phone:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Only the registered carrier can cancel this listing."
            )

        cursor.execute("DELETE FROM carrier_listings WHERE id = %s", (carrier_id,))
        conn.commit()
        return {
            "status": "success",
            "message": f"Carrier #{carrier_id} deleted successfully."
        }
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

