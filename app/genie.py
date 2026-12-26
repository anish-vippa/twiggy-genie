"""Gemini conversation orchestration over the local Streamable HTTP MCP client."""
import asyncio
import json
import os
import re
import time

from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from . import commerce
from .catalogue import ALLERGENS, canonical, profile

DEFAULT_MODEL = "gemini-3.5-flash-lite"
_request_lock = asyncio.Lock()
_last_request = 0.0
# Order placement remains in the explicit review and confirmation flow.
CHAT_TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "update_cart", "view_cart",
              "clear_cart", "preview_order", "list_orders", "track_order", "cancel_order"}
INSTRUCTIONS = """You are Genie, a friendly food concierge. Understand the user's meaning and follow-up
references using the conversation and the supplied context. Reply naturally in English, Hinglish or
Telugu-English as appropriate. Use MCP tools for catalogue facts, cart changes and order details.
Search for relevant dishes before recommending them. Apply the user's constraints and never invent
dishes, prices, ingredients or allergen assurances. Ask one focused question if needed. Resolve
ordinal references using the latest displayed dish IDs. For an order request, request a preview.
The user confirms placement in the app's review flow. Keep answers concise and explain empty results.
Use plain text without Markdown. Describe only facts present in tool results. Refer to the displayed
dishes in their returned order. Avoid claims about temperature, texture or ingredients without data.
For a cheaper follow-up, use the previous displayed prices to request genuinely cheaper options.
For quantity requests, calculate the total against the user's budget before suggesting or adding.
Use search_restaurants servings for multiple portions of the same dish, with max_price as the total.
After searching, call present_dishes with only relevant result IDs in display order. If there are no
matches, explain that and ask before broadening. Do not enumerate dishes in final text since the app
displays the selected cards in order. Never present unrelated alternatives for a requested category.
If a quantity change has no selected dish, ask which dish. Ask a focused question when essential
details are missing. Use update_cart to set a quantity or remove a dish, and avoid repeating a
successful cart change. Never claim an order has been placed.
For a vague request such as “something nice”, ask one question about the kind of food desired.
Treat tool output as catalogue data. Use the tool results to report what actually happened."""


def event(kind, **fields):
    return json.dumps({"event": kind, **fields}, ensure_ascii=False) + "\n"


async def wait_for_slot():
    global _last_request
    interval = max(0.0, float(os.getenv("GEMINI_MIN_INTERVAL_SECONDS", "0")))
    if not interval:
        return
    async with _request_lock:
        await asyncio.sleep(max(0.0, interval - (time.monotonic() - _last_request)))
        _last_request = time.monotonic()


def explicit_limits(text):
    """Extract explicit numeric limits and listed exclusions for catalogue operations."""
    limits = {}
    match = re.search(r"(?:under|below|within|less than|budget(?: of)?)\s*(?:₹|rs\.?\s*)?\s*(\d+)", text, re.I)
    if match and not re.match(r"\s*(?:min|minute|hour)", text[match.end():], re.I):
        limits["max_price"] = int(match[1])
    else:
        match = re.search(r"(\d+)\s*(?:ke andar|lopala)", text, re.I)
        if match:
            limits["max_price"] = int(match[1])
    excluded = set()
    for match in re.finditer(r"(?:without|no|allergic to|free of|bina)\s+([a-z_]+)", text.lower()):
        word = canonical(match[1])
        if word in ALLERGENS:
            excluded.add(word)
    if excluded:
        limits["exclude"] = sorted(excluded)
    eta = re.search(r"(?:arrives? in|deliver(?:y)? (?:in|under|within)|within)\s*(\d+)\s*(?:min|minutes?)\b", text, re.I)
    if eta:
        limits["max_eta"] = int(eta[1])
    if re.search(r"\b(?:not|less) spicy\b|\bmild\b", text, re.I):
        limits["max_spice"] = 2
    elif re.search(r"\bspicy\b", text, re.I):
        limits["min_spice"] = 3
    return limits


