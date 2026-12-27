"""Verify authenticated remote Streamable HTTP MCP at /mcp using POST /api/eval/token."""
import asyncio
import json
import os
from urllib.request import Request, urlopen

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def get_eval_token(base_url, profile):
    req = Request(
        base_url.rstrip("/") + "/api/eval/token",
        data=json.dumps(profile).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())["token"]


async def main():
    base_url = os.getenv("TWIGGY_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    mcp_url = os.getenv("TWIGGY_MCP_URL", f"{base_url}/mcp")
    token = get_eval_token(base_url, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            expected = {"search_dishes", "search_restaurants", "get_menu", "add_to_cart", "view_cart",
                        "preview_order", "place_order", "track_order", "cancel_order"}
            assert expected.issubset(names), names
            result = await session.call_tool("search_restaurants", {"limit": 3})
            assert not result.isError, result
            data = result.structuredContent or json.loads(result.content[0].text)
            assert "dishes" in data
            print("MCP tools:", ", ".join(names))
            print("Search results:", len(data["dishes"]))
            for query in ("Rasmalai under 500", "Something sweet"):
                result = await session.call_tool("search_dishes", {"query": query, "city": "Bengaluru",
                                                                   "max_price": 500, "limit": 5})
                assert not result.isError, result
                data = result.structuredContent or json.loads(result.content[0].text)
                assert all(d["city"] == "Bengaluru" and d["price"] <= 500 for d in data["dishes"])
                if query.startswith("Rasmalai"):
                    assert all(d["base_name"] == "Rasmalai" for d in data["dishes"])
                else:
                    assert all("dessert" in d["categories"] for d in data["dishes"])
                print(query, [(d["id"], d["name"]) for d in data["dishes"]])


if __name__ == "__main__":
    asyncio.run(main())
