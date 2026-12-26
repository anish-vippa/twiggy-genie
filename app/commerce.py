import json
import time
import uuid

from .catalogue import (
    ALLERGENS,
    CITIES,
    canonical,
    compatible,
    connect,
    get_dish,
    profile,
)


class RuleError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def save_profile(p):
    if p["city"] not in CITIES or p["diet"] not in ("veg", "jain", "eggetarian", "nonveg"):
        raise RuleError("INVALID_INPUT", "Choose a supported city and diet.")
    if not 1 <= p["budget"] <= 100000 or len(p["allergens"]) > 20:
        raise RuleError("INVALID_INPUT", "Enter a valid budget and allergen list.")
    allergens = sorted({canonical(a) for a in p["allergens"]})
    if not set(allergens) <= ALLERGENS:
        raise RuleError("INVALID_INPUT", "Supported allergens are dairy, gluten, soy, peanut, tree_nut, egg and shellfish.")
    p = {**p, "allergens": allergens}
    with connect() as db:
        db.execute("UPDATE settings SET value=? WHERE id=1", (json.dumps(p),))
        db.execute("DELETE FROM settings WHERE id=2")
    return p


def request_rules():
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE id=2").fetchone()
        return json.loads(row[0]) if row else {}


def set_request_rules(filters):
    rules = {k: v for k, v in filters.items()
             if k in ("max_price", "max_eta", "diet", "exclude", "min_spice", "max_spice")}
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (2,?)", (json.dumps(rules),))


def reset_request_rules():
    with connect() as db:
        db.execute("DELETE FROM settings WHERE id=2")


def validate_request(c, p):
    rules = request_rules()
    for d in c["items"]:
        if not compatible(d, {**p, "diet": rules.get("diet", p["diet"])}, rules.get("exclude", [])):
            raise RuleError("DIET_OR_ALLERGEN_CONFLICT", "A dish conflicts with the current request.")
        if d["spice_level"] < rules.get("min_spice", 1):
            raise RuleError("REQUEST_CONFLICT", "A dish does not match the requested spice level.")
        if d["spice_level"] > rules.get("max_spice", 5):
            raise RuleError("REQUEST_CONFLICT", "A dish exceeds the requested spice level.")
    if c["total"] > rules.get("max_price", p["budget"]):
        raise RuleError("BUDGET_EXCEEDED", "The cart exceeds the requested budget.")
    if c["eta"] > rules.get("max_eta", 10000):
        raise RuleError("ETA_EXCEEDED", "The cart exceeds the requested delivery time.")


def cart(db, p):
    items = []
    for row in db.execute("SELECT * FROM cart ORDER BY dish_id"):
        d = get_dish(db, row["dish_id"], p)
        if d:
            items.append({**d, "quantity": row["quantity"]})
    total = sum(d["price"] * d["quantity"] for d in items)
    return {"items": items, "subtotal": total, "delivery": 0, "total": total,
            "budget": p["budget"], "within_budget": total <= p["budget"],
            "eta": max((d["eta"] - d["prep_minutes"] for d in items), default=0)
                   + max((d["prep_minutes"] for d in items), default=0)}


def validate(d, p):
    if not d:
        raise RuleError("ITEM_UNAVAILABLE", "Dish not found.")
    if not d["is_open"]:
        raise RuleError("RESTAURANT_CLOSED", "This restaurant is closed.")
    if d["city"] != p["city"]:
        raise RuleError("CITY_CONFLICT", "This dish is outside your city.")
    if not compatible(d, p):
        raise RuleError("DIET_OR_ALLERGEN_CONFLICT", "This dish conflicts with your dietary preferences or allergens.")


