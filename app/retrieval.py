"""Structured dish retrieval with curated aliases and conservative fuzzy matching."""
import re
from difflib import SequenceMatcher
from functools import lru_cache

from .catalogue import ALLERGENS, CITIES, JOIN, canonical, compatible, connect, dish_row, profile
from .semantics import FOODS, base_name, food_metadata

STOP = set("i want like would some something anything food dish dishes meal meals item items eat eating give me "
           "show find suggest recommend please a an the under below within less than budget of for to in with without "
           "no free is it my our today tonight morning afternoon evening now vegetarian veg vegan jain eggetarian "
           "nonveg non spicy extra very mild sweet sweets sugary dessert desserts mithai meetha treat treats crunchy "
           "crispy crisp snack snacks light healthy refreshing refreshment breakfast lunch dinner cheap cheaper "
           "affordable rupees rs inr minutes minute min option options another else different and or best top good "
           "great nice delicious tasty yummy popular favourite favorite available open deliver delivery fast quick "
           "savoury savory seafood beverages beverage drinks drink seafoods hot high rated more less least most kind "
           "type comfort comforting hearty filling cart basket order ordering add put get can could you your we us "
           "have has do does what whats which there here feel feeling need looking craving fancy actually really "
           "just also hi hello hey chahiye kuch mujhe mera koi bhai yaar dikhao batao karo de kavali naaku edo".split())
CONCEPTS = {
    "dessert": r"\b(sweet|sweets|sugary|desserts?|mithai|meetha)\b",
    "savoury": r"\b(savoury|savory)\b",
    "seafood": r"\b(seafood|seafoods)\b",
    "crunchy": r"\b(crunchy|crispy|crisp)\b",
    "light": r"\b(light|healthy)\b",
    "comfort": r"\b(comfort|comforting|hearty|filling)\b",
    "refreshing": r"\b(refreshing|refreshment)\b",
    "breakfast": r"\bbreakfast\b", "lunch": r"\blunch\b", "dinner": r"\bdinner\b",
    "snack": r"\bsnacks?\b", "salad": r"\bsalads?\b", "beverage": r"\b(drinks?|beverages?)\b",
}


def _anchor_matches(word, tokens):
    if word in tokens:
        return True
    if word.endswith("ies") and len(word) > 4 and (word[:-3] + "y") in tokens:
        return True
    if word.endswith("es") and len(word) > 3 and word[:-2] in tokens:
        return True
    if word.endswith("s") and len(word) > 3 and word[:-1] in tokens:
        return True
    return False


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def excluded_allergens(query):
    excluded = set()
    pattern = r"\b(?:without|no|allergic to|free of|bina)\s+([a-z_]+(?:\s*(?:,|\band\b|\bor\b)\s*(?:and\s+)?[a-z_]+)*)"
    for match in re.finditer(pattern, query.casefold()):
        for item in re.split(r"\s*(?:,|\band\b|\bor\b)\s*", match[1]):
            if (word := canonical(item)) in ALLERGENS:
                excluded.add(word)
    for match in re.finditer(r"\b([a-z_]+)[- ]free\b", query.casefold()):
        if (word := canonical(match[1])) in ALLERGENS:
            excluded.add(word)
    return excluded


def query_constraints(query):
    q = normalize(query)
    concepts = [label for label, pattern in CONCEPTS.items() if re.search(pattern, q)]
    if "dessert" in concepts:
        concepts = [c for c in concepts if c not in ("lunch", "dinner", "breakfast")]
    price = re.search(r"(?:under|below|less than|budget(?: of)?)\s*(?:₹|rs\.?\s*)?\s*(\d+)", query, re.I)
    if price and re.match(r"\s*(?:min|minute|hour)", query[price.end():], re.I):
        price = None
    return q, concepts, excluded_allergens(query), int(price[1]) if price else None


@lru_cache(maxsize=8192)
def searchable_metadata(name):
    meta = food_metadata(name)
    if re.search(r"\b(fish|prawn|crab|shrimp|seafood)\b", meta["base_name"], re.I):
        meta["categories"] = [*meta["categories"], "seafood"]
    return meta


