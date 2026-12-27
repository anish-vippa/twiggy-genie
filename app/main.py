"""FastAPI web app, REST commerce API, auth/eval-token endpoints, and mounted authenticated /mcp server."""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import auth, commerce, config, conversations, favorites, genie, groups, mcp_server, metrics, suggestions
from .catalogue import CITIES, DB, connect, get_dish, profile, search, seed

WEB = Path(__file__).resolve().parents[1] / "web"
COOKIE_NAME = "twiggy_session"
weather_cache = {}

# Build authenticated Streamable HTTP MCP ASGI app once so FastAPI shares its lifespan.
_mcp_asgi = mcp_server.build_authenticated_app()


@asynccontextmanager
async def lifespan(app):
    if any(not (DB.parent / name).exists() for name in ("restaurants.json", "dishes.json")) and os.getenv("TWIGGY_AUTO_SEED") == "1":
        from scripts.seed import ensure_seeded
        ensure_seeded()
    elif not DB.exists():
        seed()
    else:
        auth.initialize()
    conversations.initialize()
    favorites.initialize()
    metrics.initialize()
    groups.initialize()
    async with mcp_server.mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie",
    description="AI-powered food ordering platform with authenticated Commerce API and remote Streamable HTTP MCP at /mcp.",
    lifespan=lifespan,
)


class _MCPMountMiddleware:
    """Serve /mcp and /mcp/ directly through the authenticated MCP ASGI app without 307 redirects."""

    def __init__(self, wrapped):
        self.wrapped = wrapped

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] in ("/mcp", "/mcp/"):
            new_scope = dict(scope)
            new_scope["path"] = "/"
            new_scope["raw_path"] = b"/"
            await _mcp_asgi(new_scope, receive, send)
            return
        await self.wrapped(scope, receive, send)


app.add_middleware(_MCPMountMiddleware)
origins = config.cors_origins()
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.exception_handler(commerce.RuleError)
async def rule_error(request: Request, exc: commerce.RuleError):
    return JSONResponse(status_code=400, content=exc.as_dict())


@app.exception_handler(auth.AuthError)
async def auth_error(request: Request, exc: auth.AuthError):
    return JSONResponse(status_code=exc.status_code, content=exc.as_dict())


def extract_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(COOKIE_NAME)


def _set_session_cookie(response: Response, token: str):
    secure = os.getenv("TWIGGY_COOKIE_SECURE", "0") == "1"
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=config.session_ttl_seconds(),
        path="/",
    )


async def require_user(request: Request):
    """Authenticate REST API calls via Bearer token or HttpOnly session cookie."""
    token = extract_token(request)
    user = auth.authenticate_token(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Authentication required."})
    ctx_tok = auth.current_user_id.set(user["id"])
    request.state.auth_token = token
    try:
        yield user
    finally:
        auth.current_user_id.reset(ctx_tok)


async def optional_user(request: Request):
    token = extract_token(request)
    user = auth.authenticate_token(token) if token else None
    ctx_tok = auth.current_user_id.set(user["id"]) if user else None
    request.state.auth_token = token if user else None
    try:
        yield user
    finally:
        if ctx_tok is not None:
            auth.current_user_id.reset(ctx_tok)


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="Guest", max_length=80)
    address: str = Field(default="", max_length=240)
    city: str = "Bengaluru"
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=1, le=100000)
    language: str = "English"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Hyderabad"
    budget: int = Field(default=500, ge=1, le=100000)
    address: str = ""
    name: str = "Eval User"


class Profile(BaseModel):
    name: str = Field(default="Guest", max_length=80)
    address: str = Field(default="", max_length=240)
    city: str
    diet: str
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(ge=1, le=100000)
    language: str = "English"


class CartChange(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=20)
    mode: str = "add"


class PreviewRequest(BaseModel):
    coupon_code: str | None = Field(default=None, max_length=32)
    scheduled_for: str | None = Field(default=None, max_length=40)


