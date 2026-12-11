"""Chat with the local llama.cpp server over loopback."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator


DEFAULT_PORT = 9931
MODEL_ALIAS = "qwen2.5-1.5b-instruct"
SYSTEM_PROMPT = "You are a local voice assistant. Give brief, conversational answers."
LlamaStatus = Literal["ready", "loading", "unavailable"]


class LlamaError(RuntimeError):
    """The local model server could not complete a request."""


class ToolFunction(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    arguments: str = Field(max_length=2048)


class ToolCall(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    type: Literal["function"] = "function"
    function: ToolFunction


class ChatMessage(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] | None = None
    tool_call_id: str | None = None

    @model_validator(mode="after")
    def validate_message(self):
        if self.role == "assistant" and self.tool_calls:
            return self
        if not self.content or (self.role == "tool" and not self.tool_call_id):
            raise ValueError("The message needs content and tool responses need a call ID.")
        return self


@dataclass(frozen=True)
class ChatReply:
    text: str
    finish_reason: str
    completion_tokens: int
    elapsed_seconds: float
    tool_calls: tuple[ToolCall, ...] = ()


class LlamaClient:
    """Reuse one connection pool and pass the conversation with each request."""

    def __init__(self, port: int = DEFAULT_PORT, *, transport: httpx.AsyncBaseTransport | None = None):
        if not 1 <= port <= 65535:
            raise ValueError("The llama-server port must be between 1 and 65535.")
        self._client = httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            trust_env=False,
            timeout=httpx.Timeout(60.0, connect=2.0),
            transport=transport,
        )

    async def __aenter__(self) -> LlamaClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    async def health(self) -> LlamaStatus:
        try:
            response = await self._client.get("/health", timeout=2.0)
            if response.status_code == 503:
                return "loading"
            if response.status_code == 200 and response.json() == {"status": "ok"}:
                return "ready"
        except (httpx.RequestError, ValueError):
            pass
        return "unavailable"

    async def complete(
        self, messages: Sequence[ChatMessage], *, tools: list[dict] | None = None, allow_calls: bool = True,
    ) -> ChatReply:
        if not messages or messages[-1].role not in {"user", "tool"}:
            raise ValueError("The conversation must end with a user message or a tool result.")

        payload = {
            "model": MODEL_ALIAS,
            "messages": [message.model_dump(exclude_none=True, mode="json") for message in messages],
            "max_tokens": 128,
            "temperature": 0.2,
            "stream": False,
        }
        if tools:
            payload.update(tools=tools, tool_choice="auto" if allow_calls else "none")

        started_at = perf_counter()
        try:
            response = await self._client.post("/v1/chat/completions", json=payload)
            response.raise_for_status()
        except httpx.TimeoutException as error:
            raise LlamaError("The local model server timed out.") from error
        except httpx.ConnectError as error:
            raise LlamaError("Could not connect to llama-server. Run bash scripts/start-llama.sh.") from error
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status == 503:
                raise LlamaError("The local model server is loading or unavailable. Check its terminal.") from error
            raise LlamaError(f"The local model server returned HTTP {status}.") from error
        except httpx.RequestError as error:
            raise LlamaError("The connection to the local model server failed.") from error

        elapsed = perf_counter() - started_at
        try:
            result = response.json()
            choice = result["choices"][0]
            message = choice["message"]
            text = message.get("content")
            calls = tuple(ToolCall.model_validate(call) for call in (message.get("tool_calls") or ()))
            reason = choice["finish_reason"]
            tokens = result["usage"]["completion_tokens"]
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            raise LlamaError("llama-server returned an invalid chat response.") from error
        if not isinstance(reason, str) or (not calls and (not isinstance(text, str) or not text.strip())):
            raise LlamaError("llama-server returned no usable reply.")
        if type(tokens) is not int or tokens < 0:
            raise LlamaError("llama-server returned an invalid completion token count.")

        if calls and (not tools or not allow_calls or len(calls) > 2):
            raise LlamaError("llama-server returned an unexpected set of tool calls.")
        return ChatReply(text.strip() if isinstance(text, str) else "", reason, tokens, elapsed, calls)


async def chat(port: int, system_prompt: str) -> None:
    messages = [ChatMessage(role="system", content=system_prompt)]
    async with LlamaClient(port) as client:
        while True:
            user_text = input("You: ").strip()
            if not user_text:
                continue
            message = ChatMessage(role="user", content=user_text)
            reply = await client.complete([*messages, message])
            messages.extend([message, ChatMessage(role="assistant", content=reply.text)])
            print(f"Assistant: {reply.text}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--system", default=SYSTEM_PROMPT, help="Instructions for the conversation")
    args = parser.parse_args()
    try:
        asyncio.run(chat(args.port, args.system))
    except (EOFError, KeyboardInterrupt):
        print()
    except (ValueError, LlamaError) as error:
        parser.exit(1, f"Local chat: {error}\n")


if __name__ == "__main__":
    main()