def name_match(query, names):
    matches = [n for n in names if f" {normalize(n)} " in f" {query} "]
    if matches:
        return max(matches, key=lambda n: len(normalize(n))), 1.0, True
    words = [w for w in query.split() if w not in STOP and not w.isdigit()
             and w not in {c.lower() for c in CITIES} and canonical(w) not in ALLERGENS]
    phrases = [" ".join(words[i:i + n]) for n in range(1, min(4, len(words)) + 1)
               for i in range(len(words) - n + 1)]
    best_name, best = None, 0.0
    for name in sorted(names):
        target = normalize(name)
        for phrase in phrases:
            if len(phrase) < 5 or abs(len(phrase) - len(target)) > 4:
                continue
            score = SequenceMatcher(None, phrase, target).ratio()
            if score > best:
                best_name, best = name, score
    return (best_name if best >= 0.84 else None), best, False


def explain_dish(d: dict, p: dict, *, query: str = "", min_spice: int | None = None,
                 max_eta: int | None = None, ordered_ids: set[str] | None = None) -> list[str]:
    """Compute factual, non-fabricated reasons why a dish matched the user's request/profile."""
    reasons = []
    if d.get("cuisine") and query and normalize(d["cuisine"]) in normalize(query):
        reasons.append(f"Matches {d['cuisine']} cuisine")
    if d["price"] <= p["budget"]:
        reasons.append(f"Within your ₹{p['budget']} budget (₹{d['price']})")
    reasons.append(f"Compatible with {p['diet']} diet")
    if p.get("allergens"):
        reasons.append(f"No listed {', '.join(p['allergens'])} allergen")
    else:
        reasons.append("No listed conflicting allergens")
    if min_spice and d["spice_level"] >= min_spice:
        reasons.append(f"Matches spice preference ({d['spice_level']}/5)")
    if max_eta and d["eta"] <= max_eta:
        reasons.append(f"ETA {d['eta']} min within {max_eta} min")
    elif d.get("eta"):
        reasons.append(f"Estimated delivery {d['eta']} min")
    if ordered_ids and d["id"] in ordered_ids:
        reasons.append("Previously ordered favourite")
    return reasons[:5]


def smart_alternatives(query: str, *, city: str | None = None, max_price: int | None = None,
                       diet: str | None = None, exclude: list[str] | None = None,
                       p: dict | None = None) -> dict:
    """Return safe deterministic alternatives when a strict search returns 0 results."""
    p = p or profile()
    city = city or p["city"]
    blocked = {canonical(x) for x in (exclude or [])} | excluded_allergens(query)
    with connect() as db:
        rows = db.execute(JOIN + " WHERE r.city=? AND r.is_open=1", (city,)).fetchall()
    eligible = [dish_row(r, {**p, "city": city}) for r in rows]
    safe = [d for d in eligible if compatible(d, p, blocked)
            and (not diet or compatible(d, {**p, "diet": diet}, blocked))]
    if not safe:
        return {}
    cheapest = min(safe, key=lambda d: (d["price"], -d["rating"]))
    fastest = min(safe, key=lambda d: (d["eta"], d["price"]))
    alts = {
        "cheapest_safe": {"id": cheapest["id"], "name": cheapest["name"], "price": cheapest["price"], "eta": cheapest["eta"]},
        "fastest_safe": {"id": fastest["id"], "name": fastest["name"], "price": fastest["price"], "eta": fastest["eta"]},
    }
    if max_price is not None and cheapest["price"] > max_price:
        alts["extra_budget_needed"] = cheapest["price"] - max_price
    return alts


def _sort_key(item, preference):
    relevance, d, _ = item
    rel_key = tuple(-n for n in relevance)
    if preference == "price":
        return (rel_key, d["price"], -d["rating"], d["eta"], d["id"])
    if preference == "eta":
        return (rel_key, d["eta"], -d["rating"], d["price"], d["id"])
    return (rel_key, -d["rating"], d["eta"], d["price"], d["id"])


