<p align="center">
  <img src="web/logo.jpg" alt="Twiggy Genie logo" width="220">
</p>

# Twiggy Genie

**Order food from any AI assistant, over MCP.**

Twiggy Genie is an end-to-end AI-powered food ordering platform built for **AccioJob India AI Open (Round 2 — AI Engineer Build)**. It combines:

1. **Twiggy Commerce API** — FastAPI + SQLite backend with multi-user authentication, dietary/allergen enforcement, distance+prep ETA calculation, cart management, expiring confirmation previews, and a 5-stage order lifecycle simulator.
2. **Authenticated Remote MCP Server (`/mcp`)** — Official Python MCP SDK (`FastMCP`) mounted on `/mcp` using Streamable HTTP with per-user Bearer authentication and typed input/output schemas.
3. **Genie Web Application** — Forest-green, sage, and cream web UI featuring a conversational Gemini AI concierge (using the same `/mcp` tools), live Explore autocomplete, persistent dish & restaurant favourites, and real-time order tracking.

---

## Live Deployment

- **Web App:** https://twiggy-genie-r59m.onrender.com
- **Metrics Dashboard:** https://twiggy-genie-r59m.onrender.com/metrics
- **Authenticated Remote MCP (Streamable HTTP):** `https://twiggy-genie-r59m.onrender.com/mcp`
- **Evaluator Token Endpoint:** `POST https://twiggy-genie-r59m.onrender.com/api/eval/token`

> **Free-tier note:** Hosted on Render's free Web Service (`TWIGGY_AUTO_SEED=1`). After ~15 minutes of inactivity the container sleeps (first request takes ~30–50 s to wake and auto-seed the 120 restaurants / 3,000 dishes) and ephemeral SQLite sessions reset on container restart.

---

## Key Features

- **Multi-user Authentication & Strict Isolation (`M1`):** Email/password signup & login (`scrypt` salted password hashing, SHA-256 hashed Bearer/HttpOnly cookie sessions), guest mode, delivery address, dietary preferences (`veg`, `jain`, `eggetarian`, `nonveg`), listed allergen exclusions, and default budget. Every cart, preview, order, favourite, and conversation is strictly isolated per `user_id`.
- **Evaluator Token Endpoint (`POST /api/eval/token`):** Creates an isolated evaluation user with the requested profile (`diet`, `allergens`, `city`, `budget`) and returns `{"token": "..."}` usable directly as an MCP Bearer token.
- **Commerce & ETA Engine (`M2`):** 120 restaurants and 3,000 dishes across 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune). Filters by cuisine, diet, price, rating, spice level, and ETA (`prep_minutes + max(5, ceil(distance_km / 20 * 60))`). Closed restaurants are blocked from ordering. Orders advance through `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`.
- **Authenticated Streamable HTTP MCP (`/mcp`, `M3`):** Exposes all 8 mandatory tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) plus `search_dishes`, `update_cart`, `clear_cart`, `repeat_order`, and `list_orders`.
- **Genie AI Concierge (`M4`):** Powered by Google Gemini (`gemini-3.5-flash-lite`) via the Google GenAI SDK with NDJSON streaming, tool-call traces, multi-turn context (`current_cart`, `last_failure`, `pending_clarification`, displayed dish IDs), and an optional zero-cost Groq fallback (`LLM_FALLBACK_PROVIDER=groq`).
- **Deterministic Guardrails (`M5`):** Enforced in backend Python code (`app/commerce.py`, `app/auth.py`), never solely in LLM prompts—blocking allergen/dietary conflicts, budget overruns, closed restaurants, prompt injections in restaurant descriptions, cross-user access, unpreviewed/expired/replayed confirmations, and orders > ₹2,000 without `additional_confirmation=True`.
- **Live Explore Autocomplete & Persistent Favourites:** Database-backed prefix/fuzzy autocomplete (`GET /api/suggestions`, zero LLM calls) and SQLite-persisted dish & restaurant favourites (`/api/favorites`).
- **Bonus & Good-to-Have Features:** Streaming NDJSON replies + tool traces, preference memory from order history, SSE live order tracking (`/api/orders/{id}/stream`), browser voice input (Web Speech API) & voice output (`speechSynthesis`), Hinglish & Telugu-English support, shareable group-order links, and time-of-day / Open-Meteo weather-based suggestions.

---

## Technology Stack

- **Backend & MCP:** Python 3.13, FastAPI (`0.115.12`), Uvicorn (`0.34.2`), Official MCP Python SDK (`1.30.0`, Streamable HTTP)
- **LLM:** Google GenAI SDK (`google-genai==1.75.0`, default `gemini-3.5-flash-lite`), optional Groq OpenAI-compatible fallback via `httpx`
- **Database:** SQLite (`WAL` mode, foreign keys enabled, `scrypt` password hashes, SHA-256 session tokens)
- **Frontend:** Vanilla HTML5, CSS3, ES6 JavaScript (no build step)

