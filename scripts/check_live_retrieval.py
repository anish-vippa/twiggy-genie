"""Three live turns over disposable local services. Stops immediately on provider errors."""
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

from app.catalogue import DATA
from app.retrieval import DEFAULT_DIRECTORY
from app.semantics import base_name

from .agent_eval import ROOT, free_port, request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--turns", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/live-retrieval.json")
    args = parser.parse_args()
    if not args.live or not os.getenv("GEMINI_API_KEY"):
        parser.error("Use --live with GEMINI_API_KEY configured. Calls may incur charges.")
    scratch = ROOT / "work"
    scratch.mkdir(exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        for name in ("restaurants.json", "dishes.json"):
            shutil.copy(DATA / name, Path(tmp) / name)
        web, mcp = free_port(), free_port()
        env = {**os.environ, "TWIGGY_DATA": tmp, "TWIGGY_RETRIEVAL_DIR": str(DEFAULT_DIRECTORY),
               "TWIGGY_MCP_PORT": str(mcp), "TWIGGY_MCP_URL": f"http://127.0.0.1:{mcp}/mcp",
               "GEMINI_MIN_INTERVAL_SECONDS": "4.5"}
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
                        raise RuntimeError("Local services exited during startup")
                    time.sleep(0.2)
            else:
                raise RuntimeError("Local services did not start")
            request(base, "/api/profile", "PUT", {"name": "Evaluation", "city": "Bengaluru", "diet": "veg",
                                                 "allergens": ["peanut"], "budget": 500})
            context, last, second = {}, None, None
            prompts = ("I want rasmalai under 500", "I want to eat something sweet", "Add the second one")
            for text in prompts[:args.turns]:
                raw = request(base, "/api/assistant", "POST", {"text": text, "context": context, "last_dish": last}, raw=True)
                events = [json.loads(line) for line in raw.splitlines() if line]
                reply = next(e["data"] for e in events if e["event"] == "reply")
                items = reply.get("items", [])
                tools = [e for e in events if e["event"] in ("tool", "tool_result")]
                checks = {"response": not reply.get("error", False)}
                if "rasmalai" in text:
                    checks["exact"] = bool(items) and all(d["base_name"] == "Rasmalai" for d in items)
                elif "sweet" in text:
                    checks["dessert"] = bool(items) and all("dessert" in d["categories"] for d in items)
                    ids = reply.get("context", {}).get("ids", [])
                    second = ids[1] if len(ids) > 1 else None
                else:
                    checks["second_in_cart"] = bool(second) and any(
                        d["id"] == second for d in reply.get("cart", {}).get("items", []))
                if items:
                    checks["dish_tool"] = any(e["event"] == "tool" and e["name"] == "search_dishes" for e in tools)
                    checks["selected_named_in_response"] = all(
                        base_name(d["name"]).casefold() in reply.get("message", "").casefold() for d in items)
                rows.append({"prompt": text, "message": reply.get("message"), "error_kind": reply.get("error_kind"),
                             "checks": checks, "items": [{k: d[k] for k in ("id", "name", "price")} for d in items],
                             "tools": tools, "usage": reply.get("usage")})
                if reply.get("error"):
                    break
                context, last = reply.get("context", {}), reply.get("last_dish", last)
        finally:
            for child in reversed(children):
                child.terminate()
                child.wait(timeout=15)
    failures = sum(not ok for row in rows for ok in row["checks"].values())
    report = {"mode": "live Gemini and MCP", "turns": len(rows), "failed_checks": failures, "results": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} live turns; {failures} failed checks. See {args.output}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
