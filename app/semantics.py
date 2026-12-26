"""Derived food concepts. Labels describe dish names, never restaurant names."""
import re

# Curated aliases describe the named dish. They do not assert ingredients or nutrition.
# Categories and meal suggestions are retrieval labels rather than source attributes.
FOODS = {
    "Aloo Paratha": ("bread main", "stuffed flatbread", "breakfast lunch dinner"),
    "Bhel Puri": ("snack crunchy", "Indian street snack", "snack"),
    "Butter Chicken": ("curry main comfort", "chicken curry", "lunch dinner"),
    "Chettinad Chicken": ("curry main", "Chettinad chicken curry", "lunch dinner"),
    "Chicken Kathi Roll": ("roll snack main", "chicken wrap", "lunch dinner snack"),
    "Chilli Paneer": ("main snack", "chilli paneer dish", "lunch dinner snack"),
    "Chocolate Brownie": ("dessert sweet", "chocolate dessert brownie", "dessert"),
    "Chole Bhature": ("main bread", "chickpea bhature meal", "breakfast lunch dinner"),
    "Crab Masala": ("curry main", "crab masala curry", "lunch dinner"),
    "Dabeli": ("snack", "Indian street snack", "snack"),
    "Dal Makhani": ("curry main comfort", "lentil dal", "lunch dinner"),
    "Egg Biryani": ("rice main", "egg biryani rice", "lunch dinner"),
    "Egg Fried Rice": ("rice main", "egg fried rice", "lunch dinner"),
    "Fish Fry": ("snack main", "fried fish", "lunch dinner"),
    "Fruit Custard": ("dessert sweet", "fruit dessert custard", "dessert"),
    "Grilled Chicken Bowl": ("main bowl", "grilled chicken meal", "lunch dinner"),
    "Gulab Jamun": ("dessert sweet", "Indian sweet mithai gulab jamun", "dessert"),
    "Hyderabadi Chicken Biryani": ("rice main", "Hyderabadi chicken biryani rice", "lunch dinner"),
    "Idli Sambar": ("breakfast main light", "idli sambar South Indian meal", "breakfast lunch"),
    "Jeera Rice": ("rice main", "jeera rice", "lunch dinner"),
    "Kadai Paneer": ("curry main", "paneer curry", "lunch dinner"),
    "Kung Pao Chicken": ("main", "Chinese chicken dish", "lunch dinner"),
    "Lemon Rice": ("rice main light", "lemon rice", "breakfast lunch dinner"),
    "Masala Dosa": ("breakfast main", "South Indian dosa", "breakfast lunch"),
    "Medu Vada": ("snack crunchy breakfast", "South Indian vada", "breakfast snack"),
    "Millet Khichdi": ("main rice light comfort", "millet khichdi", "lunch dinner"),
    "Mutton Biryani": ("rice main", "mutton biryani rice", "lunch dinner"),
    "Mysore Masala Dosa": ("breakfast main", "Mysore dosa South Indian", "breakfast lunch"),
    "Paneer Biryani": ("rice main", "paneer biryani rice", "lunch dinner"),
    "Paneer Butter Masala": ("curry main", "paneer curry", "lunch dinner"),
    "Paneer Tikka Salad": ("salad light main refreshing", "paneer salad", "lunch dinner"),
    "Pani Puri": ("snack crunchy", "golgappa pani puri street snack", "snack"),
    "Pav Bhaji": ("main snack comfort", "pav bhaji street food", "lunch dinner snack"),
    "Peanut Chikki": ("dessert sweet crunchy snack", "peanut chikki sweet mithai", "dessert snack"),
    "Prawn Curry": ("curry main", "prawn curry", "lunch dinner"),
    "Quinoa Salad": ("salad light main refreshing", "quinoa salad", "lunch dinner"),
    "Rava Upma": ("breakfast main light", "rava upma South Indian", "breakfast lunch"),
    "Rasmalai": ("dessert sweet", "Indian sweet mithai rasmalai", "dessert"),
    "Rogan Josh": ("curry main comfort", "rogan josh curry", "lunch dinner"),
    "Schezwan Fried Rice": ("rice main", "Schezwan fried rice", "lunch dinner"),
    "Sprouts Chaat": ("salad light snack refreshing", "sprouts chaat", "lunch snack"),
    "Vada Pav": ("snack crunchy", "Indian street snack", "breakfast snack"),
    "Veg Dum Biryani": ("rice main", "vegetable biryani rice", "lunch dinner"),
    "Veg Hakka Noodles": ("noodles main", "vegetable Hakka noodles", "lunch dinner"),
    "Veg Manchurian": ("main snack", "vegetable Manchurian", "lunch dinner snack"),
    "Veg Thali (Coastal)": ("main thali", "vegetarian thali coastal meal", "lunch dinner"),
}
SUFFIX = re.compile(r"\s+\((?:regular|large|combo|special)\)$", re.I)
FOOD_LOOKUP = {name.casefold(): (name, *data) for name, data in FOODS.items()}


def base_name(name):
    return SUFFIX.sub("", name.strip())


def food_metadata(name):
    base = base_name(name)
    entry = FOOD_LOOKUP.get(base.casefold())
    if not entry:
        return {"base_name": base, "categories": [], "aliases": [], "flavour": "unknown", "meal_types": []}
    _, labels, aliases, meals = entry
    labels = labels.split()
    flavour = "sweet" if "sweet" in labels else "savoury"
    return {"base_name": base, "categories": labels, "aliases": aliases.split(" | "),
            "flavour": flavour, "meal_types": meals.split()}


def categories(name, cuisine=""):
    return sorted(food_metadata(name)["categories"])


def craving(text):
    t = text.lower()
    for label, pattern in (("dessert", r"\b(sweet|desserts?|meetha|mithai)\b"),
                           ("salad", r"\b(healthy|light|salad|refreshing)\b"),
                           ("snack", r"\b(snacks?|crunchy|crispy|bites)\b"),
                           ("rice", r"\b(rice|biryani|biryanis|khichdi)\b"),
                           ("noodles", r"\b(noodles|noodle)\b"),
                           ("main", r"\b(filling|dinner|lunch|meal)\b")):
        if re.search(pattern, t):
            return label
    return None