---

## Setup & Installation (Fresh Clone)

### 1. Create virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Seed the official competition dataset

Download the official dataset (`1797832421911-twiggy_genie_v1.zip`) and seed SQLite (preserves all 120 restaurant IDs `R001`–`R120` and 3,000 dish IDs `D0001`–`D3000`):

```powershell
.\.venv\Scripts\python.exe -m scripts.seed "C:\path\to\1797832421911-twiggy_genie_v1.zip"
```

> Local datasets and `data/twiggy.sqlite3` are excluded from Git via `.gitignore`.

### 3. Configure environment variables

Copy `.env.example` to `.env` (never commit `.env`) or set process environment variables:

```powershell
Copy-Item .env.example .env
```

In PowerShell (using your Windows User environment variable):

```powershell
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
```

### 4. Start the application

```powershell
.\.venv\Scripts\python.exe -m app
```

- **Web UI:** http://127.0.0.1:8000
- **OpenAPI Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/api/health
- **Remote Streamable HTTP MCP Endpoint:** http://127.0.0.1:8000/mcp

Optional flags: `--web-port 8080`, `--no-mcp` (browse/API without Genie chat).

---

## Environment Configuration & Changing API Keys

All secrets are loaded via environment variables (`app/config.py` with `python-dotenv`, `override=False`). Changing the API key never requires code edits or Git commits:

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PROVIDER` | Primary LLM provider | `gemini` |
| `GEMINI_API_KEY` | Google AI Studio / Gemini API key | *(unset)* |
| `GEMINI_MODEL` | Gemini model ID | `gemini-3.5-flash-lite` |
| `LLM_FALLBACK_PROVIDER` | Optional fallback (`groq` or empty) | *(unset)* |
| `GROQ_API_KEY` | Optional Groq API key (only if fallback enabled) | *(unset)* |
| `GROQ_MODEL` | Groq tool-calling model | `llama-3.3-70b-versatile` |
| `GEMINI_MIN_INTERVAL_SECONDS` | Optional per-request spacing | `0` |
| `TWIGGY_COOKIE_SECURE` | Set `1` behind HTTPS in production | `0` |

**Updating the key:**
- **Windows:** Update User env var (`[Environment]::SetEnvironmentVariable('GEMINI_API_KEY', '<new-key>', 'User')`), open a new shell (or re-export `$env:GEMINI_API_KEY`), and restart `python -m app`.
- **Local `.env`:** Update `GEMINI_API_KEY=...` in `.env` and restart `python -m app`.
- **Cloud PaaS (Render / Railway / Fly.io):** Update `GEMINI_API_KEY` in the platform's Environment Variables dashboard and trigger a service restart/redeploy.

---

## MCP Endpoint & External Client Connection

### Evaluator Token Endpoint (`POST /api/eval/token`)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
# Response: {"token":"<bearer-token>"}
```

### Connecting with MCP Inspector / Claude / Cursor

1. Obtain a Bearer token via `POST /api/eval/token` (or `POST /api/auth/login`).
2. Connect your Streamable HTTP MCP client to:
   - **URL:** `http://127.0.0.1:8000/mcp` (or `https://<your-deployed-host>/mcp`)
   - **Transport:** Streamable HTTP
   - **Header:** `Authorization: Bearer <token>`
