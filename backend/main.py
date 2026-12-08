"""AeroX FastAPI server: ML airfare prediction, travel insights, and SkyRelay P2P courier API."""

from datetime import date, datetime, timedelta
import os
import sys
from typing import Literal, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  #c:\Users\HP\OneDrive\Desktop\AIRFARE_PROJECT\backend
ROOT_DIR = os.path.dirname(BASE_DIR)                   #c:\Users\HP\OneDrive\Desktop\AIRFARE_PROJECT
SERVICES_DIR = os.path.join(BASE_DIR, "services")
for _path in (SERVICES_DIR, BASE_DIR, ROOT_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import joblib
import pandas as pd
from pydantic import BaseModel, Field

from database.db import (
    LISTING_SELECT_SQL,
    db_cursor,
    fetch_owned_listing,
    get_db_connection,  # re-exported for tests/test_api.py cleanup
    get_or_create_carrier_id,
    get_or_create_city_id,
    init_parcel_db,
    purge_expired_carriers,
    serialize_listing,
)
from festivals import COVERED_UNTIL, describe, festival_near
from route_support import check_route, normalize_city
from tourism_support import get_route_sights, get_tourism
from weather_support import get_destination_weather


def get_path(subfolder_rel: str, fallback_rel: str) -> str:
    """Locate a project asset in backend/ first, then project root."""
    for rel in (subfolder_rel, fallback_rel):
        for root in (BASE_DIR, ROOT_DIR):
            p = os.path.join(root, rel)
            if os.path.exists(p):
                return p
    return os.path.join(BASE_DIR, fallback_rel)


app = FastAPI(
    title="Airfare Price Prediction API",
    description="Predict flight ticket prices using Machine Learning",
    version="1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],                       #anni websites/ports nundi vache requests ni allow cheyyi ani ardham
    allow_methods=["*"],                       # methods like get,post,put,delete...ila anni HTTP request types allow chestundi.
    allow_headers=["*"],
)

# ============================================================================
# ML MODELS & HISTORICAL DATASET AGGREGATES
# ============================================================================
model_path = get_path("ml_engine/model.pkl", "model.pkl")
try:
    model = joblib.load(model_path)
except FileNotFoundError:
    raise RuntimeError(f"model.pkl not found at {model_path}. Run the notebook to generate it.")

duration_model = joblib.load(get_path("ml_engine/duration.pkl", "duration.pkl"))

DATA_FILE = get_path("ml_engine/Dirty_Dataset.csv", "Dirty_Dataset.csv")
flights_df = pd.read_csv(
    DATA_FILE,
    usecols=["airline", "flight", "source_city", "destination_city", "class", "days_left", "price"],
).dropna()
for col in ["airline", "flight", "source_city", "destination_city", "class"]:
    flights_df[col] = flights_df[col].astype(str)

AIRLINES = sorted(flights_df["airline"].unique())
typical_flight = (
    flights_df.groupby(["source_city", "destination_city", "class", "airline"], sort=False)["flight"]
    .agg(lambda flights: flights.value_counts().index[0])
    .to_dict()
)
avg_price = (
    flights_df.groupby(["source_city", "destination_city", "class", "airline", "days_left"])["price"]
    .mean()
    .to_dict()
)

# ============================================================================
# PYDANTIC SCHEMAS & ML PREDICTION HELPERS
# ============================================================================
TimeSlot = Literal["Early_Morning", "Morning", "Afternoon", "Evening", "Night", "Late_Night"]
StopsType = Literal["zero", "one", "two_or_more"]
ClassType = Literal["Economy", "Business"]


class CompareInput(BaseModel):
    source_city: str
    destination_city: str
    departure_time: TimeSlot
    stops: StopsType
    arrival_time: TimeSlot
    flight_class: ClassType = Field(alias="class")
    days_left: int = Field(ge=0)

    model_config = {"populate_by_name": True}


class FlightInput(CompareInput):
    airline: str
    flight: Optional[str] = None


class TrendInput(CompareInput):
    airline: str
    days_left: int = Field(ge=1, le=49)



def _validate_route(source: str, destination: str) -> dict:                     # _ ante private/internal helper function
    route = check_route(source, destination)
    if not route["supported"]:
        raise HTTPException(status_code=400, detail=route["message"])
    return route


def _resolve_flight(route: dict, flight_class: str, airline: str, override: Optional[str] = None) -> str:
    flight = override or typical_flight.get(
        (route["used_source"], route["used_destination"], flight_class, airline)
    )
    if flight is None:
        raise HTTPException(
            status_code=404,
            detail=f"{airline} has no {flight_class} flights on this route in our data.",
        )
    return flight


def predict_for(airline, flight, source, destination, dep, stops, arr, travel_class, days_left):
    """Dual-stage inference: predict flight duration first, then predict airfare."""
    base_row = {
        "airline": airline,
        "flight": flight,
        "source_city": source,
        "departure_time": dep,
        "stops": stops,
        "arrival_time": arr,
        "destination_city": destination,
        "class": travel_class,
        "days_left": days_left,
    }
    duration = float(duration_model.predict(pd.DataFrame([base_row]))[0])
    price_row = {**base_row, "duration": duration}
    cols = [
        "airline", "flight", "source_city", "departure_time", "stops",
        "arrival_time", "destination_city", "class", "duration", "days_left",
    ]
    price = float(model.predict(pd.DataFrame([price_row])[cols])[0])
    return price, duration


# ============================================================================
# CORE, WEATHER, TOURISM & FARE PREDICTION ENDPOINTS
# ============================================================================
@app.get("/")
def home():
    html_file = get_path("frontend/index.html", "index (1).html")
    if os.path.exists(html_file):
        return FileResponse(html_file)
    return {"message": "Welcome to Airfare Price Prediction API"}


@app.get("/app.js")                                                                  # @ --> Decorator
def frontend_js():
    js_file = get_path("frontend/app.js", "app.js")
    if os.path.exists(js_file):
        return FileResponse(js_file, media_type="application/javascript")
    raise HTTPException(status_code=404, detail="app.js not found")


@app.get("/health")
def health():
    return {"status": "API is running successfully"}


@app.post("/predict")
def predict_price(flight_data: FlightInput):
    route = _validate_route(flight_data.source_city, flight_data.destination_city)
    flight = _resolve_flight(route, flight_data.flight_class, flight_data.airline, flight_data.flight)
    price, duration = predict_for(
        flight_data.airline,
        flight,
        route["used_source"],
        route["used_destination"],
        flight_data.departure_time,
        flight_data.stops,
        flight_data.arrival_time,
        flight_data.flight_class,
        flight_data.days_left,
    )
    return {
        "predicted_price": round(price, 2),
        "confidence": route["confidence"],
        "duration": round(duration, 2),
        "flight": flight,
        "message": route["message"],
        "distance_km": route["distance_km"],
    }


@app.get("/tourism")
def tourism(city: str):
    try:
        return get_tourism(city)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/route-sights")
def route_sights(source: str, destination: str):
    try:
        return get_route_sights(source, destination)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/weather")
def weather(city: str, travel_date: date):
    """Fetch destination weather forecast or historical climate for travel_date."""
    report = get_destination_weather(city, travel_date)
    if report.get("status") == "error":
        raise HTTPException(status_code=400, detail=report.get("message", "Weather fetch failed"))
    return report


@app.get("/festival-check")
def festival_check(travel_date: date):
    festival = festival_near(travel_date)
    if festival:
        return {"festival": festival, "message": describe(festival)}
    return {"festival": None, "message": "No major festival near this date."}


@app.post("/compare-airlines")
def compare_airlines(compare_data: CompareInput):
    route = _validate_route(compare_data.source_city, compare_data.destination_city)
    results = []
    for airline in AIRLINES:
        flight = typical_flight.get(
            (route["used_source"], route["used_destination"], compare_data.flight_class, airline)
        )
        if flight is None:
            continue
        price, duration = predict_for(
            airline,
            flight,
            route["used_source"],
            route["used_destination"],
            compare_data.departure_time,
            compare_data.stops,
            compare_data.arrival_time,
            compare_data.flight_class,
            compare_data.days_left,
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


# ============================================================================
# 49-DAY PRICE TREND & BUY NOW VS WAIT ENGINE
# ============================================================================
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
    rows["duration"] = duration_model.predict(rows)
    cols = [
        "airline", "flight", "source_city", "departure_time", "stops",
        "arrival_time", "destination_city", "class", "duration", "days_left",
    ]
    prices = model.predict(rows[cols])
    return [{"days_left": d, "price": round(float(p), 2)} for d, p in zip(days, prices)]


def price_on(trend, days_left):
    return next(p["price"] for p in trend if p["days_left"] == days_left)


def days_text(n):
    return f"{n} day{'s' if n != 1 else ''}"


def find_rise(trend, days_left):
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
    current = price_on(trend, days_left)
    later = [p for p in trend if p["days_left"] < days_left]
    drop = None
    if later:
        cheapest = min(later, key=lambda p: p["price"])
        saving = (current - cheapest["price"]) / current * 100
        if saving >= WAIT_LIMIT:
            drop = {
                "days_left": cheapest["days_left"],
                "price": cheapest["price"],
                "saving_percent": round(saving),
            }
    rise = find_rise(trend, days_left)
    if drop and rise and rise["days_left"] > drop["days_left"]:
        drop = None
    return {"current_price": current, "drop": drop, "rise": rise}


def key_numbers(trend, days_left):
    current = price_on(trend, days_left)
    pct = lambda p: round((p - current) / current * 100)
    facts = [{"label": "Today", "price": current, "change": None}]
    if days_left > 8:
        week = price_on(trend, days_left - 7)
        facts.append({"label": "In 7 days", "price": week, "change": pct(week)})
    if days_left > 1:
        last = price_on(trend, 1)
        facts.append({"label": "1 day before departure", "price": last, "change": pct(last)})
    return facts


def past_average(source, destination, travel_class, airline, first_day, last_day):
    values = [
        avg_price[(source, destination, travel_class, airline, d)]
        for d in range(max(first_day, 1), min(last_day, 49) + 1)
        if (source, destination, travel_class, airline, d) in avg_price
    ]
    return sum(values) / len(values) if values else None


def history_change(source, destination, travel_class, airline, days_left, target_day, is_rise):
    now_avg = past_average(source, destination, travel_class, airline, days_left, days_left + 2)
    later_avg = past_average(
        source, destination, travel_class, airline,
        target_day - 2 if is_rise else target_day - 1,
        target_day if is_rise else target_day + 1,
    )
    if now_avg is None or later_avg is None:
        return None
    return (later_avg - now_avg) / now_avg * 100


def combine_signals(view, change, festival, travel_date, today, days_left):
    drop, rise = view["drop"], view["rise"]
    urgent = bool(rise) and rise["in_days"] <= URGENT_DAYS
    confirms_drop = bool(drop) and change is not None and change <= -WAIT_LIMIT
    confirms_rise = bool(rise) and not drop and change is not None and change >= RISE_LIMIT

    if days_left == 1:
        ml = {"leans": "buy", "text": "Departure is very close, so there is no later day to compare."}
    elif drop:
        ml = {"leans": "wait", "text": f"The model expects a lower price about {days_text(drop['days_left'])} before departure, around {drop['saving_percent']}% cheaper than today's estimate."}
    elif rise and urgent:
        ml = {"leans": "buy", "text": f"The model expects the price to rise about {rise['rise_percent']}% in about {days_text(rise['in_days'])}."}
    elif rise:
        ml = {"leans": "wait", "text": f"The model expects the price to stay close to today's for about {days_text(rise['in_days'] - 1)}, then rise about {rise['rise_percent']}%."}
    else:
        ml = {"leans": "none", "text": "The model expects the price to stay about the same until departure."}

    if not (drop or rise):
        hist = {"leans": "none", "text": "Not checked, because the model sees no later change."}
    elif change is None:
        hist = {"leans": "none", "text": "Not enough past data for this route to check."}
    elif drop:
        if confirms_drop:
            hist = {"leans": "wait", "text": f"In past data for this route, fares around {drop['days_left']} days before departure averaged {round(-change)}% less than around {days_left} days before."}
        else:
            hist = {"leans": "buy", "text": f"In past data for this route, fares around {drop['days_left']} days before departure were not clearly lower than around {days_left} days before."}
    elif confirms_rise:
        hist = {"leans": "buy" if urgent else "wait", "text": f"In past data for this route, fares around {rise['days_left']} days before departure averaged {round(change)}% more than around {days_left} days before."}
    else:
        hist = {"leans": "none", "text": "Past data for this route does not clearly show that rise."}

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

    if days_left == 1:
        return "buy_now", "Departure is very close and there is no later day to wait for. Book now.", signals, None
    if festival:
        return "buy_now", describe(festival), signals, None
    if drop:
        if confirms_drop:
            return "wait", ml["text"] + " Past data points the same way.", signals, None
        return "buy_now", "The model sees a possible drop, but past data does not confirm it, so booking now is safer.", signals, None
    if rise and urgent:
        return "buy_now", f"Book soon: the model expects the price to rise about {rise['rise_percent']}% in about {days_text(rise['in_days'])}.", signals, None
    if rise:
        if confirms_rise:
            book_by = today + timedelta(days=max(rise["in_days"] - 2, 0))
            when = f"{book_by.day} {book_by.strftime('%b')}"
            return "book_by", f"The price should stay close to today's for about {days_text(rise['in_days'] - 1)}, then rise about {rise['rise_percent']}%. Book by {when} to be safe.", signals, book_by
        return "buy_now", f"The model expects a price rise in about {days_text(rise['in_days'])}, but past data does not clearly confirm it, so booking now is the safer choice.", signals, None
    return "no_rush", "The model expects the price to stay about the same until departure, so there is no pressure to book today.", signals, None


@app.post("/trend")
def price_trend(trend_data: TrendInput):
    route = _validate_route(trend_data.source_city, trend_data.destination_city)
    flight = _resolve_flight(route, trend_data.flight_class, trend_data.airline)
    trend = predict_trend(
        trend_data.airline, flight, route["used_source"], route["used_destination"],
        trend_data.departure_time, trend_data.stops, trend_data.arrival_time, trend_data.flight_class,
    )

    view = model_view(trend, trend_data.days_left)
    drop, rise = view["drop"], view["rise"]
    event = drop or rise
    change = (
        history_change(
            route["used_source"], route["used_destination"], trend_data.flight_class,
            trend_data.airline, trend_data.days_left, event["days_left"], is_rise=drop is None,
        )
        if event else None
    )

    today = date.today()
    travel_date = today + timedelta(days=trend_data.days_left)
    advice, message, signals, book_by = combine_signals(
        view, change, festival_near(travel_date), travel_date, today, trend_data.days_left
    )

    current_price = view["current_price"]
    upcoming = [p for p in trend if p["days_left"] <= trend_data.days_left]
    peak = max(upcoming, key=lambda p: p["price"]) if upcoming else None
    peak_days_left = peak["days_left"] if peak else None
    peak_price = peak["price"] if peak else None
    peak_percent = round((peak_price - current_price) / current_price * 100) if peak_price is not None and current_price > 0 else None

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
        "trend": [
            {
                "days_left": p["days_left"],
                "price": p["price"],
                "date": (travel_date - timedelta(days=p["days_left"])).isoformat(),
                "is_past": p["days_left"] > trend_data.days_left,
                "change_percent": round((p["price"] - current_price) / current_price * 100) if current_price > 0 else 0,
            }
            for p in trend
        ],
        "best_days_left": drop["days_left"] if (advice == "wait" and drop) else None,
        "best_price": drop["price"] if (advice == "wait" and drop) else None,
        "best_date": (travel_date - timedelta(days=drop["days_left"])).isoformat() if (advice == "wait" and drop) else None,
        "rise_days_left": rise["days_left"] if rise else None,
        "rise_price": rise["price"] if rise else None,
        "rise_date": (travel_date - timedelta(days=rise["days_left"])).isoformat() if rise else None,
        "rise_percent": rise["rise_percent"] if rise else None,
        "rise_in_days": rise["in_days"] if rise else None,
        "peak_days_left": peak_days_left,
        "peak_price": peak_price,
        "peak_date": (travel_date - timedelta(days=peak_days_left)).isoformat() if peak_days_left is not None else None,
        "peak_percent": peak_percent,
    }


# ============================================================================
# SKYRELAY PEER-TO-PEER AIR COURIER CRUD ENDPOINTS
# ============================================================================
init_parcel_db()


class ParcelCarrierInput(BaseModel):
    name: str
    phone: str
    source_city: str
    destination_city: str
    travel_date: str
    airline: Optional[str] = "N/A"
    flight: Optional[str] = "N/A"
    max_weight: Optional[str] = "2 kg"


class ParcelCarrierUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    source_city: Optional[str] = None
    destination_city: Optional[str] = None
    travel_date: Optional[str] = None
    airline: Optional[str] = None
    flight: Optional[str] = None
    max_weight: Optional[str] = None


def _validate_phone(phone: str) -> str:
    clean_phone = "".join(filter(str.isdigit, phone.strip()))
    if len(clean_phone) != 10:
        raise HTTPException(status_code=400, detail="Phone number must be exactly 10 digits.")
    return clean_phone


def _validate_travel_date(raw_date: str, allow_past: bool = False) -> date:
    try:
        parsed = date.fromisoformat(raw_date.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid travel_date format. Use YYYY-MM-DD.")
    if not allow_past and parsed < date.today():
        raise HTTPException(status_code=400, detail="Travel date cannot be in the past.")
    return parsed


@app.post("/register-carrier")
def register_carrier(carrier: ParcelCarrierInput):
    clean_phone = _validate_phone(carrier.phone)
    parsed_date = _validate_travel_date(carrier.travel_date, allow_past=False)
    today_date = date.today()

    with db_cursor(
        commit=True,
        dup_message="You already have an active carrier listing for this exact route, flight, and date.",
    ) as cursor:
        purge_expired_carriers(cursor, today_date)
        carrier_id = get_or_create_carrier_id(cursor, carrier.name, clean_phone)
        source_city_id = get_or_create_city_id(cursor, carrier.source_city)
        dest_city_id = get_or_create_city_id(cursor, carrier.destination_city)
        if source_city_id == dest_city_id:
            raise HTTPException(status_code=400, detail="Source and destination cities must be different.")

        cursor.execute(
            """
            INSERT INTO carrier_listings
            (carrier_id, source_city_id, destination_city_id, travel_date, airline, flight, max_weight, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                carrier_id,
                source_city_id,
                dest_city_id,
                parsed_date,
                (carrier.airline or "N/A").strip(),
                (carrier.flight or "N/A").strip(),
                (carrier.max_weight or "2 kg").strip(),
                datetime.now(),
            ),
        )
        listing_id = cursor.lastrowid

    return {
        "status": "success",
        "listing_id": listing_id,
        "carrier_id": carrier_id,
        "message": f"Awesome! {carrier.name.strip()} is now registered as a Parcel Carrier on this route.",
    }


@app.get("/find-carriers")
def find_carriers(source: str, destination: str, travel_date: Optional[str] = None):
    today_date = date.today()
    with db_cursor(dictionary=True, commit=True) as cursor:
        purge_expired_carriers(cursor, today_date)
        if not travel_date or not travel_date.strip():
            return {"status": "success", "count": 0, "carriers": []}

        parsed_date = _validate_travel_date(travel_date, allow_past=True)
        norm_src = normalize_city(source) or source.strip()
        norm_dst = normalize_city(destination) or destination.strip()

        cursor.execute(
            f"""
            {LISTING_SELECT_SQL}
            WHERE LOWER(sc.name) = LOWER(%s)
              AND LOWER(dc.name) = LOWER(%s)
              AND cl.travel_date = %s
              AND cl.travel_date >= %s
            ORDER BY cl.id DESC
            """,
            (norm_src, norm_dst, parsed_date, today_date),
        )
        carriers = [serialize_listing(row) for row in cursor.fetchall()]
    return {"status": "success", "count": len(carriers), "carriers": carriers}


@app.get("/my-listings")
def get_my_listings(phone: str):
    clean_phone = _validate_phone(phone)
    today_date = date.today()
    with db_cursor(dictionary=True, commit=True) as cursor:
        purge_expired_carriers(cursor, today_date)
        cursor.execute(
            f"{LISTING_SELECT_SQL} WHERE c.phone = %s AND cl.travel_date >= %s ORDER BY cl.id DESC",
            (clean_phone, today_date),
        )
        carriers = [serialize_listing(row) for row in cursor.fetchall()]
    return {"status": "success", "count": len(carriers), "carriers": carriers}


@app.put("/update-carrier/{carrier_id}")
def update_carrier(carrier_id: int, updates: ParcelCarrierUpdate, owner_phone: str):
    clean_owner_phone = _validate_phone(owner_phone)
    payload = updates.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No fields provided to update.")

    if "phone" in payload:
        payload["phone"] = _validate_phone(payload["phone"])

    for field in ("name", "source_city", "destination_city", "travel_date", "airline", "flight", "max_weight"):
        if field in payload:
            payload[field] = payload[field].strip()
            if field in ("name", "source_city", "destination_city", "travel_date") and not payload[field]:
                raise HTTPException(status_code=400, detail=f"{field} cannot be empty.")

    if "travel_date" in payload:
        payload["travel_date"] = _validate_travel_date(payload["travel_date"], allow_past=False)

    with db_cursor(
        dictionary=True,
        commit=True,
        dup_message="Duplicate phone number or identical carrier trip listing already exists.",
    ) as cursor:
        existing = fetch_owned_listing(
            cursor, carrier_id, clean_owner_phone,
            "Unauthorized: Phone number does not match this carrier listing.",
        )

        carrier_cols = [(col, payload[col]) for col in ("name", "phone") if col in payload]
        if carrier_cols:
            set_sql = ", ".join(f"{col} = %s" for col, _ in carrier_cols)
            vals = [v for _, v in carrier_cols] + [existing["carrier_id"]]
            cursor.execute(f"UPDATE carriers SET {set_sql} WHERE id = %s", tuple(vals))

        listing_cols = []
        new_src_id = get_or_create_city_id(cursor, payload["source_city"]) if "source_city" in payload else existing["source_city_id"]
        new_dst_id = get_or_create_city_id(cursor, payload["destination_city"]) if "destination_city" in payload else existing["destination_city_id"]
        if new_src_id == new_dst_id:
            raise HTTPException(status_code=400, detail="Source and destination cities must be different.")
        if "source_city" in payload:
            listing_cols.append(("source_city_id", new_src_id))
        if "destination_city" in payload:
            listing_cols.append(("destination_city_id", new_dst_id))
        for col in ("travel_date", "airline", "flight", "max_weight"):
            if col in payload:
                listing_cols.append((col, payload[col]))

        if listing_cols:
            set_sql = ", ".join(f"{col} = %s" for col, _ in listing_cols)
            vals = [v for _, v in listing_cols] + [carrier_id]
            cursor.execute(f"UPDATE carrier_listings SET {set_sql} WHERE id = %s", tuple(vals))

        cursor.execute(f"{LISTING_SELECT_SQL} WHERE cl.id = %s", (carrier_id,))
        updated_carrier = serialize_listing(cursor.fetchone())

    return {
        "status": "success",
        "message": f"Carrier #{carrier_id} updated successfully.",
        "carrier": updated_carrier,
    }


@app.delete("/delete-carrier/{carrier_id}")
def delete_carrier(carrier_id: int, owner_phone: str):
    clean_owner_phone = _validate_phone(owner_phone)
    with db_cursor(dictionary=True, commit=True) as cursor:
        fetch_owned_listing(
            cursor, carrier_id, clean_owner_phone,
            "Unauthorized: Only the registered carrier can cancel this listing.",
        )
        cursor.execute("DELETE FROM carrier_listings WHERE id = %s", (carrier_id,))

    return {"status": "success", "message": f"Carrier #{carrier_id} deleted successfully."}
