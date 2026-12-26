"""Derived food labels. The source catalogue remains unchanged."""
import re

LABELS = {
    "dessert": ("gulab jamun", "rasmalai", "brownie", "custard", "chikki"),
    "beverage": ("lassi", "juice", "shake", "tea", "coffee"),
    "snack": ("vada", "puri", "dabeli", "bhel", "chaat", "sambar", "manchurian", "fry"),
    "breakfast": ("dosa", "idli", "upma", "vada", "paratha"),
    "rice": ("biryani", "rice", "khichdi"),
    "curry": ("curry", "masala", "dal", "josh", "butter chicken", "pao bhaji", "pav bhaji"),
    "bread": ("paratha", "bhature", "dosa"),
    "noodles": ("noodles",),
    "salad": ("salad", "sprouts", "quinoa"),
    "cold": ("lassi", "juice", "shake", "custard", "rasmalai"),
    "main": ("biryani", "rice", "curry", "masala", "dal", "josh", "chicken", "thali",
             "noodles", "khichdi", "paratha", "bhature", "pav bhaji", "roll", "bowl"),
}


def categories(name, cuisine=""):
    n = name.lower()
    labels = {label for label, terms in LABELS.items() if any(term in n for term in terms)}
    if cuisine == "Desserts":
        labels.add("dessert")
    return sorted(labels)


def craving(text):
    t = text.lower()
    patterns = (
        ("dessert", r"\b(sweet|sweets|desserts?|meetha|mithai)\b"),
        ("beverage", r"\b(drink|beverage|juice|shake|lassi)\b"),
        ("cold", r"\b(cold|chilled)\b"),
        ("salad", r"\b(healthy|light|salad|refreshing)\b"),
        ("snack", r"\b(snacks?|crunchy|crispy|bites)\b"),
        ("rice", r"\b(rice|biryani|biryanis|khichdi)\b"),
        ("noodles", r"\b(noodles|noodle)\b"),
        ("main", r"\b(filling|dinner|lunch|meal)\b"),
    )
    return next((label for label, pattern in patterns if re.search(pattern, t)), None)
