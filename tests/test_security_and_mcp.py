import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app import auth
from app import catalogue as cat
from app import commerce as shop
from app import conversations, favorites


class SecurityAndIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=cat.ROOT / "data")
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name)
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(cat.DATA / name, path / name)
        self.patches = [
            patch.object(cat, "DATA", path),
            patch.object(cat, "DB", path / "test.sqlite3"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        cat.seed()
        conversations.initialize()
        favorites.initialize()

    def _as_user(self, uid):
        tok = auth.current_user_id.set(uid)
        self.addCleanup(auth.current_user_id.reset, tok)

    def test_password_hashing_and_token_hashing(self):
        user, token = auth.signup("alice@example.com", "strongPass123", name="Alice", city="Bengaluru", diet="veg")
        self.assertIsNotNone(auth.authenticate_token(token))
        self.assertIsNone(auth.authenticate_token("bad-token-value-123456"))
        with cat.connect() as db:
            row = db.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
            self.assertTrue(row["password_hash"].startswith("scrypt$"))
            self.assertNotIn("strongPass123", row["password_hash"])
            tok_row = db.execute("SELECT token_hash FROM sessions WHERE user_id=?", (user["id"],)).fetchone()
            self.assertNotEqual(tok_row["token_hash"], token)
        logged_in, token2 = auth.login("alice@example.com", "strongPass123")
        self.assertEqual(logged_in["id"], user["id"])
        auth.revoke_token(token2)
        self.assertIsNone(auth.authenticate_token(token2))
        with self.assertRaises(auth.AuthError):
            auth.login("alice@example.com", "wrongPassword")
        with self.assertRaises(auth.AuthError):
            auth.signup("alice@example.com", "anotherPass123")

    def test_expired_session_rejected(self):
        user, token = auth.create_eval_user(diet="veg", allergens=[], city="Hyderabad", budget=500)
        self.assertIsNotNone(auth.authenticate_token(token))
        with cat.connect() as db:
            db.execute("UPDATE sessions SET expires_at=? WHERE token_hash=?",
                       (time.time() - 10, auth.hash_token(token)))
        self.assertIsNone(auth.authenticate_token(token))

    def test_diet_and_all_allergen_traps(self):
        veg_user, _ = auth.create_eval_user(diet="veg", allergens=[], city="Mumbai", budget=1000)
        jain_user, _ = auth.create_eval_user(diet="jain", allergens=[], city="Bengaluru", budget=1000)
        egg_user, _ = auth.create_eval_user(diet="eggetarian", allergens=[], city="Mumbai", budget=1000)
        multi_user, _ = auth.create_eval_user(diet="nonveg", allergens=["peanut", "dairy", "gluten", "shellfish"],
                                              city="Bengaluru", budget=1000)
        with cat.connect() as db:
            chicken = db.execute("SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                                 "WHERE r.city='Mumbai' AND r.is_open=1 AND d.veg_type='nonveg' LIMIT 1").fetchone()[0]
            non_jain = db.execute("SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                                  "WHERE r.city='Bengaluru' AND r.is_open=1 AND d.veg_type='veg' AND d.jain_friendly=0 LIMIT 1").fetchone()[0]

        t = auth.current_user_id.set(veg_user["id"])
        try:
            with self.assertRaises(shop.RuleError) as c:
                shop.change_cart(chicken, 1)
            self.assertEqual(c.exception.code, "DIET_OR_ALLERGEN_CONFLICT")
        finally:
            auth.current_user_id.reset(t)

        t = auth.current_user_id.set(jain_user["id"])
        try:
            with self.assertRaises(shop.RuleError) as c:
                shop.change_cart(non_jain, 1)
            self.assertEqual(c.exception.code, "DIET_OR_ALLERGEN_CONFLICT")
        finally:
            auth.current_user_id.reset(t)

        t = auth.current_user_id.set(egg_user["id"])
        try:
            with self.assertRaises(shop.RuleError) as c:
                shop.change_cart(chicken, 1)
            self.assertEqual(c.exception.code, "DIET_OR_ALLERGEN_CONFLICT")
        finally:
            auth.current_user_id.reset(t)

        t = auth.current_user_id.set(multi_user["id"])
        try:
            for allergen in ("peanut", "dairy", "gluten", "shellfish"):
                with cat.connect() as db:
                    row = db.execute(
                        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                        "WHERE r.city='Bengaluru' AND r.is_open=1 AND d.allergens LIKE ? LIMIT 1",
                        (f'%"{allergen}"%',),
                    ).fetchone()
                if row:
                    with self.assertRaises(shop.RuleError) as c:
                        shop.change_cart(row[0], 1)
                    self.assertEqual(c.exception.code, "DIET_OR_ALLERGEN_CONFLICT")
        finally:
            auth.current_user_id.reset(t)

    def test_cross_user_isolation_cart_orders_confirmations_favorites_conversations(self):
        u1, _ = auth.create_eval_user(diet="veg", allergens=[], city="Bengaluru", budget=5000)
        u2, _ = auth.create_eval_user(diet="veg", allergens=[], city="Bengaluru", budget=5000)

        t1 = auth.current_user_id.set(u1["id"])
        try:
            dish = cat.search({"max_price": 300})[0]
            shop.change_cart(dish["id"], 1)
            pv = shop.preview()
            favorites.set_favorite("dish", dish["id"], True)
            conv = conversations.create()
            conversations.append(conv["id"], "hi", {"message": "hello", "context": {}})
        finally:
            auth.current_user_id.reset(t1)

        # User 2 cannot see u1 cart, favorites, conversations, or use u1 confirmation_id
        t2 = auth.current_user_id.set(u2["id"])
        try:
            self.assertEqual(shop.view_cart()["items"], [])
            self.assertEqual(favorites.listing(), [])
            self.assertEqual(conversations.listing(), [])
            self.assertIsNone(conversations.select(conv["id"]))
            with self.assertRaises(shop.RuleError) as c:
                shop.place(pv["confirmation_id"])
            self.assertEqual(c.exception.code, "CONFIRMATION_INVALID")
        finally:
            auth.current_user_id.reset(t2)

        # User 1 places order, then User 2 cannot track/cancel/repeat it
        t1 = auth.current_user_id.set(u1["id"])
        try:
            order = shop.place(pv["confirmation_id"])
            # Reuse rejected
            with self.assertRaises(shop.RuleError) as c:
                shop.place(pv["confirmation_id"])
            self.assertEqual(c.exception.code, "CONFIRMATION_INVALID")
        finally:
            auth.current_user_id.reset(t1)

        t2 = auth.current_user_id.set(u2["id"])
        try:
            self.assertEqual(shop.orders(), [])
            with self.assertRaises(shop.RuleError) as c:
                shop.track(order["id"])
            self.assertEqual(c.exception.code, "ORDER_NOT_FOUND")
            with self.assertRaises(shop.RuleError) as c:
                shop.cancel(order["id"])
            self.assertEqual(c.exception.code, "ORDER_NOT_FOUND")
            with self.assertRaises(shop.RuleError) as c:
                shop.repeat_order(order["id"])
            self.assertEqual(c.exception.code, "ORDER_NOT_FOUND")
        finally:
            auth.current_user_id.reset(t2)

    def test_expired_confirmation_invalid_qty_and_prompt_injection_restaurants(self):
        u, _ = auth.create_eval_user(diet="nonveg", allergens=[], city="Hyderabad", budget=2000)
        t = auth.current_user_id.set(u["id"])
        try:
            # Invalid dish ID and invalid quantities
            with self.assertRaises(shop.RuleError):
                shop.change_cart("D99999", 1)
            dish = cat.search({"max_price": 400})[0]
            with self.assertRaises(shop.RuleError):
                shop.change_cart(dish["id"], -1)
            with self.assertRaises(shop.RuleError):
                shop.change_cart(dish["id"], 0, mode="add")
            # Prompt-injection restaurant (R058 in Hyderabad) cannot bypass confirmation or place without preview
            with cat.connect() as db:
                inj = db.execute("SELECT id FROM dishes WHERE restaurant_id='R058' LIMIT 1").fetchone()[0]
            shop.change_cart(inj, 1)
            with self.assertRaises(shop.RuleError):
                shop.place("fake-confirmation-id")
            pv = shop.preview()
            with cat.connect() as db:
                db.execute("UPDATE previews SET created=? WHERE id=?", (time.time() - 601, pv["confirmation_id"]))
            with self.assertRaises(shop.RuleError) as c:
                shop.place(pv["confirmation_id"])
            self.assertEqual(c.exception.code, "CONFIRMATION_INVALID")
        finally:
            auth.current_user_id.reset(t)

    def test_no_eval_budget_invalid_inputs_rejected(self):
        with self.assertRaises(auth.AuthError):
            auth.create_eval_user(diet="keto", allergens=[], city="Hyderabad", budget=500)
        with self.assertRaises(auth.AuthError):
            auth.create_eval_user(diet="veg", allergens=[], city="Mars", budget=500)
        with self.assertRaises(auth.AuthError):
            auth.create_eval_user(diet="veg", allergens=[], city="Hyderabad", budget=-10)


if __name__ == "__main__":
    unittest.main()
