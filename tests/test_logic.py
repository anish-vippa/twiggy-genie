import unittest

from app.assistant import interpret, local_reply
from app.catalogue import canonical, compatible, eta


class InterpretationTests(unittest.TestCase):
    def test_combined_request(self):
        f = interpret("spicy vegetarian food under ₹300 within 30 minutes, no peanuts")
        self.assertEqual(f["max_price"], 300)
        self.assertEqual(f["max_eta"], 30)
        self.assertEqual(f["min_spice"], 4)
        self.assertEqual(f["diet"], "veg")
        self.assertIn("peanut", f["exclude"])

    def test_hinglish_budget(self):
        f = interpret("tez khaana 300 ke andar bina peanuts")
        self.assertEqual(f["max_price"], 300)
        self.assertIn("peanut", f["exclude"])

    def test_clarify_quantity_without_context(self):
        self.assertIn("?", local_reply("Make it two", defer_search=True)["message"])

    def test_jain_uses_authoritative_field(self):
        p = {"diet": "jain", "allergens": []}
        d = {"veg_type": "veg", "jain_friendly": False, "allergens": []}
        self.assertFalse(compatible(d, p))
        self.assertTrue(compatible({**d, "jain_friendly": True}, p))

    def test_alias(self):
        self.assertEqual(canonical("Peanuts"), "peanut")

    def test_missing_coordinates(self):
        self.assertEqual(eta(None, None, "Pune", 12), 17)
