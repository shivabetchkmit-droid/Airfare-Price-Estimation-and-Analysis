"""
festivals.py
A small table of festivals and the days around them when flights are usually busier.

Dates were checked against the Government of India (DoPT) holiday lists for 2026 and 2027,
and Drik Panchang for Makar Sankranti / Pongal. Fixed-date days (Christmas, New Year,
Republic Day, Independence Day) need no lookup.

"before" and "after" = how many days around the festival people usually travel.
These numbers are a rule of thumb, not learned from data.
"""

from datetime import date, timedelta

FESTIVALS = [
    {"name": "Guru Nanak Jayanti", "date": date(2026, 11, 24), "before": 2, "after": 1},
    {"name": "Christmas", "date": date(2026, 12, 25), "before": 4, "after": 2},
    {"name": "New Year", "date": date(2027, 1, 1), "before": 3, "after": 2},
    {"name": "Sankranti / Pongal", "date": date(2027, 1, 15), "before": 5, "after": 3},
    {"name": "Republic Day", "date": date(2027, 1, 26), "before": 2, "after": 1},
    {"name": "Holi", "date": date(2027, 3, 23), "before": 3, "after": 2},
    {"name": "Independence Day", "date": date(2027, 8, 15), "before": 2, "after": 1},
    {"name": "Dussehra", "date": date(2027, 10, 9), "before": 5, "after": 2},
    {"name": "Diwali", "date": date(2027, 10, 29), "before": 6, "after": 4},
    {"name": "Guru Nanak Jayanti", "date": date(2027, 11, 14), "before": 2, "after": 1},
    {"name": "Christmas", "date": date(2027, 12, 25), "before": 4, "after": 2},
    {"name": "New Year", "date": date(2028, 1, 1), "before": 3, "after": 2},
]

# After this date the table has no entries, so "no festival" would not be reliable
COVERED_UNTIL = date(2028, 1, 3)


def festival_near(travel_date):
    """Return the festival whose busy period includes this date, or None."""
    for f in FESTIVALS:
        start = f["date"] - timedelta(days=f["before"])
        end = f["date"] + timedelta(days=f["after"])
        if start <= travel_date <= end:
            return {
                "name": f["name"],
                "date": f["date"].isoformat(),
                "days_to_festival": (f["date"] - travel_date).days,
            }
    return None


def describe(festival):
    """One clear sentence for the page."""
    n = festival["days_to_festival"]
    if n > 0:
        when = f"{n} day{'s' if n != 1 else ''} before {festival['name']}"
    elif n < 0:
        when = f"{-n} day{'s' if n != -1 else ''} after {festival['name']}"
    else:
        when = f"on {festival['name']}"
    return (f"Your travel date is {when}. Festival periods are usually busier, "
            "so fares tend to be higher. Booking early is safer.")
