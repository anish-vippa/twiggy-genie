"""Optional local Streamable HTTP MCP server. Run with python -m app.mcp_server."""
import os

from mcp.server.fastmcp import FastMCP

from .catalogue import connect, menu, search, seed
from .commerce import cancel, change_cart, order_details, place, preview
from .commerce import clear_cart as clear_cart_impl
from .commerce import view_cart as view_cart_impl

mcp = FastMCP("Twiggy Genie", host="127.0.0.1", port=int(os.getenv("TWIGGY_MCP_PORT", "8001")),
              stateless_http=True, json_response=True)


@mcp.tool()
def search_restaurants(city: str | None = None, cuisine: str | None = None,
                       diet: str | None = None, exclude: list[str] | None = None,
                       max_price: int | None = None, max_eta: int | None = None,
                       min_spice: int | None = None, max_spice: int | None = None, min_rating: float | None = None,
                       query: str | None = None, limit: int = 20) -> dict:
    """Find open restaurants with matching dishes in the local profile's city."""
    f = {k: v for k, v in locals().items() if v is not None}
    dishes = search(f)
    restaurants = {}
    for d in dishes:
        restaurants.setdefault(d["restaurant_id"], {
            "id": d["restaurant_id"], "name": d["restaurant"], "city": d["city"],
            "cuisine": d["cuisine"], "rating": d["restaurant_rating"]})
    return {"restaurants": list(restaurants.values()), "dishes": dishes}


@mcp.tool()
def get_menu(restaurant_id: str, limit: int = 30) -> dict:
    """Return the catalogue menu for a restaurant."""
    return {"dishes": menu(restaurant_id, limit)}


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add an eligible dish to the local cart."""
    return change_cart(dish_id, quantity)


@mcp.tool()
def view_cart() -> dict:
    """Show the current local cart."""
    return view_cart_impl()


@mcp.tool()
def update_cart(dish_id: str, quantity: int) -> dict:
    """Set the quantity of a cart dish, or remove it with zero."""
    return change_cart(dish_id, quantity, "set")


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
def cancel_order(order_id: str) -> dict:
    """Cancel a simulated order before it is on the way."""
    return cancel(order_id)


if __name__ == "__main__":
    seed()
    mcp.run(transport="streamable-http")
