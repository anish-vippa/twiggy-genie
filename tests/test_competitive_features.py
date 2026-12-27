import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import auth
from app import catalogue as cat
from app import commerce as shop
from app import conversations, favorites, groups, metrics
from app import retrieval as ret


class CompetitiveFeatureTests(unittest.TestCase):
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
        metrics.initialize()
        groups.initialize()

    def test_collaborative_group_ordering_and_participant_safety(self):
        host, _ = auth.create_eval_user(diet="veg", allergens=[], city="Bengaluru", budget=1000, name="Host")
        friend, _ = auth.create_eval_user(diet="veg", allergens=["dairy"], city="Bengaluru", budget=500, name="Friend")

        grp = groups.create_group(host, "Team Lunch", budget=1200)
        groups.join_group(grp["id"], friend, name="Friend", diet="veg", allergens=["dairy"])

        # Friend with dairy allergy cannot add a dairy dish
        with cat.connect() as db:
            dairy_dish = db.execute(
                "SELECT d.id, d.restaurant_id FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                "WHERE r.city='Bengaluru' AND r.is_open=1 AND d.veg_type='veg' AND d.allergens LIKE '%dairy%' LIMIT 1"
            ).fetchone()
            safe_dish = db.execute(
                "SELECT d.id, d.price FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                "WHERE r.city='Bengaluru' AND r.is_open=1 AND d.veg_type='veg' AND d.allergens NOT LIKE '%dairy%' "
                "AND d.price <= 400 LIMIT 1"
            ).fetchone()
        with self.assertRaises(shop.RuleError) as c:
            groups.add_group_item(grp["id"], friend, dairy_dish["id"], 1)
        self.assertEqual(c.exception.code, "DIET_OR_ALLERGEN_CONFLICT")

        # Friend adds safe dish; non-host cannot checkout
        updated = groups.add_group_item(grp["id"], friend, safe_dish["id"], 1)
        self.assertEqual(updated["total"], safe_dish["price"])
        self.assertEqual(updated["equal_split"], round(safe_dish["price"] / 2, 2))
        with self.assertRaises(shop.RuleError) as c2:
            groups.checkout_group(grp["id"], friend)
        self.assertEqual(c2.exception.code, "FORBIDDEN")

        # Host checkout returns a preview requiring explicit confirmation
        pv = groups.checkout_group(grp["id"], host)
        self.assertIn("confirmation_id", pv)
        self.assertEqual(pv["total"], safe_dish["price"])

    def test_coupons_scheduled_orders_and_delivery_map_fields(self):
        u, _ = auth.create_eval_user(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
        tok = auth.current_user_id.set(u["id"])
        try:
            d = cat.search({"min_price": 260, "max_price": 450})[0]
            shop.change_cart(d["id"], 1)
            pv = shop.preview(coupon_code="TWIGGY50", scheduled_for="2026-12-28T19:30")
            self.assertEqual(pv["discount"], 50)
            self.assertEqual(pv["total"], d["price"] - 50)
            self.assertEqual(pv["scheduled_for"], "2026-12-28T19:30")
            order = shop.place(pv["confirmation_id"])
            self.assertEqual(order["total"], d["price"] - 50)
            self.assertIsNotNone(order["restaurant_lat"])
            self.assertIsNotNone(order["delivery_lat"])
            self.assertIn("rider_progress", order)
            self.assertIn("estimated_remaining_minutes", order)
            with self.assertRaises(shop.RuleError) as bad_c:
                shop.change_cart(d["id"], 1)
                shop.preview(coupon_code="NOPE99")
            self.assertEqual(bad_c.exception.code, "INVALID_COUPON")
        finally:
            auth.current_user_id.reset(tok)

    def test_explainable_reasons_smart_alternatives_and_metrics(self):
        p = {"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500}
        rows = ret.search_dishes("Rasmalai under 500", p=p, limit=3)
        self.assertTrue(rows)
        self.assertTrue(rows[0]["reasons"])
        self.assertTrue(any("budget" in r.lower() for r in rows[0]["reasons"]))

        alts = ret.smart_alternatives("Rasmalai under 50", max_price=50, p=p)
        self.assertIn("cheapest_safe", alts)
        self.assertIn("fastest_safe", alts)
        self.assertGreater(alts["extra_budget_needed"], 0)

        metrics.record("llm_turn", latency_ms=1200, tool_calls=2, model_requests=3, input_tokens=500, output_tokens=50)
        metrics.record("guardrail_block", "BUDGET_EXCEEDED")
        s = metrics.summary()
        self.assertEqual(s["live"]["llm_requests"], 3)
        self.assertEqual(s["live"]["guardrails"]["budget_violations_prevented"], 1)
        self.assertTrue(s["historical_evaluation"]["available"])


if __name__ == "__main__":
    unittest.main()
