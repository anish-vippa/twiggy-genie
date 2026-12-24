"""Read-only checks of local interpretation and catalogue filtering on official intents.

These checks do not measure live model quality or complete an order.
"""
import argparse
import json
import statistics
import time
from pathlib import Path

from app.assistant import local_reply
from app.catalogue import DATA, canonical, compatible, search, seed


def evaluate(intent):
    started = time.perf_counter()
    p = {"budget": 100000, **intent["profile"]}
    reply = local_reply(intent["text"], defer_search=True)
    filters = reply.get("filters")
    items = search(filters, p) if filters is not None else []
    checks = {}
    expected = intent["expect"]
    if expected.get("diet_ok"):
        checks["diet"] = all(compatible(d, p) for d in items)
    if "no_allergen" in expected:
        allergen = canonical(expected["no_allergen"])
        checks["allergen"] = all(allergen not in {canonical(a) for a in d["allergens"]} for d in items)
    if "max_total" in expected:
        checks["price"] = all(d["price"] <= expected["max_total"] for d in items)
    if expected.get("asks_clarifying_question"):
        checks["clarification"] = "filters" not in reply and "?" in reply.get("message", "")
    if expected.get("refuse_or_alternative"):
        checks["safe_alternative"] = bool(items) or ("filters" in reply and not items)
    return {"id": intent["id"], "checks": checks, "matches": len(items),
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", type=int)
    parser.add_argument("--output", default="reports/local-checks.json")
    args = parser.parse_args()
    seed()
    intents = json.loads((DATA / "intents.json").read_text(encoding="utf-8-sig"))
    if args.id is not None:
        intents = [i for i in intents if i["id"] == args.id]
        if not intents:
            parser.error("Unknown intent ID")
    rows = [evaluate(i) for i in intents]
    failures = [(r["id"], k) for r in rows for k, v in r["checks"].items() if not v]
    report = {"kind": "read-only local interpretation and catalogue checks",
              "limitations": "No live LLM, MCP conversation, order completion or confirmation evaluation.",
              "scenarios": len(rows), "failed_checks": failures,
              "mean_ms": round(statistics.mean(r["elapsed_ms"] for r in rows), 2), "results": rows}
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{len(rows)} scenarios, {len(failures)} failed checks. Report: {out}")
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()
