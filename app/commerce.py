import json
import time
import uuid

from . import metrics
from .catalogue import (
    ALLERGENS,
    CITIES,
    canonical,
    compatible,
    connect,
    get_dish,
    profile,
)

COUPONS = {
    "TWIGGY50": {"type": "flat", "value": 50, "min_total": 250, "label": "₹50 off orders ₹250+"},
    "WELCOME100": {"type": "flat", "value": 100, "min_total": 500, "label": "₹100 off orders ₹500+"},
    "SPICY20": {"type": "percent", "value": 20, "max_discount": 150, "min_total": 200, "label": "20% off up to ₹150"},
}


class RuleError(Exception):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details
        if code in ("ALLERGEN_CONFLICT", "DIET_CONFLICT", "DIET_OR_ALLERGEN_CONFLICT",
                    "BUDGET_EXCEEDED", "CONFIRMATION_INVALID", "CONFIRMATION_REQUIRED",
                    "RESTAURANT_CLOSED", "CART_CONFLICT"):
            metrics.record("guardrail_block", code)

    def as_dict(self):
        return {"code": self.code, "message": self.message, "details": self.details}


def _active_uid():
    from .auth import LOCAL_GUEST_ID, current_user_id
    return current_user_id.get() or LOCAL_GUEST_ID


def _use_multiuser(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone())


def save_profile(p):
    from .auth import AuthError, update_user_profile
    uid = _active_uid()
    with connect() as db:
        multi = _use_multiuser(db)
    if multi:
        try:
            return update_user_profile(uid, p)
        except AuthError as exc:
            raise RuleError(exc.code, exc.message) from exc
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
    uid = _active_uid()
    with connect() as db:
        if _use_multiuser(db):
            row = db.execute("SELECT rules FROM user_rules WHERE user_id=?", (uid,)).fetchone()
            return json.loads(row[0]) if row else {}
        row = db.execute("SELECT value FROM settings WHERE id=2").fetchone()
        return json.loads(row[0]) if row else {}


def set_request_rules(filters):
    uid = _active_uid()
    rules = {k: v for k, v in filters.items()
             if k in ("max_price", "max_eta", "diet", "exclude", "min_spice", "max_spice")}
    with connect() as db:
        if _use_multiuser(db):
            db.execute("INSERT OR REPLACE INTO user_rules(user_id,rules) VALUES (?,?)",
                       (uid, json.dumps(rules)))
        else:
            db.execute("INSERT OR REPLACE INTO settings VALUES (2,?)", (json.dumps(rules),))


def reset_request_rules():
    uid = _active_uid()
    with connect() as db:
        if _use_multiuser(db):
            db.execute("DELETE FROM user_rules WHERE user_id=?", (uid,))
        else:
            db.execute("DELETE FROM settings WHERE id=2")


def validate_request(c, p):
    rules = request_rules()
    for d in c["items"]:
        req_diet = rules.get("diet", p["diet"])
        req_excl = rules.get("exclude", [])
        if not compatible(d, {**p, "diet": req_diet}, req_excl):
            blocked = sorted({canonical(x) for x in [*p["allergens"], *req_excl]}
                             & {canonical(x) for x in d["allergens"]})
            detail = (f"contains listed allergen(s): {', '.join(blocked)}" if blocked
                      else f"is {d['veg_type']} and does not match the {req_diet} requirement")
            raise RuleError("DIET_OR_ALLERGEN_CONFLICT",
                            f"{d['name']} {detail}.",
                            dish_id=d["id"], dish_name=d["name"], allergens=blocked, diet=req_diet)
        if d["spice_level"] < rules.get("min_spice", 1):
            raise RuleError("REQUEST_CONFLICT",
                            f"{d['name']} has spice level {d['spice_level']}/5, below the requested minimum of {rules['min_spice']}/5.",
                            dish_id=d["id"], dish_name=d["name"],
                            spice_level=d["spice_level"], min_spice=rules["min_spice"])
        if d["spice_level"] > rules.get("max_spice", 5):
            raise RuleError("REQUEST_CONFLICT",
                            f"{d['name']} has spice level {d['spice_level']}/5, above the requested maximum of {rules['max_spice']}/5.",
                            dish_id=d["id"], dish_name=d["name"],
                            spice_level=d["spice_level"], max_spice=rules["max_spice"])
    limit = rules.get("max_price", p["budget"])
    if c["total"] > limit:
        raise RuleError("BUDGET_EXCEEDED",
                        f"Your cart total of {c['total']} rupees exceeds the active {limit} rupee budget limit.",
                        proposed_total=c["total"], budget=limit)
    if c["eta"] > rules.get("max_eta", 10000):
        raise RuleError("ETA_EXCEEDED",
                        f"Estimated delivery ({c['eta']} min) exceeds the requested {rules['max_eta']} min limit.",
                        eta=c["eta"], max_eta=rules["max_eta"])


