# Architecture

```mermaid
flowchart LR
  Browser --> Web[FastAPI web API]
  Web --> Agent[Assistant]
  Agent --> Gemini[Optional Gemini]
  Agent --> Client[MCP client]
  Client --> MCP[Local Streamable HTTP MCP]
  Web --> Commerce[Commerce and catalogue]
  MCP --> Commerce
  Commerce --> DB[(SQLite)]
```

The browser uses the web API for catalogue browsing, cart changes, preview and orders. The assistant interprets requests, calls the MCP search or cart tools when the companion is running, and streams events to the browser. Gemini can provide a function-call proposal and stream an explanation from returned rows.

The local database stores catalogue records, one profile, request limits, cart items, previews and order snapshots. A preview captures the cart and profile. Placement compares the current snapshot, consumes the preview and records the order in a transaction. Tracking derives the stage from the saved creation time.

The application currently has one local profile and no account boundary. The MCP companion is local only. A multi-user deployment requires the missing competition features described in `RUBRIC.md`.
