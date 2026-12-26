# Competition readiness checklist

This mapping uses the supplied dataset README and the requirements in the implementation brief. A complete official grading specification was not present in the repository. Status reflects the local application.

| Requirement | Status | Implementation and evidence |
| --- | --- | --- |
| FastAPI and OpenAPI | Implemented locally | `app/main.py`, `/docs`, `/api/health` |
| Catalogue and original IDs | Implemented | `scripts/seed.py`, `app/catalogue.py`; repeatable seed tests |
| Persistent database | Implemented locally | SQLite stores catalogue, profile, cart, previews, orders and conversations. |
| Accounts and profiles | Partial | Local profile preferences work. Registration and login are absent. |
| User isolation and evaluator token | Missing | No multi-user accounts or evaluator endpoint. |
| Restaurant and dish discovery | Implemented locally | `app/catalogue.py`, `/api/dishes`, `/api/restaurants`, menu tools |
| Dietary, allergy, budget and availability constraints | Implemented locally | Catalogue filtering and commerce rules; listed allergens only |
| Pricing and ETA | Implemented locally | `app/catalogue.py`, `app/commerce.py`; unit checks |
| Cart and order preview | Implemented locally | `app/commerce.py`, shared Chat and Explore cart; unit checks |
| Cart quantities and removal | Implemented locally | Shared cart API and UI controls; live conversation trace in `reports/live-conversations.json` |
| Simulated placement and order history | Implemented locally | Browser checkout and restart check in `TEST_REPORT.md` |
| Order lifecycle, tracking and cancellation | Implemented locally | Simulated stages in `app/commerce.py` |
| MCP tools | Partial | Local Streamable HTTP tools in `app/mcp_server.py`; live tool calls in the evaluation |
| Authenticated remote MCP | Missing | Only the local companion is configured. |
| LLM conversation and tool selection | Implemented locally | `app/genie.py`, live Gemini requests and MCP discovery |
| Tool progress and streamed responses | Implemented locally | NDJSON events from `app/genie.py`, rendered by `web/ui.js` |
| Provider failures and retries | Partial | Bounded transient retries and daily-quota reporting; latest change awaits a live run |
| Context and streaming | Implemented locally | SQLite conversation history, saved references and streamed Gemini text. |
| Semantic recommendations | Partial | Derived labels in `app/semantics.py`; live relevance evaluation is incomplete. |
| Sweet, spicy, light and meal requests | Partial | Derived food labels and explicit limits. Live examples exposed spice mismatches before the latest fix. |
| Multiple portions | Partial | Quantity-aware search and price limits. Latest changes await live verification. |
| Contextual follow-ups and corrections | Partial | Stored turns, dish references and explicit limits. See the 22-turn live report for observed gaps. |
| Frontend integration | Partial | Chat, Explore, cart, profile, preview, orders and local favourites; account screens are absent. |
| Evaluation | Partial | `scripts/agent_eval.py`, `scripts/check_conversation.py`; selected assertions only |
| Voice and language | Partial | Browser speech support and model-driven language responses |
| English, Hinglish and Telugu-English | Partial | Live examples exist. Telugu-English verification was interrupted by a read error. |
| Favourites and recently ordered | Implemented locally | Browser favourites and order-history-based discovery |
| Time and weather | Partial | Local time and opt-in weather endpoint |
| Group ordering | Partial | Single-device planning in `web/ui.js` |
| Windows startup | Implemented locally | `python -m app` with configurable ports and dependency checks |
| Deployment and submission | Incomplete | Container files exist. Public deployment and submission verification remain outstanding. |

The competition score and complete end-to-end acceptance remain unverified. See `TEST_REPORT.md` for measured results.
