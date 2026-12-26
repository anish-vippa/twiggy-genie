"""Persistent dish-level hybrid retrieval over SQLite FTS5 and sqlite-vec."""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import sqlite_vec

from .catalogue import (
    ALLERGENS,
    CITIES,
    DATA,
    JOIN,
    canonical,
    compatible,
    connect,
    dish_row,
    profile,
)
from .embedding import MODEL_ID, MODEL_REVISION, get_encoder
from .semantics import food_metadata

INDEX_VERSION = "dish-hybrid-3"
DEFAULT_DIRECTORY = Path(os.environ.get("TWIGGY_RETRIEVAL_DIR", DATA / "retrieval"))
STOP = set("i want like would some something food dish dishes meal meals eat eating give me show find suggest recommend "
           "please a an the under below within less than budget of for to in with without no free is it my today "
           "vegetarian veg vegan jain eggetarian nonveg non vegetarian spicy mild sweet dessert desserts mithai "
           "meetha crunchy crispy snack snacks light healthy refreshing breakfast lunch dinner cheap affordable "
           "rupees rs minutes minute min option options and or".split())
CONCEPTS = {
    "dessert": r"\b(sweet|sweets|desserts?|mithai|meetha)\b",
    "crunchy": r"\b(crunchy|crispy|crisp)\b",
    "light": r"\b(light|healthy)\b",
    "refreshing": r"\b(refreshing|refreshment)\b",
    "breakfast": r"\bbreakfast\b", "lunch": r"\blunch\b", "dinner": r"\bdinner\b",
    "snack": r"\bsnacks?\b", "salad": r"\bsalads?\b", "beverage": r"\b(drinks?|beverages?)\b",
}
PROTOTYPES = {
    "dessert": "sweet dessert sugary treat confectionery mithai pudding brownie rasmalai gulab jamun",
    "crunchy": "crunchy crispy crunchy textured street snack to munch on",
    "light": "light meal light dinner simple easy meal salad khichdi",
    "refreshing": "refreshing fresh light salad fruit cooling refreshing food",
    "snack": "small snack to munch on street food snack bites",
    "beverage": "drink beverage juice smoothie something to sip",
    "main": "filling substantial main course hearty meal",
    "comfort": "comfort food comforting familiar hearty satisfying meal",
}


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def fingerprint():
    digest = hashlib.sha256(f"{INDEX_VERSION}:{MODEL_ID}:{MODEL_REVISION}".encode())
    for name in ("restaurants.json", "dishes.json"):
        digest.update((DATA / name).read_bytes())
    for name in ("semantics.py", "embedding.py"):
        digest.update((Path(__file__).parent / name).read_bytes())
    return digest.hexdigest()