def change_cart(dish_id, quantity, mode="add", max_total=None, exclude=None):
    p = profile()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not 0 <= quantity <= 20 or (mode == "add" and quantity == 0):
            raise RuleError("INVALID_INPUT", "Quantity must be between 1 and 20.")
        if quantity == 0:
            db.execute("DELETE FROM cart WHERE dish_id=?", (dish_id,))
        else:
            d = get_dish(db, dish_id, p)
            validate(d, p)
            current = db.execute("SELECT quantity FROM cart WHERE dish_id=?", (dish_id,)).fetchone()
            qty = quantity + (current[0] if current and mode == "add" else 0)
            if qty > 20:
                raise RuleError("INVALID_INPUT", "Maximum quantity is 20.")
            existing = cart(db, p)
            if any(x["restaurant_id"] != d["restaurant_id"] for x in existing["items"]):
                raise RuleError("CART_CONFLICT", "Clear the cart before choosing another restaurant.")
            db.execute("INSERT OR REPLACE INTO cart VALUES (?,?)", (dish_id, qty))
            updated = cart(db, p)
            if not updated["within_budget"]:
                raise RuleError("BUDGET_EXCEEDED", "The cart exceeds your saved budget.")
            if max_total is not None and updated["total"] > max_total:
                raise RuleError("BUDGET_EXCEEDED", "The cart exceeds the requested budget.")
            if exclude and any(not compatible(item, p, exclude) for item in updated["items"]):
                raise RuleError("DIET_OR_ALLERGEN_CONFLICT", "The cart conflicts with the requested exclusions.")
            validate_request(updated, p)
        return cart(db, p)


def view_cart():
    with connect() as db:
        return cart(db, profile())


def clear_cart():
    with connect() as db:
        db.execute("DELETE FROM cart")
    return view_cart()


def snapshot(db, p):
    c = cart(db, p)
    if not c["items"]:
        raise RuleError("CART_EMPTY", "Add a dish before previewing.")
    for d in c["items"]:
        validate(d, p)
    if not c["within_budget"]:
        raise RuleError("BUDGET_EXCEEDED", "The cart exceeds your saved budget.")
    validate_request(c, p)
    return {"cart": c, "profile": p}


def preview():
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        s = snapshot(db, profile())
        ident = str(uuid.uuid4())
        db.execute("INSERT INTO previews VALUES (?,?,?,0)", (ident, json.dumps(s, sort_keys=True), time.time()))
        return {"confirmation_id": ident, **s["cart"], "additional_confirmation": s["cart"]["total"] > 2000}


def place(confirmation_id, additional_confirmation=False):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM previews WHERE id=?", (confirmation_id,)).fetchone()
        if not row or row["used"] or time.time() - row["created"] > 600:
            raise RuleError("CONFIRMATION_INVALID", "Please preview the order again.")
        s = snapshot(db, profile())
        if json.dumps(s, sort_keys=True) != row["snapshot"]:
            raise RuleError("CART_CONFLICT", "Your cart or profile changed. Preview again.")
        if s["cart"]["total"] > 2000 and not additional_confirmation:
            raise RuleError("CONFIRMATION_REQUIRED", "Confirm the high-value order a second time.")
        ident = str(uuid.uuid4())
        db.execute("INSERT INTO orders VALUES (?,?,?,0)", (ident, row["snapshot"], time.time()))
        db.execute("UPDATE previews SET used=1 WHERE id=?", (confirmation_id,))
        db.execute("DELETE FROM cart")
        return order_details(db.execute("SELECT * FROM orders WHERE id=?", (ident,)).fetchone())


STAGES = [(0, "PLACED"), (30, "ACCEPTED"), (60, "PREPARING"),
          (180, "OUT_FOR_DELIVERY"), (600, "DELIVERED")]


def order_details(row):
    if not row:
        raise RuleError("ORDER_NOT_FOUND", "Order not found.")
    elapsed = max(0, time.time() - row["created"])
    stage = "Cancelled" if row["cancelled"] else next(label for t, label in reversed(STAGES) if elapsed >= t)
    return {"id": row["id"], "created": row["created"], "status": stage,
            "timeline": [label for t, label in STAGES if elapsed >= t] if not row["cancelled"] else ["Cancelled"],
            **json.loads(row["snapshot"])["cart"]}


def orders():
    with connect() as db:
        return [order_details(r) for r in db.execute("SELECT * FROM orders ORDER BY created DESC")]


def cancel(order_id):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        order = order_details(row)
        if order["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
            raise RuleError("CANCELLATION_CLOSED", "This order can no longer be cancelled.")
        db.execute("UPDATE orders SET cancelled=1 WHERE id=?", (order_id,))
        return order_details(db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())
