# Decisions

- SQLite keeps local setup small. The competition's PostgreSQL and migration requirements remain open.
- Plain HTML, CSS and JavaScript avoid a frontend build step.
- MCP runs as a separate local process and shares the commerce database.
- Production conversation requires Gemini and the MCP companion. The older local interpreter remains only for offline tests and catalogue experiments.
- The default profile uses Bengaluru, vegetarian, peanut exclusion and ₹500.
- Evaluation profiles without a budget use ₹500. This is a local assumption.
- Prices use integer rupees because the supplied catalogue uses whole rupees.
- The dataset is excluded from version control until redistribution permission is established.
