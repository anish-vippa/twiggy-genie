"""Authenticated Streamable HTTP MCP server mounted at /mcp (or standalone via python -m app.mcp_server)."""
import json
import os
from typing import Any, TypedDict

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from typing_extensions import NotRequired


class ToolErrorInfo(TypedDict):
    code: str
    message: str
    details: dict[str, Any]


class SearchDishesOut(TypedDict):
    dishes: NotRequired[list[dict[str, Any]] | None]
    quantity: NotRequired[int | None]
    empty_reason: NotRequired[str | None]
    alternatives: NotRequired[dict[str, Any] | None]
    error: NotRequired[ToolErrorInfo | None]


class SearchRestaurantsOut(TypedDict):
    restaurants: NotRequired[list[dict[str, Any]] | None]
    dishes: NotRequired[list[dict[str, Any]] | None]
    quantity: NotRequired[int | None]
    error: NotRequired[ToolErrorInfo | None]


class MenuOut(TypedDict):
    dishes: NotRequired[list[dict[str, Any]] | None]
    error: NotRequired[ToolErrorInfo | None]


class CartOut(TypedDict):
    items: NotRequired[list[dict[str, Any]] | None]
    subtotal: NotRequired[int | None]
    delivery: NotRequired[int | None]
    total: NotRequired[int | None]
    budget: NotRequired[int | None]
    within_budget: NotRequired[bool | None]
    eta: NotRequired[int | None]
    error: NotRequired[ToolErrorInfo | None]


class RepeatOrderOut(TypedDict):
    cart: NotRequired[dict[str, Any] | None]
    changes: NotRequired[list[dict[str, Any]] | None]
    order_id: NotRequired[str | None]
    error: NotRequired[ToolErrorInfo | None]


class PreviewOut(TypedDict):
    confirmation_id: NotRequired[str | None]
    expires_at: NotRequired[float | None]
    additional_confirmation: NotRequired[bool | None]
    items: NotRequired[list[dict[str, Any]] | None]
    subtotal: NotRequired[int | None]
    discount: NotRequired[int | None]
    coupon_code: NotRequired[str | None]
    scheduled_for: NotRequired[str | None]
    delivery: NotRequired[int | None]
    total: NotRequired[int | None]
    budget: NotRequired[int | None]
    within_budget: NotRequired[bool | None]
    eta: NotRequired[int | None]
    error: NotRequired[ToolErrorInfo | None]


class OrderOut(TypedDict):
    id: NotRequired[str | None]
    created: NotRequired[float | None]
    status: NotRequired[str | None]
    timeline: NotRequired[list[str] | None]
    restaurant_lat: NotRequired[float | None]
    restaurant_lng: NotRequired[float | None]
    delivery_lat: NotRequired[float | None]
    delivery_lng: NotRequired[float | None]
    city: NotRequired[str | None]
    location_estimated: NotRequired[bool | None]
    rider_progress: NotRequired[float | None]
    estimated_remaining_minutes: NotRequired[int | None]
    discount: NotRequired[int | None]
    coupon_code: NotRequired[str | None]
    scheduled_for: NotRequired[str | None]
    items: NotRequired[list[dict[str, Any]] | None]
    subtotal: NotRequired[int | None]
    delivery: NotRequired[int | None]
    total: NotRequired[int | None]
    budget: NotRequired[int | None]
    within_budget: NotRequired[bool | None]
    eta: NotRequired[int | None]
    error: NotRequired[ToolErrorInfo | None]


class OrderListOut(TypedDict):
    orders: list[dict[str, Any]]


from . import auth
from .catalogue import compatible, menu, profile, search, seed
from .commerce import RuleError, cancel, change_cart, orders, place, preview, track
from .commerce import clear_cart as clear_cart_impl
from .commerce import repeat_order as repeat_order_impl
from .commerce import view_cart as view_cart_impl
from .retrieval import explain_empty_search, normalize, smart_alternatives
from .retrieval import search_dishes as retrieve_dishes
from .semantics import base_name

