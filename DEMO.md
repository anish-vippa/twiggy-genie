# Local demonstration

1. Start the app and open the local web interface.
2. Open Preferences and choose a diet, city, listed allergens and budget.
3. Ask Genie for spicy food under ₹300. Observe the MCP search event and select a result.
4. Open Cart, change a quantity and preview the order.
5. Confirm the simulated order, open Orders and observe its status.
6. Cancel while the order is eligible.
7. Run `python -m scripts.check_mcp` with the app running to list tools and perform a real MCP search.
8. Show the local evaluation report and explain its limitations.

The preview binds the displayed cart and profile to the order. A changed cart requires a new preview. High-value orders require a second confirmation.

The assistant uses profile preferences and recognized request constraints to search. It asks for clarification when a quantity change lacks a selected dish. The local evaluation failure and correction are recorded in `TEST_REPORT.md`.
