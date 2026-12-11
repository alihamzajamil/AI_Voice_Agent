import json
import os

import httpx
import pytest
from pydantic import ValidationError

from backend.services.llama import DEFAULT_PORT, MODEL_ALIAS, ChatMessage, LlamaClient, LlamaError


@pytest.mark.asyncio
async def test_sends_history_to_loopback_chat_endpoint():
    messages = [
        ChatMessage(role="system", content="Keep it brief."),
        ChatMessage(role="user", content="My cat is Juniper."),
        ChatMessage(role="assistant", content="Got it."),
        ChatMessage(role="user", content="What is her name?"),
    ]

    def respond(request):
        assert str(request.url) == "http://127.0.0.1:9931/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == MODEL_ALIAS
        assert payload["messages"] == [message.model_dump(exclude_none=True) for message in messages]
        assert payload["max_tokens"] == 128
        return httpx.Response(200, json={
            "choices": [{"message": {"content": " Juniper "}, "finish_reason": "stop"}],
            "usage": {"completion_tokens": 3},
        })

    async with LlamaClient(transport=httpx.MockTransport(respond)) as client:
        reply = await client.complete(messages)

    assert reply.text == "Juniper"
    assert reply.finish_reason == "stop"
    assert reply.completion_tokens == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status, body, message",
    [(503, {}, "loading or unavailable"), (400, {}, "HTTP 400"), (200, {}, "invalid chat response")],
)
async def test_reports_unavailable_server_and_bad_responses(status, body, message):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    async with LlamaClient(transport=transport) as client:
        with pytest.raises(LlamaError, match=message):
            await client.complete([ChatMessage(role="user", content="Hello")])


@pytest.mark.asyncio
async def test_reports_timeout():
    def time_out(request):
        raise httpx.ReadTimeout("timeout", request=request)

    async with LlamaClient(transport=httpx.MockTransport(time_out)) as client:
        with pytest.raises(LlamaError, match="timed out"):
            await client.complete([ChatMessage(role="user", content="Hello")])


def test_rejects_blank_message():
    with pytest.raises(ValidationError):
        ChatMessage(role="user", content="  ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code, body, state",
    [(200, {"status": "ok"}, "ready"), (503, {}, "loading"), (200, {}, "unavailable")],
)
async def test_interprets_llama_server_health(status_code, body, state):
    def respond(request):
        assert request.url.path == "/health"
        return httpx.Response(status_code, json=body)

    async with LlamaClient(transport=httpx.MockTransport(respond)) as client:
        assert await client.health() == state


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("RUN_LOCAL_LLM_TESTS") != "1", reason="Requires a running llama-server")
async def test_qwen_remembers_name_from_earlier_turn():
    port = int(os.getenv("LLAMA_PORT", str(DEFAULT_PORT)))
    initial = ChatMessage(role="user", content="My cat's name is Juniper. Reply with OK.")
    async with LlamaClient(port) as client:
        first = await client.complete([initial])
        second = await client.complete([
            initial,
            ChatMessage(role="assistant", content=first.text),
            ChatMessage(role="user", content="What is the name of my cat? Answer in one short sentence."),
        ])

    assert "juniper" in second.text.lower()
    assert second.completion_tokens > 0