def cart(db, p):
    uid = _active_uid()
    multi = _use_multiuser(db)
    rows = (db.execute("SELECT dish_id, quantity FROM cart_items WHERE user_id=? ORDER BY dish_id", (uid,))
            if multi else db.execute("SELECT dish_id, quantity FROM cart ORDER BY dish_id"))
    items = []
    for row in rows:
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
        raise RuleError("RESTAURANT_CLOSED",
                        f"{d['restaurant']} is currently closed and cannot accept orders.",
                        restaurant=d["restaurant"], dish_id=d["id"], dish_name=d["name"])
    if d["city"] != p["city"]:
        raise RuleError("CITY_CONFLICT",
                        f"{d['name']} is from {d['restaurant']} in {d['city']}, outside your delivery city ({p['city']}).",
                        dish_city=d["city"], user_city=p["city"], dish_id=d["id"], dish_name=d["name"])
    if not compatible(d, p):
        blocked = sorted({canonical(x) for x in p["allergens"]}
                         & {canonical(x) for x in d["allergens"]})
        if blocked:
            reason = f"lists allergen(s) you excluded: {', '.join(blocked)}"
        elif p["diet"] == "jain":
            reason = "is not marked Jain-friendly" if d["veg_type"] == "veg" else f"is {d['veg_type']}, not Jain vegetarian"
        else:
            reason = f"is {d['veg_type']}, which conflicts with your {p['diet']} preference"
        raise RuleError("DIET_OR_ALLERGEN_CONFLICT",
                        f"{d['name']} {reason}.",
                        dish_id=d["id"], dish_name=d["name"], allergens=blocked,
                        diet=p["diet"], veg_type=d["veg_type"])


def change_cart(dish_id, quantity, mode="add", max_total=None, exclude=None):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        return change_cart_in(db, profile(), dish_id, quantity, mode, max_total, exclude)


def change_cart_in(db, p, dish_id, quantity, mode="add", max_total=None, exclude=None):
    uid = _active_uid()
    multi = _use_multiuser(db)
    if not 0 <= quantity <= 20 or (mode == "add" and quantity == 0):
        raise RuleError("INVALID_INPUT", "Quantity must be between 1 and 20.")
    if quantity == 0:
        if multi:
            db.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?", (uid, dish_id))
        else:
            db.execute("DELETE FROM cart WHERE dish_id=?", (dish_id,))
    else:
        d = get_dish(db, dish_id, p)
        validate(d, p)
        current = (db.execute("SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?", (uid, dish_id)).fetchone()
                   if multi else db.execute("SELECT quantity FROM cart WHERE dish_id=?", (dish_id,)).fetchone())
        qty = quantity + (current[0] if current and mode == "add" else 0)
        if qty > 20:
            raise RuleError("INVALID_INPUT", "Maximum quantity is 20.")
        existing = cart(db, p)
        if any(x["restaurant_id"] != d["restaurant_id"] for x in existing["items"]):
            restaurant = existing["items"][0]["restaurant"]
            raise RuleError("CART_CONFLICT",
                            f"Your cart contains food from {restaurant}. A cart can contain items from only one restaurant. "
                            f"Remove those items before adding {d['name']} from {d['restaurant']}.",
                            cart_restaurant=restaurant, requested_restaurant=d["restaurant"], dish_id=dish_id)
        if multi:
            db.execute("INSERT OR REPLACE INTO cart_items(user_id,dish_id,quantity) VALUES (?,?,?)",
                       (uid, dish_id, qty))
        else:
            db.execute("INSERT OR REPLACE INTO cart VALUES (?,?)", (dish_id, qty))
        updated = cart(db, p)
        if not updated["within_budget"]:
            raise RuleError("BUDGET_EXCEEDED",
                            f"Your cart contains {existing['total']} rupees. This change would bring it to "
                            f"{updated['total']} rupees, above your {p['budget']} rupee budget.",
                            cart_total=existing["total"], proposed_total=updated["total"], budget=p["budget"])
        if max_total is not None and updated["total"] > max_total:
            raise RuleError("BUDGET_EXCEEDED",
                            f"This change would bring your cart to {updated['total']} rupees, "
                            f"above your requested {max_total} rupee budget.",
                            cart_total=existing["total"], proposed_total=updated["total"], budget=max_total)
        if exclude and any(not compatible(item, p, exclude) for item in updated["items"]):
            raise RuleError("DIET_OR_ALLERGEN_CONFLICT", "The cart conflicts with the requested exclusions.")
        validate_request(updated, p)
    return cart(db, p)


