# Architecture

```mermaid
flowchart LR
  Browser[Web UI] -->|HTTPS / Cookie or Bearer| FastAPI[FastAPI App :PORT]
  MCPClient[External MCP Client] -->|Streamable HTTP + Bearer| MCPMount[/mcp Middleware]
  FastAPI --> MCPMount
  MCPMount --> MCP[FastMCP Server]
  FastAPI --> Auth[scrypt + SHA-256 Sessions]
  FastAPI --> Genie[Genie Orchestrator]
  Genie -->|Google GenAI SDK| Gemini[Gemini API]
  Genie -->|Optional Fallback| Groq[Groq API]
  Genie -->|Streamable HTTP + Bearer| MCPMount
  FastAPI --> Commerce[Commerce & Guardrails]
  MCP --> Commerce
  MCP --> Retrieval[Structured Retrieval]
  Commerce --> SQLite[(SQLite WAL DB)]
  Retrieval --> SQLite
  Auth --> SQLite
```

## 1. Single-Port Web + Authenticated MCP Hosting
`app/main.py` mounts the Streamable HTTP MCP ASGI app (`app/mcp_server.py`) directly at `/mcp` and `/mcp/` via `_MCPMountMiddleware`, sharing FastAPI's lifespan (`mcp.session_manager.run()`). This exposes both the web/REST API and `/mcp` on a single port (`$PORT`, default `8000`) with zero 307 redirects, making it compatible with single-port PaaS deployments (Render, Railway, Fly.io) as well as local `python -m app`.

## 2. Authentication & User Isolation (`app/auth.py`)
- **Passwords:** Salted `scrypt` (`N=16384, r=8, p=1`) stored in `users.password_hash`.
- **Sessions:** `secrets.token_urlsafe(32)` tokens stored as SHA-256 hex digests in `sessions(token_hash, user_id, expires_at, is_eval)`.
- **Request Scoping:** `require_user` (REST) and `MCPAuthMiddleware` (`/mcp`) validate the Bearer token or `twiggy_session` HttpOnly cookie and bind `auth.current_user_id` (`contextvars.ContextVar`) for the duration of the request.
- **Evaluator Endpoint (`POST /api/eval/token`):** Creates an isolated `eval-<uuid>` user with the supplied `diet`, `allergens`, `city`, and `budget` and returns a Bearer token accepted by both `/mcp` and REST endpoints.

## 3. Database Schema (SQLite, WAL + Foreign Keys)
- **Catalogue (read-only after seed):** `restaurants` (120 rows), `dishes` (3,000 rows, indexed on `restaurant_id`).
- **Auth & Profiles:** `users`, `sessions` (indexed on `user_id`).
- **Isolated User State:** `cart_items(user_id, dish_id, quantity)`, `user_rules(user_id, rules)`, `user_state(user_id, active_conversation_id)`, `previews(id, snapshot, created, used, user_id)`, `orders(id, snapshot, created, cancelled, user_id)`, `favorites(profile_id, kind, item_id)`, `conversations(id, created, user_id)`, `conversation_turns(id, conversation_id, prompt, reply)`, `group_sessions`, `group_participants`, `group_items`, and `metric_events`.

## 4. Commerce, ETA & Confirmation Lifecycle (`app/commerce.py`)
- **ETA:** Haversine distance from city centre to restaurant `(lat, lng)` at 20 km/h (`max(5, ceil(km / 20 * 60))`) plus `prep_minutes`.
- **Confirmation (`preview` → `place`):** `preview()` creates a `uuid4` `confirmation_id` bound to `user_id` and a sorted-JSON snapshot of `cart` + `profile`, expiring in 600 s. `place()` verifies ownership, non-reuse (`used=0`), expiry, exact snapshot match, and `additional_confirmation=True` when `total > 2000`.
- **Order Simulation:** Elapsed time since `created` drives `PLACED` (0 s) → `ACCEPTED` (30 s) → `PREPARING` (60 s) → `OUT_FOR_DELIVERY` (180 s) → `DELIVERED` (600 s). Cancellation is permitted prior to `OUT_FOR_DELIVERY`. `/api/orders/{id}/stream` pushes updates over SSE.

## 5. Structured Retrieval vs. Vector RAG (`app/retrieval.py`, `app/semantics.py`)
The catalogue has 3,000 dishes across 46 distinct base dish names. Structured SQLite filtering + curated dish-level metadata (`FOODS`), concept regexes (`dessert`, `seafood`, `spicy`, `crunchy`, `light`, `comfort`, etc.), plural anchor matching, and conservative `SequenceMatcher` fuzzy matching (`>= 0.84`) achieved **528/528 (100%)** local retrieval accuracy with zero false positives (e.g., never matching restaurant names like *Sweet Point 80* for dessert queries) and zero embedding overhead.

## 6. LLM Orchestration & Optional Fallback (`app/genie.py`, `app/llm_providers.py`)
Genie uses `gemini-3.5-flash-lite` with MCP tool discovery, `read_cache` for idempotent reads, `completed_changes` deduplication for mutations, grounded final responses, and `last_failure`/`pending_clarification` state. If `LLM_FALLBACK_PROVIDER=groq` and `GROQ_API_KEY` are configured, Genie can fall back to Groq on Gemini quota exhaustion **only when no mutating tool has been attempted** (`not mutating_attempted`), preventing duplicate cart/order mutations.
