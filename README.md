# Twiggy Genie

Twiggy Genie is a local simulated food-ordering application. FastAPI serves the HTML, CSS and JavaScript interface and the OpenAPI endpoints. SQLite stores the catalogue, local profile, cart, previews and orders. The official Python MCP SDK runs a separate Streamable HTTP companion. Gemini uses the Google Gen AI Python SDK for conversation and tool selection.

## Current scope

The default model is `gemini-3.5-flash-lite`. Genie discovers MCP tools, returns their results to Gemini and streams the final response. The production chat has no local conversational fallback. Without a configured key or MCP companion, it reports that chat is unavailable.

Conversations are saved in SQLite and can be reopened from Chat history. The latest displayed dishes and recent dialogue are carried into follow-up requests.

This remains a single-user local application. Account registration, login, multi-user isolation, the evaluator token endpoint and an authenticated remote MCP service are not implemented. The app is not ready for competition submission or public deployment. Group planning is local to one device. Orders and delivery stages are simulated.

## Windows setup

Install Python 3.13 and use PowerShell from this directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.seed "C:\path\to\1797832421911-twiggy_genie_v1.zip"
.\.venv\Scripts\python.exe -m scripts.build_retrieval --download
```

Seed once after obtaining the original dataset. The import preserves the supplied IDs and can be repeated. Keep `data/` locally. The dataset and generated database are excluded from Git.

The retrieval build downloads the pinned [MiniLM ONNX model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) and tokenizer once, then creates a persistent SQLite FTS5 and sqlite-vec index. The download is explicit and uses local CPU inference. Later starts reuse the index and rebuild it when the catalogue or derived metadata changes. The model and index live in `data/retrieval/` and are excluded from Git. To rebuild without downloading, run `python -m scripts.build_retrieval`.

Set `GEMINI_API_KEY` in the process environment before starting. If it is already configured in the Windows user environment, load it into the current PowerShell process with the following command.

```powershell
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User')
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m app
```

If no key is configured, obtain one from [Google AI Studio](https://aistudio.google.com/apikey). Use a secure prompt in the same terminal before launching the app.

```powershell
$key = Read-Host 'Gemini API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $key).Password
.\.venv\Scripts\python.exe -m app
```

Do not paste keys into source files or chat. No billing was enabled by this project. Provider quotas and charges depend on the configured account.

Set `GEMINI_MIN_INTERVAL_SECONDS` to space model requests within the app process. For example, `$env:GEMINI_MIN_INTERVAL_SECONDS = '4.5'` reduces bursts during evaluation. Daily limits still apply. The app reports daily quota exhaustion and the evaluation runner stops after repeated daily-quota errors.

Open http://127.0.0.1:8000 or http://127.0.0.1:8000/docs. The MCP endpoint is http://127.0.0.1:8001/mcp. `GET /api/health` reports catalogue and configuration status; it does not make a Gemini request. If a port is occupied, choose alternatives with `python -m app --web-port 8002 --mcp-port 8003`. `--no-mcp` starts browsing without chat.

## MCP and orders

The core tools are `search_dishes`, `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. The companion also exposes `update_cart`, `clear_cart` and `list_orders`. Genie uses `search_dishes` for recommendations and the companion for cart actions. Placement remains in the explicit review flow. See `RETRIEVAL_REPORT.md` for the retrieval audit and measured results.

The catalogue supplies 120 restaurants, 3,000 dishes and 40 evaluation intents across six cities. Search applies the local profile's dietary, listed-allergen, city, availability and budget constraints. Food labels are derived separately from the original records. Prices are integer rupees and delivery is free in this simulation. ETAs use preparation time and estimated travel from the city centre.

Orders advance through `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY` and `DELIVERED` as time elapses. Cancellation is available before dispatch. Listed allergen data cannot establish real-world ingredient or cross-contact safety.

## Checks

```powershell
python -m unittest discover -s tests -p test_genie_limits.py -v
python -m unittest discover -s tests -p test_lifecycle.py -v
python -m unittest discover -s tests -p test_conversations.py -v
python -m ruff check app scripts tests
node --check web/ui.js
node --check web/art.js
python -m scripts.check_mcp
python -m scripts.check_retrieval
python -m scripts.check_live_retrieval --live --turns 3
```

Ruff requires `requirements-dev.txt`. Run `check_mcp` while the companion is running. `check_retrieval` runs locally without Gemini. The optional live check starts disposable local services and makes Gemini requests that may incur charges. It stops on provider errors. See `RETRIEVAL_REPORT.md`, `TEST_REPORT.md` and `RUBRIC.md` for results and gaps.

## Local containers

After seeding `data/`, `docker compose up --build` starts the local web interface. Container execution remains unverified. Public deployment and the complete competition submission remain outstanding.