@contextmanager
def vector_db(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        with db:
            yield db
    finally:
        db.close()


def build_index(directory=DEFAULT_DIRECTORY, force=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if any(not (directory / "model" / name).is_file() for name in ("model.onnx", "tokenizer.json")):
        raise RuntimeError("Local embedding model missing. Run python -m scripts.build_retrieval --download.")
    target = directory / "dishes.sqlite3"
    signature = fingerprint()
    if target.exists() and not force:
        with vector_db(target) as db:
            row = db.execute("SELECT value FROM manifest WHERE key='fingerprint'").fetchone()
            if row and row[0] == signature:
                return "Dish index is current."
    restaurants = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text(encoding="utf-8-sig"))}
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf-8-sig"))
    documents, texts = [], []
    for dish in dishes:
        restaurant = restaurants[dish["restaurant_id"]]
        meta = food_metadata(dish["name"])
        meta.update(cuisine=restaurant["cuisine"], restaurant_id=restaurant["id"])
        text = " ".join([meta["base_name"], *meta["aliases"], *meta["categories"],
                         meta["flavour"], *meta["meal_types"]])
        documents.append((dish["id"], meta, text))
        texts.append(text)
    unique = list(dict.fromkeys(texts))
    encoder = get_encoder(directory / "model")
    vectors = dict(zip(unique, encoder.encode(unique), strict=True))
    prototypes = dict(zip(PROTOTYPES, encoder.encode(list(PROTOTYPES.values())), strict=True))
    temporary = directory / "dishes.build.sqlite3"
    temporary.unlink(missing_ok=True)
    try:
        with vector_db(temporary) as db:
            db.executescript("""
              CREATE TABLE manifest(key TEXT PRIMARY KEY, value TEXT);
              CREATE TABLE documents(rowid INTEGER PRIMARY KEY, dish_id TEXT UNIQUE, metadata TEXT);
              CREATE TABLE concepts(name TEXT PRIMARY KEY, embedding BLOB);
              CREATE VIRTUAL TABLE words USING fts5(name, aliases, concepts);
              CREATE VIRTUAL TABLE vectors USING vec0(embedding float[384] distance_metric=cosine);
            """)
            db.executemany("INSERT INTO manifest VALUES (?,?)", [("fingerprint", signature), ("model", MODEL_ID),
                            ("revision", MODEL_REVISION), ("version", INDEX_VERSION)])
            db.executemany("INSERT INTO concepts VALUES (?,?)", [(name, vector.astype("float32").tobytes())
                           for name, vector in prototypes.items()])
            for rowid, (dish_id, meta, text) in enumerate(documents, 1):
                db.execute("INSERT INTO documents VALUES (?,?,?)", (rowid, dish_id, json.dumps(meta)))
                db.execute("INSERT INTO words(rowid,name,aliases,concepts) VALUES (?,?,?,?)",
                           (rowid, meta["base_name"], " ".join(meta["aliases"]),
                            " ".join([*meta["categories"], meta["flavour"], *meta["meal_types"], meta["cuisine"]])))
                db.execute("INSERT INTO vectors(rowid,embedding) VALUES (?,?)",
                           (rowid, vectors[text].astype("float32").tobytes()))
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    retrieval_state.cache_clear()
    return f"Indexed {len(documents)} dishes from {len(unique)} distinct texts."


@lru_cache(maxsize=4)
def retrieval_state(directory=DEFAULT_DIRECTORY):
    path = Path(directory) / "dishes.sqlite3"
    if not path.exists():
        raise RuntimeError("Dish index missing. Run python -m scripts.build_retrieval --download.")
    with vector_db(path) as db:
        row = db.execute("SELECT value FROM manifest WHERE key='fingerprint'").fetchone()
        if not row or row[0] != fingerprint():
            raise RuntimeError("Dish index is out of date. Run python -m scripts.build_retrieval.")
        names = {json.loads(r[0])["base_name"] for r in db.execute("SELECT metadata FROM documents")}
    return path, get_encoder(Path(directory) / "model"), names


def excluded_allergens(query):
    excluded = set()
    pattern = r"\b(?:without|no|allergic to|free of|bina)\s+([a-z_]+(?:\s*(?:,|\band\b|\bor\b)\s*(?:and\s+)?[a-z_]+)*)"
    for match in re.finditer(pattern, query.casefold()):
        for item in re.split(r"\s*(?:,|\band\b|\bor\b)\s*", match[1]):
            word = canonical(item)
            if word in ALLERGENS:
                excluded.add(word)
    for match in re.finditer(r"\b([a-z_]+)[- ]free\b", query.casefold()):
        word = canonical(match[1])
        if word in ALLERGENS:
            excluded.add(word)
    return excluded


def query_constraints(query):
    q = normalize(query)
    concepts = [label for label, pattern in CONCEPTS.items() if re.search(pattern, q)]
    if "dessert" in concepts:
        concepts = [c for c in concepts if c not in ("lunch", "dinner", "breakfast")]
    excluded = excluded_allergens(query)
    price = re.search(r"(?:under|below|less than|budget(?: of)?)\s*(?:₹|rs\.?\s*)?\s*(\d+)", query, re.I)
    if price and re.match(r"\s*(?:min|minute|hour)", query[price.end():], re.I):
        price = None
    return q, concepts, excluded, int(price[1]) if price else None


