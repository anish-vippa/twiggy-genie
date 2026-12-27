"""Local, profile-aware autocomplete over the current catalogue."""
from difflib import SequenceMatcher
from functools import lru_cache

from .catalogue import JOIN, compatible, connect, dish_row, profile
from .retrieval import normalize, searchable_metadata


@lru_cache(maxsize=32768)
def match_score(query, text):
    text = normalize(text)
    if text == query:
        return 4.0
    if text.startswith(query):
        return 3.0
    if any(word.startswith(query) for word in text.split()):
        return 2.5
    if query in text:
        return 2.0
    if len(query) < 3:
        return 0
    candidates = [text, *text.split()]
    ratio = max((SequenceMatcher(None, query, word).ratio() for word in candidates), default=0)
    return ratio if ratio >= 0.72 else 0


def suggest(text, limit=10):
    q = normalize(text[:100])
    if not q:
        return []
    p = profile()
    entries = {}
    with connect() as db:
        rows = db.execute(JOIN + " WHERE r.city=? AND r.is_open=1", (p["city"],)).fetchall()
        restaurants = db.execute("SELECT id,name,cuisine,rating FROM restaurants WHERE city=? AND is_open=1",
                                 (p["city"],)).fetchall()
    for row in rows:
        d = dish_row(row, p)
        if not compatible(d, p) or d["price"] > p["budget"]:
            continue
        meta = searchable_metadata(d["name"])
        score = max(match_score(q, d["name"]), *(match_score(q, a) for a in meta["aliases"]), 0)
        if score:
            key = ("dish", meta["base_name"].casefold())
            item = {"type": "dish", "id": d["id"], "label": d["name"], "price": d["price"],
                    "restaurant": d["restaurant"], "rating": d["rating"]}
            previous = entries.get(key)
            if not previous or (score, -d["price"], d["rating"]) > previous[0]:
                entries[key] = ((score, -d["price"], d["rating"]), item)
        for label in [*meta["categories"], d["cuisine"]]:
            score = match_score(q, label)
            key = ("cuisine" if label == d["cuisine"] else "category", label.casefold())
            if score and (key not in entries or score > entries[key][0][0]):
                entries[key] = ((score, 0, 0), {"type": key[0], "label": label})
    for r in restaurants:
        name_score = match_score(q, r["name"])
        cuisine_score = match_score(q, r["cuisine"]) * 0.65
        score = max(name_score, cuisine_score)
        if score >= 1.5:
            entries[("restaurant", r["id"])] = ((score, 0, r["rating"]),
                {"type": "restaurant", "id": r["id"], "label": r["name"], "rating": r["rating"],
                 "cuisine": r["cuisine"]})
    ranked = sorted(entries.values(), key=lambda entry: (-entry[0][0], -entry[0][1], -entry[0][2],
                                                         entry[1]["label"]))
    # Reserve room for restaurant and category suggestions when they match.
    result, counts = [], {}
    for _, item in ranked:
        kind = item["type"]
        cap = {"dish": 5, "restaurant": 3, "category": 2, "cuisine": 2}[kind]
        if counts.get(kind, 0) >= cap:
            continue
        result.append(item)
        counts[kind] = counts.get(kind, 0) + 1
        if len(result) >= max(1, min(limit, 12)):
            break
    return result
