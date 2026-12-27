import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import catalogue as cat
from app import commerce as shop
from app import favorites as favs
from app import genie
from app import retrieval as ret
from app import suggestions as sug


class FeatureRegressionTests(unittest.TestCase):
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
        favs.initialize()

    def test_desserts_never_return_seafood_from_sweet_named_restaurants(self):
        for city in ("Hyderabad", "Mumbai", "Chennai"):
            p = {"city": city, "diet": "nonveg", "allergens": [], "budget": 1000}
            for query in ("I want something sweet", "Rasmalai under 500", "Suggest a dessert under 500"):
                rows = ret.search_dishes(query, p=p, limit=5)
                self.assertEqual(rows, [], f"Expected no desserts for {query!r} in {city}")
                reason = ret.explain_empty_search(query, p=p)
                self.assertIn(city, reason)
                self.assertIn("Bengaluru", reason)
        p_blr = {"city": "Bengaluru", "diet": "nonveg", "allergens": [], "budget": 500}
        rows = ret.search_dishes("Rasmalai under 500", p=p_blr, limit=5)
        self.assertTrue(rows)
        self.assertTrue(all(d["base_name"] == "Rasmalai" and d["price"] <= 500 for d in rows))

    def test_spicy_seafood_and_filler_words(self):
        p = {"city": "Mumbai", "diet": "nonveg", "allergens": [], "budget": 1000}
        spicy = ret.search_dishes("Something spicy under 300", p=p, limit=5)
        self.assertTrue(spicy)
        self.assertTrue(all(d["spice_level"] >= 3 and d["price"] <= 300 for d in spicy))
        ratings = [d["rating"] for d in spicy]
        self.assertEqual(ratings, sorted(ratings, reverse=True))
        spicy_cart = ret.search_dishes("Add something spicy to my cart", p=p, limit=5)
        self.assertTrue(spicy_cart)
        self.assertTrue(all(d["spice_level"] >= 3 for d in spicy_cart))
        seafood = ret.search_dishes("Best seafood under 500", p=p, limit=5)
        self.assertTrue(seafood)
        self.assertTrue(all("seafood" in d["categories"] and d["price"] <= 500 for d in seafood))
        self.assertTrue(all("Veg Thali" not in d["name"] for d in seafood))

    def test_structured_cart_errors_and_details(self):
        p = shop.save_profile({"name": "Tester", "city": "Mumbai", "diet": "nonveg",
                               "allergens": ["dairy"], "budget": 500, "language": "English"})
        self.assertEqual(p["city"], "Mumbai")
        prawn = ret.search_dishes("Prawn Curry", city="Mumbai", max_price=500, limit=1)[0]
        shop.change_cart(prawn["id"], 1)
        # Same restaurant, budget exceeded
        with cat.connect() as db:
            other_same = db.execute(
                "SELECT id, price FROM dishes WHERE restaurant_id=? AND id!=? ORDER BY price DESC LIMIT 1",
                (prawn["restaurant_id"], prawn["id"]),
            ).fetchone()
        if prawn["price"] + other_same["price"] > 500:
            with self.assertRaises(shop.RuleError) as ctx:
                shop.change_cart(other_same["id"], 1)
            self.assertEqual(ctx.exception.code, "BUDGET_EXCEEDED")
            self.assertEqual(ctx.exception.details["cart_total"], prawn["price"])
            self.assertEqual(ctx.exception.details["budget"], 500)
        # Different restaurant conflict
        with cat.connect() as db:
            other_rest = db.execute(
                "SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                "WHERE r.city='Mumbai' AND r.is_open=1 AND r.id!=? AND d.allergens NOT LIKE '%dairy%' LIMIT 1",
                (prawn["restaurant_id"],),
            ).fetchone()
        with self.assertRaises(shop.RuleError) as ctx:
            shop.change_cart(other_rest["id"], 1)
        self.assertEqual(ctx.exception.code, "CART_CONFLICT")
        self.assertIn("cart_restaurant", ctx.exception.details)
        self.assertIn("requested_restaurant", ctx.exception.details)

        # Allergen conflict
        with cat.connect() as db:
            dairy_dish = db.execute(
                "SELECT d.id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                "WHERE r.city='Mumbai' AND r.is_open=1 AND d.allergens LIKE '%dairy%' LIMIT 1"
            ).fetchone()
        with self.assertRaises(shop.RuleError) as ctx:
            shop.change_cart(dairy_dish["id"], 1)
        self.assertEqual(ctx.exception.code, "DIET_OR_ALLERGEN_CONFLICT")
        self.assertIn("dairy", ctx.exception.details["allergens"])

    def test_repeat_order_validation_and_high_value_guard(self):
        shop.save_profile({"name": "Tester", "city": "Bengaluru", "diet": "nonveg",
                           "allergens": [], "budget": 5000, "language": "English"})
        dish = cat.search({"max_price": 400})[0]
        shop.change_cart(dish["id"], 1)
        pv = shop.preview()
        order = shop.place(pv["confirmation_id"])
        # Repeat succeeds when eligible
        rep = shop.repeat_order(order["id"])
        self.assertEqual(rep["cart"]["total"], dish["price"])
        # Repeat fails atomically if profile now conflicts
        shop.clear_cart()
        shop.save_profile({"name": "Tester", "city": "Hyderabad", "diet": "nonveg",
                           "allergens": [], "budget": 5000, "language": "English"})
        with self.assertRaises(shop.RuleError) as ctx:
            shop.repeat_order(order["id"])
        self.assertEqual(ctx.exception.code, "CITY_CONFLICT")
        self.assertEqual(shop.view_cart()["total"], 0)
        # High-value (> 2000) order requires additional_confirmation
        expensive = cat.search({"min_price": 250, "limit": 10})
        if expensive:
            target = max(expensive, key=lambda d: d["price"])
            qty = min(20, (2100 // target["price"]) + 1)
            if target["price"] * qty > 2000:
                shop.change_cart(target["id"], qty)
                hpv = shop.preview()
                self.assertTrue(hpv["additional_confirmation"])
                with self.assertRaises(shop.RuleError) as ctx:
                    shop.place(hpv["confirmation_id"], additional_confirmation=False)
                self.assertEqual(ctx.exception.code, "CONFIRMATION_REQUIRED")
                placed = shop.place(hpv["confirmation_id"], additional_confirmation=True)
                self.assertEqual(placed["status"], "PLACED")

    def test_autocomplete_suggestions(self):
        shop.save_profile({"name": "Tester", "city": "Mumbai", "diet": "nonveg",
                           "allergens": [], "budget": 1000, "language": "English"})
        bir = sug.suggest("bir")
        self.assertTrue(any(x["type"] == "dish" and "biryani" in x["label"].lower() for x in bir))
        self.assertTrue(any(x["type"] == "restaurant" for x in bir))
        pan = sug.suggest("pan")
        self.assertTrue(any(x["type"] == "dish" and "paneer" in x["label"].lower() for x in pan))
        pra = sug.suggest("pra")
        self.assertTrue(any(x["type"] == "dish" and "prawn" in x["label"].lower() for x in pra))
        # Exact/prefix before fuzzy
        exact_res = sug.suggest("biryani")
        self.assertEqual(exact_res[0]["type"], "cuisine")
        name_res = sug.suggest("masala cafe")
        self.assertTrue(any(x["type"] == "restaurant" and x["label"] == "Masala Cafe 68" for x in name_res))
        fuzzy_res = sug.suggest("paneer")
        self.assertTrue(fuzzy_res)
        # Empty query returns []
        self.assertEqual(sug.suggest("   "), [])

    def test_favorites_persistence_dedup_availability_and_user_isolation(self):
        shop.save_profile({"name": "UserA", "city": "Bengaluru", "diet": "veg",
                           "allergens": [], "budget": 500, "language": "English"})
        dish = cat.search({"limit": 1})[0]
        rest_id = dish["restaurant_id"]
        favs.set_favorite("dish", dish["id"], True)
        favs.set_favorite("dish", dish["id"], True)  # duplicate ignored
        favs.set_favorite("restaurant", rest_id, True)
        listing = favs.listing()
        self.assertEqual(len(listing), 2)
        self.assertTrue(all(x["available"] for x in listing))
        # Change city -> saved items persist but show unavailable
        shop.save_profile({"name": "UserA", "city": "Mumbai", "diet": "veg",
                           "allergens": [], "budget": 500, "language": "English"})
        listing2 = favs.listing()
        self.assertEqual(len(listing2), 2)
        self.assertTrue(all(not x["available"] for x in listing2))
        # User isolation via profile_id
        with cat.connect() as db:
            db.execute("INSERT INTO favorites VALUES (?,?,?)", ("other-user-id", "dish", dish["id"]))
        favs.set_favorite("dish", dish["id"], False)
        self.assertEqual([x["id"] for x in favs.listing()], [rest_id])
        with cat.connect() as db:
            other_rows = db.execute("SELECT item_id FROM favorites WHERE profile_id=?", ("other-user-id",)).fetchall()
        self.assertEqual([r["item_id"] for r in other_rows], [dish["id"]])

    def test_conversation_contents_exposes_manual_cart_and_focus(self):
        dish = cat.search({"max_price": 200})[0]
        shop.change_cart(dish["id"], 2)
        c = genie.conversation_contents("Make it three", {}, None)
        payload = c[-1].parts[0].text
        self.assertIn(dish["id"], payload)
        self.assertIn("current_cart", payload)
        self.assertIn(dish["name"], payload)

        # With recommendations focus, last_dish must not silently bind to an older cart item
        c2 = genie.conversation_contents("Make it two", {"focus": {"kind": "recommendations"}}, dish["id"])
        self.assertIn('"last_dish": null', c2[-1].parts[0].text)


if __name__ == "__main__":
    unittest.main()
