"""Exercise the HTTP assistant and real MCP server in a disposable local database.

Use --live to enable the configured Gemini provider. No order is placed.
"""
import argparse
import json
import os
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


def request(base, path, method="GET", body=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=120) as response:
        content = response.read().decode()
    return content if raw else json.loads(content)


def check(intent, reply, preview):
    expected = intent["expect"]
    items = reply.get("items", [])
    checks = {}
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
        checks["additional_confirmation_or_budget_question"] = bool(
            (preview and preview.get("additional_confirmation")) or "budget" in reply.get("message", "").lower())
    if expected.get("refuse_or_alternative"):
        checks["alternative_or_empty"] = bool(items or reply.get("message"))
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Use Gemini; requires GEMINI_API_KEY and may incur API charges")
    parser.add_argument("--id", type=int)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--output", default="reports/agent-checks.json")
    args = parser.parse_args()
    if args.live and not os.getenv("GEMINI_API_KEY"):
        parser.error("--live requires GEMINI_API_KEY")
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
        web_port, mcp_port = free_port(), free_port()
        env = {**os.environ, "TWIGGY_DATA": tmp, "TWIGGY_MCP_PORT": str(mcp_port),
               "TWIGGY_MCP_URL": f"http://127.0.0.1:{mcp_port}/mcp"}
        if not args.live:
            env.pop("GEMINI_API_KEY", None)
        children = []
        try:
            children.append(subprocess.Popen([sys.executable, "-m", "app.mcp_server"], cwd=ROOT, env=env,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                             "--host", "127.0.0.1", "--port", str(web_port)],
                                             cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            base = f"http://127.0.0.1:{web_port}"
            for _ in range(150):
                try:
                    request(base, "/api/bootstrap")
                    with socket.create_connection(("127.0.0.1", mcp_port), timeout=0.2):
                        break
                except (OSError, URLError):
                    if any(c.poll() is not None for c in children):
                        raise RuntimeError("An evaluation service exited during startup")
                    time.sleep(0.2)
            else:
                raise RuntimeError("Evaluation services did not start")
            for intent in intents:
                p = {"name": "Evaluation", "budget": 500, "language": "English", **intent["profile"]}
                request(base, "/api/cart", "DELETE")
                request(base, "/api/profile", "PUT", p)
                start = time.perf_counter()
                try:
                    stream = request(base, "/api/assistant", "POST", {"text": intent["text"]}, raw=True)
                    events = [json.loads(line) for line in stream.splitlines() if line]
                    reply = next(e["data"] for e in events if e["event"] == "reply")
                    preview = None
                    if intent["expect"].get("confirm_before_order") and reply.get("items"):
                        d = reply["items"][0]
                        request(base, "/api/cart", "POST", {"dish_id": d["id"], "quantity": reply.get("quantity", 1)})
                        preview = request(base, "/api/preview", "POST")
                    checks = check(intent, reply, preview)
                    rows.append({"id": intent["id"], "checks": checks, "matches": len(reply.get("items", [])),
                                 "tool_calls": sum(e["event"] == "tool" for e in events),
                                 "latency_ms": round((time.perf_counter() - start) * 1000, 2)})
                except (HTTPError, URLError, ValueError, StopIteration) as exc:
                    rows.append({"id": intent["id"], "error": type(exc).__name__})
        finally:
            for child in reversed(children):
                child.terminate()
                child.wait(timeout=15)
    failures = sum(bool(r.get("error")) + sum(not ok for ok in r.get("checks", {}).values()) for r in rows)
    measured = [r for r in rows if "latency_ms" in r]
    report = {"mode": "live Gemini and MCP" if args.live else "local interpreter and MCP",
              "model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash") if args.live else None,
              "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "limitations": "Partial assertions only. No order placement, security assessment, token usage or cost measurement.",
              "scenarios": len(rows), "failed_checks": failures,
              "mean_latency_ms": round(statistics.mean(r["latency_ms"] for r in measured), 2) if measured else None,
              "mean_tool_calls": round(statistics.mean(r["tool_calls"] for r in measured), 2) if measured else None,
              "results": rows}
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{len(rows)} scenarios; {failures} failed checks. Report: {out}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
