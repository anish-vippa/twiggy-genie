import json
import os
import re

from .catalogue import ALIASES, CITIES, search
from .commerce import change_cart, clear_cart


def interpret(text):
    t = text.lower()
    f = {}
    budget = re.search(r"(?:under|below|budget(?: of)?|within|less than)\s*(?:₹|rs\.?\s*)?\s*(\d+)", t)
    if not budget:
        budget = re.search(r"(\d+)\s*ke andar", t)
    if budget:
        f["max_price"] = int(budget.group(1))
    minutes = re.search(r"(?:in|within|under)\s*(\d+)\s*(?:min|minute)", t)
    if minutes:
        f["max_eta"] = int(minutes.group(1))
        if budget and budget.group(1) == minutes.group(1):
            f.pop("max_price", None)
    if "spicy" in t or "spice" in t or "tez" in t:
        f["min_spice"] = 4
    if "mild" in t or "less spicy" in t:
        f["min_spice"] = 1
    if "jain" in t:
        f["diet"] = "jain"
    elif "vegetarian" in t or "veg food" in t:
        f["diet"] = "veg"
    excluded = set()
    for match in re.finditer(r"(?:no |without |allergic to |allergy to |free of |bina )([a-z_]+)", t):
        word = match.group(1)
        excluded.add(ALIASES.get(word, word))
    for word in ("gluten", "dairy", "soy", "peanut", "egg", "shellfish"):
        if word + " free" in t or word + "-free" in t:
            excluded.add(word)
    if excluded:
        f["exclude"] = sorted(excluded)
    for cuisine in ("South Indian", "North Indian", "Chinese", "Italian", "Biryani", "Dessert"):
        if cuisine.lower() in t:
            if cuisine in ("Biryani", "Dessert"):
                f["query"] = cuisine
            else:
                f["cuisine"] = cuisine
            break
    for city in CITIES:
        if city.lower() in t:
            f["city"] = city
    return f


def local_reply(text, last_dish=None, defer_search=False):
    t = text.strip().lower()
    trace = []
    if re.search(r"\b(make it|quantity|two|three)\b", t) and not re.search(r"biryani for|for (two|three)", t):
        if not last_dish:
            return {"message": "Which dish would you like to change? Add a dish first or select one from the cart.", "trace": trace}
        qty = 3 if "three" in t else 2 if "two" in t else int((re.search(r"\d+", t) or ["2"])[0])
        if defer_search:
            return {"action": "update_cart", "arguments": {"dish_id": last_dish, "quantity": qty},
                    "message": f"Updated the quantity to {qty}."}
        c = change_cart(last_dish, qty, "set")
        return {"message": f"Updated the quantity to {qty}.", "cart": c, "trace": ["update_cart"], "last_dish": last_dish}
    if "clear cart" in t:
        if defer_search:
            return {"action": "clear_cart", "arguments": {}, "message": "Your cart is clear."}
        return {"message": "Your cart is clear.", "cart": clear_cart(), "trace": ["clear_cart"]}
    if "remove" in t:
        if not last_dish:
            return {"message": "Which item should I remove? Select it in your cart first.", "trace": trace}
        if defer_search:
            return {"action": "update_cart", "arguments": {"dish_id": last_dish, "quantity": 0},
                    "message": "Removed the selected dish."}
        return {"message": "Removed the selected dish.", "cart": change_cart(last_dish, 0, "set"), "trace": ["update_cart"]}
    if t in ("yes", "confirm", "place order", "order now", "haan", "ha"):
        return {"message": "Review your cart and use Preview order to confirm the simulated order.", "trace": trace}
    if t in ("no", "don't order yet", "do not order", "stop"):
        return {"message": "Understood. No order was placed.", "trace": trace}
    if "cancel my last order" in t:
        return {"action": "cancel_latest", "arguments": {}}
    if any(x in t for x in ("where is my order", "track my order")):
        return {"action": "track_latest", "arguments": {}}
    if "my usual" in t:
        return {"action": "usual", "arguments": {}}
    if t in ("something nice", "food", "hungry", "help", "hi", "hello"):
        return {"message": "What sounds good? Tell me a cuisine or dish, and optionally your budget or delivery time.", "trace": trace}
    f = interpret(t)
    f["limit"] = 6
    # A dietary request can narrow the saved profile, and never broadens it.
    phrases = ("paneer biryani", "chicken biryani", "egg fried rice", "prawn curry",
               "chicken", "prawn", "paneer", "biryani", "dosa", "idli", "samosa",
               "paratha", "thali", "pulao", "noodles", "pav bhaji", "dal", "curry")
    for phrase in phrases:
        if phrase in t or phrase + "s" in t:
            f["query"] = phrase
            break
    amount = re.search(r"\border\s+(\d+)\b", t)
    quantity = min(20, int(amount.group(1))) if amount else 2 if "for two" in t else 1
    if defer_search:
        return {"filters": f, "trace": trace, "quantity": quantity}
    items = search(f)
    trace.append("search_restaurants")
    if not items:
        return {"message": "I couldn't find a match with these preferences and restrictions. Try a different dish or adjust your budget.", "trace": trace}
    return {"message": "Here are dishes matching your request and saved preferences. Choose one to add it to your cart.",
            "items": items, "trace": trace}


def gemini_plan(text):
    """Use a Gemini function call to propose search filters."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    properties = {
        "query": {"type": "STRING"}, "cuisine": {"type": "STRING"},
        "max_price": {"type": "INTEGER"}, "max_eta": {"type": "INTEGER"},
        "min_spice": {"type": "INTEGER"}, "diet": {"type": "STRING", "enum": ["veg", "jain", "eggetarian", "nonveg"]},
        "exclude": {"type": "ARRAY", "items": {"type": "STRING"}},
    }
    declaration = types.FunctionDeclaration(
        name="search_restaurants", description="Find dishes matching the user's food request.",
        parameters={"type": "OBJECT", "properties": properties})
    result = client.models.generate_content(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
        contents="Call search_restaurants with filters for this food request: " + text,
        config=types.GenerateContentConfig(
            tools=[types.Tool(function_declarations=[declaration])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
    for call in result.function_calls or []:
        if call.name == "search_restaurants":
            return dict(call.args or {})
    return {}


def gemini_explain_stream(text, items, quantity):
    """Stream a short explanation grounded in the returned catalogue rows."""
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    rows = [{k: d[k] for k in ("name", "price", "eta", "veg_type", "allergens", "spice_level")}
            for d in items]
    prompt = ("Write a short helpful food recommendation for the request below. "
              "Use only the supplied catalogue facts. Prices are per serving and ETAs are estimates. "
              "Ask the user to select a dish. Never claim an order was placed. "
              f"Request: {text}\nQuantity: {quantity}\nMatches: {json.dumps(rows)}")
    for chunk in client.models.generate_content_stream(
            model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"), contents=prompt):
        if chunk.text:
            yield chunk.text
