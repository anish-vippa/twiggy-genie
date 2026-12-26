# Dish retrieval report

## Previous architecture and reproduced failures

The previous recommender called `search_restaurants`. Its `query` filter searched the dish name for multiword queries, and dish, cuisine and restaurant names for single-word queries. Results were sorted mainly by rating. There was no full-text index, vector index or dish-level semantic ranking. A local MCP client did execute the tool.

The current local profile was Hyderabad, non-vegetarian, no listed exclusions and a ₹1,000 budget when audited. Replaying the old `search` with `query="rasmalai under 500"` returned no rows. The literal phrase did not match dish names. Even `query="rasmalai"` returned no rows in Hyderabad, where the supplied catalogue has no Rasmalai. The historical tool arguments were not available, so the exact cause of the original interaction cannot be established.

Replaying `query="sweet"` on that profile returned Veg Thali and Fish Fry from Sweet Express 40. The restaurant name satisfied the text match and rating determined the order. This reproduces the reported class of error. Restaurant names now have no role in dish relevance.

The original data contains 68 Rasmalai records, all listing dairy and tree nuts. Among open restaurants with prices at or below ₹500, there are 25 in Bengaluru, 16 in Delhi and 22 in Pune. Mumbai, Hyderabad and Chennai have none. Dietary and allergen constraints can reduce these counts further.

## Current architecture

1. Gemini interprets the conversation and calls the dedicated `search_dishes` MCP tool for recommendations. Existing restaurant and commerce tools remain available.
2. The tool filters the live catalogue by city, availability, profile diet, listed allergens, price, requested servings, spice and optional ETA. Explicit query constraints are applied as well.
3. The persistent index supplies exact-name and fuzzy-name matching, SQLite FTS5 BM25 scores and cosine similarity from sqlite-vec. Exact name matches take priority. Other candidates use 70% cosine similarity and 30% normalized lexical score, with rating and ETA used for ties.
4. Curated dish-name metadata supplies aliases, categories, flavour and suggested meal types. These are derived labels. The source records and IDs are unchanged. No ingredient quantities or nutrition values are inferred. Descriptive paraphrases can match stored concept vectors when the similarity and margin exceed the configured thresholds.
5. Gemini receives a compact set of actual results and selects IDs for display. The final response receives the selected records and completed actions. The displayed IDs are retained for follow-ups. The server includes the selected names and prices if the generated text omits them.

The local encoder is `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The [official ONNX export](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) runs through ONNX Runtime on CPU. Mean-pooled, normalized 384-dimensional vectors are generated once per distinct text. The index contains all 3,000 original dish IDs, 46 distinct texts, FTS5 records and sqlite-vec vectors. It is stored under `data/retrieval/`. A fingerprint detects dataset and metadata changes. No Gemini embedding requests are made.

## Local results

`python -m scripts.check_retrieval` passed **528 cases** covering 22 queries, six cities and four dietary/allergen profiles. Checks compare returned dishes and coverage with the source catalogue and derived labels. They measure those labels and constraints, not independent human judgments of taste or nutrition.

Examples from `reports/retrieval-checks.json` use the Bengaluru non-vegetarian profile with a ₹500 budget unless stated otherwise.

| Query | Retrieved examples |
| --- | --- |
| Rasmalai under 500 | D2555 Rasmalai, ₹148 |
| Something sweet | Chocolate Brownie, Fruit Custard, Peanut Chikki |
| Something spicy | Chilli Paneer, Chettinad Chicken, Pani Puri, each with spice level at least 3 |
| Chocolate dessert | D1357 Chocolate Brownie (Large), ₹100 |
| Something crunchy | Vada Pav, Pani Puri, Bhel Puri |
| A light dinner | D0015 Lemon Rice (Special), ₹286 |
| Vegetarian food under 200 | Dabeli, Vada Pav, Chole Bhature |
| Desserts without dairy | D0167 Peanut Chikki (Large), ₹148 |
| Paneer biryani | No matching open record in this profile and city |
| Something refreshing | No matching labelled record in this profile and city |

The real MCP client discovered `search_dishes` and executed both reported queries. For the Hyderabad profile, Rasmalai and sweet searches returned no matches. Paneer Biryani was available there. No alternate city or unrelated dish was substituted.

## Live Gemini checks

`reports/live-retrieval-final.json` records two genuine turns in a disposable Bengaluru vegetarian profile with peanut exclusion. Gemini called `search_dishes` for both queries. The exact search returned Rasmalai D0769 at ₹124. The sweet search returned Rasmalai, Fruit Custard and Gulab Jamun. The response named the selected dishes. Both turns passed their checks.

`reports/live-retrieval.json` records an earlier three-turn run, including “Add the second one,” which added Fruit Custard D0773 at ₹156. The initial run in `live-retrieval-first.json` reached the correct tool result but encountered an empty final response. The final response prompt and empty-stream handling were then revised. Subsequent deterministic refinements prioritize exact full variant names, remove unselected dish names from generated recommendations, and parse multiple explicit allergen exclusions. The local suite passed after these changes, and the MCP checks passed after the ranking refinement.

The final two-turn run used eight recorded model requests. The last deterministic refinements were verified locally without additional Gemini calls. No paid service was enabled. The limited live checks do not establish broad conversational accuracy or real-world allergen safety.

## Rebuild and verify

After installing `requirements.txt` and seeding the original archive, run `python -m scripts.build_retrieval --download` once. Later runs use `python -m scripts.build_retrieval` and reuse the downloaded files. Run `python -m scripts.check_retrieval` without an API key. With the local app running, `python -m scripts.check_mcp` verifies real MCP calls. The optional `python -m scripts.check_live_retrieval --live --turns 3` makes Gemini requests and stops on provider errors.