def name_match(query, names):
    matches = [n for n in names if f" {normalize(n)} " in f" {query} "]
    if matches:
        return max(matches, key=lambda n: len(normalize(n))), 1.0, True
    words = [w for w in query.split() if w not in STOP and not w.isdigit() and w not in {c.lower() for c in CITIES}]
    phrases = [" ".join(words[i:i + n]) for n in range(1, min(4, len(words)) + 1)
               for i in range(len(words) - n + 1)]
    best_name, best = None, 0.0
    for name in names:
        for phrase in phrases:
            if len(phrase) < 5 or abs(len(phrase) - len(normalize(name))) > 4:
                continue
            score = SequenceMatcher(None, phrase, normalize(name)).ratio()
            if score > best:
                best_name, best = name, score
    return (best_name if best >= 0.84 else None), best, False


def infer_concept(path, vector):
    """Match descriptive paraphrases to stored food concepts with a confidence margin."""
    with vector_db(path) as db:
        rows = db.execute("SELECT name, 1-vec_distance_cosine(embedding,?) AS score "
                          "FROM concepts ORDER BY score DESC LIMIT 2", (vector,)).fetchall()
    if rows and rows[0]["score"] >= 0.44 and rows[0]["score"] - rows[1]["score"] >= 0.05:
        return rows[0]["name"]
    return None


