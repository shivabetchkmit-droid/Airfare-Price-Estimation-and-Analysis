# ✈️ AeroX: Airfare Price Estimation & Analysis
### *Next-Gen ML Flight Intelligence & SkyRelay P2P Air Courier Hub*

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Scikit-Learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)
![Git LFS](https://img.shields.io/badge/Git-LFS-orange?style=for-the-badge&logo=git-lfs&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?style=for-the-badge&logo=mysql&logoColor=white)

---

## 🌟 Overview
**AeroX** is an end-to-end intelligent air travel platform combining **Machine Learning Flight Fare Estimation** with **SkyRelay Express**—a novel Peer-to-Peer (P2P) air baggage space courier network.

Whether you are planning travel budgets or seeking urgent same-day document and parcel transit between metro cities, AeroX bridges predictive analytics, real-time weather tracking, and community logistics in a unified cyberpunk-glassmorphic portal.

---

## 🎯 Problem Identification & Objectives

### Problem Statement
1. **Unpredictable Airfare Fluctuations:** Travelers struggle to decide whether to book immediately or wait, often overpaying during peak or festival windows.
2. **Limited City Coverage in ML Models:** Standard fare-prediction models only support a small set of metro training cities and fail for Tier-2/regional airports.
3. **Lack of Contextual Trip Intelligence:** Fare tools rarely integrate destination weather forecasts, sightseeing routes, and airline comparisons in one place.
4. **Slow & Expensive Urgent Inter-City Delivery:** Sending urgent documents or medicine between cities via traditional couriers often takes 1–3 days despite frequent daily flights with unused baggage space.

### Objectives
- Build a **Dual-Stage ML Pipeline** (Duration ➔ Airfare) with geospatial nearest-hub fallback supporting **22 Indian cities**.
- Provide an interpretable **3-Signal Buy Now vs. Wait Advisor** combining 49-day ML curves, historical averages, and the Indian festival calendar.
- Offer **role-separated portals** for Tourists, Common Passengers, Parcel Carriers, and Parcel Senders.
- Persist carrier listings in a **normalized 3NF MySQL database** with strict validation, owner-verified CRUD, and automated pytest coverage.

---

## 🧠 Proposed Methodology & System Architecture

```
┌───────────────────────────────────────────────────────────────────────────┐
│                 Frontend Portal (frontend/index.html)                     │
│   [ Tourist Suite ]   [ Common Passenger Suite ]   [ SkyRelay Courier ]   │
└───────────────────────────────────┬───────────────────────────────────────┘
                                    │ REST API (JSON / Fetch)
                                    ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                     FastAPI Backend Server (main.py)                      │
│   Pydantic Validation • Route Confidence • 3-Signal Trend • CRUD Auth     │
└──────┬──────────────────────┬──────────────────────────┬──────────────────┘
       │                      │                          │
       ▼                      ▼                          ▼
┌─────────────────┐  ┌──────────────────────┐   ┌───────────────────────────┐
│   ML Engine     │  │   Support Services   │   │   MySQL 8.0 (parcel_db)   │
│ 1. duration.pkl │  │ • route_support.py   │   │ 3NF Normalized Tables:    │
│    (XGBoost/RF) │  │   (Haversine Hub)    │   │ • carriers (PK, UNIQUE)   │
│ 2. model.pkl    │  │ • weather_support.py │   │ • cities (22 seeded hubs) │
│    (Fare Pipe)  │  │ • tourism_support.py │   │ • carrier_listings (FKs,  │
│ 3. Trend Stats  │  │ • festivals.py       │   │   CHECK, idx_route_date)  │
└─────────────────┘  └──────────────────────┘   └───────────────────────────┘
```

1. **Dual-Stage Inference:** Inputs are validated via Pydantic (`FlightInput` / `TrendInput`) and mapped through `check_route()` (Haversine fallback if non-dataset city). Stage 1 predicts flight duration (`duration.pkl`), and Stage 2 predicts ticket price (`model.pkl`).
2. **3-Signal Decision Fusion (`/trend`):** Evaluates 49 days of predicted prices alongside historical route averages and `festivals.py` to output `buy_now`, `wait`, `book_by`, or `no_rush`.
3. **Transactional Carrier Registry:** Carrier registration, search, owner-verified updates, and deletes execute parameterized `INNER JOIN` queries over `carriers`, `cities`, and `carrier_listings` while auto-purging expired dates.

---

## 🚀 Key Features

### 1. 🤖 ML Flight Fare Estimation Engine
- **Multi-Factor Regression Model**: Predicts accurate domestic flight fares based on airline, source city, destination city, departure slot, arrival slot, stops, cabin class, and booking lead days.
- **Flight & Route Analytics**: Estimates expected flight duration, distance in kilometers, confidence intervals, and flight identification codes.

### 2. ⚡ SkyRelay Express (Peer-to-Peer Air Courier Hub)
- **Spare Baggage Space Sharing**: Air travelers with extra luggage allowance can register to carry small packages (1 kg documents, 2 kg parcels, 5 kg bag space) along their scheduled flight.
- **Instant Sender-Carrier Connection**: Senders can search active carriers matching their specific route and travel date, connecting directly via pre-filled WhatsApp links or phone calls.
- **Strict Data Integrity**: Enforces strict 10-digit mobile verification on both frontend and backend.
- **Automatic Lifecycle Cleanup**: Past and completed flight dates are automatically purged from the MySQL database to ensure search results remain active and relevant.

### 3. 🌦️ Live Destination Weather & Environmental Insights
- Real-time weather data integration (temperature, conditions, humidity, and wind speed) for destination airports via Open-Meteo.
- Helps travelers prepare luggage and anticipate flight delays caused by adverse weather.

### 4. 🏛️ Smart Tourism & Cultural Festival Engine
- Destination recommendations, iconic landmarks, and upcoming local festivals for trip planning.

### 5. 🎨 Modern Cyberpunk UI / Glassmorphism Portal
- Dark-mode responsive interface with animated neon accents, instant toast notifications, quick view switching, and zero-reload state management.

---

## 📂 Project Architecture

```
air_backend/
│
├── frontend/
│   ├── index.html             # Web Portal HTML & CSS
│   └── app.js                 # Frontend JavaScript logic & interactive charts
│
├── backend/
│   ├── main.py                # High-performance FastAPI server
│   ├── services/              # Microservices & Support Modules
│   │   ├── __init__.py
│   │   ├── weather_support.py # Live weather integration
│   │   ├── tourism_support.py # City landmarks & tourist hotspots
│   │   ├── route_support.py   # Distance and flight routing logic
│   │   └── festivals.py       # Regional festival calendar
│   ├── ml_engine/             # Machine Learning Models & Training
│   │   ├── model.pkl          # Trained fare prediction pipeline (Git LFS)
│   │   ├── duration.pkl       # Flight duration model (Git LFS)
│   │   ├── Dirty_Dataset.csv  # Raw training flight dataset
│   │   └── model.ipynb        # Jupyter Notebook with EDA & modeling
│   └── database/
│       ├── db.py              # MySQL connection, migrations & query helpers
│       └── schema.sql         # Normalized 3NF MySQL schema (carriers, cities, carrier_listings)
│
├── tests/
│   └── test_api.py            # Automated pytest suite (ML, validation, errors, CRUD)
│
├── requirements.txt           # Python dependencies
├── .gitattributes             # Git LFS configurations for large ML models
└── .gitignore                 # Exclusion rules for databases and caches
```

---

## 🛠️ Tech Stack

| Domain | Technologies |
|---|---|
| **Backend** | Python 3.10+, FastAPI, Uvicorn, Pydantic |
| **Machine Learning** | Scikit-Learn, XGBoost, Pandas, NumPy, Joblib |
| **Frontend** | Modern HTML5, Vanilla JavaScript, CSS3 Glassmorphism (ARIA & Keyboard Accessible) |
| **Database** | MySQL 8.0+ (`parcel_db`) — 3NF normalized schema (`carriers`, `cities`, `carrier_listings`) |
| **Testing** | Pytest, FastAPI TestClient, HTTPX |
| **External APIs** | Open-Meteo API, OpenStreetMap Overpass |
| **Version Control** | Git, Git LFS (Large File Storage) |

---

## ⚡ Quick Start & Installation

### 1. Clone the Repository
Make sure you have [Git LFS installed](https://git-lfs.com/) before cloning so that the ML model files download properly:
```bash
git clone https://github.com/shivabetchkmit-droid/Airfare-Price-Estimation-and-Analysis.git
cd Airfare-Price-Estimation-and-Analysis
git lfs pull
```

### 2. Create and Activate Virtual Environment
```bash
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Launch the Server
```bash
python -m uvicorn backend.main:app --reload
```

### 5. Run Automated Tests
```bash
python -m pytest -v
```

The application will be live at:
👉 **`http://localhost:8000`**

Interactive Swagger API docs available at:
👉 **`http://localhost:8000/docs`**

---

## 📡 Key API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves the AeroX web portal |
| `POST` | `/predict` | Predicts airfare and flight duration from flight parameters |
| `POST` | `/register-carrier` | Registers a flight traveler as a SkyRelay parcel carrier (10-digit & date validation) |
| `GET` | `/find-carriers` | Finds active parcel carriers for a specific route and date (`JOIN` across normalized tables) |
| `GET` | `/my-listings` | Fetches active listings belonging to a verified 10-digit carrier phone |
| `PUT` | `/update-carrier/{carrier_id}` | Updates an existing carrier profile/listing (owner-phone verified) |
| `DELETE` | `/delete-carrier/{carrier_id}` | Cancels and deletes a carrier listing (owner-phone verified) |
| `GET` | `/health` | API health check and status |

---

## 👥 Stakeholders & Practical Workflows

| Stakeholder / Role | Portal / Entry Point | Workflow & Capabilities |
|---|---|---|
| **Tourist** | Tourist Portal | Selects route & travel date ➔ gets ML fare + duration prediction, 49-day buy/wait advice, live destination weather, nearby hotels/landmarks (`/tourism`), and flight air-corridor sights (`/route-sights`). |
| **Common Passenger / Commuter** | Common Passenger Portal | Streamlined fare prediction, cheapest airline comparison (`/compare-airlines`), weather alerts, and Smart Commuter & Pocket-Saver Hub (airport rail, off-peak fare tips, baggage rules). |
| **Parcel Carrier (Flyer)** | Flight Result Opt-In / **Manage My Listings** | Registers spare baggage space (`1–5 kg`) via `POST /register-carrier`; manages or cancels active listings securely using 10-digit owner-phone verification (`GET /my-listings`, `PUT /update-carrier/{id}`, `DELETE /delete-carrier/{id}`). |
| **Parcel Sender** | **SkyRelay Express** | Searches verified active carriers matching source, destination, and exact travel date (`GET /find-carriers` read-only view), reviews DGCA safety guidelines, and connects via WhatsApp or phone call. |

---

## 💡 Innovation & Problem-Solving Highlights

- **Dual-Purpose Aviation + P2P Logistics Platform:** Unifies machine learning fare estimation with **SkyRelay Express**, enabling flyers to share unused baggage allowance for same-day urgent document/parcel delivery.
- **Dual-Stage ML + Geospatial Hub Fallback:** Predicts flight duration (`duration.pkl`) before estimating airfare (`model.pkl`), and uses Haversine nearest-known-city substitution (`services/route_support.py`) so 22 Indian cities work seamlessly with confidence ratings (`High`, `Medium`, `Low`).
- **3-Signal "Buy Now vs Wait" Decision Engine (`/trend`):** Combines 49-day ML fare forecasts, historical route averages, and the Indian festival calendar (`services/festivals.py`) into actionable `buy_now`, `wait`, and `book_by` recommendations.
- **Dual-Mode Weather & Air-Corridor Explorer:** Uses live 16-day Open-Meteo forecasts or historical seasonal archives (`services/weather_support.py`), plus OpenStreetMap Overpass queries along a 60 km flight corridor (`services/tourism_support.py`).
- **Data Integrity & Lifecycle Hygiene:** 3NF MySQL schema (`database/schema.sql`) with `FOREIGN KEY`, `CHECK`, and `UNIQUE` constraints, combined with automatic purging of expired travel dates.

---

## 🚀 Future Enhancements & Scalability

### Future Enhancements
- **OTP & PNR / KYC Verification:** Verify carrier flight PNR tickets and identity via OTP/DigiLocker for higher trust and safety.
- **Live Airline API Integration:** Connect real-time GDS/airline feeds (e.g., Amadeus/Skyscanner) alongside historical ML models for live seat availability and dynamic pricing.
- **In-App Parcel Request Tracking & Escrow Payments:** Add a `parcel_requests` workflow (`Pending → Accepted → Delivered`) with UPI escrow payments released only upon OTP-confirmed delivery.
- **Automated ML Retraining Pipeline:** Schedule periodic model retraining on updated fare datasets to prevent concept drift.

### Scalability Architecture
- **Built-in Foundations:** Modular separation across `services/`, `ml_engine/`, and `main.py`; stateless FastAPI endpoints; and a normalized 3NF MySQL schema with composite route-date indexing (`idx_route_date`) for fast lookups as listings grow.
- **Scale-Up Roadmap:** Introduce MySQL connection pooling (`MySQLConnectionPool`), Redis caching for frequent fare/weather queries and precomputed dataset aggregates, horizontal FastAPI worker scaling behind a load balancer, and managed Cloud MySQL with read replicas.

---

## 🛡️ License & Contributing
Distributed under the MIT License. Contributions, issues, and feature requests are welcome!

⭐ *If you find this project useful, don't forget to star the repository!*
