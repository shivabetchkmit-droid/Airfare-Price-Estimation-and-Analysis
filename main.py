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
from typing import Optional
from datetime import date, timedelta
from fastapi.middleware.cors import CORSMiddleware

# Helper modules from services/
from route_support import check_route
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


# Input data structure                                                      #user ivalsina details
class FlightInput(BaseModel):                                               #API ki vachina data tho match avutunnayo check cheyyadaniki Pydantic help chestundi. example, duration number kakunda text ga vaste, input tappu ani chepthundhi.

    airline: str                                                        #airline: Literal["SpiceJet", "AirAsia", "Vistara", "GO_FIRST", "Indigo", "Air_India"]
    flight: Optional[str] = None                                          # optional: if empty, we use the airline's usual flight on this route
    source_city: str
    departure_time: str
    stops: str
    arrival_time: str
    destination_city: str
    flight_class: str = Field(alias="class")                              #another name (alias)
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
    departure_time: str
    stops: str
    arrival_time: str
    flight_class: str = Field(alias="class")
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
    departure_time: str
    stops: str
    arrival_time: str
    flight_class: str = Field(alias="class")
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

    return {
        "advice": advice,
        "message": message,
        "signals": signals,
        "flight": flight,
        "travel_date": travel_date.isoformat(),
        "book_by": book_by.isoformat() if book_by else None,
        "current_price": view["current_price"],
        "facts": key_numbers(trend, trend_data.days_left),
        "trend": trend,
        # green ring on the chart: only when the advice is "wait"
        "best_days_left": drop["days_left"] if (advice == "wait" and drop) else None,
        "best_price": drop["price"] if (advice == "wait" and drop) else None,
        # amber ring on the chart: where the price is expected to jump
        "rise_days_left": rise["days_left"] if rise else None,
        "rise_price": rise["price"] if rise else None,
        "rise_percent": rise["rise_percent"] if rise else None,
        "rise_in_days": rise["in_days"] if rise else None,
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

import mysql.connector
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

def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "parcel_db"),
    )

def init_parcel_db():
    """Carrier details permanently store avvadaniki MySQL table create chesthundhi."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parcel_carriers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                phone VARCHAR(15) NOT NULL,
                source_city VARCHAR(100) NOT NULL,
                destination_city VARCHAR(100) NOT NULL,
                travel_date VARCHAR(20) NOT NULL,
                airline VARCHAR(100),
                flight VARCHAR(50),
                max_weight VARCHAR(50),
                created_at VARCHAR(50)
            )
        """)
        conn.commit()
    finally:
        cursor.close()
        conn.close()

# Server start avvagane database table ready ga untundi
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


# Helper: Purge expired carrier listings whose travel_date has passed
def _purge_expired_carriers(cursor, today_str: str) -> None:
    cursor.execute("DELETE FROM parcel_carriers WHERE travel_date < %s", (today_str,))