def explain_empty_search(query, *, city=None, cuisine=None, max_price=None, diet=None, exclude=None,
                         min_spice=None, max_spice=None, max_eta=None, servings=1, open_only=True, p=None):
    """Return a concise, factual explanation when search_dishes finds no matches."""
    p = p or profile()
    city = city or p["city"]
    q, concepts, blocked, query_price = query_constraints(query)
    blocked |= {canonical(x) for x in (exclude or [])}
    named, _, _ = name_match(q, FOODS)
    with connect() as db:
        all_rows = db.execute(JOIN).fetchall()
    all_dishes = [dish_row(r, {**p, "city": r["city"]}) for r in all_rows]

    def matches_subject(d):
        meta = searchable_metadata(d["name"])
        if named and normalize(meta["base_name"]) != normalize(named):
            return False
        labels = set(meta["categories"]) | set(meta["meal_types"])
        if meta["flavour"] in ("sweet", "savoury"):
            labels.add(meta["flavour"])
        if not all(c in labels for c in concepts):
            return False
        return True

    subject_all = [d for d in all_dishes if matches_subject(d)]
    if not subject_all and (named or concepts):
        label = named or ", ".join(concepts)
        return f"No {label} dishes exist in the catalogue."
    subject_city = [d for d in subject_all if d["city"] == city and (not open_only or d["is_open"])]
    if not subject_city:
        other_cities = sorted({d["city"] for d in subject_all if not open_only or d["is_open"]})
        label = named or ", ".join(concepts) or "matching"
        if other_cities:
            return f"No {label} dishes are available in {city} in the catalogue (available in: {', '.join(other_cities)})."
        return f"No open {label} dishes are available in {city}."
    ceiling = min(v for v in (p["budget"], max_price, query_price) if v is not None) // max(1, min(servings, 20))
    diet_ok = [d for d in subject_city if compatible(d, p, blocked)
               and (not diet or compatible(d, {**p, "diet": diet}, blocked))]
    if not diet_ok:
        reasons = []
        if p["diet"] != "nonveg" or diet:
            reasons.append(f"diet ({diet or p['diet']})")
        all_blocked = sorted({canonical(x) for x in [*p["allergens"], *blocked]})
        if all_blocked:
            reasons.append(f"listed allergen exclusions ({', '.join(all_blocked)})")
        return f"Matching dishes exist in {city}, but none fit your {' and '.join(reasons) or 'dietary restrictions'}."
    spice_ok = [d for d in diet_ok if (min_spice or 1) <= d["spice_level"] <= (max_spice if max_spice is not None else 5)]
    if not spice_ok:
        return f"Matching dishes exist in {city}, but none meet the requested spice level (min {min_spice or 1}, max {max_spice if max_spice is not None else 5})."
    price_ok = [d for d in spice_ok if d["price"] <= ceiling]
    if not price_ok:
        cheapest = min(d["price"] for d in spice_ok)
        return f"Matching dishes exist in {city} starting at ₹{cheapest}, above your ₹{ceiling} per-serving budget limit."
    if max_eta is not None and not any(d["eta"] <= max_eta for d in price_ok):
        fastest = min(d["eta"] for d in price_ok)
        return f"Matching dishes exist in {city}, but the fastest estimated delivery is {fastest} min (above {max_eta} min)."
    return f"No dishes in {city} matched all parts of your request."


