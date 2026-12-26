# Verification report

For the latest dish retrieval audit, 528 local checks, MCP calls and limited live Gemini results, see [RETRIEVAL_REPORT.md](RETRIEVAL_REPORT.md). The older evaluations below describe the earlier retrieval implementation.

## Status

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
