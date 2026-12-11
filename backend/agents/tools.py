"""Allowlisted functions for the local model's native tool calling protocol."""

from datetime import datetime
import json
from math import isfinite
import operator
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat, ValidationError

from backend.services.llama import ChatMessage, ChatReply, LlamaClient, ToolCall


class CalculatorArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["add", "subtract", "multiply", "divide"]
    a: FiniteFloat
    b: FiniteFloat


OPERATIONS = {"add": operator.add, "subtract": operator.sub, "multiply": operator.mul, "divide": operator.truediv}
TOOLS = [
    {"type": "function", "function": {
        "name": "calculate", "description": "Calculate the exact result of two numbers. Use for arithmetic.",
        "parameters": CalculatorArguments.model_json_schema(),
    }},
    {"type": "function", "function": {
        "name": "get_local_datetime", "description": "Get the current date and time in the Mac's local time zone.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    }},
]


def run_tool(call: ToolCall) -> tuple[dict, bool]:
    try:
        if call.function.name == "calculate":
            args = CalculatorArguments.model_validate_json(call.function.arguments)
            value = OPERATIONS[args.operation](args.a, args.b)
            if isfinite(value):
                return {"result": value}, True
            return {"error": "The result is outside the numeric range."}, False
        if call.function.name == "get_local_datetime":
            if json.loads(call.function.arguments) != {}:
                return {"error": "The local clock takes no arguments."}, False
            now = datetime.now().astimezone()
            return {"datetime": now.isoformat(timespec="seconds"), "weekday": now.strftime("%A")}, True
    except ZeroDivisionError:
        return {"error": "Division by zero is undefined."}, False
    except (ValidationError, ValueError, OverflowError):
        return {"error": "The tool arguments were invalid."}, False
    return {"error": "That tool is unavailable."}, False


async def reply_with_tools(llama: LlamaClient, messages: list[ChatMessage]) -> tuple[ChatReply, tuple[str, ...]]:
    started = perf_counter()
    first = await llama.complete(messages, tools=TOOLS)
    if not first.tool_calls:
        return first, ()
    messages = [*messages, ChatMessage(role="assistant", content=first.text or None, tool_calls=first.tool_calls)]
    used = []
    for call in first.tool_calls:
        result, executed = run_tool(call)
        if executed:
            used.append(call.function.name)
        messages.append(ChatMessage(role="tool", content=json.dumps(result), tool_call_id=call.id))
    final = await llama.complete(messages, tools=TOOLS, allow_calls=False)
    return ChatReply(final.text, final.finish_reason, first.completion_tokens + final.completion_tokens,
                     perf_counter() - started), tuple(dict.fromkeys(used))
