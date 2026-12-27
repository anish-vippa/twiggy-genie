# Twiggy Genie — Handover & Submission Status

**Updated:** 2026-12-27

## Project Purpose
AccioJob India AI Open (Round 2 — AI Engineer Build): AI-powered food ordering platform with Commerce API, authenticated remote Streamable HTTP MCP server (`/mcp`), and Gemini-powered Genie web concierge.

## Current Architecture
- **Single-port FastAPI server** (`app/main.py`) serving Web UI (`/`), Metrics Dashboard (`/metrics`), REST API (`/api/*`), and authenticated Streamable HTTP MCP (`/mcp`).
- **Database:** SQLite (`data/twiggy.sqlite3`, WAL mode, `PRAGMA foreign_keys=ON`).
- **Auth & Isolation:** `app/auth.py` (`scrypt` passwords, SHA-256 hashed session tokens, `ContextVar` user scoping, `POST /api/eval/token`).
- **LLM:** `gemini-3.5-flash-lite` via `google-genai` (`app/genie.py`), optional Groq fallback (`app/llm_providers.py`, `app/config.py`).

## Completed & Verified Tasks
- **P0 — CI & Docker Auto-Seeding:** Fixed `.github/workflows/ci.yml` (`web/ui.js` + `web/art.js` + `compileall` + `test_logic.py` + `test_retrieval_grounding.py`) and added `ensure_seeded()` / `TWIGGY_AUTO_SEED=1` in `scripts/seed.py`, `Dockerfile`, `app/__main__.py`, and `app/main.py`.
- **P1 — Visual Delivery Map:** Leaflet + OpenStreetMap delivery tracking map in `My Orders` and expandable chat tracking card, synchronized via SSE `/api/orders/{id}/stream` with persisted `rider_progress`, restaurant/estimated destination markers, and stage timeline (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **P1 — Metrics & Evaluation Dashboard (`/metrics`, `/api/metrics`):** `app/metrics.py` + `web/metrics.html` showing historical evaluation breakdown (`37/40` pre-auth run, `528/528` retrieval audit) clearly separated from live SQLite runtime counters (LLM requests, P50/P95 latency, tool calls, guardrail blocks prevented, order stats, downloadable sanitized JSON).
- **P1 — Explainable Recommendations & Smart Alternatives:** Computed `reasons` (`Why this dish? ▾`) on dish cards, Safety Verification Summary in order preview, and deterministic `smart_alternatives()` (`cheapest_safe`, `fastest_safe`, `extra_budget_needed`) when searches return 0 matches.
- **P1 — Collaborative Group Ordering:** `app/groups.py` + `/api/groups/*` with shareable `#group=<id>` invite links, participant-specific diet & allergen enforcement, per-participant subtotals, equal bill split, group budget, and host-only checkout returning an explicit confirmation preview.
- **P1 — Multilingual & Voice:** Language selector supporting `English`, `Hindi`, `Hinglish`, `Telugu`, `Telugu-English`, `Tamil`, and `Kannada` with localized UI labels and Web Speech API input/output.
- **P2 — Coupons, Scheduled Orders, Dish Comparison, PWA & Dark Mode:** Simulated coupons (`TWIGGY50`, `SPICY20`, `WELCOME100`), simulated `scheduled_for`, side-by-side 3-dish comparison modal (`⚖`), installable PWA (`web/sw.js` caching static shell only), and optional dark mode toggle.

## Test Commands & Latest Results
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` → **48/48 OK**
- `.\.venv\Scripts\python.exe -m scripts.check_retrieval` → **528/528 OK**
- `.\.venv\Scripts\python.exe -m scripts.e2e_eval --url https://twiggy-genie-r59m.onrender.com` → **17/17 OK**
- Baseline 40-intent eval (`reports/agent-checks.json`): **36/40** (0 constraint violations, $0.099655)
- Post-fix 25-intent eval (`reports/agent-checks-after-fix.json`): **22/25** (0 constraint violations, $0.063032), followed by **3/3** live pass on `#4`, `#11`, `#25` after `vague_open`/`vague_cart` grounding fix.
- `node --check web/ui.js; node --check web/art.js; node --check web/sw.js` → **OK**
- `.\.venv\Scripts\python.exe -m compileall -q app scripts tests` → **OK**

## Live Deployment (Render)
- **Web App:** `https://twiggy-genie-r59m.onrender.com`
- **Metrics Dashboard:** `https://twiggy-genie-r59m.onrender.com/metrics`
- **MCP Endpoint:** `https://twiggy-genie-r59m.onrender.com/mcp`
- **Evaluator Token:** `POST https://twiggy-genie-r59m.onrender.com/api/eval/token`

## Pending / Remaining Items
- Verify Render auto-redeploy after latest push (`ui.js` 401/session-expiry UX fix, `sw.js` network-first assets, `Dockerfile` `reports/` copy).
- Optional: Run `.\.venv\Scripts\python.exe -m scripts.agent_eval --live --limit 40 --delay 4.5` when ready to record a fresh post-auth 40-intent live report.

## Startup Command (PowerShell)
```powershell
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m app
```
Open `http://127.0.0.1:8000` (Metrics at `/metrics`, MCP at `/mcp`).
