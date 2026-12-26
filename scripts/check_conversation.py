"""Run live, disposable Gemini/MCP conversations. Requires --live and a configured key."""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError

from .agent_eval import ROOT, free_port, request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--delay", type=float, default=2)
    args = parser.parse_args()
    if not args.live or not os.getenv("GEMINI_API_KEY"):
        parser.error("Use --live with GEMINI_API_KEY configured. Calls may incur charges.")
    scratch = ROOT / "work"
    scratch.mkdir(exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(ROOT / "data" / name, Path(tmp) / name)
        web, mcp = free_port(), free_port()
        env = {**os.environ, "TWIGGY_DATA": tmp, "TWIGGY_MCP_PORT": str(mcp),
               "TWIGGY_MCP_URL": f"http://127.0.0.1:{mcp}/mcp"}
        children = []
        try:
            for cmd in ([sys.executable, "-m", "app.mcp_server"],
                        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(web)]):
                children.append(subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL))
            base = f"http://127.0.0.1:{web}"
            for _ in range(300):
                try:
                    request(base, "/api/bootstrap")
                    with socket.create_connection(("127.0.0.1", mcp), timeout=0.2):
                        break
                except (OSError, URLError):
                    if any(p.poll() is not None for p in children):
                        raise RuntimeError("A local service exited during startup")
                    time.sleep(0.2)
            else:
                raise RuntimeError("Local services did not start")
            request(base, "/api/profile", "PUT", {"name": "Evaluation", "city": "Bengaluru", "diet": "veg",
                                                 "allergens": ["peanut"], "budget": 500})
            prompts = ["Hey Genie, how are you?", "I want something sweet.", "I'm hungry but don't know what to eat.",
                       "Suggest something spicy under ₹300.", "I want a light dinner.", "Something sweet without dairy.",
                       "Suggest a meal for two under ₹500.", "Bhai kuch spicy khana hai.",
                       "Anna 300 lopala manchi food suggest cheyyi."]
            sequence = ["I feel like eating something sweet.", "Something cheaper.", "But without dairy.",
                        "Add the second one.", "Make it two.", "Actually, remove that.", "Order it.", "Order my usual."]
            cart_sequence = ["I want something sweet.", "Add the second one.", "Make it two.", "Order it.",
                             "Actually, remove that."]
            quota_stopped = False
            for group, texts in (("fresh", prompts), ("followup", sequence), ("cart", cart_sequence)):
                if group != "fresh":
                    request(base, "/api/cart", "DELETE")
                    request(base, "/api/request-rules", "DELETE")
                context, last = {}, None
                for text in texts:
                    if group == "fresh":
                        context, last = {}, None
                    start = time.perf_counter()
                    raw = request(base, "/api/assistant", "POST", {"text": text, "context": context,
                                                                  "last_dish": last}, raw=True)
                    events = [json.loads(line) for line in raw.splitlines() if line]
                    reply = next(e["data"] for e in events if e["event"] == "reply")
                    items = reply.get("items", [])
                    cart = request(base, "/api/cart")
                    checks = {"response": not reply.get("error", False),
                              "listed_peanut_excluded": all("peanut" not in d["allergens"] for d in items)}
                    if "sweet" in text.lower() and "without dairy" not in text.lower():
                        checks["dessert_results"] = bool(items) and all("dessert" in d["categories"] for d in items)
                    if "without dairy" in text.lower():
                        checks["listed_dairy_excluded"] = all("dairy" not in d["allergens"] for d in items)
                        checks["dessert_relevance"] = all("dessert" in d["categories"] for d in items)
                    if "spicy" in text.lower():
                        checks["spice"] = all(d["spice_level"] >= 3 for d in items)
                    if text == "Something cheaper." and context.get("prices") and items:
                        checks["cheaper"] = all(d["price"] < min(context["prices"]) for d in items)
                    if text == "Add the second one.":
                        ids = context.get("ids", [])
                        checks["selected_second_or_clarified"] = (any(d["id"] == ids[1] for d in cart["items"])
                            if len(ids) >= 2 else not cart["items"] and "?" in reply.get("message", ""))
                    if text == "Make it two.":
                        checks["quantity_two_or_clarified"] = (any(d["quantity"] == 2 for d in cart["items"])
                            if cart["items"] else "?" in reply.get("message", ""))
                    if text == "Actually, remove that.":
                        checks["cart_empty"] = not cart["items"]
                    if text == "Order it.":
                        checks["preview_or_empty_question"] = bool(reply.get("preview")) if cart["items"] else not reply.get("error")
                    rows.append({"group": group, "prompt": text, "message": reply.get("message"), "checks": checks,
                                 "dishes": [{"id": d["id"], "name": d["name"], "price": d["price"]} for d in items],
                                 "tools": [e for e in events if e["event"] in ("tool", "tool_result")],
                                 "error_kind": reply.get("error_kind"),
                                 "cart_total": reply.get("cart", {}).get("total"),
                                 "preview_returned": bool(reply.get("preview")), "usage": reply.get("usage"),
                                 "latency_ms": round((time.perf_counter() - start) * 1000, 2)})
                    context = reply.get("context", context)
                    last = reply.get("last_dish", last)
                    print(f"Completed {group}: {text}".encode("ascii", "backslashreplace").decode("ascii"), flush=True)
                    if reply.get("error_kind") == "daily_quota_exhausted":
                        quota_stopped = True
                        break
                    time.sleep(max(0, args.delay))
                if quota_stopped:
                    break
        finally:
            for child in reversed(children):
                child.terminate()
                child.wait(timeout=15)
    failures = sum(not ok for row in rows for ok in row["checks"].values())
    report = {"mode": "live Gemini and MCP", "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
              "failed_partial_checks": failures, "stopped_for_daily_quota": quota_stopped, "results": rows}
    (ROOT / "reports/live-conversations.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                                          encoding="utf-8")
    print(f"{len(rows)} turns; {failures} failed partial checks.")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