def search_dishes(query, *, city=None, cuisine=None, max_price=None, diet=None, exclude=None, min_spice=None,
                  max_spice=None, max_eta=None, servings=1, open_only=True, limit=5, sort=None, p=None, directory=None):
    p = p or profile()
    city = city or p["city"]
    if city not in CITIES or diet and diet not in ("veg", "jain", "eggetarian", "nonveg"):
        raise ValueError("Unsupported city or diet.")
    q, concepts, blocked, query_price = query_constraints(query)
    blocked |= {canonical(x) for x in (exclude or [])}
    cuisines = ("North Indian", "South Indian", "Chinese", "Street Food")
    if cuisine is None:
        cuisine = next((c for c in cuisines if f" {normalize(c)} " in f" {q} "), None)
    if re.search(r"\b(?:not|less) spicy\b|\bmild\b", q):
        max_spice = min(max_spice if max_spice is not None else 5, 2)
    elif re.search(r"\b(?:extra|very)\s+spicy\b", q):
        min_spice = max(min_spice or 1, 4)
    elif re.search(r"\bspicy\b", q):
        min_spice = max(min_spice or 1, 3)
    eta = re.search(r"(?:arrives? in|deliver(?:y)? (?:in|under|within)|within|under)\s*(\d+)\s*(?:min|minutes?)\b",
                    query, re.I)
    if eta:
        max_eta = min(max_eta if max_eta is not None else int(eta[1]), int(eta[1]))
    nonveg = bool(re.search(r"\b(?:nonveg|non veg|non vegetarian|nonvegetarian)\b", q))
    extra_diet = ("jain" if re.search(r"\bjain\b", q) else
                  "eggetarian" if re.search(r"\beggetarian\b", q) else
                  "veg" if not nonveg and re.search(r"\b(?:vegetarian|veg)\b", q) else diet)
    ceiling = min(v for v in (p["budget"], max_price, query_price) if v is not None) // max(1, min(servings, 20))
    named, fuzzy_score, exact = name_match(q, FOODS)
    anchors = {w for w in q.split() if w not in STOP and not w.isdigit()
               and w not in {c.lower() for c in CITIES} and canonical(w) not in ALLERGENS}
    if cuisine:
        anchors -= set(normalize(cuisine).split())
    # A cuisine, category, spice level or budget alone is a valid structured query.
    if nonveg:
        anchors -= {"veg", "vegetarian"}
    with connect() as db:
        rows = db.execute(JOIN + " WHERE r.city=?" + (" AND r.is_open=1" if open_only else ""), (city,)).fetchall()
    ranked = []
    for row in rows:
        d = dish_row(row, {**p, "city": city})
        if cuisine and d["cuisine"].casefold() != cuisine.casefold():
            continue
        if d["price"] > ceiling or max_eta is not None and d["eta"] > max_eta or not compatible(d, p, blocked):
            continue
        if any(v and not compatible(d, {**p, "diet": v}, blocked) for v in (diet, extra_diet)):
            continue
        if nonveg and d["veg_type"] != "nonveg":
            continue
        if not (min_spice or 1) <= d["spice_level"] <= (max_spice if max_spice is not None else 5):
            continue
        meta = searchable_metadata(d["name"])
        labels = set(meta["categories"]) | set(meta["meal_types"])
        if meta["flavour"] in ("sweet", "savoury"):
            labels.add(meta["flavour"])
        if named and normalize(meta["base_name"]) != normalize(named):
            continue
        if not all(c in labels for c in concepts):
            continue
        searchable = set(normalize(" ".join([meta["base_name"], *meta["aliases"], d["cuisine"]])).split())
        if not named and anchors and not all(_anchor_matches(w, searchable) for w in anchors):
            continue
        full_name = normalize(d["name"])
        full_exact = bool(named and f" {full_name} " in f" {q} ")
        base_tokens = set(normalize(meta["base_name"]).split())
        relevance = (int(full_exact), int(bool(named and exact)), fuzzy_score if named else 0,
                     sum(1 for w in anchors if _anchor_matches(w, base_tokens)))
        ranked.append((relevance, d, meta))
    preference = sort or ("price" if re.search(r"\b(cheap|cheaper|affordable)\b", q) else
                          "eta" if re.search(r"\b(quick|fast|fastest)\b", q) else "rating")
    ranked.sort(key=lambda item: _sort_key(item, preference))
    results, seen = [], set()
    for _, dish, meta in ranked:
        key = normalize(meta["base_name"])
        if key in seen:
            continue
        seen.add(key)
        results.append({**dish, **meta,
                        "reasons": explain_dish(dish, p, query=query, min_spice=min_spice, max_eta=max_eta),
                        "retrieval": {"match": "exact" if named and exact else
                        "fuzzy" if named else "category" if concepts else "structured"}})
        if len(results) >= max(1, min(limit, 20)):
            break
    return results
