# Twiggy Genie — Handover & Submission Status

**Updated:** 2026-12-27

## Project Purpose
AccioJob India AI Open (Round 2 — AI Engineer Build): AI-powered food ordering platform with Commerce API, authenticated remote Streamable HTTP MCP server (`/mcp`), and Gemini-powered Genie web concierge.

## Current Architecture
- **Single-port FastAPI server** (`app/main.py`) serving Web UI (`/`), REST API (`/api/*`), and authenticated Streamable HTTP MCP (`/mcp`).
- **Database:** SQLite (`data/twiggy.sqlite3`, WAL mode, `PRAGMA foreign_keys=ON`).
- **Auth & Isolation:** `app/auth.py` (`scrypt` passwords, SHA-256 hashed session tokens, `ContextVar` user scoping, `POST /api/eval/token`).
- **LLM:** `gemini-3.5-flash-lite` via `google-genai` (`app/genie.py`), optional Groq fallback (`app/llm_providers.py`, `app/config.py`).

## Completed & Verified Tasks
- Multi-user signup/login/guest/logout + `POST /api/eval/token` + strict per-user isolation across carts, previews, orders, favourites, and conversations (`45/45` unit/security tests passed).
- Authenticated `/mcp` endpoint with all 13 tools having typed input & output schemas (`FastMCP` `TypedDict` + `NotRequired[... | None]`), verified end-to-end with `mcp.client.streamable_http.ClientSession`.
- Structured dish retrieval (`528/528` checks passed), dessert/seafood separation, factual `empty_reason`, structured `RuleError` details, and `Why?`/`Ok` context handling.
- Live Explore autocomplete (`/api/suggestions`), persistent SQLite favourites (`/api/favorites`), sticky dialog close buttons, and official Twiggy Genie logo (`web/logo.jpg`, `web/favicon.png`, `web/icon-192.png`).
- Live Gemini via authenticated `/mcp` verified (`"I want rasmalai under 500"` -> `search_dishes` -> `D2555 Rasmalai` ₹148, 4 requests).

## Pending / Remaining Items
- Create public GitHub repository `twiggy-genie` and push (awaiting user approval / GitHub auth).
- Deploy to a public PaaS (e.g., Render / Railway / Fly.io) if remote judging URL is required (awaiting user approval).
- Optional: Run `python -m scripts.agent_eval --live --limit 25 --delay 4.5` after quota reset for a fresh post-auth 25-intent live score.
- Optional: Live verification of Groq fallback if user configures `GROQ_API_KEY`.

## Test Commands & Latest Results
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` → **45/45 OK**
- `.\.venv\Scripts\python.exe -m scripts.check_retrieval` → **528/528 OK**
- `node --check web/ui.js; node --check web/art.js` → **OK**
- End-to-end `/mcp` + REST + 1-turn live Gemini check → **PASSED**

## Startup & Deployment
```powershell
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m app
```
Open `http://127.0.0.1:8000` (MCP at `http://127.0.0.1:8000/mcp`).