def view_cart():
    with connect() as db:
        return cart(db, profile())


def clear_cart():
    uid = _active_uid()
    with connect() as db:
        if _use_multiuser(db):
            db.execute("DELETE FROM cart_items WHERE user_id=?", (uid,))
        else:
            db.execute("DELETE FROM cart")
    return view_cart()


def repeat_order(order_id=None):
    """Add the requested past order atomically, using current catalogue values."""
    uid = _active_uid()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        p = profile()
        multi = _use_multiuser(db)
        if order_id:
            row = (db.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, uid)).fetchone()
                   if multi else db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())
        else:
            row = (db.execute("SELECT * FROM orders WHERE cancelled=0 AND user_id=? ORDER BY created DESC LIMIT 1",
                              (uid,)).fetchone()
                   if multi else db.execute("SELECT * FROM orders WHERE cancelled=0 ORDER BY created DESC LIMIT 1").fetchone())
        if not row or row["cancelled"]:
            raise RuleError("ORDER_NOT_FOUND", "No eligible previous order was found.")
        old = order_details(row)
        changes = []
        for previous in old["items"]:
            current = get_dish(db, previous["id"], p)
            try:
                validate(current, p)
                if current["price"] != previous["price"]:
                    changes.append({"dish_id": previous["id"], "name": current["name"],
                                    "previous_price": previous["price"], "current_price": current["price"]})
                change_cart_in(db, p, previous["id"], previous["quantity"])
            except RuleError as exc:
                raise RuleError(exc.code, f"Could not repeat {previous['name']}. {exc.message} "
                                "No items were added.", **exc.details) from exc
        return {"cart": cart(db, p), "changes": changes, "order_id": old["id"]}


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


