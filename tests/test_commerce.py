import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import catalogue as cat
from app import commerce as shop
from app.assistant import local_reply


class CommerceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=cat.ROOT / "data")
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name)
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(cat.DATA / name, path / name)
        self.data_patch = patch.object(cat, "DATA", path)
        self.db_patch = patch.object(cat, "DB", path / "test.sqlite3")
        self.data_patch.start()
        self.db_patch.start()
        self.addCleanup(self.data_patch.stop)
        self.addCleanup(self.db_patch.stop)
        cat.seed()

    def test_seed_is_repeatable(self):
        cat.seed()
        with cat.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM restaurants").fetchone()[0], 120)
            self.assertEqual(db.execute("SELECT count(*) FROM dishes").fetchone()[0], 3000)
            self.assertIsNotNone(db.execute("SELECT id FROM dishes WHERE id='D0001'").fetchone())

    def test_search_combines_constraints(self):
        results = cat.search({"min_spice": 4, "max_price": 300, "max_eta": 40, "limit": 100})
        self.assertTrue(results)
        for d in results:
            self.assertEqual(d["veg_type"], "veg")
            self.assertNotIn("peanut", d["allergens"])
            self.assertLessEqual(d["price"], 300)
            self.assertLessEqual(d["eta"], 40)
            self.assertGreaterEqual(d["spice_level"], 4)
            self.assertTrue(d["is_open"])

    def test_jain_filter(self):
        results = cat.search({"diet": "jain", "limit": 100})
        self.assertTrue(results)
        self.assertTrue(all(d["jain_friendly"] and d["veg_type"] == "veg" for d in results))

    def test_multiword_dish_search_uses_dish_name(self):
        results = cat.search({"query": "chicken biryani"}, {"city": "Mumbai", "diet": "nonveg",
                                                           "allergens": [], "budget": 1000})
        self.assertTrue(results)
        self.assertTrue(all("chicken" in d["name"].lower() and "biryani" in d["name"].lower() for d in results))

    def test_sweet_requests_return_only_desserts(self):
        for text in ("I want something sweet", "Dessert under ₹150", "Something sweet without dairy",
                     "Something sweet without peanuts"):
            with self.subTest(text=text):
                filters = local_reply(text, defer_search=True)["filters"]
                rows = cat.search(filters, {"city": "Bengaluru", "diet": "nonveg",
                                            "allergens": [], "budget": 500})
                self.assertTrue(rows)
                self.assertTrue(all("dessert" in d["categories"] for d in rows))
                if "max_price" in filters:
                    self.assertTrue(all(d["price"] <= filters["max_price"] for d in rows))
                if filters.get("exclude"):
                    self.assertTrue(all(not set(d["allergens"]) & set(filters["exclude"]) for d in rows))

    def test_category_pagination(self):
        first = cat.search({"category": "dessert", "limit": 2})
        second = cat.search({"category": "dessert", "limit": 2, "offset": 2})
        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 2)
        self.assertFalse({d["id"] for d in first} & {d["id"] for d in second})
        self.assertTrue(all("dessert" in d["categories"] for d in first + second))

    def test_contextual_followups(self):
        first = local_reply("Something sweet", defer_search=True)["filters"]
        ctx = {"filters": first, "ids": ["D0001", "D0002"], "prices": [120, 150]}
        cheaper = local_reply("Something cheaper", defer_search=True, context=ctx)["filters"]
        self.assertEqual(cheaper["category"], "dessert")
        self.assertEqual(cheaper["max_price"], 119)
        dairy = local_reply("Without dairy", defer_search=True, context=ctx)["filters"]
        self.assertEqual(dairy["category"], "dessert")
        self.assertIn("dairy", dairy["exclude"])
        selected = local_reply("Add the second one", defer_search=True, context=ctx)
        self.assertEqual(selected["arguments"]["dish_id"], "D0002")
        self.assertEqual(local_reply("Order it", defer_search=True)["action"], "preview_order")

    def test_cart_preview_order_and_cancel(self):
        d = cat.search({"max_price": 200})[0]
        cart = shop.change_cart(d["id"], 1)
        self.assertEqual(cart["total"], d["price"])
        p = shop.preview()
        order = shop.place(p["confirmation_id"])
        self.assertEqual(order["status"], "PLACED")
        self.assertEqual(shop.view_cart()["total"], 0)
        self.assertEqual(shop.cancel(order["id"])["status"], "Cancelled")

    def test_budget_and_quantity(self):
        d = cat.search({"max_price": 200})[0]
        shop.change_cart(d["id"], 1)
        with self.assertRaises(shop.RuleError):
            shop.change_cart(d["id"], 20, "set")
        self.assertEqual(shop.view_cart()["total"], d["price"])

    def test_requested_cart_ceiling(self):
        d = cat.search({"max_price": 200})[0]
        with self.assertRaises(shop.RuleError):
            shop.change_cart(d["id"], 2, max_total=d["price"])
        self.assertEqual(shop.view_cart()["total"], 0)

    def test_profile_change_rechecks_cart(self):
        d = cat.search({"max_price": 200})[0]
        shop.change_cart(d["id"], 1)
        p = cat.profile()
        p["budget"] = 1
        shop.save_profile(p)
        with self.assertRaises(shop.RuleError):
            shop.preview()

    def test_changed_cart_requires_new_preview(self):
        d = cat.search({"max_price": 100})[0]
        shop.change_cart(d["id"], 1)
        p = shop.preview()
        shop.change_cart(d["id"], 2, "set")
        with self.assertRaises(shop.RuleError):
            shop.place(p["confirmation_id"])

    def test_request_budget_applies_to_cart(self):
        d = cat.search({"max_price": 200})[0]
        shop.set_request_rules({"max_price": d["price"]})
        shop.change_cart(d["id"], 1)
        with self.assertRaises(shop.RuleError):
            shop.change_cart(d["id"], 2, "set")

    def test_closed_restaurant(self):
        with cat.connect() as db:
            d = db.execute("SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE r.is_open=0 AND r.city=? LIMIT 1",
                           (cat.profile()["city"],)).fetchone()
        self.assertIsNotNone(d)
        with self.assertRaises(shop.RuleError):
            shop.change_cart(d[0], 1)

    def test_eta(self):
        a, b = cat.CITIES["Bengaluru"]
        self.assertEqual(cat.eta(a, b, "Bengaluru", 12), 17)


if __name__ == "__main__":
    unittest.main()
