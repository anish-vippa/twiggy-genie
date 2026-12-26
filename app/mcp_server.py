"""Optional local Streamable HTTP MCP server. Run with python -m app.mcp_server."""
import os

from mcp.server.fastmcp import FastMCP

from .catalogue import compatible, connect, menu, profile, search, seed
from .commerce import cancel, change_cart, order_details, orders, place, preview
from .commerce import clear_cart as clear_cart_impl
from .commerce import view_cart as view_cart_impl
from .retrieval import search_dishes as retrieve_dishes

mcp = FastMCP("Twiggy Genie", host="127.0.0.1", port=int(os.getenv("TWIGGY_MCP_PORT", "8001")),
              stateless_http=True, json_response=True)


@mcp.tool()
def search_dishes(query: str, city: str | None = None, cuisine: str | None = None, max_price: int | None = None,
                 diet: str | None = None, exclude: list[str] | None = None, min_spice: int | None = None,
                 max_spice: int | None = None, max_eta: int | None = None, open_only: bool = True,
                 servings: int = 1, limit: int = 5) -> dict:
    """Search individual dishes by name or craving using hybrid local retrieval.

    Use this for all food recommendations. City defaults to the saved profile. Price is the
    total budget for the requested servings. Dietary and listed allergen constraints always apply.
    """
    dishes = retrieve_dishes(query, city=city, cuisine=cuisine, max_price=max_price, diet=diet, exclude=exclude,
                             min_spice=min_spice, max_spice=max_spice, max_eta=max_eta,
                             open_only=open_only, servings=servings, limit=limit)
    return {"dishes": dishes, "quantity": max(1, min(servings, 20))}


@mcp.tool()
def search_restaurants(city: str | None = None, cuisine: str | None = None,
                       diet: str | None = None, exclude: list[str] | None = None,
                       max_price: int | None = None, max_eta: int | None = None,
                       min_spice: int | None = None, max_spice: int | None = None, min_rating: float | None = None,
                       query: str | None = None, category: str | None = None,
                       quick: bool = False, affordable: bool = False, limit: int = 20, servings: int = 1) -> dict:
    """Find open restaurants with matching dishes in the local profile's city."""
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
             max_eta: int | None = None, min_spice: int = 1, max_spice: int = 5) -> dict:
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
                exclude: list[str] | None = None) -> dict:
    """Add an eligible dish to the local cart."""
    return change_cart(dish_id, quantity, max_total=max_total, exclude=exclude)


@mcp.tool()
def view_cart() -> dict:
    """Show the current local cart."""
    return view_cart_impl()


@mcp.tool()
def update_cart(dish_id: str, quantity: int, max_total: int | None = None,
                exclude: list[str] | None = None) -> dict:
    """Set the quantity of a cart dish, or remove it with zero."""
    return change_cart(dish_id, quantity, "set", max_total=max_total, exclude=exclude)


@mcp.tool()
def clear_cart() -> dict:
    """Remove all dishes from the local cart."""
    return clear_cart_impl()


@mcp.tool()
def preview_order() -> dict:
    """Prepare an order summary for user review."""
    return preview()


@mcp.tool()
def place_order(confirmation_id: str, additional_confirmation: bool = False) -> dict:
    """Place the reviewed simulated order after the user confirms."""
    return place(confirmation_id, additional_confirmation)


@mcp.tool()
def track_order(order_id: str) -> dict:
    """Read the status of a simulated order."""
    with connect() as db:
        return order_details(db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone())


@mcp.tool()
def list_orders() -> dict:
    """List recent orders and their dish IDs for history and usual-order requests."""
    return {"orders": orders()[:10]}


@mcp.tool()
def cancel_order(order_id: str) -> dict:
    """Cancel a simulated order before it is on the way."""
    return cancel(order_id)


if __name__ == "__main__":
    seed()
    mcp.run(transport="streamable-http")
