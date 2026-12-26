import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import commerce, conversations, genie
from .catalogue import CITIES, DB, connect, get_dish, profile, search, seed

WEB = Path(__file__).resolve().parents[1] / "web"
weather_cache = {}


@asynccontextmanager
async def lifespan(app):
    if not DB.exists():
        seed()
    conversations.initialize()
    yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.exception_handler(commerce.RuleError)
async def rule_error(request: Request, exc: commerce.RuleError):
    return JSONResponse(status_code=400, content={"code": exc.code, "message": exc.message})


class Profile(BaseModel):
    name: str = Field(default="Guest", max_length=80)
    city: str
    diet: str
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(ge=1, le=100000)
    language: str = "English"


class CartChange(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=20)
    mode: str = "add"


class Place(BaseModel):
    confirmation_id: str
    additional_confirmation: bool = False


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    last_dish: str | None = None
    context: dict = Field(default_factory=dict)
    conversation_id: str | None = None


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health():
    with connect() as db:
        count = db.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    return {"status": "ok", "catalogue_dishes": count, "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
            "mcp_configured": bool(os.getenv("TWIGGY_MCP_URL"))}


@app.get("/api/bootstrap")
def bootstrap():
    hour = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30))).hour
    meal = "Breakfast" if 5 <= hour < 11 else "Lunch" if 11 <= hour < 16 else "Evening" if 16 <= hour < 19 else "Dinner"
    return {"profile": profile(), "cities": list(CITIES), "cart": commerce.view_cart(),
            "mode": "Gemini" if os.getenv("GEMINI_API_KEY") else "Unavailable",
            "mcp": bool(os.getenv("TWIGGY_MCP_URL")), "request_rules": commerce.request_rules(),
            "meal": meal}


@app.get("/api/context")
def context(weather: bool = False):
    p = profile()
    hour = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30))).hour
    meal = "Breakfast" if 5 <= hour < 11 else "Lunch" if 11 <= hour < 16 else "Evening" if 16 <= hour < 19 else "Dinner"
    label = f"{meal} suggestions"
    filters = {"cuisine": "South Indian" if meal == "Breakfast" else "North Indian" if meal == "Dinner" else "",
               "limit": 6}
    if weather:
        city = p["city"]
        cached = weather_cache.get(city)
        if cached and time.time() - cached[0] < 600:
            current = cached[1]
        else:
            lat, lng = CITIES[city]
            url = "https://api.open-meteo.com/v1/forecast?" + urlencode({
                "latitude": lat, "longitude": lng, "current": "temperature_2m,weather_code"})
            try:
                with urlopen(url, timeout=8) as response:
                    current = json.load(response)["current"]
                weather_cache[city] = (time.time(), current)
            except Exception:
                raise commerce.RuleError("WEATHER_UNAVAILABLE", "Weather is unavailable right now.")
        label = f"{city}: {current['temperature_2m']}°C · Weather-based suggestions"
        if current["weather_code"] >= 51:
            filters["min_spice"] = 3
        elif current["temperature_2m"] >= 30:
            filters["max_spice"] = 2
    return {"label": label, "dishes": search(filters, p), "weather": weather}


@app.get("/api/profile")
def get_profile():
    return profile()


@app.put("/api/profile")
def update_profile(p: Profile):
    return commerce.save_profile(p.model_dump())


@app.get("/api/dishes")
def dishes(query: str = "", cuisine: str = "", max_price: int | None = None,
           min_spice: int = 1, restaurant_id: str = "", limit: int = 30, diet: str = "",
           category: str = "", quick: bool = False, affordable: bool = False, offset: int = 0):
    f = {"query": query, "cuisine": cuisine, "min_spice": min_spice, "limit": limit}
    if max_price is not None:
        f["max_price"] = max_price
    if restaurant_id:
        f["restaurant_id"] = restaurant_id
    if diet:
        f["diet"] = diet
    if category:
        f["category"] = category
    f.update(quick=quick, affordable=affordable, category=category, diet=diet, offset=offset)
    return {"dishes": search(f)}


@app.get("/api/dish/{dish_id}")
def dish_detail(dish_id: str):
    with connect() as db:
        d = get_dish(db, dish_id, profile())
    if not d:
        raise commerce.RuleError("ITEM_UNAVAILABLE", "Dish not found.")
    return d


@app.get("/api/recommendations")
def recommendations():
    history = commerce.orders()
    ordered = {d["id"] for o in history if o["status"] != "Cancelled" for d in o["items"]}
    cuisines = {d["cuisine"] for o in history if o["status"] != "Cancelled" for d in o["items"]}
    rows = search({"limit": 100})
    rows.sort(key=lambda d: (d["id"] not in ordered, d["cuisine"] not in cuisines,
                             -d["rating"], d["eta"], d["price"]))
    seen, chosen = set(), []
    for d in rows:
        base = d["name"].split(" (")[0].lower()
        if base not in seen:
            seen.add(base)
            chosen.append(d)
    return {"dishes": chosen, "has_history": bool(ordered)}


@app.get("/api/restaurants")
def restaurants():
    with connect() as db:
        rows = db.execute("SELECT id,name,city,cuisine,rating,open_hours,is_open,price_band FROM restaurants WHERE city=? AND is_open=1 ORDER BY rating DESC", (profile()["city"],))
        return {"restaurants": [dict(r) for r in rows]}


@app.get("/api/cart")
def get_cart():
    return commerce.view_cart()


@app.post("/api/cart")
def update_cart(c: CartChange):
    return commerce.change_cart(c.dish_id, c.quantity, c.mode)


@app.delete("/api/cart")
def delete_cart():
    return commerce.clear_cart()


@app.delete("/api/request-rules")
def reset_request():
    commerce.reset_request_rules()
    return {"ok": True}


@app.post("/api/preview")
def order_preview():
    return commerce.preview()


@app.post("/api/orders")
def order_place(p: Place):
    return commerce.place(p.confirmation_id, p.additional_confirmation)


@app.get("/api/orders")
def order_history():
    return {"orders": commerce.orders()}


@app.post("/api/orders/{order_id}/cancel")
def order_cancel(order_id: str):
    return commerce.cancel(order_id)


@app.post("/api/assistant")
async def chat(m: Message):
    async def events():
        async for line in genie.respond(m.text, m.context, m.last_dish):
            if m.conversation_id:
                item = json.loads(line)
                if item["event"] == "reply" and not item["data"].get("error"):
                    conversations.append(m.conversation_id, m.text, item["data"])
            yield line

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.get("/api/conversations/active")
def active_conversation():
    return conversations.active()


@app.post("/api/conversations")
def new_conversation():
    commerce.reset_request_rules()
    return conversations.create()


@app.get("/api/conversations")
def list_conversations():
    return {"conversations": conversations.listing()}


@app.post("/api/conversations/{ident}/select")
def select_conversation(ident: str):
    result = conversations.select(ident)
    if result is None:
        raise commerce.RuleError("NOT_FOUND", "Conversation not found.")
    turns = result["turns"]
    commerce.set_request_rules(turns[-1]["reply"].get("context", {}).get("limits", {}) if turns else {})
    return result
