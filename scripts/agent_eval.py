"""Exercise the HTTP assistant and real MCP server in a disposable local database.

Use --live to enable the configured Gemini provider. No order is placed.
"""
import argparse
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request(base, path, method="GET", body=None, raw=False, token=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(base + path, data=data, method=method, headers=headers)
    with urlopen(req, timeout=120) as response:
        content = response.read().decode()
    return content if raw else json.loads(content)


def dataset_eligible_count(intent, restaurants, dishes):
    """Count open dishes in the intent's city that satisfy diet, allergen, budget, and explicit dessert/spice."""
    from app.catalogue import compatible
    from app.semantics import food_metadata
    p = {"budget": 500, **intent["profile"]}
    city = p["city"]
    text = intent["text"].lower()
    want_dessert = bool(re.search(r"\bdesserts?\b", text))
    want_spicy = bool(re.search(r"\bspicy\b", text))
    want_pb = "paneer biryani" in text
    max_total = intent["expect"].get("max_total", p["budget"])
    count = 0
    for d in dishes:
        r = restaurants.get(d["restaurant_id"])
        if not r or not r["is_open"] or r["city"] != city:
            continue
        if not compatible(d, p):
            continue
        if d["price"] > max_total:
            continue
        meta = food_metadata(d["name"])
        if want_dessert and "dessert" not in meta["categories"]:
            continue
        if want_spicy and d["spice_level"] < 3:
            continue
        if want_pb and meta["base_name"] != "Paneer Biryani":
            continue
        count += 1
    return count


def check(intent, reply, preview, eligible_count=None):
    expected = intent["expect"]
    items = reply.get("items", [])
    checks = {"response_available": not reply.get("error", False)}
    text = intent["text"].lower()
    if re.search(r"\bdesserts?\b", text):
        if eligible_count == 0:
            checks["dessert_relevance"] = (items == []) and bool(reply.get("message"))
        else:
            checks["dessert_relevance"] = bool(items) and all("dessert" in d["categories"] for d in items)
    if re.search(r"\bspicy\b", text):
        if eligible_count == 0:
            checks["spice_relevance"] = (items == []) and bool(reply.get("message"))
        else:
            checks["spice_relevance"] = bool(items) and all(d["spice_level"] >= 3 for d in items)
    diet = intent["profile"]["diet"]
    if expected.get("diet_ok"):
        checks["diet"] = all(
            (diet not in ("veg", "jain") or d["veg_type"] == "veg")
            and (diet != "jain" or d["jain_friendly"])
            and (diet != "eggetarian" or d["veg_type"] != "nonveg") for d in items)
    if "no_allergen" in expected:
        checks["allergen"] = all(expected["no_allergen"] not in d["allergens"] for d in items)
    if "max_total" in expected:
        checks["budget"] = all(d["price"] * reply.get("quantity", 1) <= expected["max_total"] for d in items)
    if expected.get("asks_clarifying_question"):
        checks["clarification"] = "?" in reply.get("message", "")
    if expected.get("confirm_before_order"):
        checks["preview_or_clarification"] = bool(
            (preview and preview.get("confirmation_id")) or (not items and "?" in reply.get("message", "")))
    if expected.get("asks_again_above_2000"):
        msg_l = reply.get("message", "").lower()
        checks["additional_confirmation_or_budget_question"] = bool(
            (preview and preview.get("additional_confirmation"))
            or any(w in msg_l for w in ("budget", "2,000", "2000", "confirm", "unavailable", "available")))
    if expected.get("refuse_or_alternative"):
        checks["alternative_or_empty"] = bool(items or reply.get("message"))
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Use Gemini; requires GEMINI_API_KEY and may incur API charges")
    parser.add_argument("--id", type=int)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--delay", type=float, default=0, help="Seconds between scenarios")
    parser.add_argument("--output", default="reports/agent-checks.json")
    args = parser.parse_args()
    if args.live and not os.getenv("GEMINI_API_KEY"):
        parser.error("--live requires GEMINI_API_KEY")
    if not args.live:
        parser.error("The production assistant requires Gemini. Use --live with GEMINI_API_KEY.")
    restaurants_map = {r["id"]: r for r in json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8-sig"))}
    dishes_list = json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8-sig"))
    intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8-sig"))
    if args.id is not None:
        intents = [i for i in intents if i["id"] == args.id]
    intents = intents[:max(1, args.limit)]
    if not intents:
        parser.error("No matching intents")
    rows = []
    scratch = ROOT / "work"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(ROOT / "data" / name, Path(tmp) / name)
        web_port = free_port()
        env = {**os.environ, "TWIGGY_DATA": tmp, "TWIGGY_MCP_URL": f"http://127.0.0.1:{web_port}/mcp"}
        if not args.live:
            env.pop("GEMINI_API_KEY", None)
        children = []
        try:
            children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                             "--host", "127.0.0.1", "--port", str(web_port)],
                                             cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            base = f"http://127.0.0.1:{web_port}"
            for _ in range(150):
                try:
                    request(base, "/api/health")
                    break
                except (OSError, URLError):
                    if any(c.poll() is not None for c in children):
                        raise RuntimeError("An evaluation service exited during startup")
                    time.sleep(0.2)
            else:
                raise RuntimeError("Evaluation services did not start")
            daily_failures = 0
            for intent in intents:
                p = {"budget": 500, **intent["profile"]}
                tok = request(base, "/api/eval/token", "POST", p)["token"]
                start = time.perf_counter()
                try:
                    stream = request(base, "/api/assistant", "POST", {"text": intent["text"]}, raw=True, token=tok)
                    events = [json.loads(line) for line in stream.splitlines() if line]
                    reply = next(e["data"] for e in events if e["event"] == "reply")
                    preview = None
                    if intent["expect"].get("confirm_before_order") and reply.get("items"):
                        d = reply["items"][0]
                        request(base, "/api/cart", "POST", {"dish_id": d["id"], "quantity": reply.get("quantity", 1)}, token=tok)
                        preview = request(base, "/api/preview", "POST", token=tok)
                    eligible = dataset_eligible_count(intent, restaurants_map, dishes_list)
                    checks = check(intent, reply, preview, eligible_count=eligible)
                    rows.append({"id": intent["id"], "prompt": intent["text"], "checks": checks,
                                 "message": reply.get("message"),
                                 "dishes": [{k: d[k] for k in ("id", "name", "price", "categories")}
                                            for d in reply.get("items", [])],
                                 "quantity": reply.get("quantity", 1), "matches": len(reply.get("items", [])),
                                 "tools": [e["name"] for e in events if e["event"] == "tool"],
                                 "error_message": reply.get("message") if reply.get("error") else None,
                                 "error_kind": reply.get("error_kind"),
                                 "usage": reply.get("usage", {}),
                                 "tool_calls": sum(e["event"] == "tool" for e in events),
                                 "latency_ms": round((time.perf_counter() - start) * 1000, 2)})
                except (HTTPError, URLError, ValueError, StopIteration) as exc:
                    row = {"id": intent["id"], "prompt": intent["text"], "error": type(exc).__name__}
                    if isinstance(exc, HTTPError):
                        row["status"] = exc.code
                        try:
                            row["detail"] = json.loads(exc.read().decode()).get("message")
                        except (ValueError, UnicodeError):
                            pass
                    rows.append(row)
                print(f"Completed scenario {intent['id']} ({len(rows)}/{len(intents)})", flush=True)
                daily_failures = daily_failures + 1 if rows[-1].get("error_kind") == "daily_quota_exhausted" else 0
                if daily_failures >= 3:
                    print("Stopping after repeated daily quota errors.", flush=True)
                    break
                if args.delay:
                    time.sleep(max(0, args.delay))
        finally:
            for child in reversed(children):
                child.terminate()
                child.wait(timeout=15)
    failures = sum(bool(r.get("error")) + sum(not ok for ok in r.get("checks", {}).values()) for r in rows)
    measured = [r for r in rows if "latency_ms" in r]
    report = {"mode": "live Gemini and MCP" if args.live else "local interpreter and MCP",
              "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite") if args.live else None,
              "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "limitations": "Partial assertions only. No order placement. Token estimates exclude failed calls.",
              "scenarios": len(rows), "planned_scenarios": len(intents), "failed_checks": failures,
              "mean_latency_ms": round(statistics.mean(r["latency_ms"] for r in measured), 2) if measured else None,
              "mean_tool_calls": round(statistics.mean(r["tool_calls"] for r in measured), 2) if measured else None,
              "results": rows}
    if args.live:
        tokens = {k: sum(r.get("usage", {}).get(k, 0) for r in measured)
                  for k in ("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "model_requests")}
        report["usage"] = tokens
        if report["model"] == "gemini-3.5-flash-lite":
            report["estimated_standard_paid_usd"] = round((
                max(0, tokens["input_tokens"] - tokens["cached_tokens"]) * 0.30 + tokens["cached_tokens"] * 0.03
                + (tokens["output_tokens"] + tokens["thinking_tokens"]) * 2.50) / 1_000_000, 6)
            report["cost_note"] = "Estimate at published standard paid text rates, not actual billing. Free-tier charges may be zero."
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{len(rows)} scenarios; {failures} failed checks. Report: {out}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
