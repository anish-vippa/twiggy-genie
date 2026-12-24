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

from . import assistant, commerce
from .catalogue import CITIES, DB, connect, profile, search, seed

WEB = Path(__file__).resolve().parents[1] / "web"
weather_cache = {}


@asynccontextmanager
async def lifespan(app):
    if not DB.exists():
        seed()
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


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/api/bootstrap")
def bootstrap():
    hour = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30))).hour
    meal = "Breakfast" if 5 <= hour < 11 else "Lunch" if 11 <= hour < 16 else "Evening" if 16 <= hour < 19 else "Dinner"
    return {"profile": profile(), "cities": list(CITIES), "cart": commerce.view_cart(),
            "mode": "Gemini" if os.getenv("GEMINI_API_KEY") else "Local assistant",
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
           min_spice: int = 1, restaurant_id: str = "", limit: int = 30, diet: str = ""):
    f = {"query": query, "cuisine": cuisine, "min_spice": min_spice, "limit": limit}
    if max_price is not None:
        f["max_price"] = max_price
    if restaurant_id:
        f["restaurant_id"] = restaurant_id
    if diet:
        f["diet"] = diet
    return {"dishes": search(f)}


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


async def mcp_call(name, arguments):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client(os.environ["TWIGGY_MCP_URL"]) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            if result.isError:
                raise RuntimeError("MCP search failed")
            if result.structuredContent:
                return result.structuredContent
            return json.loads(result.content[0].text)


@app.post("/api/assistant")
async def chat(m: Message):
    async def events():
        try:
            yield json.dumps({"event": "start"}) + "\n"
            reply = assistant.local_reply(m.text, m.last_dish, defer_search=True)
            if "action" in reply:
                name, args = reply["action"], reply["arguments"]
                if name in ("track_latest", "cancel_latest", "usual"):
                    previous = commerce.orders()
                    if not previous:
                        reply = {"message": "You have no previous orders yet.", "trace": []}
                    elif name == "usual":
                        items = []
                        with connect() as db:
                            from .catalogue import get_dish
                            for old in previous[0]["items"]:
                                d = get_dish(db, old["id"], profile())
                                if d:
                                    try:
                                        commerce.validate(d, profile())
                                        if d["price"] <= profile()["budget"]:
                                            items.append(d)
                                    except commerce.RuleError:
                                        continue
                        reply = {"message": "Here are available dishes from your latest order. Choose one to add."
                                 if items else "Your latest dishes do not fit your current preferences.",
                                 "items": items, "trace": []}
                    else:
                        tool = "track_order" if name == "track_latest" else "cancel_order"
                        ident = previous[0]["id"]
                        if os.getenv("TWIGGY_MCP_URL"):
                            result = await mcp_call(tool, {"order_id": ident})
                        elif tool == "cancel_order":
                            result = commerce.cancel(ident)
                        else:
                            result = previous[0]
                        reply = {"message": "Latest order status: " + result["status"] + ".",
                                 "trace": [tool]}
                else:
                    if os.getenv("TWIGGY_MCP_URL"):
                        result = await mcp_call(name, args)
                    elif name == "update_cart":
                        result = commerce.change_cart(args["dish_id"], args["quantity"], "set")
                    else:
                        result = commerce.clear_cart()
                    reply = {"message": reply["message"], "cart": result, "trace": [name]}
            if "filters" in reply:
                filters = reply["filters"]
                if m.text.lower().startswith(("actually", "keep it", "under ", "less spicy")):
                    filters = {**commerce.request_rules(), **filters}
                if os.getenv("GEMINI_API_KEY"):
                    proposed = assistant.gemini_plan(m.text)
                    # Preserve locally recognized constraints when the model omits them.
                    filters = {**proposed, **filters}
                    filters.pop("city", None)
                if os.getenv("TWIGGY_MCP_URL"):
                    items = (await mcp_call("search_restaurants", filters))["dishes"]
                else:
                    items = search(filters)
                commerce.set_request_rules(filters)
                quantity = reply.get("quantity", 1)
                budget = min(profile()["budget"], filters.get("max_price", profile()["budget"]))
                if quantity > 1:
                    items = [d for d in items if d["price"] * quantity <= budget]
                reply = {"message": ("Here are dishes matching your request and preferences. Choose one to add it."
                                     if items else "No matching dishes found. Would you like to try a different dish or adjust your budget?"),
                         "items": items, "quantity": quantity, "trace": ["search_restaurants"],
                         "request_rules": commerce.request_rules()}
                if not items and quantity > 1:
                    reply["message"] = "I couldn't find enough matching dishes within your budget. Would you like to change the quantity or budget?"
                if any(word in m.text.lower() for word in ("ke andar", "bina ", "dikhao", "khaana")) or profile().get("language") == "Hinglish":
                    if items:
                        reply["message"] = "Aapki preferences ke hisaab se ye dishes mil sakti hain. Cart mein add karne ke liye ek choose karein."
            for name in reply.get("trace", []):
                yield json.dumps({"event": "tool", "name": name}) + "\n"
            if os.getenv("GEMINI_API_KEY") and reply.get("items"):
                try:
                    for chunk in assistant.gemini_explain_stream(m.text, reply["items"], reply.get("quantity", 1)):
                        yield json.dumps({"event": "delta", "text": chunk}) + "\n"
                        reply["streamed"] = True
                except Exception:
                    pass
            yield json.dumps({"event": "reply", "data": reply}) + "\n"
        except commerce.RuleError as exc:
            yield json.dumps({"event": "reply", "data": {"message": exc.message, "trace": []}}) + "\n"
        except Exception:
            yield json.dumps({"event": "reply", "data": {"message": "The assistant service is unavailable. Please try again.", "trace": []}}) + "\n"
    return StreamingResponse(events(), media_type="application/x-ndjson")