# Disable DNS-rebinding host allowlist so public PaaS domains work behind reverse proxies;
# access control is strictly enforced by bearer-token authentication in MCPAuthMiddleware.
mcp = FastMCP(
    "Twiggy Genie",
    host=os.getenv("TWIGGY_MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("TWIGGY_MCP_PORT", "8001")),
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def commerce_result(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except RuleError as exc:
        return {"error": exc.as_dict()}


@mcp.tool()
def search_dishes(query: str, city: str | None = None, cuisine: str | None = None, max_price: int | None = None,
                  diet: str | None = None, exclude: list[str] | None = None, min_spice: int | None = None,
                  max_spice: int | None = None, max_eta: int | None = None, open_only: bool = True,
                  servings: int = 1, limit: int = 5, exclude_ids: list[str] | None = None,
                  sort: str | None = None) -> SearchDishesOut:
    """Search individual dishes by name or craving using structured local retrieval.

    Use this for all food recommendations. City defaults to the authenticated user's profile.
    Price is the total budget for the requested servings. Diet and allergen rules always apply.
    """
    try:
        dishes = retrieve_dishes(query, city=city, cuisine=cuisine, max_price=max_price, diet=diet, exclude=exclude,
                                 min_spice=min_spice, max_spice=max_spice, max_eta=max_eta,
                                 open_only=open_only, servings=servings,
                                 limit=20 if exclude_ids else limit, sort=sort)
    except ValueError as exc:
        return {"error": {"code": "INVALID_INPUT", "message": str(exc), "details": {}}}
    if exclude_ids:
        from .catalogue import connect
        with connect() as db:
            marks = ",".join("?" for _ in exclude_ids)
            excluded_bases = {normalize(base_name(r[0])) for r in
                              db.execute(f"SELECT name FROM dishes WHERE id IN ({marks})", list(exclude_ids))}
        dishes = [d for d in dishes if d["id"] not in exclude_ids
                  and normalize(d["base_name"]) not in excluded_bases][:max(1, min(limit, 20))]
    payload = {"dishes": dishes, "quantity": max(1, min(servings, 20))}
    if not dishes:
        payload["empty_reason"] = explain_empty_search(
            query, city=city, cuisine=cuisine, max_price=max_price, diet=diet, exclude=exclude,
            min_spice=min_spice, max_spice=max_spice, max_eta=max_eta, servings=servings, open_only=open_only)
        alts = smart_alternatives(query, city=city, max_price=max_price, diet=diet, exclude=exclude)
        if alts:
            payload["alternatives"] = alts
    return payload


@mcp.tool()
def search_restaurants(city: str | None = None, cuisine: str | None = None,
                       diet: str | None = None, exclude: list[str] | None = None,
                       max_price: int | None = None, max_eta: int | None = None,
                       min_spice: int | None = None, max_spice: int | None = None, min_rating: float | None = None,
                       query: str | None = None, category: str | None = None,
                       quick: bool = False, affordable: bool = False, limit: int = 20, servings: int = 1) -> SearchRestaurantsOut:
    """Find open restaurants with matching dishes in the authenticated user's city."""
    f = {k: v for k, v in locals().items() if v is not None}
    servings = max(1, min(servings, 20))
    if servings > 1:
        f["max_price"] = min(f.get("max_price", profile()["budget"]), profile()["budget"]) // servings
    dishes = search(f)
    restaurants = {}
    for d in dishes:
        restaurants.setdefault(d["restaurant_id"], {
            "id": d["restaurant_id"], "name": d["restaurant"], "city": d["city"],
            "cuisine": d["cuisine"], "rating": d["restaurant_rating"]})
    return {"restaurants": list(restaurants.values()), "dishes": dishes, "quantity": servings}


@mcp.tool()
def get_menu(restaurant_id: str, limit: int = 30, eligible_only: bool = False,
             max_price: int | None = None, exclude: list[str] | None = None,
             max_eta: int | None = None, min_spice: int = 1, max_spice: int = 5) -> MenuOut:
    """Return the catalogue menu for a restaurant."""
    dishes = menu(restaurant_id, limit)
    if eligible_only:
        p = profile()
        ceiling = min(p["budget"], max_price if max_price is not None else p["budget"])
        dishes = [d for d in dishes if d["is_open"] and d["city"] == p["city"]
                  and d["price"] <= ceiling and d["eta"] <= (max_eta if max_eta is not None else 10000)
                  and min_spice <= d["spice_level"] <= max_spice
                  and compatible(d, p, exclude or [])]
    return {"dishes": dishes}


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1, max_total: int | None = None,
                exclude: list[str] | None = None) -> CartOut:
    """Add an eligible dish to the authenticated user's cart."""
    return commerce_result(change_cart, dish_id, quantity, max_total=max_total, exclude=exclude)


@mcp.tool()
def view_cart() -> CartOut:
    """Show the authenticated user's current cart."""
    return view_cart_impl()


@mcp.tool()
def update_cart(dish_id: str, quantity: int, max_total: int | None = None,
                exclude: list[str] | None = None) -> CartOut:
    """Set the quantity of a cart dish, or remove it with zero."""
    return commerce_result(change_cart, dish_id, quantity, "set", max_total=max_total, exclude=exclude)


@mcp.tool()
def repeat_order(order_id: str | None = None) -> RepeatOrderOut:
    """Add a previous order belonging to the user to the cart after re-validating constraints."""
    return commerce_result(repeat_order_impl, order_id)


@mcp.tool()
def clear_cart() -> CartOut:
    """Remove all dishes from the authenticated user's cart."""
    return clear_cart_impl()


@mcp.tool()
def preview_order() -> PreviewOut:
    """Prepare an order summary and return an expiring user-bound confirmation_id."""
    return commerce_result(preview)


@mcp.tool()
def place_order(confirmation_id: str, additional_confirmation: bool = False) -> OrderOut:
    """Place the reviewed order using a valid confirmation_id belonging to the authenticated user."""
    return commerce_result(place, confirmation_id, additional_confirmation)


@mcp.tool()
def track_order(order_id: str) -> OrderOut:
    """Read the status of an order belonging to the authenticated user."""
    return commerce_result(track, order_id)


@mcp.tool()
def list_orders() -> OrderListOut:
    """List recent orders belonging to the authenticated user."""
    return {"orders": orders()[:10]}


@mcp.tool()
def cancel_order(order_id: str) -> OrderOut:
    """Cancel an order belonging to the authenticated user before dispatch."""
    return commerce_result(cancel, order_id)


class MCPAuthMiddleware:
    """ASGI bearer-token authentication wrapper for the Streamable HTTP MCP app."""

    def __init__(self, asgi_app, *, require_auth: bool = True):
        self.app = asgi_app
        self.require_auth = require_auth

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")
        token = None
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        user = auth.authenticate_token(token) if token else None
        if self.require_auth and not user:
            body = json.dumps({"error": "UNAUTHORIZED", "message": "Valid Bearer token required."}).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b"Bearer"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return
        ctx_token = auth.current_user_id.set(user["id"] if user else auth.LOCAL_GUEST_ID)
        try:
            await self.app(scope, receive, send)
        finally:
            auth.current_user_id.reset(ctx_token)


def build_authenticated_app():
    require_auth = os.getenv("TWIGGY_MCP_REQUIRE_AUTH", "1") != "0"
    return MCPAuthMiddleware(mcp.streamable_http_app(), require_auth=require_auth)


if __name__ == "__main__":
    import uvicorn
    seed()
    auth.initialize()
    port = int(os.getenv("TWIGGY_MCP_PORT", "8001"))
    host = os.getenv("TWIGGY_MCP_HOST", "127.0.0.1")
    uvicorn.run(build_authenticated_app(), host=host, port=port)