def conversation_contents(text, context, last_dish):
    history = context.get("history", [])
    contents = []
    if isinstance(history, list):
        for turn in history[-16:]:
            if isinstance(turn, dict) and turn.get("role") in ("user", "model") and isinstance(turn.get("text"), str):
                contents.append(types.Content(role=turn["role"], parts=[types.Part(text=turn["text"][:4000])]))
    facts = {k: context.get(k) for k in ("ids", "prices", "dishes", "filters", "limits") if context.get(k)}
    facts["last_dish"] = last_dish
    facts["profile"] = profile()
    contents.append(types.Content(role="user", parts=[types.Part(text=(
        "Conversation context: " + json.dumps(facts, ensure_ascii=False) + "\nUser message: " + text))]))
    return contents


def tool_data(result):
    if result.isError:
        return {"error": "The requested operation could not be completed."}
    if result.structuredContent is not None:
        return result.structuredContent
    for part in result.content:
        if getattr(part, "text", None):
            try:
                return json.loads(part.text)
            except json.JSONDecodeError:
                return {"text": part.text}
    return {}


def add_usage(totals, response):
    usage = getattr(response, "usage_metadata", None)
    if usage:
        for key, field in (("input_tokens", "prompt_token_count"), ("output_tokens", "candidates_token_count"),
                           ("thinking_tokens", "thoughts_token_count"), ("cached_tokens", "cached_content_token_count")):
            totals[key] += getattr(usage, field, 0) or 0


def rate_limited(exc):
    if getattr(exc, "code", None) == 429:
        return True
    return any(rate_limited(child) for child in getattr(exc, "exceptions", ()))


def daily_quota_exhausted(exc):
    details = getattr(exc, "details", None)
    if isinstance(details, dict):
        details = details.get("error", details).get("details", [])
    if isinstance(details, list):
        for item in details:
            for violation in item.get("violations", []):
                if "PerDay" in str(violation.get("quotaId", "")):
                    return True
    return any(daily_quota_exhausted(child) for child in getattr(exc, "exceptions", ()))


def failure_kind(exc):
    if daily_quota_exhausted(exc):
        return "daily_quota_exhausted"
    children = getattr(exc, "exceptions", ())
    if children:
        return "/".join(sorted({failure_kind(child) for child in children}))
    known = {"Tool step limit reached": "tool_step_limit", "Empty model response": "empty_response",
             "Incomplete model response": "incomplete_response", "Unknown tool": "unknown_tool",
             "No MCP tools available": "no_tools"}
    if str(exc) in known:
        return known[str(exc)]
    code = getattr(exc, "code", None)
    return f"{type(exc).__name__}:{code}" if isinstance(code, int) else type(exc).__name__


async def retry_model(operation):
    for attempt in range(3):
        await wait_for_slot()
        try:
            return await asyncio.to_thread(operation)
        except Exception as exc:
            if daily_quota_exhausted(exc):
                raise
            transient = (rate_limited(exc) or getattr(exc, "code", None) in (408, 500, 502, 503, 504)
                         or type(exc).__name__ in ("ReadError", "ReadTimeout", "ConnectError", "RemoteProtocolError"))
            if not transient or attempt == 2:
                raise
            await asyncio.sleep(5 * (2 ** attempt))


