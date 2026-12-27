"""Sanitized live runtime metrics and historical evaluation summary (no PII or secrets)."""
import json
import statistics
import time
from pathlib import Path

from . import config
from .catalogue import ROOT, connect


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS metric_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts REAL NOT NULL,
          kind TEXT NOT NULL,
          code TEXT NOT NULL DEFAULT '',
          latency_ms REAL NOT NULL DEFAULT 0,
          tool_calls INTEGER NOT NULL DEFAULT 0,
          model_requests INTEGER NOT NULL DEFAULT 0,
          input_tokens INTEGER NOT NULL DEFAULT 0,
          output_tokens INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS metric_events_kind_ts ON metric_events(kind, ts DESC);
        """)


def record(kind: str, code: str = "", *, latency_ms: float = 0.0, tool_calls: int = 0,
           model_requests: int = 0, input_tokens: int = 0, output_tokens: int = 0):
    try:
        with connect() as db:
            db.execute(
                "INSERT INTO metric_events(ts,kind,code,latency_ms,tool_calls,model_requests,input_tokens,output_tokens) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), kind, code[:64], float(latency_ms or 0), int(tool_calls or 0),
                 int(model_requests or 0), int(input_tokens or 0), int(output_tokens or 0)),
            )
    except Exception:
        pass


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


def _historical_eval() -> dict:
    reports_dir = ROOT / "reports"
    out = {"available": False, "source": None}
    for name in ("live-evaluation-iteration.json", "live-evaluation.json"):
        path = reports_dir / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        results = data.get("results", [])
        if not results:
            continue
        passed = sum(
            1 for r in results
            if not r.get("error") and r.get("checks") and all(r["checks"].values())
        )
        total = len(results)
        viol = sum(
            1 for r in results
            for k in ("diet", "allergen", "budget")
            if k in r.get("checks", {}) and not r["checks"][k]
        )
        latencies = [float(r["latency_ms"]) for r in results if isinstance(r.get("latency_ms"), (int, float))]
        tools = [int(r["tool_calls"]) for r in results if isinstance(r.get("tool_calls"), int)]
        out = {
            "available": True,
            "source": f"reports/{name}",
            "timestamp_utc": data.get("timestamp_utc"),
            "model": data.get("model"),
            "scenarios": total,
            "passed": passed,
            "failed": total - passed,
            "success_rate_pct": round((passed / total) * 100, 1) if total else 0.0,
            "constraint_violations": viol,
            "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
            "p50_latency_ms": _percentile(latencies, 50),
            "p95_latency_ms": _percentile(latencies, 95),
            "mean_tool_calls": round(statistics.mean(tools), 2) if tools else 0.0,
            "usage": data.get("usage", {}),
            "estimated_cost_usd": data.get("estimated_standard_paid_usd", 0.0),
            "breakdown": [
                {
                    "id": r.get("id"),
                    "passed": bool(not r.get("error") and r.get("checks") and all(r["checks"].values())),
                    "latency_ms": r.get("latency_ms"),
                    "tool_calls": r.get("tool_calls", 0),
                    "error": r.get("error") or r.get("error_kind"),
                    "checks": r.get("checks", {}),
                }
                for r in results
            ],
        }
        if passed > 5:
            break
    ret_path = reports_dir / "retrieval-checks.json"
    if ret_path.exists():
        try:
            rdata = json.loads(ret_path.read_text(encoding="utf-8"))
            out["retrieval_audit"] = {
                "cases": rdata.get("cases", 0),
                "failed_cases": rdata.get("failed_cases", 0),
                "passed_cases": rdata.get("cases", 0) - rdata.get("failed_cases", 0),
            }
        except Exception:
            pass
    return out


def summary() -> dict:
    initialize()
    with connect() as db:
        rows = db.execute("SELECT * FROM metric_events ORDER BY id DESC LIMIT 2000").fetchall()
        order_rows = db.execute("SELECT cancelled, created FROM orders").fetchall()
    llm_rows = [r for r in rows if r["kind"] == "llm_turn"]
    latencies = [float(r["latency_ms"]) for r in llm_rows if r["latency_ms"] > 0]
    tool_counts = [int(r["tool_calls"]) for r in llm_rows]
    total_reqs = sum(int(r["model_requests"]) for r in llm_rows)
    in_tok = sum(int(r["input_tokens"]) for r in llm_rows)
    out_tok = sum(int(r["output_tokens"]) for r in llm_rows)
    est_cost = round((in_tok * 0.30 + out_tok * 2.50) / 1_000_000, 6)

    blocks = [r["code"] for r in rows if r["kind"] == "guardrail_block"]
    allergen_blocked = sum(1 for c in blocks if c == "ALLERGEN_CONFLICT")
    diet_blocked = sum(1 for c in blocks if c in ("DIET_CONFLICT", "DIET_OR_ALLERGEN_CONFLICT"))
    budget_blocked = sum(1 for c in blocks if c == "BUDGET_EXCEEDED")
    confirm_rejected = sum(1 for c in blocks if c in ("CONFIRMATION_INVALID", "CONFIRMATION_REQUIRED", "CART_CONFLICT"))
    closed_blocked = sum(1 for c in blocks if c == "RESTAURANT_CLOSED")

    now = time.time()
    active_orders = sum(1 for o in order_rows if not o["cancelled"] and (now - o["created"]) < 600)
    delivered_orders = sum(1 for o in order_rows if not o["cancelled"] and (now - o["created"]) >= 600)
    cancelled_orders = sum(1 for o in order_rows if o["cancelled"])

    cfg = config.config_status()
    return {
        "live": {
            "llm_turns": len(llm_rows),
            "llm_requests": total_reqs,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "estimated_cost_usd": est_cost,
            "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
            "p50_latency_ms": _percentile(latencies, 50),
            "p95_latency_ms": _percentile(latencies, 95),
            "mean_tool_calls": round(statistics.mean(tool_counts), 2) if tool_counts else 0.0,
            "guardrails": {
                "allergen_conflicts_prevented": allergen_blocked,
                "dietary_conflicts_prevented": diet_blocked,
                "budget_violations_prevented": budget_blocked,
                "invalid_confirmations_rejected": confirm_rejected,
                "closed_restaurant_blocks": closed_blocked,
                "total_prevented": len(blocks),
            },
            "orders": {
                "total": len(order_rows),
                "active": active_orders,
                "delivered": delivered_orders,
                "cancelled": cancelled_orders,
            },
            "providers": {
                "primary": cfg["primary_provider"],
                "gemini_configured": cfg["gemini_configured"],
                "gemini_model": cfg["gemini_model"],
                "fallback_provider": cfg["fallback_provider"],
                "groq_configured": cfg["groq_configured"],
                "quota_note": "Gemini free-tier limit is 500 req/day per project; live local count shown above.",
            },
        },
        "historical_evaluation": _historical_eval(),
    }
