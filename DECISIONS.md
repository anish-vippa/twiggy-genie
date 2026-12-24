# Decisions

- SQLite keeps local setup small. The competition's PostgreSQL and migration requirements remain open.
- Plain HTML, CSS and JavaScript avoid a frontend build step.
- MCP runs as a separate local process and shares the commerce database.
- The local interpreter is explicitly identified. Gemini calls are opt-in.
- The default profile uses Bengaluru, vegetarian, peanut exclusion and ₹500.
- Evaluation profiles without a budget use ₹500. This is a local assumption.
- Prices use integer rupees because the supplied catalogue uses whole rupees.
- The dataset is excluded from version control until redistribution permission is established.
