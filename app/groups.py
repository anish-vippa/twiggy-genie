"""Collaborative multi-participant group ordering with per-participant safety & host-only checkout."""
import json
import secrets
import time
import uuid

from . import auth, commerce
from .catalogue import ALLERGENS, CITIES, canonical, compatible, connect, get_dish

GROUP_TTL_SECONDS = 7200  # 2 hours


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS group_sessions (
          id TEXT PRIMARY KEY,
          host_user_id TEXT NOT NULL,
          title TEXT NOT NULL,
          city TEXT NOT NULL,
          budget INTEGER NOT NULL,
          created REAL NOT NULL,
          expires_at REAL NOT NULL,
          checked_out INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS group_participants (
          group_id TEXT NOT NULL,
          user_id TEXT NOT NULL,
          name TEXT NOT NULL,
          diet TEXT NOT NULL,
          allergens TEXT NOT NULL DEFAULT '[]',
          joined REAL NOT NULL,
          PRIMARY KEY(group_id, user_id),
          FOREIGN KEY(group_id) REFERENCES group_sessions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS group_items (
          id TEXT PRIMARY KEY,
          group_id TEXT NOT NULL,
          user_id TEXT NOT NULL,
          participant_name TEXT NOT NULL,
          dish_id TEXT NOT NULL,
          quantity INTEGER NOT NULL CHECK(quantity >= 1 AND quantity <= 20),
          added_at REAL NOT NULL,
          FOREIGN KEY(group_id) REFERENCES group_sessions(id) ON DELETE CASCADE,
          FOREIGN KEY(dish_id) REFERENCES dishes(id)
        );
        """)


def _load_group(db, group_id: str):
    row = db.execute("SELECT * FROM group_sessions WHERE id=?", (group_id,)).fetchone()
    if not row:
        raise commerce.RuleError("GROUP_NOT_FOUND", "Group order session not found.")
    if time.time() > row["expires_at"]:
        raise commerce.RuleError("GROUP_EXPIRED", "This group order session has expired.")
    return row


def create_group(host: dict, title: str = "Group Order", budget: int | None = None) -> dict:
    initialize()
    gid = f"grp-{secrets.token_urlsafe(8)}"
    now = time.time()
    grp_budget = int(budget or host["budget"] or 1000)
    if not 1 <= grp_budget <= 100000:
        raise commerce.RuleError("INVALID_INPUT", "Group budget must be between 1 and 100000 rupees.")
    with connect() as db:
        db.execute(
            "INSERT INTO group_sessions(id,host_user_id,title,city,budget,created,expires_at,checked_out) "
            "VALUES (?,?,?,?,?,?,?,0)",
            (gid, host["id"], (title or "Group Order").strip()[:80], host["city"], grp_budget, now, now + GROUP_TTL_SECONDS),
        )
        db.execute(
            "INSERT INTO group_participants(group_id,user_id,name,diet,allergens,joined) VALUES (?,?,?,?,?,?)",
            (gid, host["id"], host["name"], host["diet"], json.dumps(host["allergens"]), now),
        )
    return get_group(gid, host)


def join_group(group_id: str, user: dict, name: str | None = None,
               diet: str | None = None, allergens: list[str] | None = None) -> dict:
    initialize()
    with connect() as db:
        _load_group(db, group_id)
        p_diet = (diet or user["diet"]).strip().lower()
        if p_diet not in auth.VALID_DIETS:
            raise commerce.RuleError("INVALID_INPUT", "Unsupported diet.")
        raw_all = user["allergens"] if allergens is None else allergens
        p_allergens = sorted({canonical(str(a)) for a in raw_all if str(a).strip()})
        if not set(p_allergens) <= ALLERGENS:
            raise commerce.RuleError("INVALID_INPUT", "Unsupported allergen in list.")
        p_name = (name or user["name"]).strip()[:60] or "Participant"
        db.execute(
            "INSERT OR REPLACE INTO group_participants(group_id,user_id,name,diet,allergens,joined) "
            "VALUES (?,?,?,?,?,?)",
            (group_id, user["id"], p_name, p_diet, json.dumps(p_allergens), time.time()),
        )
    return get_group(group_id, user)


def get_group(group_id: str, user: dict) -> dict:
    initialize()
    with connect() as db:
        g = _load_group(db, group_id)
        participants = [
            {
                "user_id": r["user_id"],
                "name": r["name"],
                "diet": r["diet"],
                "allergens": json.loads(r["allergens"]),
                "is_host": r["user_id"] == g["host_user_id"],
            }
            for r in db.execute("SELECT * FROM group_participants WHERE group_id=? ORDER BY joined", (group_id,)).fetchall()
        ]
        items = []
        subtotals = {p["user_id"]: 0 for p in participants}
        for row in db.execute("SELECT * FROM group_items WHERE group_id=? ORDER BY added_at", (group_id,)).fetchall():
            d = get_dish(db, row["dish_id"], {"city": g["city"], "diet": "nonveg", "allergens": [], "budget": g["budget"]})
            if not d:
                continue
            line_total = d["price"] * row["quantity"]
            subtotals[row["user_id"]] = subtotals.get(row["user_id"], 0) + line_total
            items.append({
                "item_id": row["id"],
                "user_id": row["user_id"],
                "participant_name": row["participant_name"],
                "dish_id": d["id"],
                "name": d["name"],
                "restaurant": d["restaurant"],
                "restaurant_id": d["restaurant_id"],
                "price": d["price"],
                "quantity": row["quantity"],
                "line_total": line_total,
                "allergens": d["allergens"],
                "veg_type": d["veg_type"],
            })
        total = sum(i["line_total"] for i in items)
        n_part = max(1, len(participants))
        for p in participants:
            p["subtotal"] = subtotals.get(p["user_id"], 0)
        return {
            "id": g["id"],
            "title": g["title"],
            "city": g["city"],
            "budget": g["budget"],
            "total": total,
            "within_budget": total <= g["budget"],
            "equal_split": round(total / n_part, 2),
            "is_host": g["host_user_id"] == user["id"],
            "checked_out": bool(g["checked_out"]),
            "expires_at": g["expires_at"],
            "participants": participants,
            "items": items,
        }


def add_group_item(group_id: str, user: dict, dish_id: str, quantity: int = 1) -> dict:
    initialize()
    if not 1 <= quantity <= 20:
        raise commerce.RuleError("INVALID_INPUT", "Quantity must be between 1 and 20.")
    with connect() as db:
        g = _load_group(db, group_id)
        if g["checked_out"]:
            raise commerce.RuleError("GROUP_LOCKED", "This group order has already been checked out by the host.")
        part = db.execute("SELECT * FROM group_participants WHERE group_id=? AND user_id=?",
                          (group_id, user["id"])).fetchone()
        if not part:
            raise commerce.RuleError("FORBIDDEN", "Join the group order before adding items.")
        p_profile = {
            "city": g["city"],
            "diet": part["diet"],
            "allergens": json.loads(part["allergens"]),
            "budget": g["budget"],
        }
        d = get_dish(db, dish_id, p_profile)
        commerce.validate(d, p_profile)
        existing_items = db.execute("SELECT gi.dish_id, gi.quantity, d.restaurant_id, d.price "
                                    "FROM group_items gi JOIN dishes d ON d.id=gi.dish_id "
                                    "WHERE gi.group_id=?", (group_id,)).fetchall()
        if any(x["restaurant_id"] != d["restaurant_id"] for x in existing_items):
            raise commerce.RuleError("CART_CONFLICT", "Group order items must come from the same restaurant.")
        current_total = sum(x["price"] * x["quantity"] for x in existing_items)
        if current_total + d["price"] * quantity > g["budget"]:
            raise commerce.RuleError(
                "BUDGET_EXCEEDED",
                f"Group cart is {current_total} rupees; adding {d['name']} exceeds the {g['budget']} rupee group budget.",
                cart_total=current_total, proposed_total=current_total + d["price"] * quantity, budget=g["budget"],
            )
        db.execute(
            "INSERT INTO group_items(id,group_id,user_id,participant_name,dish_id,quantity,added_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), group_id, user["id"], part["name"], dish_id, quantity, time.time()),
        )
    return get_group(group_id, user)


def remove_group_item(group_id: str, user: dict, item_id: str) -> dict:
    initialize()
    with connect() as db:
        g = _load_group(db, group_id)
        if g["checked_out"]:
            raise commerce.RuleError("GROUP_LOCKED", "This group order has already been checked out.")
        row = db.execute("SELECT user_id FROM group_items WHERE id=? AND group_id=?", (item_id, group_id)).fetchone()
        if not row:
            raise commerce.RuleError("ITEM_UNAVAILABLE", "Group item not found.")
        if row["user_id"] != user["id"] and g["host_user_id"] != user["id"]:
            raise commerce.RuleError("FORBIDDEN", "Only the item owner or group host can remove this item.")
        db.execute("DELETE FROM group_items WHERE id=? AND group_id=?", (item_id, group_id))
    return get_group(group_id, user)


def checkout_group(group_id: str, host: dict) -> dict:
    """Host-only checkout: loads group items into host's cart and returns a normal order preview."""
    initialize()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        g = _load_group(db, group_id)
        if g["host_user_id"] != host["id"]:
            raise commerce.RuleError("FORBIDDEN", "Only the group host can checkout the group order.")
        rows = db.execute("SELECT dish_id, SUM(quantity) AS qty FROM group_items WHERE group_id=? GROUP BY dish_id",
                          (group_id,)).fetchall()
        if not rows:
            raise commerce.RuleError("CART_EMPTY", "Add at least one dish before checking out.")
        # Temporarily expand host budget to group budget only if host explicitly initiates checkout,
        # while still validating restaurant open/city/host rules.
        db.execute("DELETE FROM cart_items WHERE user_id=?", (host["id"],))
        for r in rows:
            d = get_dish(db, r["dish_id"], host)
            if not d or not d["is_open"] or d["city"] != host["city"]:
                raise commerce.RuleError("ITEM_UNAVAILABLE", f"{d['name'] if d else r['dish_id']} is unavailable.")
            db.execute("INSERT INTO cart_items(user_id,dish_id,quantity) VALUES (?,?,?)",
                       (host["id"], r["dish_id"], min(20, int(r["qty"]))))
        db.execute("UPDATE group_sessions SET checked_out=1 WHERE id=?", (group_id,))
    # Return preview requiring explicit host confirmation
    tok = auth.current_user_id.set(host["id"])
    try:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            c = commerce.cart(db, host)
            if not c["within_budget"]:
                raise commerce.RuleError(
                    "BUDGET_EXCEEDED",
                    f"Group total ₹{c['total']} exceeds your personal budget of ₹{host['budget']}. Update your budget to checkout.",
                    cart_total=c["total"], proposed_total=c["total"], budget=host["budget"],
                )
            ident = str(uuid.uuid4())
            created = time.time()
            snap = {"cart": {**c, "discount": 0, "coupon_code": None}, "profile": host}
            db.execute("INSERT INTO previews(id,snapshot,created,used,user_id) VALUES (?,?,?,0,?)",
                       (ident, json.dumps(snap, sort_keys=True), created, host["id"]))
            return {"confirmation_id": ident, "expires_at": created + 600,
                    **c, "additional_confirmation": c["total"] > 2000}
    finally:
        auth.current_user_id.reset(tok)
