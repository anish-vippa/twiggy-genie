# Progress

Completed locally

- Dataset import and repeatable SQLite seeding (original IDs and files unchanged).
- Catalogue search, profile preferences, cart, preview, simulated orders, repeat order, and tracking.
- Local Streamable HTTP MCP companion (13 tools) and Gemini tool-calling orchestration (`gemini-3.5-flash-lite`).
- Structured dish retrieval (`app/retrieval.py`) with dish-only concept/alias matching, plural anchor support, conservative fuzzy matching, rating-first ranking (price/ETA on explicit request), and factual `empty_reason` explanations.
- Confirmed root cause of dessert failures: desserts exist only in Bengaluru, Delhi, and Pune (zero in Mumbai, Hyderabad, and Chennai), while `Sweet Express 40` (Hyderabad) and `Sweet Point 80` (Mumbai) are Seafood restaurants whose name matched the old search.
- Detailed structured `RuleError` payloads (`code`, `message`, `details`) for cart conflicts, profile/request budgets, closed restaurants, city mismatches, dietary/allergen conflicts, and spice limits.
- Improved Genie context: `current_cart` always visible to Genie, tighter follow-up limit inheritance (fresh requests and `repeat_order` do not inherit stale search constraints), `last_failure` explanation on `"Why?"` without retrying, and `"Ok"` clarification after multi-option questions.
- Live Explore autocomplete (`GET /api/suggestions`) with 180 ms debounce, AbortController/sequence guard, keyboard navigation, Escape/click-outside dismissal, loading/empty states, and zero Gemini calls.
- Persistent SQLite-backed favourites (`/api/favorites`) for both dishes and restaurants, synced across Genie, Explore, restaurant menus, Popular Picks, Recently Ordered, and Favourites panel, with unavailable state and `profile_id` isolation.
- Persistent dialog headers and close (`×`) buttons across all modals/drawers (only `#dialog-body` scrolls), plus Repeat button in My Orders.
- Responsive forest-green, sage, and cream UI preserved.
- 39/39 unit tests, 528/528 local retrieval checks, JS syntax checks, direct FastAPI/MCP handler checks, real Streamable HTTP MCP check (13 tools), and 2 targeted live Gemini batches (26 total requests) passed.

Outstanding

- Competition authentication (registration/login), multi-user accounts/isolation across HTTP/MCP, and `POST /api/eval/token` endpoint.
- Authenticated remote MCP endpoint and PostgreSQL migrations.
- Browser-automated UI walkthrough for autocomplete, favourites persistence across refresh, and scrolling dialogs at mobile/desktop viewports.
- Full 40-intent live Gemini evaluation after quota-safe scheduling.
- Public repository/deployment and final competition submission verification.

Startup command (PowerShell)

```powershell
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m app
```

Open `http://127.0.0.1:8000` (MCP companion listens on `http://127.0.0.1:8001/mcp`). Use `--no-mcp` to browse without chat.
