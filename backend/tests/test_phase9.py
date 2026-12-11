import asyncio
import json
import os

import httpx
import pytest

from backend.agents.tools import reply_with_tools, run_tool
from backend.config.settings import Settings
from backend.main import create_app
from backend.memory.store import ConversationMissing, ConversationStore
from backend.services.llama import DEFAULT_PORT, ChatMessage, LlamaClient, ToolCall


@pytest.mark.asyncio
async def test_conversation_survives_restart_and_delete_cascades(tmp_path):
    db = "sqlite+aiosqlite:///history.db"
    async with ConversationStore(db, tmp_path) as store:
        first = await store.create()
        second = await store.create()
        await store.append(first, "turn-1", "My dog is Maple.", "I will remember Maple.", {"total": 20}, [])
        assert not await store.turns(second, recent=True)
    async with ConversationStore(db, tmp_path) as store:
        assert [row.public()["transcript"] for row in await store.turns(first, recent=True)] == ["My dog is Maple."]
        assert (await store.summaries())[0]["title"] == "My dog is Maple."
        await store.delete(first)
        with pytest.raises(ConversationMissing):
            await store.append(first, "turn-2", "Late result", "Gone", {}, [])
        with pytest.raises(ConversationMissing):
            await store.turns(first)
        assert [row["id"] for row in await store.summaries()] == [second]


@pytest.mark.asyncio
async def test_native_tool_result_is_sent_back_to_model():
    requests = []

    def response(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            assert body["tool_choice"] == "auto"
            message = {"content": None, "tool_calls": [{
                "id": "calc-1", "type": "function", "function": {
                    "name": "calculate", "arguments": '{"operation":"multiply","a":137,"b":29}',
                },
            }]}
            finish = "tool_calls"
        else:
            assert body["tool_choice"] == "none"
            result = body["messages"][-1]
            assert result["role"] == "tool" and result["tool_call_id"] == "calc-1"
            assert json.loads(result["content"]) == {"result": 3973}
            message = {"content": "The result is 3973."}
            finish = "stop"
        return httpx.Response(200, json={"choices": [{"message": message, "finish_reason": finish}],
                                         "usage": {"completion_tokens": 6}})

    async with LlamaClient(transport=httpx.MockTransport(response)) as client:
        answer, used = await reply_with_tools(client, [ChatMessage(role="user", content="137 times 29?")])
    assert (answer.text, answer.completion_tokens, used) == ("The result is 3973.", 12, ("calculate",))


@pytest.mark.parametrize("name, args", [
    ("unknown", "{}"), ("calculate", '{"operation":"divide","a":1,"b":0}'),
    ("calculate", '{"operation":"multiply","a":"invalid","b":29}'),
])
def test_tool_errors_are_structured(name, args):
    result, executed = run_tool(ToolCall.model_validate({"id": "test", "function": {"name": name, "arguments": args}}))
    assert not executed and "error" in result


@pytest.mark.asyncio
async def test_history_api_respects_loopback_and_reports_resources():
    app = create_app(Settings(_env_file=None, database_url="sqlite+aiosqlite:///:memory:"))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        base_url="http://127.0.0.1", transport=httpx.ASGITransport(app=app),
    ) as client:
        created = await client.post("/api/conversations")
        assert created.status_code == 201
        identifier = created.json()["id"]
        assert (await client.get("/api/conversations")).json() == [{"id": identifier, "title": None}]
        for headers in ({"origin": "https://example.org"}, {"x-forwarded-host": "example.org"}):
            assert (await client.get(f"/api/conversations/{identifier}", headers=headers)).status_code == 403
        assert (await client.delete(f"/api/conversations/{identifier}")).status_code == 204
        assert (await client.get(f"/api/conversations/{identifier}")).status_code == 404
        await asyncio.sleep(1)
        resources = (await client.get("/api/health")).json()["resources"]
        assert 0 <= resources["cpu_percent"] <= 100
        assert 0 < resources["ram_used_bytes"] <= resources["ram_total_bytes"]


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv("RUN_LOCAL_LLM_TESTS") != "1", reason="Requires a running llama-server with Jinja")
async def test_qwen_calls_both_local_tools():
    port = int(os.getenv("LLAMA_PORT", str(DEFAULT_PORT)))
    system = ChatMessage(role="system", content="Use calculate for arithmetic and get_local_datetime for local time.")
    async with LlamaClient(port) as client:
        math, used = await reply_with_tools(client, [system, ChatMessage(role="user", content="What is 137 times 29?")])
        assert used == ("calculate",) and "3973" in math.text.replace(",", "")
        clock, used = await reply_with_tools(client, [system, ChatMessage(role="user", content="Use get_local_datetime to tell me the local time now.")])
        assert used == ("get_local_datetime",) and clock.text
