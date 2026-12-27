# Verification report

For the earlier MiniLM retrieval audit, see [RETRIEVAL_REPORT.md](RETRIEVAL_REPORT.md). That index/encoder was replaced by uncommitted structured retrieval work left by Codex, which has now been completed and verified below.

## Handover update (2026-12-27)

### Automated local checks (0 Gemini requests)

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`: **39/39 passed** (includes new `tests/test_features.py` covering dessert/seafood separation, empty reasons, spicy ranking, filler words, structured cart errors, repeat order validation, high-value > ₹2,000 confirmation guard, autocomplete suggestions, favourites persistence/dedup/availability/`profile_id` isolation, and `current_cart` context visibility).
- `.\.venv\Scripts\python.exe -m scripts.check_retrieval`: **528/528 passed, 0 failed** (fixed 56 failures left from the MiniLM removal by adding `sugary`, `comfort`/`comforting`/`hearty`/`filling` concepts and plural anchor matching).
- `node --check web/ui.js` and `node --check web/art.js`: **passed**.
- Ruff check: **not executed** (`ruff` is not installed in `.venv`).
- Direct FastAPI & MCP handler smoke check on a disposable database: **passed** (`/api/health`, `/api/bootstrap`, `/api/suggestions`, `/api/dishes`, `/api/favorites`, `search_dishes`, `empty_reason`, `exclude_ids` base-name filtering, `track_order` error handling, `preview_order` invalidation on cart clear).

### Real Streamable HTTP MCP and live Gemini verification (26 model requests)

Tested on disposable database copies (local `data/twiggy.sqlite3` untouched) using the real `app.mcp_server` over Streamable HTTP (`13` tools verified: `add_to_cart`, `cancel_order`, `clear_cart`, `get_menu`, `list_orders`, `place_order`, `preview_order`, `repeat_order`, `search_dishes`, `search_restaurants`, `track_order`, `update_cart`, `view_cart`) and real `gemini-3.5-flash-lite`:

- Batch 1 (17 Gemini requests, Mumbai nonveg/dairy-free/₹500):
  - `"I want something sweet under 500"` -> `search_dishes(query='sweet', max_price=500)` -> `items=[]`; replied: `"No dessert dishes are available in Mumbai in the catalogue (available in: Bengaluru, Delhi, Pune). Would you like to look for something else in Mumbai?"`
  - `"Get me something spicy under 300"` -> `search_dishes(query='spicy', min_spice=3, max_price=300)` -> 5 dishes, all with `spice_level >= 3` and `price <= 300`.
  - `"Add prawn curry"` -> `search_dishes(query='prawn curry')` -> proposed `Prawn Curry (Regular)` (₹471) and asked confirmation before adding.
  - `"Do one thing add crab masala"` -> `search_dishes` + `add_to_cart(dish_id='D0778')` -> added Crab Masala (₹395) to cart.
  - `"Why?"` -> **0 tool calls**; explained cleanly.
- Batch 2 (9 Gemini requests):
  - Cart seeded with Prawn Curry (`D1380`, Tadka Cafe 56, ₹471); `"Add crab masala D0778 to my cart"` -> `add_to_cart` returned structured `CART_CONFLICT` (`cart_restaurant: Tadka Cafe 56`, `requested_restaurant: Dosa Point 32`); Genie explained the exact single-restaurant restriction.
  - `"Why?"` -> **0 tool calls, 1 request**; accurately explained `Tadka Cafe 56` vs `Dosa Point 32` without retrying `add_to_cart`.
  - `"Ok"` after multi-option `pending_clarification` -> **0 tool calls, 1 request**; asked: `"Which option would you like to choose: increase your budget or look for something less spicy?"`
  - `"I want rasmalai under 500"` (Bengaluru veg/peanut-free/₹500) -> `search_dishes(query='rasmalai', max_price=500)` -> returned `D2555` `Rasmalai` (₹148).

### Limitations and unverified items

- Interactive browser click/scroll testing of autocomplete keyboard navigation, heart toggle persistence across refresh, and sticky dialog headers was not run via browser automation in this session (syntax/CSS/backend verified).
- Full 40-intent live evaluation was not re-run to conserve the 500/day free-tier Gemini quota.
- Competition auth (registration/login), multi-user isolation across HTTP/MCP, `POST /api/eval/token`, authenticated remote MCP, and PostgreSQL migrations remain unimplemented.
- Note from live trace: Gemini described `spice_level: 3` as "high spice level" (minor wording nuance).

---

## Status (historical)

The application runs locally with FastAPI, SQLite, the Google Gen AI SDK and the official MCP SDK. Genie uses `gemini-3.5-flash-lite` by default. Real Gemini responses and local Streamable HTTP MCP calls were observed. The application remains single-user and is not ready for competition submission or public deployment.

## Live evaluation

The supplied 40 intents were exercised in several runs. Results vary with the model and provider availability. The reports contain selected assertions, not an official competition score.

| Run | Partial checks | Notes |
| --- | --- | --- |
| `reports/live-evaluation-before-fix.json` | 17/40 scenarios passed | Earlier implementation. 20 responses were unavailable. |
| `reports/live-evaluation-iteration.json` | 37/40 passed | 0 failed of 49 recorded diet, allergen and budget checks. Mean 15.72 s and 1.41 MCP tool calls. Scenario 4 did not ask a question, 8 encountered a local HTTP error, and 12 returned a runtime error. |
| `reports/live-evaluation.json` | 1/40 passed | The subsequent run encountered HTTP 429 in 39 scenarios. It does not establish the updated implementation's success rate. |

The provider reported a free-tier daily limit of 500 requests per project and model. At the time of the quota check, its retry delay was 50,364 seconds. No paid billing was enabled. The latest run's zero recorded constraint failures are largely empty-result checks and provide no evidence of zero violations.

The iteration run recorded 149 successful model requests, 255,674 input tokens and 4,266 output tokens. The estimated standard paid text cost was US$0.087367, excluding failed calls. The estimate uses [Google's published model pricing](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite#pricing) and is not a billing statement. Actual charges are unknown.

Changes after the iteration included explicit spice and delivery limits, quantity-aware searches, bounded retries for transient failures and separate reporting for daily quota exhaustion. The full live evaluation of these changes remains blocked by quota. The evaluation runner now stops after repeated daily-quota errors.

## Live conversations

`reports/live-conversations.json` records 22 turns and four failed partial checks. Two spicy prompts included dishes below the chosen spice threshold, one Telugu-English request encountered a read error, and a cart-removal turn encountered HTTP 429. The spice filtering and transient retry handling were updated afterward. These changes still need a fresh live run.

An observed conversation in that report selected Gulab Jamun after the user said “Add the second one.” “Make it two” updated the cart to ₹296, and “Order it” returned a preview awaiting confirmation. A separate follow-up found no cheaper dairy-free sweet under the active constraints and asked for clarification. These are actual recorded responses and tool results.

## Local verification

- The official MCP client listed 11 tools and performed a search returning three dishes.
- The browser was used to add a dish in Explore, review and place a simulated order, view its status and cancel it.
- A disposable local database was checked across a restart for order and conversation persistence.
- Targeted tests cover explicit limits, simulated order stages and conversation persistence. Ruff, Python compilation and JavaScript syntax checks passed.

## Remaining work

Repeat the live evaluation and conversation checks after the provider quota resets. The local checks cannot establish complete recommendation relevance or the 95% task-success target. Account registration and login, multi-user operation, the evaluator endpoint, remote MCP, public deployment and submission verification remain incomplete. See `RUBRIC.md` for the requirement mapping.