class GroupCreate(BaseModel):
    title: str = Field(default="Group Order", max_length=80)
    budget: int | None = Field(default=None, ge=1, le=100000)


class GroupJoin(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    diet: str | None = None
    allergens: list[str] | None = None


class GroupItemAdd(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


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


@app.get("/favicon.ico")
def favicon():
    return FileResponse(WEB / "favicon.png", media_type="image/png")


@app.get("/sw.js")
def service_worker():
    return FileResponse(WEB / "sw.js", media_type="application/javascript")


@app.get("/metrics")
def metrics_page():
    return FileResponse(WEB / "metrics.html")


@app.get("/api/metrics")
def metrics_api():
    return metrics.summary()


@app.get("/api/health")
def health():
    with connect() as db:
        count = db.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    cfg = config.config_status()
    return {
        "status": "ok",
        "catalogue_dishes": count,
        "mcp_endpoint": "/mcp",
        "gemini_configured": cfg["gemini_configured"],
        "mcp_configured": bool(os.getenv("TWIGGY_MCP_URL")),
        "fallback_provider": cfg["fallback_provider"],
        "fallback_configured": cfg["groq_configured"] if cfg["fallback_provider"] == "groq" else False,
    }


@app.post("/api/auth/signup")
def auth_signup(body: SignupRequest, response: Response):
    user, token = auth.signup(
        email=body.email, password=body.password, name=body.name, address=body.address,
        city=body.city, diet=body.diet, allergens=body.allergens, budget=body.budget,
        language=body.language,
    )
    _set_session_cookie(response, token)
    return {"user": user, "token": token}


@app.post("/api/auth/login")
def auth_login(body: LoginRequest, response: Response):
    user, token = auth.login(body.email, body.password)
    _set_session_cookie(response, token)
    return {"user": user, "token": token}


@app.post("/api/auth/guest")
def auth_guest(response: Response):
    user, token = auth.guest_session()
    _set_session_cookie(response, token)
    return {"user": user, "token": token}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    auth.revoke_token(extract_token(request))
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(user=Depends(require_user)):
    return {"user": user}


@app.post("/api/eval/token")
def eval_token(body: EvalTokenRequest):
    """Competition evaluator endpoint: create a fresh isolated user and return a Bearer token."""
    _, token = auth.create_eval_user(
        diet=body.diet, allergens=body.allergens, city=body.city,
        budget=body.budget, address=body.address, name=body.name,
    )
    return {"token": token}


@app.get("/api/bootstrap")
def bootstrap(user=Depends(require_user)):
    hour = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30))).hour
    meal = "Breakfast" if 5 <= hour < 11 else "Lunch" if 11 <= hour < 16 else "Evening" if 16 <= hour < 19 else "Dinner"
    cfg = config.config_status()
    return {
        "profile": user,
        "cities": list(CITIES),
        "cart": commerce.view_cart(),
        "mode": "Gemini" if cfg["gemini_configured"] else (
            "Groq" if (cfg["fallback_provider"] == "groq" and cfg["groq_configured"]) else "Unavailable"
        ),
        "mcp": bool(os.getenv("TWIGGY_MCP_URL")),
        "request_rules": commerce.request_rules(),
        "favorites": favorites.favorite_ids(),
        "meal": meal,
    }


@app.get("/api/context")
def context(weather: bool = False, user=Depends(require_user)):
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
def get_profile(user=Depends(require_user)):
    return user


@app.put("/api/profile")
def update_profile(p: Profile, user=Depends(require_user)):
    return commerce.save_profile(p.model_dump())


