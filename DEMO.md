# Local demonstration

1. Start the app and open the local web interface.
2. Open Preferences and choose a diet, city, listed allergens and budget.
3. Configure the Gemini key, then ask Genie for spicy food under ₹300. Observe the MCP search event and select a result.
4. Open Cart, change a quantity and preview the order.
5. Confirm the simulated order, open Orders and observe its status.
6. Cancel while the order is eligible.
7. Run `python -m scripts.check_mcp` with the app running to list tools and perform a real MCP search.
8. Show the local evaluation report and explain its limitations.

The preview binds the displayed cart and profile to the order. A changed cart requires a new preview. High-value orders require a second confirmation.

Genie uses the configured Gemini model to choose MCP tools. The application shows streamed replies and tool events. Evaluation results and limitations are recorded in `TEST_REPORT.md`.
