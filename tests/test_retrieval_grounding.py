import unittest

from app.genie import complete_selected_names
from app.retrieval import name_match, normalize, query_constraints
from app.semantics import FOODS, food_metadata


class RetrievalGroundingTests(unittest.TestCase):
    def test_exact_and_fuzzy_name_matching(self):
        self.assertEqual(name_match(normalize("I want rasmalai under 500"), FOODS), ("Rasmalai", 1.0, True))
        name, _, exact = name_match(normalize("rasmalay under 500"), FOODS)
        self.assertEqual(name, "Rasmalai")
        self.assertFalse(exact)

    def test_restaurant_cuisine_does_not_label_a_dish_sweet(self):
        self.assertNotIn("dessert", food_metadata("Fish Fry")["categories"])
        self.assertIn("dessert", food_metadata("Rasmalai (Large)")["categories"])

    def test_time_and_allergen_parsing(self):
        self.assertIsNone(query_constraints("within 30 minutes")[3])
        self.assertEqual(query_constraints("dairy-free desserts")[2], {"dairy"})
        self.assertEqual(query_constraints("Desserts without dairy and peanuts")[2], {"dairy", "peanut"})

    def test_response_names_follow_selected_cards(self):
        items = [{"name": "Rasmalai (Large)", "price": 124}, {"name": "Fruit Custard", "price": 156}]
        message = complete_selected_names("Try Fish Fry. Would you like to order?", items)
        self.assertNotIn("Fish Fry", message)
        self.assertIn("Rasmalai", message)
        self.assertIn("Fruit Custard", message)
        self.assertLess(message.index("Rasmalai"), message.index("Fruit Custard"))


if __name__ == "__main__":
    unittest.main()