def search_dishes(query, *, city=None, cuisine=None, max_price=None, diet=None, exclude=None, min_spice=None,
                  max_spice=None, max_eta=None, servings=1, open_only=True, limit=5, p=None,
                  directory=DEFAULT_DIRECTORY):
    p = p or profile()
    city = city or p["city"]
    if city not in CITIES:
        raise ValueError("Unsupported city.")
    if diet and diet not in ("veg", "jain", "eggetarian", "nonveg"):
        raise ValueError("Unsupported diet.")
    path, encoder, names = retrieval_state(Path(directory))
    q, concepts, blocked, query_price = query_constraints(query)
    eta = re.search(r"(?:arrives? in|deliver(?:y)? (?:in|under|within)|within|under)\s*(\d+)\s*(?:min|minutes?)\b",
                    query, re.I)
    if eta:
        max_eta = min(max_eta if max_eta is not None else int(eta[1]), int(eta[1]))
    cuisines = ("North Indian", "South Indian", "Chinese", "Seafood")
    if cuisine is None:
        cuisine = next((c for c in cuisines if f" {normalize(c)} " in f" {q} "), None)
    blocked |= {canonical(x) for x in (exclude or [])}
    ceiling = min(v for v in (p["budget"], max_price, query_price) if v is not None) // max(1, min(servings, 20))
    if re.search(r"\b(?:not|less) spicy\b|\bmild\b", q):
        max_spice = min(max_spice if max_spice is not None else 5, 2)
    elif re.search(r"\bspicy\b", q):
        min_spice = max(min_spice or 1, 3)
    wants_nonveg = bool(re.search(r"\b(?:nonveg|non veg|non vegetarian|nonvegetarian)\b", q))
    if wants_nonveg:
        extra_diet = diet
    elif re.search(r"\bjain\b", q):
        extra_diet = "jain"
    elif re.search(r"\beggetarian\b", q):
        extra_diet = "eggetarian"
    elif re.search(r"\b(?:vegetarian|veg)\b", q):
        extra_diet = "veg"
    else:
        extra_diet = diet
    named, fuzzy_score, exact = name_match(q, names)
    anchors = {w for w in q.split() if w not in STOP and not w.isdigit()
               and w not in {c.lower() for c in CITIES} and canonical(w) not in ALLERGENS}
    if cuisine:
        anchors -= set(normalize(cuisine).split())
    vector = encoder.encode([query])[0].astype("float32").tobytes()
    inferred = None
    if not named and not concepts and anchors and re.search(r"\b(something|food|meal|treat|dish|craving|comforting)\b", q):
        inferred = infer_concept(path, vector)
        if inferred:
            concepts, anchors = [inferred], set()
    with connect() as db:
        rows = db.execute(JOIN + " WHERE r.city=?" + (" AND r.is_open=1" if open_only else ""), (city,)).fetchall()
    eligible = {}
    for row in rows:
        d = dish_row(row, {**p, "city": city})
        if cuisine and d["cuisine"].casefold() != cuisine.casefold():
            continue
        if d["price"] > ceiling or (max_eta is not None and d["eta"] > max_eta) or not compatible(d, p, blocked):
            continue
        if diet and not compatible(d, {**p, "diet": diet}, blocked):
            continue
        if wants_nonveg and d["veg_type"] != "nonveg":
            continue
        if extra_diet and not compatible(d, {**p, "diet": extra_diet}, blocked):
            continue
        if not (min_spice or 1) <= d["spice_level"] <= (max_spice if max_spice is not None else 5):
            continue
        meta = food_metadata(d["name"])
        labels = set(meta["categories"]) | set(meta["meal_types"])
        if named and normalize(meta["base_name"]) != normalize(named):
            continue
        if concepts and not all(c in labels for c in concepts):
            continue
        if not named and anchors:
            searchable = set(normalize(" ".join([meta["base_name"], *meta["aliases"]])).split())
            if not anchors.intersection(searchable):
                continue
        eligible[d["id"]] = (d, meta)
    if not eligible:
        return []
    terms = [w for w in q.split() if w not in STOP and not w.isdigit() and canonical(w) not in ALLERGENS]
    fts_query = " OR ".join('"' + w + '"' for w in dict.fromkeys(terms))
    with vector_db(path) as db:
        db.execute("CREATE TEMP TABLE eligible(id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO eligible VALUES (?)", [(i,) for i in eligible])
        distances = {r["dish_id"]: r["distance"] for r in db.execute("""
          SELECT d.dish_id, vec_distance_cosine(v.embedding, ?) AS distance
          FROM eligible e JOIN documents d ON d.dish_id=e.id JOIN vectors v ON v.rowid=d.rowid
        """, (vector,))}
        lexical = {}
        if fts_query:
            lexical = {r["dish_id"]: -r["rank"] for r in db.execute("""
              SELECT d.dish_id, bm25(words, 5.0, 3.0, 1.0) AS rank FROM words
              JOIN documents d ON d.rowid=words.rowid JOIN eligible e ON e.id=d.dish_id
              WHERE words MATCH ?
            """, (fts_query,))}
    max_lex = max(lexical.values(), default=0) or 1
    ranked = []
    for ident, (dish, meta) in eligible.items():
        semantic = max(0.0, 1.0 - distances.get(ident, 2.0))
        lex = lexical.get(ident, 0.0) / max_lex
        full_name = normalize(dish["name"])
        exact_rank = (2 if f" {full_name} " in f" {q} " else 1) if named else 0
        score = 0.7 * semantic + 0.3 * lex
        if not named and not concepts and anchors and semantic < 0.30 and not lex:
            continue
        ranked.append((exact_rank, score, dish, meta, semantic, lex))
    ranked.sort(key=lambda x: (-x[0], -x[1], -x[2]["rating"], x[2]["eta"], x[2]["id"]))
    results, seen = [], set()
    for _, score, dish, meta, semantic, lex in ranked:
        key = normalize(meta["base_name"])
        if key in seen:
            continue
        seen.add(key)
        results.append({**dish, **meta, "retrieval": {"match": "exact" if named and exact else "fuzzy" if named else "hybrid",
                       "concept": inferred, "semantic": round(semantic, 4), "lexical": round(lex, 4),
                       "score": round(score, 4)}})
        if len(results) >= max(1, min(limit, 20)):
            break
    return results
