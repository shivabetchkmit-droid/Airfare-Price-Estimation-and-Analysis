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
│   └── index.html             # Single-Page Web Portal (UI, CSS & JS)
│
├── services/                  # Microservices & Support Modules
│   ├── __init__.py
│   ├── weather_support.py     # Live weather integration
│   ├── tourism_support.py     # City landmarks & tourist hotspots
│   ├── route_support.py       # Distance and flight routing logic
│   └── festivals.py           # Regional festival calendar
│
├── ml_engine/                 # Machine Learning Models & Training
│   ├── model.pkl              # Trained fare prediction pipeline (Git LFS)
│   ├── duration.pkl           # Flight duration model (Git LFS)
│   ├── Dirty_Dataset.csv      # Raw training flight dataset
│   └── model.ipynb            # Jupyter Notebook with EDA & modeling
│
├── database/
│   └── schema.sql             # Normalized 3NF MySQL schema (carriers, cities, carrier_listings)
│
├── main.py                    # High-performance FastAPI server
├── requirements.txt           # Python dependencies
├── .gitattributes             # Git LFS configurations for large ML models
└── .gitignore                 # Exclusion rules for databases and caches
```

---

## 🛠️ Tech Stack

| Domain | Technologies |
|---|---|
| **Backend** | Python 3.10+, FastAPI, Uvicorn, Pydantic |
| **Machine Learning** | Scikit-Learn, Pandas, NumPy, Joblib |
| **Frontend** | Modern HTML5, Vanilla JavaScript, CSS3 Glassmorphism |
| **Database** | MySQL 8.0+ (`parcel_db`) — 3NF normalized schema (`carriers`, `cities`, `carrier_listings`) |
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
uvicorn main:app --reload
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

## 🛡️ License & Contributing
Distributed under the MIT License. Contributions, issues, and feature requests are welcome!

⭐ *If you find this project useful, don't forget to star the repository!*
