# Twiggy Genie

A local simulated food-ordering application with a browsable catalogue, conversational search, cart review, simulated orders and tracking. The supplied catalogue retains its original IDs.

## Status

This is a working **single-user local build**. It is not ready for public deployment or the complete competition rubric. Signup, login, multi-user isolation, the evaluator token endpoint and authenticated remote MCP are absent. The database is SQLite. Collaborative group ordering is absent. No public repository or deployment has been created.

## Run locally

Requires Python 3.13 and Node 22 for JavaScript checks. From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.seed "C:\path\to\1797832421911-twiggy_genie_v1.zip"
.\.venv\Scripts\python.exe -m app
```

Open http://127.0.0.1:8000. The MCP companion listens at http://127.0.0.1:8001/mcp. Use `python -m app --no-mcp` for the web interface alone. The seed command imports the exact named archive members and can be rerun. Local data is under `data/`.

The supplied dataset is excluded from version control pending redistribution permission. Supply the original ZIP locally before running the seed command. The archive and extracted records remain separate from the generated SQLite database.

## Assistant

Without a Gemini key the interface uses a deterministic local interpreter. Search and cart changes go through the real MCP companion when launched with `python -m app`. The local interpreter supports a limited set of English and Hinglish phrases. Select dishes and review the cart before confirming a simulated order.

To opt into Gemini, set `GEMINI_API_KEY` in the process environment before starting the app. Optionally set `GEMINI_MODEL`; the default is `gemini-3.8-flash`. The integration requests a search function call and streams a grounded explanation. Live Gemini operation has not been verified in this workspace because no key was provided. Provider availability, quotas and charges depend on the account. No billing was enabled.

Voice input uses browser speech recognition when available. The browser may send audio to its speech service. Read-aloud uses browser speech synthesis. Weather suggestions make an on-demand request to [Open-Meteo](https://open-meteo.com/) using city-centre coordinates. The free service has usage terms and limits.

## Checks

```powershell
python -m unittest discover -s tests -v
python -m ruff check app scripts tests
node --check web/app.js
node --check web/art.js
python -m scripts.check_mcp
python -m scripts.evaluate
python -m scripts.agent_eval
```

Run `check_mcp` with the companion running. `agent_eval` starts disposable local services and uses the actual MCP transport. Its default mode uses the local interpreter. `--live` requires a Gemini key and makes provider calls that may incur charges. Use `--id 1` or `--limit 5` for a smaller run. The runner checks a subset of expectations and does not place orders. The separate `evaluate` command checks local filtering only.

Install `requirements-dev.txt` to run Ruff.

The latest recorded local run covered 40 scenarios with zero failed partial checks, averaging 0.85 tool events and 348.27 ms. These are local measurements, not live model success rates. See `reports/agent-checks.json` and `TEST_REPORT.md`.

## MCP tools

The eight core tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. The companion also provides `update_cart` and `clear_cart`. Inspect the typed schemas with the official MCP client or MCP Inspector against the local endpoint. `python -m scripts.check_mcp` lists the tools and performs a search.

## Ordering rules

One restaurant per cart. Prices are integer rupees from the catalogue, with zero delivery fees. Saved dietary and listed-allergen preferences apply to cart additions and checkout. Request limits can be reset in the interface. Estimates use Haversine distance from the city centre, 20 km/h travel speed and a five-minute minimum travel time. Multi-item ETA uses the longest preparation time plus the longest travel time. The dataset's open flag controls availability. Opening hours are displayed in catalogue data and are not used to change that flag.

An order requires a preview. A changed cart or profile requires another preview. Orders over ₹2,000 require an additional checkbox. Simulated stages advance with elapsed time. Cancellation is available while confirmed or preparing. All stages and ETAs are estimates. Listed allergens cannot establish cross-contact or ingredient safety.

## Local container

Seed `data/` first, then run `docker compose up --build`. The compose configuration publishes the local web interface on port 8000. Docker execution has not been verified here. This configuration is intended for local use.

## Further reading

See `ARCHITECTURE.md`, `RUBRIC.md`, `DEMO.md`, `DECISIONS.md` and `PROGRESS.md`. SDK references include the [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/run/) and [Google Gen AI SDK](https://googleapis.github.io/python-genai/). Model availability is listed in the [Gemini model documentation](https://ai.google.dev/gemini-api/docs/models).