@app.get("/api/dishes")
def dishes(query: str = "", cuisine: str = "", max_price: int | None = None,
           min_spice: int = 1, max_spice: int = 5, max_eta: int | None = None,
           min_rating: float = 0, restaurant_id: str = "", limit: int = 30, diet: str = "",
           category: str = "", quick: bool = False, affordable: bool = False, offset: int = 0,
           user=Depends(require_user)):
    f = {"query": query, "cuisine": cuisine, "min_spice": min_spice, "max_spice": max_spice,
         "min_rating": min_rating, "limit": limit, "dish_only": True}
    if max_price is not None:
        f["max_price"] = max_price
    if max_eta is not None:
        f["max_eta"] = max_eta
    if restaurant_id:
        f["restaurant_id"] = restaurant_id
    if diet:
        f["diet"] = diet
    if category:
        f["category"] = category
    f.update(quick=quick, affordable=affordable, offset=offset)
    return {"dishes": search(f)}


@app.get("/api/suggestions")
def search_suggestions(q: str = "", limit: int = 10, user=Depends(require_user)):
    return {"suggestions": suggestions.suggest(q, limit)}


@app.get("/api/favorites")
def favorite_list(user=Depends(require_user)):
    return {"favorites": favorites.listing()}


@app.put("/api/favorites/{kind}/{item_id}")
def favorite_add(kind: Literal["dish", "restaurant"], item_id: str, user=Depends(require_user)):
    result = favorites.set_favorite(kind, item_id, True)
    if not result:
        raise commerce.RuleError("ITEM_UNAVAILABLE", "This item was not found in the catalogue.")
    return result


@app.delete("/api/favorites/{kind}/{item_id}")
def favorite_remove(kind: Literal["dish", "restaurant"], item_id: str, user=Depends(require_user)):
    return favorites.set_favorite(kind, item_id, False)


@app.get("/api/dish/{dish_id}")
def dish_detail(dish_id: str, user=Depends(require_user)):
    with connect() as db:
        d = get_dish(db, dish_id, profile())
    if not d:
        raise commerce.RuleError("ITEM_UNAVAILABLE", "Dish not found.")
    return d


@app.get("/api/recommendations")
def recommendations(user=Depends(require_user)):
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
def restaurants(city: str = "", cuisine: str = "", price_band: int | None = None,
                min_rating: float = 0, open_only: bool = True, q: str = "",
                user=Depends(require_user)):
    target_city = city or profile()["city"]
    clauses = ["city=?"]
    params = [target_city]
    if open_only:
        clauses.append("is_open=1")
    if cuisine:
        clauses.append("LOWER(cuisine)=LOWER(?)")
        params.append(cuisine)
    if price_band is not None:
        clauses.append("price_band<=?")
        params.append(price_band)
    if min_rating > 0:
        clauses.append("rating>=?")
        params.append(min_rating)
    if q:
        clauses.append("(LOWER(name) LIKE ? OR LOWER(cuisine) LIKE ?)")
        like = f"%{q.lower()}%"
        params.extend([like, like])
    sql = ("SELECT id,name,city,cuisine,rating,open_hours,is_open,price_band "
           "FROM restaurants WHERE " + " AND ".join(clauses) + " ORDER BY rating DESC")
    with connect() as db:
        rows = db.execute(sql, params)
        return {"restaurants": [dict(r) for r in rows]}


@app.get("/api/cart")
def get_cart(user=Depends(require_user)):
    return commerce.view_cart()


@app.post("/api/cart")
def update_cart(c: CartChange, user=Depends(require_user)):
    return commerce.change_cart(c.dish_id, c.quantity, c.mode)


@app.delete("/api/cart")
def delete_cart(user=Depends(require_user)):
    return commerce.clear_cart()


@app.delete("/api/request-rules")
def reset_request(user=Depends(require_user)):
    commerce.reset_request_rules()
    return {"ok": True}


@app.get("/api/coupons")
def list_coupons(user=Depends(require_user)):
    return {"coupons": [{"code": k, **v} for k, v in commerce.COUPONS.items()]}


@app.post("/api/preview")
def order_preview(body: PreviewRequest | None = None, user=Depends(require_user)):
    return commerce.preview(
        coupon_code=body.coupon_code if body else None,
        scheduled_for=body.scheduled_for if body else None,
    )


