"""Persistent favourites for the application's local profile."""
import uuid

from .catalogue import compatible, connect, get_dish, profile


def initialize():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS favorites (
          profile_id TEXT NOT NULL, kind TEXT NOT NULL, item_id TEXT NOT NULL,
          PRIMARY KEY(profile_id, kind, item_id))""")
        db.execute("INSERT OR IGNORE INTO settings VALUES (4,?)", (str(uuid.uuid4()),))


def profile_id(db):
    from .auth import LOCAL_GUEST_ID, current_user_id
    uid = current_user_id.get()
    if uid:
        return uid
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
        return LOCAL_GUEST_ID
    row = db.execute("SELECT value FROM settings WHERE id=4").fetchone()
    return row[0] if row else LOCAL_GUEST_ID


def item_record(db, kind, item_id, p):
    if kind == "dish":
        dish = get_dish(db, item_id, p)
        if not dish:
            return None
        available = bool(dish["is_open"] and dish["city"] == p["city"] and compatible(dish, p)
                         and dish["price"] <= p["budget"])
        return {"kind": kind, "id": item_id, "item": dish, "available": available}
    if kind == "restaurant":
        row = db.execute("SELECT * FROM restaurants WHERE id=?", (item_id,)).fetchone()
        if row:
            restaurant = dict(row)
            return {"kind": kind, "id": item_id, "item": restaurant,
                    "available": bool(row["is_open"] and row["city"] == p["city"])}
    return None


def favorite_ids():
    with connect() as db:
        rows = db.execute("SELECT kind,item_id FROM favorites WHERE profile_id=? ORDER BY rowid DESC",
                          (profile_id(db),)).fetchall()
    return {"dish": [r["item_id"] for r in rows if r["kind"] == "dish"],
            "restaurant": [r["item_id"] for r in rows if r["kind"] == "restaurant"]}


def listing():
    p = profile()
    with connect() as db:
        rows = db.execute("SELECT kind,item_id FROM favorites WHERE profile_id=? ORDER BY rowid DESC",
                          (profile_id(db),)).fetchall()
        return [record for row in rows if (record := item_record(db, row["kind"], row["item_id"], p))]


def set_favorite(kind, item_id, saved, *, require_available=False):
    p = profile()
    with connect() as db:
        owner = profile_id(db)
        if saved:
            record = item_record(db, kind, item_id, p)
            if not record:
                return None
            if require_available and not record["available"]:
                return None
            db.execute("INSERT OR IGNORE INTO favorites VALUES (?,?,?)", (owner, kind, item_id))
        else:
            db.execute("DELETE FROM favorites WHERE profile_id=? AND kind=? AND item_id=?",
                       (owner, kind, item_id))
    return {"kind": kind, "id": item_id, "saved": saved}