# STEP 1 ENDPOINT: Ramesh lanti travelers parcel carrier ga register avvadaniki
@app.post("/register-carrier")
def register_carrier(carrier: ParcelCarrierInput):
    """
    Ramesh flight lo travel chesthunappudu, chinna parcel carry cheyadaniki
    willing unte athani details ni database lo store chesthundhi.
    Store chese mundhu past/completed flight dates ni automatic ga database nundi delete chesthundhi.
    """
    clean_phone = _validate_phone(carrier.phone)

    today_str = date.today().isoformat()
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # RULE 1: Flight date complete aypoyina paatha records automatic ga permanent ga delete avuthayi
        _purge_expired_carriers(cursor, today_str)

        cursor.execute("""
            INSERT INTO parcel_carriers 
            (name, phone, source_city, destination_city, travel_date, airline, flight, max_weight, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            carrier.name.strip(),
            clean_phone,
            carrier.source_city.strip(),
            carrier.destination_city.strip(),
            carrier.travel_date.strip(),
            carrier.airline,
            carrier.flight,
            carrier.max_weight,
            datetime.now().isoformat()
        ))
        conn.commit()
        return {
            "status": "success",
            "message": f"Awesome! {carrier.name} is now registered as a Parcel Carrier on this route."
        }
    except Exception as e:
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
    today_str = date.today().isoformat()
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # RULE 1: Flight date aypoyina records ni automatic ga permanent ga delete chesthunnam
        _purge_expired_carriers(cursor, today_str)
        conn.commit()

        # RULE 2: Date select cheyakapothe ye names chupinchakudadhu
        if not travel_date or not travel_date.strip():
            return {
                "status": "success",
                "count": 0,
                "carriers": []
            }

        # Specific date match ayye travelers ni matrame thestham
        cursor.execute("""
            SELECT * FROM parcel_carriers 
            WHERE LOWER(source_city) = LOWER(%s) 
              AND LOWER(destination_city) = LOWER(%s)
              AND travel_date = %s
              AND travel_date >= %s
            ORDER BY id DESC
        """, (source.strip(), destination.strip(), travel_date.strip(), today_str))

        rows = cursor.fetchall()
        carriers = [dict(row) for row in rows]
        return {
            "status": "success",
            "count": len(carriers),
            "carriers": carriers
        }
    except Exception as e:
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
    today_str = date.today().isoformat()
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        _purge_expired_carriers(cursor, today_str)
        conn.commit()

        cursor.execute(
            "SELECT * FROM parcel_carriers WHERE phone = %s AND travel_date >= %s ORDER BY id DESC",
            (clean_phone, today_str)
        )
        rows = cursor.fetchall()
        carriers = [dict(row) for row in rows]
        return {
            "status": "success",
            "count": len(carriers),
            "carriers": carriers
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# UPDATE (OWNER-VERIFIED): Edit an existing carrier's details by id + owner_phone
@app.put("/update-carrier/{carrier_id}")
def update_carrier(carrier_id: int, updates: ParcelCarrierUpdate, owner_phone: str):
    """Updates an existing parcel carrier record in MySQL after verifying owner_phone."""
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

    allowed_columns = ("name", "phone", "source_city", "destination_city", "travel_date", "airline", "flight", "max_weight")
    fields_to_set = [(col, payload[col]) for col in allowed_columns if col in payload]
    if not fields_to_set:
        raise HTTPException(status_code=400, detail="No valid fields provided to update.")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, phone FROM parcel_carriers WHERE id = %s", (carrier_id,))
        existing = cursor.fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Carrier #{carrier_id} not found.")
        if existing["phone"] != clean_owner_phone:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Phone number does not match this carrier listing."
            )

        set_clause = ", ".join(f"{col} = %s" for col, _ in fields_to_set)
        values = [val for _, val in fields_to_set] + [carrier_id]
        cursor.execute(f"UPDATE parcel_carriers SET {set_clause} WHERE id = %s", tuple(values))
        conn.commit()

        cursor.execute("SELECT * FROM parcel_carriers WHERE id = %s", (carrier_id,))
        updated_carrier = dict(cursor.fetchone())
        return {
            "status": "success",
            "message": f"Carrier #{carrier_id} updated successfully.",
            "carrier": updated_carrier
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


# DELETE (OWNER-VERIFIED): Cancel / remove a carrier listing by id + owner_phone
@app.delete("/delete-carrier/{carrier_id}")
def delete_carrier(carrier_id: int, owner_phone: str):
    """Deletes a parcel carrier record from MySQL after verifying owner_phone."""
    clean_owner_phone = _validate_phone(owner_phone)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, phone FROM parcel_carriers WHERE id = %s", (carrier_id,))
        existing = cursor.fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Carrier #{carrier_id} not found.")
        if existing["phone"] != clean_owner_phone:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Only the registered carrier can cancel this listing."
            )

        cursor.execute("DELETE FROM parcel_carriers WHERE id = %s", (carrier_id,))
        conn.commit()
        return {
            "status": "success",
            "message": f"Carrier #{carrier_id} deleted successfully."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

