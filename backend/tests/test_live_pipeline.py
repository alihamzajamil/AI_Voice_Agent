"""Exercise the installed engines through real HTTP and WebSocket connections."""

import asyncio
from base64 import b64decode
from io import BytesIO
import json
import os
from pathlib import Path
import wave

import httpx
import pytest
import pytest_asyncio
from websockets.asyncio.client import connect

from backend.voice.stream import FRAME_BYTES, MAX_PACKET_BYTES, SAMPLE_RATE


pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(os.getenv("RUN_LIVE_STACK_TESTS") != "1", reason="Run bash scripts/verify-local.sh"),
]


@pytest_asyncio.fixture
async def client():
    port = int(os.environ["BACKEND_PORT"])
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=100, trust_env=False) as session:
        yield session


@pytest_asyncio.fixture
async def conversation(client):
    response = await client.post("/api/conversations")
    response.raise_for_status()
    identifier = response.json()["id"]
    try:
        yield identifier
    finally:
        response = await client.delete(f"/api/conversations/{identifier}")
        assert response.status_code == 204


def sample(name: str) -> bytes:
    return (Path(os.environ["VOICE_TEST_FIXTURES"]) / f"{name}.wav").read_bytes()


def assert_wav(data: bytes):
    with wave.open(BytesIO(data)) as wav:
        assert (wav.getnchannels(), wav.getsampwidth()) == (1, 2)
        assert wav.getframerate() in {22_050, 24_000}
        assert any(wav.readframes(wav.getnframes()))


def stream_url(client) -> str:
    return str(client.base_url.copy_with(scheme="ws", path="/api/voice/stream"))


async def send_audio(socket, fixture: str, *, silence: float = 0):
    with wave.open(BytesIO(sample(fixture))) as wav:
        pcm = wav.readframes(wav.getnframes())
    pcm += bytes(round(silence * SAMPLE_RATE) * 2)
    pcm += bytes(-len(pcm) % FRAME_BYTES)
    for offset in range(0, len(pcm), MAX_PACKET_BYTES):
        await socket.send(pcm[offset:offset + MAX_PACKET_BYTES])


async def completed_turn(socket):
    events = []
    async with asyncio.timeout(90):
        while True:
            message = await socket.recv()
            if isinstance(message, bytes):
                assert_wav(message)
                break
            payload = json.loads(message)
            assert payload["type"] != "error", payload
            events.append(payload)
    assert events[-1]["type"] == "reply"
    assert any(event["type"] == "transcript" and event["final"] for event in events)
    return events


async def test_http_memory_is_used_by_websocket(client, conversation):
    original = await client.post("/api/voice", params={"conversation_id": conversation},
                                 content=sample("memory"), headers={"Content-Type": "audio/wav"})
    original.raise_for_status()
    result = original.json()
    assert "maple" in result["transcript"].lower()
    assert_wav(b64decode(result["audio"]["data_base64"], validate=True))

    async with connect(stream_url(client), open_timeout=5, max_size=4_000_000, proxy=None) as socket:
        await socket.send(json.dumps({"type": "start", "mode": "manual", "conversation_id": conversation}))
        assert json.loads(await asyncio.wait_for(socket.recv(), 5))["type"] == "ready"
        await send_audio(socket, "recall")
        await socket.send('{"type":"end"}')
        events = await completed_turn(socket)
        assert "maple" in events[-1]["reply"].lower()

    saved = (await client.get(f"/api/conversations/{conversation}")).json()
    assert [turn["turn_id"] for turn in saved] == [result["turn_id"], events[-1]["turn_id"]]
    assert all("audio" not in turn for turn in saved)


async def test_silero_endpoint_runs_calculator(client, conversation):
    async with connect(stream_url(client), open_timeout=5, max_size=4_000_000, proxy=None) as socket:
        await socket.send(json.dumps({"type": "start", "mode": "hands_free", "conversation_id": conversation}))
        assert json.loads(await asyncio.wait_for(socket.recv(), 5))["type"] == "ready"
        await send_audio(socket, "calculate", silence=1.1)
        events = await completed_turn(socket)
        kinds = [event["type"] for event in events]
        assert kinds.index("speech_started") < kinds.index("processing")
        assert "calculate" in events[-1]["tools"]
        assert "3973" in events[-1]["reply"].replace(",", "")


async def test_disconnected_turn_leaves_conversation_empty(client, conversation):
    async with connect(stream_url(client), open_timeout=5, proxy=None) as socket:
        await socket.send(json.dumps({"type": "start", "mode": "manual", "conversation_id": conversation}))
        assert json.loads(await asyncio.wait_for(socket.recv(), 5))["type"] == "ready"
        await send_audio(socket, "question")
        await socket.send('{"type":"end"}')
        async with asyncio.timeout(10):
            while json.loads(await socket.recv())["type"] != "processing":
                pass
    async with asyncio.timeout(20):
        while (await client.get("/api/health")).json()["busy"]:
            await asyncio.sleep(0.1)
    assert (await client.get(f"/api/conversations/{conversation}")).json() == []
