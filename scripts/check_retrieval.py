"""Evaluate the local dish index across cities and profiles without calling Gemini."""
import json
from pathlib import Path

from app.catalogue import CITIES, DATA, compatible
from app.retrieval import search_dishes
from app.semantics import food_metadata

CASES = [
    ("Rasmalai under 500", {"name": "Rasmalai", "price": 500}),
    ("Something sweet", {"label": "dessert"}),
    ("Something spicy", {"spice": 3}),
    ("Chocolate dessert", {"name": "Chocolate Brownie", "label": "dessert"}),
    ("Something crunchy", {"label": "crunchy"}),
    ("A light dinner", {"labels": ["light", "dinner"]}),
    ("Vegetarian food under 200", {"diet": "veg", "price": 200}),
    ("Desserts without dairy", {"label": "dessert", "exclude": ["dairy"]}),
    ("Paneer biryani", {"name": "Paneer Biryani"}),
    ("Something refreshing", {"label": "refreshing"}),
    ("Rasmalay under 500", {"name": "Rasmalai", "price": 500}),
    ("A sugary treat", {"label": "dessert"}),
    ("Something comforting", {"label": "comfort"}),
    ("A hearty meal", {"label": "comfort"}),
    ("Sushi", {"name": "Sushi"}),
    ("Chinese food", {"cuisine": "Chinese"}),
    ("South Indian food", {"cuisine": "South Indian"}),
    ("Dairy-free desserts", {"label": "dessert", "exclude": ["dairy"]}),
    ("Desserts without dairy and peanuts", {"label": "dessert", "exclude": ["dairy", "peanut"]}),
    ("Non-vegetarian food", {"veg_type": "nonveg"}),
    ("Jain food", {"diet": "jain"}),
    ("Eggetarian food", {"diet": "eggetarian"}),
]
PROFILES = [
    {"diet": "nonveg", "allergens": [], "budget": 500},
    {"diet": "veg", "allergens": ["peanut"], "budget": 500},
    {"diet": "jain", "allergens": ["dairy", "tree_nut"], "budget": 500},
    {"diet": "eggetarian", "allergens": ["gluten"], "budget": 500},
]


def matches(dish, expected, profile):
    meta = food_metadata(dish["name"])
    labels = set(meta["categories"]) | set(meta["meal_types"])
    return (dish["price"] <= expected.get("price", profile["budget"])
            and (not expected.get("cuisine") or dish["cuisine"] == expected["cuisine"])
            and (not expected.get("veg_type") or dish["veg_type"] == expected["veg_type"])
            and (not expected.get("name") or meta["base_name"] == expected["name"])
            and (not expected.get("label") or expected["label"] in labels)
            and set(expected.get("labels", [])) <= labels
            and dish["spice_level"] >= expected.get("spice", 1)
            and compatible(dish, profile, expected.get("exclude", []))
            and (not expected.get("diet") or compatible(dish, {**profile, "diet": expected["diet"]})))


def main():
    restaurants = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text(encoding="utf-8-sig"))}
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf-8-sig"))
    rows = []
    for city in CITIES:
        available = [{**d, "cuisine": restaurants[d["restaurant_id"]]["cuisine"]} for d in dishes
                     if restaurants[d["restaurant_id"]]["city"] == city and restaurants[d["restaurant_id"]]["is_open"]]
        for base in PROFILES:
            p = {**base, "city": city}
            for query, expected in CASES:
                candidates = [d for d in available if matches(d, expected, p)]
                results = search_dishes(query, p=p, limit=5)
                checks = {"relevance_and_constraints": all(matches(d, expected, p) for d in results),
                          "open_and_city": all(d["is_open"] and d["city"] == city for d in results),
                          "coverage": bool(results) == bool(candidates)}
                rows.append({"query": query, "city": city, "profile": base, "eligible_count": len(candidates),
                             "checks": checks, "results": [{k: d[k] for k in
                               ("id", "name", "price", "restaurant", "spice_level", "retrieval")} for d in results]})
    failures = [r for r in rows if not all(r["checks"].values())]
    report = {"mode": "local hybrid retrieval; no Gemini calls", "cases": len(rows),
              "failed_cases": len(failures), "results": rows}
    out = Path(__file__).resolve().parents[1] / "reports" / "retrieval-checks.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} cases; {len(failures)} failed. Report: {out}")
    for row in failures[:15]:
        print(row["city"], row["profile"]["diet"], row["query"], row["checks"])
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
