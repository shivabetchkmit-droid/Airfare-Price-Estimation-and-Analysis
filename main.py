#%%writefile main.py

from fastapi import FastAPI, HTTPException
from route_support import check_route
from pydantic import BaseModel, Field
import pandas as pd
import joblib
from fastapi.middleware.cors import CORSMiddleware
from tourism_support import get_tourism, get_route_sights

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

# Load trained model
try:
    model = joblib.load("model.pkl")
except FileNotFoundError:
    raise RuntimeError("model.pkl not found. Run the notebook to generate it.")

duration_model=joblib.load("duration.pkl")

# Load valid routes from dataset
# df = pd.read_csv("Dirty_Dataset.csv")
# valid_routes = set(zip(df["source_city"], df["destination_city"]))





# Input data structure                                                      #user ivalsina details
class FlightInput(BaseModel):                                               #API ki vachina data tho match avutunnayo check cheyyadaniki Pydantic help chestundi. example, duration number kakunda text ga vaste, input tappu ani chepthundhi.

    airline: str                                                        #airline: Literal["SpiceJet", "AirAsia", "Vistara", "GO_FIRST", "Indigo", "Air_India"]
    flight: str
    source_city: str
    departure_time: str
    stops: str
    arrival_time: str
    destination_city: str
    flight_class: str = Field(alias="class")                              #another name (alias)
    # duration: float = Field(gt=0)                                         # value should greater than zero 
    days_left: int = Field(ge=0)                                          # value should greater than and equal to zero 

    model_config = {"populate_by_name": True}


# Home route
@app.get("/")
def home():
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

    duration_input = pd.DataFrame([{
    "airline": flight_data.airline,
    "flight": flight_data.flight,
    "source_city": route["used_source"],
    "departure_time": flight_data.departure_time,
    "stops": flight_data.stops,
    "arrival_time": flight_data.arrival_time,
    "destination_city": route["used_destination"],
    "class": flight_data.flight_class,
    "days_left": flight_data.days_left
    }])

    predicted_duration = duration_model.predict(duration_input)[0]

    # Check if the route exists in the dataset
    # if (flight_data.source_city, flight_data.destination_city) not in valid_routes:
    #     raise HTTPException(status_code=400, detail="No data for this route")

    input_data = pd.DataFrame([{                                           #user input data ni tabular form ki convert chesthundhi
        "airline": flight_data.airline,
        "flight": flight_data.flight,
        "source_city": route["used_source"],
        "departure_time": flight_data.departure_time,
        "stops": flight_data.stops,
        "arrival_time": flight_data.arrival_time,
        "destination_city": route["used_destination"],
        "class": flight_data.flight_class,
        "duration": float(predicted_duration),
        "days_left": flight_data.days_left
    }])

    # row = flight_data.dict()
    # row["source_city"] = route["used_source"]
    # row["destination_city"] = route["used_destination"]

    # df = pd.DataFrame([row])
    # price = model.predict(df)[0]

    prediction = model.predict(input_data)[0]

    return {
        "predicted_price": round(float(prediction), 2),
        "confidence": route["confidence"],
        "duration": round(float(predicted_duration), 2),
        "message": route["message"],
        "distance_km": route["distance_km"],
    }

    # return {
    #     "predicted_ticket_price": round(float(prediction), 2),
    #     "currency": "INR"
    # }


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
    
