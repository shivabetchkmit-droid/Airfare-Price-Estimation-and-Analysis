"""MySQL database initialization, connection pooling/context helpers, and SkyRelay queries."""

from contextlib import contextmanager
from datetime import date, datetime
import os
import re
import sys

from fastapi import HTTPException
import mysql.connector
from mysql.connector import errorcode

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
SERVICES_DIR = os.path.join(BACKEND_DIR, "services")
for _p in (SERVICES_DIR, BACKEND_DIR, ROOT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from route_support import CITY_COORDS, KNOWN_CITIES, normalize_city


def _load_env_file(env_path: str) -> None:
    """Load key=value pairs from .env into environment variables if present."""
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(os.path.join(BACKEND_DIR, ".env"))
_load_env_file(os.path.join(ROOT_DIR, ".env"))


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


@contextmanager
def db_cursor(dictionary: bool = False, commit: bool = False, dup_message: str | None = None):
    """Manage MySQL connection/cursor lifecycle with automatic commit, rollback, and HTTP error mapping."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=dictionary)
        yield cursor
        if commit:
            conn.commit()
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except mysql.connector.Error as e:
        if conn is not None:
            conn.rollback()
        if dup_message and e.errno == errorcode.ER_DUP_ENTRY:
            raise HTTPException(status_code=409, detail=dup_message)
        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    except Exception as e:
        if conn is not None:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {e}")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def _seed_cities(cursor) -> None:
    """Seed supported cities from route_support.CITY_COORDS into the cities lookup table."""
    rows = [
        (city, float(lat), float(lon), 1 if city in KNOWN_CITIES else 0)
        for city, (lat, lon) in CITY_COORDS.items()
    ]
    cursor.executemany(
        "INSERT IGNORE INTO cities (name, latitude, longitude, is_ml_supported) VALUES (%s, %s, %s, %s)",
        rows,
    )


def get_or_create_city_id(cursor, city_name: str) -> int:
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


def get_or_create_carrier_id(cursor, name: str, clean_phone: str) -> int:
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
        "SELECT id, name, phone, source_city, destination_city, travel_date, airline, flight, max_weight, created_at "
        "FROM parcel_carriers ORDER BY id ASC"
    )
    for old_id, name, phone, src, dst, t_date, airline, flight, max_weight, created_at in cursor.fetchall():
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

        carrier_id = get_or_create_carrier_id(cursor, name or "Traveler", digits)
        src_id = get_or_create_city_id(cursor, src)
        dst_id = get_or_create_city_id(cursor, dst)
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


def init_parcel_db() -> None:
    """Create normalized MySQL tables (carriers, cities, carrier_listings) with foreign keys & constraints."""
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


LISTING_SELECT_SQL = """
    SELECT
        cl.id, c.name, c.phone,
        sc.name AS source_city, dc.name AS destination_city,
        cl.travel_date, cl.airline, cl.flight, cl.max_weight, cl.created_at,
        cl.carrier_id, cl.source_city_id, cl.destination_city_id
    FROM carrier_listings cl
    INNER JOIN carriers c ON cl.carrier_id = c.id
    INNER JOIN cities sc ON cl.source_city_id = sc.id
    INNER JOIN cities dc ON cl.destination_city_id = dc.id
"""


def serialize_listing(row: dict) -> dict:
    item = dict(row)
    if isinstance(item.get("travel_date"), (date, datetime)):
        item["travel_date"] = item["travel_date"].isoformat()[:10]
    if isinstance(item.get("created_at"), datetime):
        item["created_at"] = item["created_at"].isoformat()
    return item


def purge_expired_carriers(cursor, today_date: date) -> None:
    cursor.execute("DELETE FROM carrier_listings WHERE travel_date < %s", (today_date,))


def fetch_owned_listing(cursor, carrier_id: int, owner_phone: str, unauth_msg: str) -> dict:
    """Fetch a carrier listing and verify that owner_phone matches its registered carrier."""
    cursor.execute(
        """
        SELECT cl.id, cl.carrier_id, cl.source_city_id, cl.destination_city_id, c.phone
        FROM carrier_listings cl
        INNER JOIN carriers c ON cl.carrier_id = c.id
        WHERE cl.id = %s
        """,
        (carrier_id,),
    )
    existing = cursor.fetchone()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Carrier #{carrier_id} not found.")
    if existing["phone"] != owner_phone:
        raise HTTPException(status_code=403, detail=unauth_msg)
    return existing