def compute_discount(subtotal: int, coupon_code: str | None) -> tuple[str | None, int]:
    if not coupon_code:
        return None, 0
    code = coupon_code.strip().upper()
    spec = COUPONS.get(code)
    if not spec:
        raise RuleError("INVALID_COUPON", f"Coupon '{code}' is invalid or expired.", coupon=code)
    if subtotal < spec["min_total"]:
        raise RuleError("COUPON_MIN_NOT_MET",
                        f"Coupon {code} requires a minimum subtotal of ₹{spec['min_total']}.",
                        coupon=code, min_total=spec["min_total"], subtotal=subtotal)
    if spec["type"] == "flat":
        disc = min(subtotal, spec["value"])
    else:
        disc = min(spec["max_discount"], (subtotal * spec["value"]) // 100)
    return code, int(disc)


def preview(coupon_code: str | None = None, scheduled_for: str | None = None):
    uid = _active_uid()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        p = profile()
        s = snapshot(db, p)
        code, discount = compute_discount(s["cart"]["subtotal"], coupon_code)
        final_total = max(0, s["cart"]["subtotal"] - discount)
        cart_snap = {**s["cart"], "discount": discount, "coupon_code": code,
                     "total": final_total, "within_budget": final_total <= p["budget"]}
        if scheduled_for:
            scheduled_for = scheduled_for.strip()[:40]
            cart_snap["scheduled_for"] = scheduled_for
        snap_payload = {"cart": cart_snap, "profile": p}
        ident = str(uuid.uuid4())
        created = time.time()
        if _use_multiuser(db):
            db.execute("INSERT INTO previews(id,snapshot,created,used,user_id) VALUES (?,?,?,0,?)",
                       (ident, json.dumps(snap_payload, sort_keys=True), created, uid))
        else:
            db.execute("INSERT INTO previews VALUES (?,?,?,0)", (ident, json.dumps(snap_payload, sort_keys=True), created))
        return {"confirmation_id": ident, "expires_at": created + 600,
                **cart_snap, "additional_confirmation": final_total > 2000}


def place(confirmation_id, additional_confirmation=False):
    uid = _active_uid()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        multi = _use_multiuser(db)
        row = (db.execute("SELECT * FROM previews WHERE id=? AND user_id=?", (confirmation_id, uid)).fetchone()
               if multi else db.execute("SELECT * FROM previews WHERE id=?", (confirmation_id,)).fetchone())
        if not row or row["used"] or time.time() - row["created"] > 600:
            raise RuleError("CONFIRMATION_INVALID", "Please preview the order again.")
        saved_snap = json.loads(row["snapshot"])
        saved_cart = saved_snap["cart"]
        s = snapshot(db, profile())
        # Verify current cart items & profile match snapshot (allowing applied coupon discount in saved_cart)
        code, discount = compute_discount(s["cart"]["subtotal"], saved_cart.get("coupon_code"))
        expected_total = max(0, s["cart"]["subtotal"] - discount)
        expected_cart = {**s["cart"], "discount": discount, "coupon_code": code,
                         "total": expected_total, "within_budget": expected_total <= s["profile"]["budget"]}
        if saved_cart.get("scheduled_for"):
            expected_cart["scheduled_for"] = saved_cart["scheduled_for"]
        if json.dumps({"cart": expected_cart, "profile": s["profile"]}, sort_keys=True) != json.dumps(saved_snap, sort_keys=True):
            raise RuleError("CART_CONFLICT", "Your cart or profile changed. Preview again.")
        if expected_total > 2000 and not additional_confirmation:
            raise RuleError("CONFIRMATION_REQUIRED", "Confirm the high-value order a second time.")
        ident = str(uuid.uuid4())
        if multi:
            db.execute("INSERT INTO orders(id,snapshot,created,cancelled,user_id) VALUES (?,?,?,0,?)",
                       (ident, row["snapshot"], time.time(), uid))
            db.execute("UPDATE previews SET used=1 WHERE id=? AND user_id=?", (confirmation_id, uid))
            db.execute("DELETE FROM cart_items WHERE user_id=?", (uid,))
        else:
            db.execute("INSERT INTO orders VALUES (?,?,?,0)", (ident, row["snapshot"], time.time()))
            db.execute("UPDATE previews SET used=1 WHERE id=?", (confirmation_id,))
            db.execute("DELETE FROM cart")
        metrics.record("order_placed")
        return order_details(db.execute("SELECT * FROM orders WHERE id=?", (ident,)).fetchone())


STAGES = [(0, "PLACED"), (30, "ACCEPTED"), (60, "PREPARING"),
          (180, "OUT_FOR_DELIVERY"), (600, "DELIVERED")]


def order_details(row):
    if not row:
        raise RuleError("ORDER_NOT_FOUND", "Order not found.")
    snap = json.loads(row["snapshot"])
    cart_data = snap["cart"]
    prof = snap.get("profile", {})
    city = prof.get("city") or (cart_data["items"][0]["city"] if cart_data.get("items") else "Bengaluru")
    dest_lat, dest_lng = CITIES.get(city, CITIES["Bengaluru"])
    rest_lat = cart_data["items"][0].get("lat") if cart_data.get("items") else dest_lat
    rest_lng = cart_data["items"][0].get("lng") if cart_data.get("items") else dest_lng
    elapsed = max(0, time.time() - row["created"])
    stage = "Cancelled" if row["cancelled"] else next(label for t, label in reversed(STAGES) if elapsed >= t)
    if row["cancelled"]:
        progress = 0.0
        rem_min = 0
    elif stage == "DELIVERED":
        progress = 1.0
        rem_min = 0
    elif stage == "OUT_FOR_DELIVERY":
        progress = min(0.98, max(0.05, (elapsed - 180) / (600 - 180)))
        rem_min = max(1, round((cart_data.get("eta", 25)) * (1.0 - progress)))
    else:
        progress = 0.0
        rem_min = max(1, int(cart_data.get("eta", 25) - (elapsed / 60)))
    return {
        "id": row["id"],
        "created": row["created"],
        "status": stage,
        "timeline": [label for t, label in STAGES if elapsed >= t] if not row["cancelled"] else ["Cancelled"],
        "restaurant_lat": rest_lat,
        "restaurant_lng": rest_lng,
        "delivery_lat": dest_lat,
        "delivery_lng": dest_lng,
        "city": city,
        "location_estimated": not bool(prof.get("address")),
        "rider_progress": round(progress, 3),
        "estimated_remaining_minutes": rem_min,
        **cart_data,
    }


def track(order_id):
    uid = _active_uid()
    with connect() as db:
        row = (db.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, uid)).fetchone()
               if _use_multiuser(db) else db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())
        return order_details(row)


def orders():
    uid = _active_uid()
    with connect() as db:
        rows = (db.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC", (uid,))
                if _use_multiuser(db) else db.execute("SELECT * FROM orders ORDER BY created DESC"))
        return [order_details(r) for r in rows]


def cancel(order_id):
    uid = _active_uid()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        multi = _use_multiuser(db)
        row = (db.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, uid)).fetchone()
               if multi else db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())
        order = order_details(row)
        if order["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
            raise RuleError("CANCELLATION_CLOSED", "This order can no longer be cancelled.")
        if multi:
            db.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?", (order_id, uid))
        else:
            db.execute("UPDATE orders SET cancelled=1 WHERE id=?", (order_id,))
        metrics.record("order_cancelled")
        return order_details(db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())
