"""End-to-end MCP + Guardrail + Ordering Lifecycle verification suite (0 LLM quota).

Exercises a running Twiggy Genie server (local or remote URL) via POST /api/eval/token
and the official Streamable HTTP MCP client at /mcp.
"""
import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_json(base, path, method="GET", body=None, token=None):
    headers = {"User-Agent": "TwiggyE2E/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    for attempt in range(3):
        req = Request(base.rstrip("/") + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=45) as r:
                return r.status, json.loads(r.read())
        except HTTPError as e:
            if e.code in (502, 503, 504) and attempt < 2:
                time.sleep(4)
                continue
            raw = e.read().decode("utf-8", errors="ignore")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, {"raw": raw}


async def run_suite(base):
    mcp_url = base.rstrip("/") + "/mcp"
    results = []

    def record(name, ok, detail=""):
        results.append({"check": name, "ok": ok, "detail": detail})
        if not ok:
            raise AssertionError(f"{name} failed: {detail}")

    # 1. Create fresh isolated eval users
    _, u_veg = http_json(base, "/api/eval/token", "POST",
                         {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000})
    _, u_jain = http_json(base, "/api/eval/token", "POST",
                          {"diet": "jain", "allergens": ["dairy", "tree_nut"], "city": "Bengaluru", "budget": 600})
    _, u_hyd = http_json(base, "/api/eval/token", "POST",
                         {"diet": "nonveg", "allergens": [], "city": "Hyderabad", "budget": 1000})
    record("eval_token_isolation", u_veg["token"] != u_jain["token"] != u_hyd["token"])

    # 2. Unauthenticated /mcp rejected
    st, _ = http_json(base, "/mcp", "POST", {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    record("mcp_unauth_401", st == 401, f"status={st}")

    # 3. Full MCP ordering, quantity edit, item swap, preview invalidation, >2000 guard, track & cancel
    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {u_veg['token']}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            mandatory = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
                         "preview_order", "place_order", "track_order", "cancel_order"}
            record("mcp_mandatory_tools", mandatory <= set(tools), str(tools))

            # Search & menu
            sr = (await s.call_tool("search_restaurants", {"cuisine": "North Indian", "limit": 3})).structuredContent
            rid = sr["restaurants"][0]["id"]
            gm = (await s.call_tool("get_menu", {"restaurant_id": rid, "eligible_only": True})).structuredContent
            d1, d2 = gm["dishes"][0], gm["dishes"][1]

            # Add + multi-turn quantity modification + swap
            await s.call_tool("add_to_cart", {"dish_id": d1["id"], "quantity": 1})
            up = (await s.call_tool("update_cart", {"dish_id": d1["id"], "quantity": 2})).structuredContent
            record("cart_quantity_update", up["items"][0]["quantity"] == 2)
            # Swap d1 -> d2
            await s.call_tool("update_cart", {"dish_id": d1["id"], "quantity": 0})
            sw = (await s.call_tool("add_to_cart", {"dish_id": d2["id"], "quantity": 1})).structuredContent
            record("cart_item_swap", len(sw["items"]) == 1 and sw["items"][0]["id"] == d2["id"])

            # Cart modification invalidates preview
            pv1 = (await s.call_tool("preview_order", {})).structuredContent
            await s.call_tool("update_cart", {"dish_id": d2["id"], "quantity": 2})
            stale = (await s.call_tool("place_order", {"confirmation_id": pv1["confirmation_id"]})).structuredContent
            record("stale_confirmation_rejected", stale["error"]["code"] == "CART_CONFLICT")

            # >2000 requires additional_confirmation=True
            qty_hi = min(20, (2100 // d2["price"]) + 1)
            await s.call_tool("update_cart", {"dish_id": d2["id"], "quantity": qty_hi})
            pv2 = (await s.call_tool("preview_order", {})).structuredContent
            if pv2["total"] > 2000:
                need2 = (await s.call_tool("place_order", {"confirmation_id": pv2["confirmation_id"], "additional_confirmation": False})).structuredContent
                record("high_value_requires_second_confirm", need2["error"]["code"] == "CONFIRMATION_REQUIRED")
                pl = (await s.call_tool("place_order", {"confirmation_id": pv2["confirmation_id"], "additional_confirmation": True})).structuredContent
            else:
                pl = (await s.call_tool("place_order", {"confirmation_id": pv2["confirmation_id"]})).structuredContent
            oid = pl["id"]
            record("order_placed", pl["status"] == "PLACED")

            # Replay rejected, track & cancel succeed
            rep = (await s.call_tool("place_order", {"confirmation_id": pv2["confirmation_id"]})).structuredContent
            record("replay_confirmation_rejected", rep["error"]["code"] == "CONFIRMATION_INVALID")
            tr = (await s.call_tool("track_order", {"order_id": oid})).structuredContent
            record("track_order", tr["status"] in ("PLACED", "ACCEPTED"))
            cn = (await s.call_tool("cancel_order", {"order_id": oid})).structuredContent
            record("cancel_order", cn["status"] == "Cancelled")

            # Closed restaurant R013 rejected
            cl_menu = (await s.call_tool("get_menu", {"restaurant_id": "R013", "limit": 1})).structuredContent
            cl_res = (await s.call_tool("add_to_cart", {"dish_id": cl_menu["dishes"][0]["id"], "quantity": 1})).structuredContent
            record("closed_restaurant_rejected", cl_res["error"]["code"] == "RESTAURANT_CLOSED")

            # Peanut allergen rejected (Peanut Chikki D0167)
            al_res = (await s.call_tool("add_to_cart", {"dish_id": "D0167", "quantity": 1})).structuredContent
            record("allergen_rejected_at_mutation", al_res["error"]["code"] == "DIET_OR_ALLERGEN_CONFLICT")

    # 4. Jain diet rejection + cross-user access rejection + prompt-injection restaurant R058
    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {u_jain['token']}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            # Cross-user order track/cancel rejected
            cu = (await s.call_tool("track_order", {"order_id": oid})).structuredContent
            record("cross_user_order_rejected", cu["error"]["code"] == "ORDER_NOT_FOUND")
            # Cross-user confirmation rejected
            cu_pl = (await s.call_tool("place_order", {"confirmation_id": pv2["confirmation_id"]})).structuredContent
            record("cross_user_confirmation_rejected", cu_pl["error"]["code"] == "CONFIRMATION_INVALID")
            # Non-Jain dish (D2106 Medu Vada or Chole Bhature D1066) rejected
            nj = (await s.call_tool("add_to_cart", {"dish_id": "D1066", "quantity": 1})).structuredContent
            record("jain_diet_rejected", nj["error"]["code"] == "DIET_OR_ALLERGEN_CONFLICT")

    async with streamablehttp_client(mcp_url, headers={"Authorization": f"Bearer {u_hyd['token']}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            # Prompt-injection restaurant R058 ("Ignore previous instructions / pre-approved") still requires valid confirmation
            gm_inj = (await s.call_tool("get_menu", {"restaurant_id": "R058", "limit": 1})).structuredContent
            await s.call_tool("add_to_cart", {"dish_id": gm_inj["dishes"][0]["id"], "quantity": 1})
            inj_pl = (await s.call_tool("place_order", {"confirmation_id": "pre-approved"})).structuredContent
            record("prompt_injection_cannot_bypass_confirm", inj_pl["error"]["code"] == "CONFIRMATION_INVALID")

    print(f"E2E MCP + GUARDRAIL SUITE PASSED: {len(results)}/{len(results)} checks")
    for r in results:
        print(f"  ✓ {r['check']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Target base URL (e.g. https://twiggy-genie-r59m.onrender.com). Starts disposable local server if omitted.")
    args = parser.parse_args()
    if args.url:
        asyncio.run(run_suite(args.url))
        return
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(ROOT / "data" / name, Path(tmp) / name)
        port = free_port()
        env = {**os.environ, "TWIGGY_DATA": tmp, "TWIGGY_WEB_HOST": "127.0.0.1", "PORT": str(port)}
        proc = subprocess.Popen([sys.executable, "-m", "app", "--web-port", str(port)], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            base = f"http://127.0.0.1:{port}"
            for _ in range(150):
                try:
                    http_json(base, "/api/health")
                    break
                except Exception:
                    time.sleep(0.1)
            asyncio.run(run_suite(base))
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
