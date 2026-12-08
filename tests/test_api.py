"""
Automated API, ML Pipeline, Input Validation, Error Handling, and MySQL CRUD Tests.
Run with: python -m pytest -v
"""

import os
import sys
from datetime import date, timedelta
from fastapi.testclient import TestClient

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
for _p in (ROOT_DIR, BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import main

client = TestClient(main.app)


def test_home_and_health():
    home_res = client.get("/")
    assert home_res.status_code == 200
    assert 'id="main-content"' in home_res.text
    assert 'src="app.js"' in home_res.text

    js_res = client.get("/app.js")
    assert js_res.status_code == 200
    assert "estimate" in js_res.text

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "API is running successfully"


def test_predict_valid_and_geospatial_fallback():
    # Known route (High confidence)
    res_known = client.post(
        "/predict",
        json={
            "airline": "Indigo",
            "source_city": "Delhi",
            "destination_city": "Mumbai",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 10,
        },
    )
    assert res_known.status_code == 200
    body = res_known.json()
    assert body["predicted_price"] > 0
    assert body["duration"] > 0
    assert body["confidence"] == "High"

    # Extra city fallback (Medium/Low confidence)
    res_fallback = client.post(
        "/predict",
        json={
            "airline": "Indigo",
            "source_city": "Jaipur",
            "destination_city": "Mumbai",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 10,
        },
    )
    assert res_fallback.status_code == 200
    assert res_fallback.json()["confidence"] in ("Medium", "Low")


def test_predict_validation_and_errors():
    # Same city -> 400
    same_city = client.post(
        "/predict",
        json={
            "airline": "Indigo",
            "source_city": "Delhi",
            "destination_city": "Delhi",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 10,
        },
    )
    assert same_city.status_code == 400

    # Unsupported city -> 400
    bad_city = client.post(
        "/predict",
        json={
            "airline": "Indigo",
            "source_city": "Atlantis",
            "destination_city": "Mumbai",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 10,
        },
    )
    assert bad_city.status_code == 400

    # Invalid categorical field / negative days_left -> 422
    bad_category = client.post(
        "/predict",
        json={
            "airline": "Indigo",
            "source_city": "Delhi",
            "destination_city": "Mumbai",
            "departure_time": "InvalidSlot",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": -1,
        },
    )
    assert bad_category.status_code == 422


def test_compare_airlines_and_trend():
    cmp_res = client.post(
        "/compare-airlines",
        json={
            "source_city": "Hyderabad",
            "destination_city": "Delhi",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 10,
        },
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert len(cmp_data["airlines"]) >= 1
    prices = [a["price"] for a in cmp_data["airlines"]]
    assert prices == sorted(prices)

    trend_res = client.post(
        "/trend",
        json={
            "airline": "Vistara",
            "source_city": "Hyderabad",
            "destination_city": "Delhi",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 15,
        },
    )
    assert trend_res.status_code == 200
    trend_data = trend_res.json()
    assert trend_data["advice"] in ("buy_now", "wait", "book_by", "no_rush")
    assert len(trend_data["trend"]) == 49
    assert trend_data["prediction_date"] == date.today().isoformat()
    assert trend_data["peak_price"] is not None
    assert all("date" in pt and "is_past" in pt and "change_percent" in pt for pt in trend_data["trend"])
    assert sum(1 for pt in trend_data["trend"] if pt["is_past"]) == 49 - 15

    # Out-of-bounds days_left (>49) -> 422
    bad_trend = client.post(
        "/trend",
        json={
            "airline": "Vistara",
            "source_city": "Hyderabad",
            "destination_city": "Delhi",
            "departure_time": "Morning",
            "stops": "zero",
            "arrival_time": "Afternoon",
            "class": "Economy",
            "days_left": 60,
        },
    )
    assert bad_trend.status_code == 422


def test_festival_weather_and_tourism_error_handling():
    fest = client.get("/festival-check?travel_date=2026-12-25")
    assert fest.status_code == 200
    assert fest.json()["festival"]["name"] == "Christmas"

    bad_weather = client.get(f"/weather?city=Atlantis&travel_date={date.today().isoformat()}")
    assert bad_weather.status_code == 400

    bad_tourism = client.get("/tourism?city=Atlantis")
    assert bad_tourism.status_code == 404

    bad_sights = client.get("/route-sights?source=Atlantis&destination=Delhi")
    assert bad_sights.status_code == 404


def test_tourism_and_route_sights_fallback(monkeypatch):
    import tourism_support

    tourism_support._TOURISM_CACHE.clear()
    tourism_support._SIGHTS_CACHE.clear()

    def fail_overpass(_query):
        raise RuntimeError("Simulated Overpass outage")

    monkeypatch.setattr(tourism_support, "_run", fail_overpass)

    tour_res = client.get("/tourism?city=Hyderabad")
    assert tour_res.status_code == 200
    tour_data = tour_res.json()
    assert tour_data["city"] == "Hyderabad"
    assert len(tour_data["hotels"]) >= 1
    assert len(tour_data["places"]) >= 1

    sights_res = client.get("/route-sights?source=Hyderabad&destination=Delhi")
    assert sights_res.status_code == 200
    sights_data = sights_res.json()
    assert sights_data["from"] == "Hyderabad"
    assert sights_data["to"] == "Delhi"
    assert sights_data["distance_km"] > 0
    assert len(sights_data["cities"]) >= 1
    assert len(sights_data["rivers"]) >= 1


def test_weather_outage_fallback(monkeypatch):
    import weather_support

    weather_support._WEATHER_CACHE.clear()

    def fail_weather(*_args, **_kwargs):
        raise RuntimeError("Simulated Open-Meteo 429/outage")

    monkeypatch.setattr(weather_support, "_fetch_json", fail_weather)

    target_date = (date.today() + timedelta(days=5)).isoformat()
    res = client.get(f"/weather?city=Mumbai&travel_date={target_date}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["city"] == "Mumbai"
    assert data["temp_max"] != "N/A"
    assert data["forecast_type"] == "Seasonal Climate Estimate"


def test_skyrelay_crud_and_integrity_lifecycle():
    test_phone = "9000011111"
    other_phone = "9000022222"
    future_date = (date.today() + timedelta(days=7)).isoformat()
    past_date = (date.today() - timedelta(days=2)).isoformat()

    try:
        # Integrity validations
        assert client.post(
            "/register-carrier",
            json={
                "name": "PyTest Carrier",
                "phone": "12345",
                "source_city": "Hyderabad",
                "destination_city": "Delhi",
                "travel_date": future_date,
            },
        ).status_code == 400

        assert client.post(
            "/register-carrier",
            json={
                "name": "PyTest Carrier",
                "phone": test_phone,
                "source_city": "Delhi",
                "destination_city": "Delhi",
                "travel_date": future_date,
            },
        ).status_code == 400

        assert client.post(
            "/register-carrier",
            json={
                "name": "PyTest Carrier",
                "phone": test_phone,
                "source_city": "Hyderabad",
                "destination_city": "Delhi",
                "travel_date": past_date,
            },
        ).status_code == 400

        # Create
        create_res = client.post(
            "/register-carrier",
            json={
                "name": "PyTest Carrier",
                "phone": test_phone,
                "source_city": "Hyderabad",
                "destination_city": "Bangalore",
                "travel_date": future_date,
                "airline": "Indigo",
                "flight": "6E-TEST1",
                "max_weight": "2 kg",
            },
        )
        assert create_res.status_code == 200
        listing_id = create_res.json()["listing_id"]

        # Duplicate listing conflict -> 409
        dup_res = client.post(
            "/register-carrier",
            json={
                "name": "PyTest Carrier",
                "phone": test_phone,
                "source_city": "Hyderabad",
                "destination_city": "Bangalore",
                "travel_date": future_date,
                "airline": "Indigo",
                "flight": "6E-TEST1",
                "max_weight": "2 kg",
            },
        )
        assert dup_res.status_code == 409

        # Read: sender search + carrier my-listings
        find_res = client.get(
            f"/find-carriers?source=Hyderabad&destination=Bangalore&travel_date={future_date}"
        )
        assert find_res.status_code == 200
        assert any(c["id"] == listing_id for c in find_res.json()["carriers"])

        mine_res = client.get(f"/my-listings?phone={test_phone}")
        assert mine_res.status_code == 200
        assert any(c["id"] == listing_id for c in mine_res.json()["carriers"])

        # Unauthorized update -> 403
        unauth_upd = client.put(
            f"/update-carrier/{listing_id}?owner_phone={other_phone}",
            json={"max_weight": "5 kg"},
        )
        assert unauth_upd.status_code == 403

        # Authorized update -> 200
        upd_res = client.put(
            f"/update-carrier/{listing_id}?owner_phone={test_phone}",
            json={"destination_city": "Chennai", "max_weight": "5 kg"},
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["carrier"]["destination_city"] == "Chennai"
        assert upd_res.json()["carrier"]["max_weight"] == "5 kg"

        # Unauthorized delete -> 403
        assert (
            client.delete(f"/delete-carrier/{listing_id}?owner_phone={other_phone}").status_code
            == 403
        )

        # Authorized delete -> 200
        del_res = client.delete(f"/delete-carrier/{listing_id}?owner_phone={test_phone}")
        assert del_res.status_code == 200
    finally:
        # Clean up test carrier row from MySQL
        conn = main.get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM carriers WHERE phone = %s", (test_phone,))
        conn.commit()
        cur.close()
        conn.close()


#python -m pytest -v