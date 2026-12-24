import asyncio
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    url = os.getenv("TWIGGY_MCP_URL", "http://127.0.0.1:8001/mcp")
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            expected = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
                        "preview_order", "place_order", "track_order", "cancel_order"}
            assert expected.issubset(names), names
            result = await session.call_tool("search_restaurants", {"limit": 3})
            assert not result.isError, result
            data = result.structuredContent or json.loads(result.content[0].text)
            assert "dishes" in data
            print("MCP tools:", ", ".join(names))
            print("Search results:", len(data["dishes"]))


if __name__ == "__main__":
    asyncio.run(main())
