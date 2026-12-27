import json
import math
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .semantics import categories

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("TWIGGY_DATA", ROOT / "data"))
DB = DATA / "twiggy.sqlite3"
CITIES = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090), "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
ALIASES = {"peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
           "nuts": "tree_nut", "tree nuts": "tree_nut", "tree_nuts": "tree_nut",
           "milk": "dairy", "eggs": "egg", "soya": "soy"}
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}


def canonical(value):
    value = value.strip().lower()
    return ALIASES.get(value, value)


@contextmanager
def connect():
    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    try:
        with db:
            yield db
    finally:
        db.close()


def seed():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY, name TEXT, city TEXT,
          cuisine TEXT, description TEXT, lat REAL, lng REAL, rating REAL, open_hours TEXT,
          is_open INTEGER, price_band INTEGER);
        CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY, restaurant_id TEXT, name TEXT,
          veg_type TEXT, jain_friendly INTEGER, spice_level INTEGER, allergens TEXT,
          price INTEGER, prep_minutes INTEGER, rating REAL);
        CREATE INDEX IF NOT EXISTS dish_restaurant ON dishes(restaurant_id);
        CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS cart(dish_id TEXT PRIMARY KEY, quantity INTEGER);
        CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY, snapshot TEXT, created REAL, used INTEGER);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, snapshot TEXT, created REAL, cancelled INTEGER);
        """)
        for table, filename in [("restaurants", "restaurants.json"), ("dishes", "dishes.json")]:
            rows = json.loads((DATA / filename).read_text(encoding="utf-8-sig"))
            for row in rows:
                row = dict(row)
                if table == "dishes":
                    row["allergens"] = json.dumps(row["allergens"])
                keys = list(row)
                db.execute(f"INSERT OR REPLACE INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})",
                           [row[k] for k in keys])
        db.execute("INSERT OR IGNORE INTO settings VALUES (1, ?)", (json.dumps({
            "name": "Guest", "city": "Bengaluru", "diet": "veg", "allergens": ["peanut"],
            "budget": 500, "language": "English"}),))
    from . import auth
    auth.initialize()


def profile():
    from . import auth
    uid = auth.current_user_id.get()
    if uid:
        user = auth.get_user(uid)
        if user:
            return user
    with connect() as db:
        has_users = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        if has_users:
            row = db.execute("SELECT * FROM users WHERE id=?", (auth.LOCAL_GUEST_ID,)).fetchone()
            if row:
                return auth._row_to_profile(row)
        return json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0])


def eta(lat, lng, city, prep):
    a, b = CITIES.get(city, CITIES["Bengaluru"])
    if lat is None or lng is None:
        return prep + 5
    p1, p2 = math.radians(a), math.radians(lat)
    d = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(lng-b)/2)**2
    km = 6371 * 2 * math.asin(min(1, math.sqrt(d)))
    return prep + max(5, math.ceil(km / 20 * 60))


def compatible(dish, p, exclusions=()):
    diet = p["diet"]
    if diet == "veg" and dish["veg_type"] != "veg":
        return False
    if diet == "jain" and (dish["veg_type"] != "veg" or not dish["jain_friendly"]):
        return False
    if diet == "eggetarian" and dish["veg_type"] == "nonveg":
        return False
    blocked = {canonical(x) for x in [*p["allergens"], *exclusions]}
    return not blocked.intersection(canonical(x) for x in dish["allergens"])


def dish_row(row, p):
    d = dict(row)
    d["allergens"] = json.loads(d["allergens"])
    d["jain_friendly"] = bool(d["jain_friendly"])
    d["categories"] = categories(d["name"], d["cuisine"])
    d["eta"] = eta(d["lat"], d["lng"], p["city"], d["prep_minutes"])
    return d


JOIN = """SELECT d.*, r.name AS restaurant, r.city, r.cuisine, r.lat, r.lng,
 r.is_open, r.rating AS restaurant_rating FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id"""


def get_dish(db, dish_id, p):
    row = db.execute(JOIN + " WHERE d.id=?", (dish_id,)).fetchone()
    return dish_row(row, p) if row else None


def search(filters=None, p=None):
    f, p = filters or {}, p or profile()
    city = f.get("city") or p["city"]
    exclusions = f.get("exclude", [])
    with connect() as db:
        rows = db.execute(JOIN + " WHERE r.city=? AND r.is_open=1", (city,)).fetchall()
    result = []
    for row in rows:
        d = dish_row(row, {**p, "city": city})
        if f.get("category") and f["category"] not in d["categories"]:
            continue
        if not compatible(d, p, exclusions):
            continue
        if f.get("diet") and not compatible(d, {**p, "diet": f["diet"]}, exclusions):
            continue
        if f.get("cuisine") and f["cuisine"].lower() != d["cuisine"].lower():
            continue
        if f.get("query"):
            words = f["query"].lower().split()
            haystack = (d["name"] + " " + d["cuisine"]).lower()
            if len(words) == 1 and not f.get("dish_only"):
                haystack += " " + d["restaurant"].lower()
            if not all(word in haystack for word in words):
                continue
        if d["price"] > min(f.get("max_price", p["budget"]), p["budget"]) or d["price"] < f.get("min_price", 0):
            continue
        if d["eta"] > f.get("max_eta", 1000) or d["spice_level"] < f.get("min_spice", 1):
            continue
        if d["spice_level"] > f.get("max_spice", 5):
            continue
        if d["rating"] < f.get("min_rating", 0):
            continue
        if f.get("restaurant_id") and d["restaurant_id"] != f["restaurant_id"]:
            continue
        result.append(d)
    if f.get("quick"):
        result.sort(key=lambda d: (d["eta"], -d["rating"], d["price"], d["id"]))
    elif f.get("affordable"):
        result.sort(key=lambda d: (d["price"], -d["rating"], d["eta"], d["id"]))
    else:
        result.sort(key=lambda d: (-d["rating"], d["eta"], d["price"], d["id"]))
    offset = max(0, int(f.get("offset", 0)))
    return result[offset:offset + min(max(int(f.get("limit", 30)), 1), 100)]


def menu(restaurant_id, limit=30):
    p = profile()
    with connect() as db:
        rows = db.execute(JOIN + " WHERE d.restaurant_id=? ORDER BY d.id LIMIT ?",
                          (restaurant_id, min(max(limit, 1), 100))).fetchall()
    return [dish_row(row, {**p, "city": row["city"]}) for row in rows]