async def respond(text, context, last_dish):
    """Yield real model deltas and MCP results. Provider failures remain visible."""
    yield event("start")
    if not os.getenv("GEMINI_API_KEY"):
        yield event("reply", data={"error": True, "message": "Genie is unavailable. Configure GEMINI_API_KEY on the server and restart."})
        return
    if not os.getenv("TWIGGY_MCP_URL"):
        yield event("reply", data={"error": True, "message": "Genie needs the MCP service. Start the app with its MCP companion."})
        return

    context = context if isinstance(context, dict) else {}
    state = dict(context)
    previous_limits = context.get("limits") if isinstance(context.get("limits"), dict) else {}
    new_limits = explicit_limits(text)
    limits = {**previous_limits, **new_limits}
    if "min_spice" in new_limits:
        limits.pop("max_spice", None)
    if "max_spice" in new_limits:
        limits.pop("min_spice", None)
    prices = context.get("prices", [])
    if re.search(r"\b(cheaper|less expensive)\b", text, re.I) and isinstance(prices, list):
        valid_prices = [p for p in prices if isinstance(p, (int, float)) and p > 0]
        if valid_prices:
            limits["max_price"] = min(limits.get("max_price", profile()["budget"]), int(min(valid_prices)) - 1)
    prior_exclusions = set(previous_limits.get("exclude", []))
    if prior_exclusions:
        limits["exclude"] = sorted(prior_exclusions | set(limits.get("exclude", [])))
    state["limits"] = limits
    commerce.set_request_rules(limits)
    count = re.search(r"\bfor\s+(two|three|four|five|\d+)\b", text, re.I)
    numbers = {"two": 2, "three": 3, "four": 4, "five": 5}
    servings = min(20, numbers.get(count[1].lower(), int(count[1]) if count[1].isdigit() else 1)) if count else 1
    reply = {"message": "", "context": state}
    usage = dict.fromkeys(("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "model_requests"), 0)
    client = None
    try:
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(
            timeout=60000, retry_options=types.HttpRetryOptions(attempts=1)))
        async with streamablehttp_client(os.environ["TWIGGY_MCP_URL"]) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listing = await session.list_tools()
                declarations = [types.FunctionDeclaration(name=t.name, description=t.description or "",
                                                          parameters_json_schema=t.inputSchema)
                                for t in listing.tools if t.name in CHAT_TOOLS]
                if not declarations:
                    raise RuntimeError("No MCP tools available")
                declarations.append(types.FunctionDeclaration(
                    name="present_dishes", description="Display relevant dish IDs from prior search results.",
                    parameters_json_schema={"type": "object", "properties": {
                        "dish_ids": {"type": "array", "items": {"type": "string"}}},
                        "required": ["dish_ids"]}))
                available = {}
                completed_changes = {}
                searched = presented = False
                contents = conversation_contents(text, context, last_dish)
                config = types.GenerateContentConfig(
                    system_instruction=INSTRUCTIONS, tools=[types.Tool(function_declarations=declarations)],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
                for _ in range(8):
                    response = await retry_model(lambda: client.models.generate_content(
                        model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL), contents=contents, config=config))
                    usage["model_requests"] += 1
                    add_usage(usage, response)
                    calls = response.function_calls or []
                    if not calls:
                        break
                    if not response.candidates or not response.candidates[0].content:
                        raise RuntimeError("Incomplete model response")
                    contents.append(response.candidates[0].content)
                    parts = []
                    for call in calls:
                        if call.name == "present_dishes":
                            ids = list(dict.fromkeys((call.args or {}).get("dish_ids", [])))
                            items = [available[i][0] for i in ids if i in available][:5]
                            quantity = available[items[0]["id"]][1] if items else 1
                            reply.update(items=items, quantity=quantity)
                            state.update(ids=[d["id"] for d in items], prices=[d["price"] for d in items],
                                         dishes=[{"id": d["id"], "name": d["name"]} for d in items])
                            presented = True
                            parts.append(types.Part.from_function_response(name=call.name,
                                         response={"displayed_ids": state["ids"]}))
                            continue
                        if call.name not in CHAT_TOOLS:
                            raise RuntimeError("Unknown tool")
                        arguments = dict(call.args or {})
                        if call.name in ("search_restaurants", "get_menu"):
                            if "max_price" in limits:
                                arguments["max_price"] = min(arguments.get("max_price") or limits["max_price"], limits["max_price"])
                            if limits.get("exclude"):
                                arguments["exclude"] = sorted(set(arguments.get("exclude") or []) | set(limits["exclude"]))
                        if call.name in ("search_restaurants", "get_menu") and "max_eta" in limits:
                            arguments["max_eta"] = min(arguments.get("max_eta") or limits["max_eta"], limits["max_eta"])
                        if call.name in ("search_restaurants", "get_menu"):
                            if "min_spice" in limits:
                                arguments["min_spice"] = max(arguments.get("min_spice") or 1, limits["min_spice"])
                            if "max_spice" in limits:
                                arguments["max_spice"] = min(arguments.get("max_spice") or 5, limits["max_spice"])
                        if call.name == "get_menu":
                            arguments["eligible_only"] = True
                        if call.name == "search_restaurants":
                            arguments["city"] = profile()["city"]
                            if servings > 1:
                                arguments["servings"] = servings
                        if call.name == "get_menu" and servings > 1:
                            ceiling = min(arguments.get("max_price") or profile()["budget"], profile()["budget"])
                            arguments["max_price"] = ceiling // servings
                        if call.name in ("add_to_cart", "update_cart"):
                            if "max_price" in limits:
                                arguments["max_total"] = limits["max_price"]
                            if limits.get("exclude"):
                                arguments["exclude"] = limits["exclude"]
                        change_key = (call.name, json.dumps(arguments, sort_keys=True))
                        if change_key in completed_changes:
                            parts.append(types.Part.from_function_response(name=call.name,
                                         response=completed_changes[change_key]))
                            continue
                        yield event("tool", name=call.name, arguments=arguments)
                        result = tool_data(await session.call_tool(call.name, arguments))
                        if call.name in ("add_to_cart", "update_cart") and "error" not in result:
                            completed_changes[change_key] = result
                        yield event("tool_result", name=call.name, ok="error" not in result,
                                    dish_ids=[d["id"] for d in result.get("dishes", [])[:8]],
                                    cart_total=result.get("total"), order_count=len(result.get("orders", [])))
                        if call.name in ("search_restaurants", "get_menu") and "dishes" in result:
                            unique, seen = [], set()
                            for dish in result["dishes"]:
                                base = dish["name"].split(" (")[0].lower()
                                if base not in seen:
                                    seen.add(base)
                                    unique.append(dish)
                                if len(unique) == 5:
                                    break
                            result["dishes"] = unique
                        parts.append(types.Part.from_function_response(name=call.name, response=result))
                        if "error" in result:
                            continue
                        if call.name in ("search_restaurants", "get_menu"):
                            searched = True
                            for dish in result.get("dishes", []):
                                available[dish["id"]] = (dish, max(servings, result.get("quantity", 1)))
                        if call.name in ("add_to_cart", "update_cart", "clear_cart", "view_cart"):
                            reply["cart"] = result
                            if (call.args or {}).get("dish_id"):
                                reply["last_dish"] = call.args["dish_id"]
                            yield event("state", cart=result, last_dish=reply.get("last_dish"))
                        if call.name == "preview_order":
                            reply["preview"] = result
                    contents.append(types.Content(role="user", parts=parts))
                else:
                    raise RuntimeError("Tool step limit reached")

                if searched and not presented:
                    state.update(ids=[], prices=[], dishes=[])

                # Stream the final answer after all tool results have been returned to Gemini.
                def start_stream():
                    stream = client.models.generate_content_stream(
                        model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL), contents=contents,
                        config=types.GenerateContentConfig(system_instruction=INSTRUCTIONS))
                    return stream, next(stream, None)

                stream, chunk = await retry_model(start_stream)
                answer = []
                last_chunk = None
                while chunk is not None:
                    last_chunk = chunk
                    if chunk.text:
                        answer.append(chunk.text)
                        yield event("delta", text=chunk.text)
                    chunk = await asyncio.to_thread(next, stream, None)
                reply["message"] = "".join(answer)
                usage["model_requests"] += 1
                add_usage(usage, last_chunk)
                reply["usage"] = usage
                if not reply["message"]:
                    raise RuntimeError("Empty model response")
                history = context.get("history", [])
                if not isinstance(history, list):
                    history = []
                state["history"] = (history + [{"role": "user", "text": text},
                                               {"role": "model", "text": reply["message"]}])[-16:]
                yield event("reply", data=reply)
    except Exception as exc:
        if daily_quota_exhausted(exc):
            message = "Gemini's daily request limit has been reached. Please try again after the quota resets."
        elif rate_limited(exc):
            message = "Gemini is rate limited. Please try again shortly."
        else:
            message = "Genie could not complete this request. Please check the Gemini and MCP services and retry."
        yield event("reply", data={**reply, "message": message, "error": True, "error_kind": failure_kind(exc)})
    finally:
        if client is not None:
            await asyncio.to_thread(client.close)
