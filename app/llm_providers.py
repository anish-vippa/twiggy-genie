"""Optional secondary LLM provider (Groq OpenAI-compatible tool calling)."""
import json

import httpx

from .config import groq_api_key, groq_model

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _to_openai_tools(tools) -> list[dict]:
    converted = []
    for t in tools:
        schema = t.inputSchema if hasattr(t, "inputSchema") else t.get("parameters_json_schema", {"type": "object"})
        name = t.name if hasattr(t, "name") else t["name"]
        desc = (t.description if hasattr(t, "description") else t.get("description")) or ""
        converted.append({
            "type": "function",
            "function": {"name": name, "description": desc, "parameters": schema},
        })
    return converted


def call_groq_chat(messages: list[dict], tools: list[dict] | None = None, timeout: float = 45.0) -> dict:
    """Perform one non-streaming chat completion request to Groq.

    Returns dict with keys: content (str), tool_calls (list[{id, name, args}]), usage (dict).
    """
    key = groq_api_key()
    if not key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    payload = {"model": groq_model(), "messages": messages, "temperature": 0.2}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(GROQ_URL, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Groq HTTP {resp.status_code}")
        data = resp.json()
    choice = (data.get("choices") or [{}])[0].get("message") or {}
    raw_calls = choice.get("tool_calls") or []
    parsed_calls = []
    for tc in raw_calls:
        fn = tc.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        parsed_calls.append({"id": tc.get("id", ""), "name": fn.get("name", ""), "args": args})
    u = data.get("usage") or {}
    return {
        "content": choice.get("content") or "",
        "tool_calls": parsed_calls,
        "usage": {
            "input_tokens": u.get("prompt_tokens", 0) or 0,
            "output_tokens": u.get("completion_tokens", 0) or 0,
        },
    }
