# Test report

## Verified locally

- 17 Python unit and commerce tests passed.
- Ruff checks passed.
- JavaScript syntax checks passed for both scripts.
- Official MCP client listed the eight core tools and called search over Streamable HTTP.
- Browser checks reached a preview, placed a simulated order and cancelled it.
- The local interpreter and MCP evaluation ran 40 scenarios with zero failed partial assertions. Mean latency was 348.27 ms and mean tool events were 0.85.

The evaluation did not use Gemini. No model token or cost measurements are available. The checks do not establish full task success or cover all competition expectations.

## Observed failure and correction

The first local run reported missing previews for intents 15 and 29. Both requested chicken biryani in cities with no matching catalogue dishes. The runner incorrectly required a preview even when no order could be made. The search was also updated to match multiword dish requests against dish names, avoiding unrelated restaurant-name matches. The assistant now asks about alternatives when no match exists, and the check accepts an explicit clarification in that case. The subsequent local run had zero failed partial checks.

The original report is `reports/agent-checks-before-query-fix.json`. The later report is `reports/agent-checks.json`.

## Not verified

Live Gemini calls, actual provider costs, public endpoints, Docker execution, full browser automation, multi-user flows and the complete competition rubric.