@app.post("/api/groups")
def group_create(body: GroupCreate, user=Depends(require_user)):
    return groups.create_group(user, body.title, body.budget)


@app.get("/api/groups/{group_id}")
def group_get(group_id: str, user=Depends(require_user)):
    return groups.get_group(group_id, user)


@app.post("/api/groups/{group_id}/join")
def group_join(group_id: str, body: GroupJoin, user=Depends(require_user)):
    return groups.join_group(group_id, user, body.name, body.diet, body.allergens)


@app.post("/api/groups/{group_id}/items")
def group_add_item(group_id: str, body: GroupItemAdd, user=Depends(require_user)):
    return groups.add_group_item(group_id, user, body.dish_id, body.quantity)


@app.delete("/api/groups/{group_id}/items/{item_id}")
def group_remove_item(group_id: str, item_id: str, user=Depends(require_user)):
    return groups.remove_group_item(group_id, user, item_id)


@app.post("/api/groups/{group_id}/checkout")
def group_checkout(group_id: str, user=Depends(require_user)):
    return groups.checkout_group(group_id, user)


@app.post("/api/orders")
def order_place(p: Place, user=Depends(require_user)):
    return commerce.place(p.confirmation_id, p.additional_confirmation)


@app.get("/api/orders")
def order_history(user=Depends(require_user)):
    return {"orders": commerce.orders()}


@app.get("/api/orders/{order_id}")
def order_get(order_id: str, user=Depends(require_user)):
    return commerce.track(order_id)


@app.get("/api/orders/{order_id}/stream")
async def order_stream(order_id: str, request: Request, user=Depends(require_user)):
    """Server-Sent Events stream pushing order lifecycle updates for the authenticated user."""
    uid = user["id"]

    async def event_gen():
        last_status = None
        for _ in range(30):
            if await request.is_disconnected():
                break
            tok = auth.current_user_id.set(uid)
            try:
                current = commerce.track(order_id)
            except commerce.RuleError as exc:
                yield f"event: error\ndata: {json.dumps(exc.as_dict())}\n\n"
                break
            finally:
                auth.current_user_id.reset(tok)
            if current["status"] != last_status:
                last_status = current["status"]
                yield f"data: {json.dumps(current)}\n\n"
            if current["status"] in ("DELIVERED", "Cancelled"):
                break
            await asyncio.sleep(5)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/api/orders/{order_id}/repeat")
def order_repeat(order_id: str, user=Depends(require_user)):
    return commerce.repeat_order(order_id)


@app.post("/api/orders/{order_id}/cancel")
def order_cancel(order_id: str, user=Depends(require_user)):
    return commerce.cancel(order_id)


@app.post("/api/assistant")
async def chat(m: Message, request: Request, user=Depends(require_user)):
    uid = user["id"]
    tok = request.state.auth_token

    async def events():
        ctx_tok = auth.current_user_id.set(uid)
        try:
            async for line in genie.respond(m.text, m.context, m.last_dish, bearer_token=tok):
                if m.conversation_id:
                    item = json.loads(line)
                    if item["event"] == "reply" and not item["data"].get("error"):
                        conversations.append(m.conversation_id, m.text, item["data"])
                yield line
        finally:
            auth.current_user_id.reset(ctx_tok)

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.get("/api/conversations/active")
def active_conversation(user=Depends(require_user)):
    return conversations.active()


@app.post("/api/conversations")
def new_conversation(user=Depends(require_user)):
    commerce.reset_request_rules()
    return conversations.create()


@app.get("/api/conversations")
def list_conversations(user=Depends(require_user)):
    return {"conversations": conversations.listing()}


@app.post("/api/conversations/{ident}/select")
def select_conversation(ident: str, user=Depends(require_user)):
    result = conversations.select(ident)
    if result is None:
        raise commerce.RuleError("NOT_FOUND", "Conversation not found.")
    turns = result["turns"]
    commerce.set_request_rules(turns[-1]["reply"].get("context", {}).get("limits", {}) if turns else {})
    return result
