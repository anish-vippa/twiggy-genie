"""Summarize partial evaluation checks without treating them as full task success."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    rows = report["results"]
    failed = [r["id"] for r in rows if r.get("error") or not r.get("checks") or not all(r["checks"].values())]
    constraints = [ok for r in rows for k, ok in r.get("checks", {}).items() if k in ("diet", "allergen", "budget")]
    summary = {"scenarios": len(rows), "partial_check_pass_rate": round((len(rows) - len(failed)) / len(rows), 4),
               "failed_scenario_ids": failed, "constraint_checks": len(constraints),
               "failed_constraint_checks": sum(not ok for ok in constraints),
               "constraint_check_failure_rate": round(sum(not ok for ok in constraints) / len(constraints), 4)
               if constraints else None, "mean_latency_ms": report.get("mean_latency_ms"),
               "mean_tool_calls": report.get("mean_tool_calls"), "usage": report.get("usage"),
               "estimated_standard_paid_usd": report.get("estimated_standard_paid_usd"),
               "note": "Partial checks can pass on empty results. These rates do not establish task success."}
    out = args.report.with_name(args.report.stem + "-summary.json")
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