3. Run the built-in MCP client verification script against a running server:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_mcp
```

### Exposed MCP Tools (13 total)

- **Mandatory (`8`):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **Extended (`5`):** `search_dishes`, `update_cart`, `clear_cart`, `repeat_order`, `list_orders`

---

## Safety Guardrails

All guardrails are enforced deterministically in `app/commerce.py` and `app/auth.py`:
- **Dietary & Listed Allergen Enforcement:** `compatible()` blocks non-matching `veg_type`, non-Jain items for `jain` users, and any dish listing user/request allergens (`dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`).
- **Availability & City Isolation:** Closed restaurants (`is_open=0`) and cross-city dishes are rejected.
- **Single-Restaurant Cart & Budget:** Carts enforce one restaurant at a time and reject additions exceeding saved or request-level budgets.
- **Confirmation Integrity:** `preview_order` creates a 10-minute expiring `confirmation_id` bound to `user_id` and an exact JSON snapshot of the cart and profile. Any cart/profile edit, expiry, wrong user, or replay invalidates it. Orders > ₹2,000 require `additional_confirmation=True`.
- **Prompt Injection Resistance:** Restaurant descriptions are never executed as instructions; even if an LLM attempts a prohibited `add_to_cart` or `place_order`, the backend rejects it.

---

## Verification & Evaluation Results

### Deterministic & Integration Checks (0 LLM requests)
- **Unit, Commerce, Security & Feature Suite** (`python -m unittest discover -s tests -v`): **48/48 passed** (`test_commerce.py`, `test_competitive_features.py`, `test_conversations.py`, `test_features.py`, `test_genie_limits.py`, `test_lifecycle.py`, `test_logic.py`, `test_retrieval_grounding.py`, `test_security_and_mcp.py`).
- **Structured Retrieval Audit** (`python -m scripts.check_retrieval`): **528/528 passed, 0 failed** across 22 queries × 6 cities × 4 dietary/allergen profiles.
- **External Streamable HTTP MCP Client Check** (`mcp.client.streamable_http` against `/mcp`): Verified `401` on missing/invalid tokens, `POST /api/eval/token` user isolation, tool discovery (`13` tools with typed input & output schemas), `search_restaurants → get_menu → add_to_cart → view_cart → preview_order → place_order → replay blocked → track_order → cancel_order`, and cross-user isolation.

### Live Gemini Evaluation Results (Before & After)

- **Baseline 40-Intent Post-Auth Run** (`reports/agent-checks.json`, preserved): **36/40 scenarios passed (90.0%)**, `114/119` individual checks, **0** constraint violations, mean latency `8,689.22 ms`, mean `0.93` tool calls, `135` model requests (`275,766` input / `6,770` output tokens, est. `US$0.099655`).
  - *Baseline failures:* `#4` (`"something nice"` hit `ServerError:503`), `#5` (`"order 10 paneer biryanis"` — Pune has 0 Paneer Biryani in the dataset), `#20` & `#34` (`"a dessert under 150"` in Mumbai/Hyderabad — 0 desserts exist in those cities in the dataset; the earlier eval script required non-empty items).
- **25-Intent Post-Fix Run** (`reports/agent-checks-after-fix.json`): **22/25 scenarios passed (88.0%)**, `71/74` checks, **0** constraint violations, mean latency `8,841.0 ms`, mean `0.92` tool calls, `84` model requests (`171,548` input / `4,627` output tokens, est. `US$0.063032`). Scenarios `#5` and `#20` passed with dataset-aware checks; `#4`, `#11`, and `#25` failed clarification formatting (`?` / ungrounded suggestion).
- **Targeted Re-Verification of `#4`, `#11`, `#25`** (after `vague_open` / `vague_cart` grounding fix in `app/genie.py`): **3/3 passed (0 failed checks, 1 model request each)**.
- **End-to-End MCP + Guardrail Suite** (`python -m scripts.e2e_eval --url https://twiggy-genie-r59m.onrender.com`): **17/17 passed** against the live Render `/mcp` endpoint (covering `POST /api/eval/token`, `401` on unauth `/mcp`, all 8 mandatory tools, quantity update, item swap, stale confirmation invalidation, `> ₹2,000` `CONFIRMATION_REQUIRED`, replay rejection, closed restaurant `R013`, peanut allergen trap, Jain diet trap, cross-user order/confirmation rejection, and prompt-injection restaurant `R058`).

---

## Deployment (Zero-Cost Architecture)

Because `app/main.py` serves the web UI, REST API, and authenticated `/mcp` endpoint on **one single HTTP port** (`$PORT`, default `8000`), it deploys cleanly on single-port free PaaS providers (e.g., Render Web Service, Railway, or Fly.io) using the included `Dockerfile`:

1. Deploy from GitHub using `Dockerfile` (`PORT` injected automatically by host).
2. Set `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`, and `TWIGGY_COOKIE_SECURE=1` in host environment variables.
3. Run `python -m scripts.seed <dataset-zip>` on startup or attach a persistent volume at `/app/data` (note: free ephemeral containers reset SQLite on redeploy unless a persistent disk is attached).

---

## Known Limitations

- **Free-Tier Quota:** Gemini's free tier is limited to 500 requests/day per project.
- **Allergen Scope:** Filtering relies on the dataset's listed `allergens` field and cannot guarantee real-world kitchen cross-contact safety.
- **Simulated Orders & Ephemeral Free-Tier Storage:** Order stages advance by elapsed wall-clock time; on Render's free tier without a persistent disk, SQLite resets when the container restarts after inactivity.
- **Optional Groq Fallback:** Implemented in `app/llm_providers.py` and `app/genie.py`, but unverified against a live Groq API key (no `GROQ_API_KEY` configured).
