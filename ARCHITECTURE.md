# Architecture

```mermaid
flowchart LR
  Browser --> FastAPI
  FastAPI --> Genie[Gemini conversation orchestrator]
  Genie --> Gemini[Google Gen AI SDK]
  Genie --> MCP[Local Streamable HTTP MCP]
  FastAPI --> Commerce[Catalogue and commerce]
  MCP --> Commerce
  Commerce --> SQLite
```

The browser sends the current message and conversation context to FastAPI. `app/genie.py` discovers the MCP tool schemas, asks Gemini to choose tools, returns the tool results to the model and streams its final response. Tool events and cart updates are streamed to the browser as NDJSON. SQLite stores completed turns and their structured context. The browser restores the selected conversation and supplies recent history and displayed dish IDs with follow-ups.

The web API and MCP companion use shared catalogue and commerce functions. SQLite holds the original catalogue, one local profile, cart, previews, conversations and order snapshots. Order stages are derived from elapsed time. The application does not yet support multiple accounts.
