import asyncio
from base64 import b64decode
from io import BytesIO
from threading import get_ident
import wave

import httpx
import pytest
import pytest_asyncio

from backend.agents import voice_agent
from backend.agents.voice_agent import ModelStatus, VoiceAgent
from backend.config.settings import Settings
from backend.main import create_app
from backend.services.llama import ChatReply, LlamaClient, LlamaError
from backend.voice.tts import SpeechAudio, TextToSpeech
from backend.voice.whisper import MAX_WAV_BYTES, Transcription


AUDIO_HEADERS = {"Content-Type": "audio/wav"}
pytestmark = pytest.mark.asyncio


def make_wav(rate=16_000):
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x01\x10" * rate)
    return buffer.getvalue()


@pytest.fixture
def app():
    return create_app(Settings(_env_file=None, database_url="sqlite+aiosqlite:///:memory:"))


@pytest_asyncio.fixture
async def client(app):
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        yield client


async def test_audio_uses_all_three_engines_and_returns_playable_wav(client, monkeypatch):
    original = make_wav()
    synthesized = make_wav(24_000)
    request_thread = None

    async def transcribe(audio):
        nonlocal request_thread
        assert audio == original
        request_thread = get_ident()
        return Transcription("What is the capital of France?", "en", 1.0, 0.13)

    async def generate(self, messages, **_):
        assert [message.role for message in messages] == ["system", "user"]
        assert messages[-1].content == "What is the capital of France?"
        return ChatReply("The capital of France is Paris.", "stop", 8, 0.31)

    def synthesize(self, text, *, voice, speed):
        assert get_ident() != request_thread
        assert (text, voice, speed) == ("The capital of France is Paris.", "bf_emma", 1.25)
        return SpeechAudio(synthesized, "kokoro", voice, 24_000, 1.0, 0.2)

    monkeypatch.setattr(voice_agent, "transcribe", transcribe)
    monkeypatch.setattr(LlamaClient, "complete", generate)
    monkeypatch.setattr(TextToSpeech, "synthesize", synthesize)

    response = await client.post("/api/voice?voice=bf_emma&speed=1.25", headers=AUDIO_HEADERS, content=original)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["transcript"] == "What is the capital of France?"
    assert body["language"] == "en"
    assert body["reply"] == "The capital of France is Paris."
    assert body["completion_tokens"] == 8
    assert b64decode(body["audio"]["data_base64"], validate=True) == synthesized
    assert body["audio"]["sample_rate"] == 24_000
    assert body["audio"]["voice"] == "bf_emma"
    assert body["latency_ms"]["transcription"] == 130
    assert body["latency_ms"]["generation"] == 310
    assert body["latency_ms"]["synthesis"] == 200


async def test_typed_messages_use_saved_context_and_return_spoken_replies(client, monkeypatch):
    async def unexpected_transcription(*_args, **_kwargs):
        pytest.fail("Typed messages should bypass speech recognition")

    calls = []
    wav = make_wav(24_000)

    async def generate(self, messages, **_):
        calls.append([(message.role, message.content) for message in messages if message.role != "system"])
        reply = "I’ll remember Maple." if len(calls) == 1 else "Your dog’s name is Maple."
        return ChatReply(reply, "stop", 8, 0.31)

    def synthesize(self, text, *, voice, speed):
        assert "Maple" in text
        assert (voice, speed) == ("bf_emma", 1.25)
        return SpeechAudio(wav, "kokoro", voice, 24_000, 1.0, 0.2)

    monkeypatch.setattr(voice_agent, "transcribe", unexpected_transcription)
    monkeypatch.setattr(LlamaClient, "complete", generate)
    monkeypatch.setattr(TextToSpeech, "synthesize", synthesize)

    conversation_id = (await client.post("/api/conversations")).json()["id"]
    payload = {"voice": "bf_emma", "speed": 1.25, "conversation_id": conversation_id}
    first = await client.post("/api/text", json={**payload, "message": "  My dog's name is Maple.  "})
    second = await client.post("/api/text", json={**payload, "message": "What is my dog's name?"})
    for response in (first, second):
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["latency_ms"]["transcription"] == 0
        assert b64decode(response.json()["audio"]["data_base64"], validate=True) == wav

    assert first.json()["transcript"] == "My dog's name is Maple."
    assert second.json()["reply"] == "Your dog’s name is Maple."
    assert calls[1] == [("user", "My dog's name is Maple."), ("assistant", "I’ll remember Maple."),
                        ("user", "What is my dog's name?")]
    saved = await client.get(f"/api/conversations/{conversation_id}")
    assert [turn["turn_id"] for turn in saved.json()] == [first.json()["turn_id"], second.json()["turn_id"]]


@pytest.mark.parametrize("payload", [
    {"message": "  "}, {"message": "x" * 1501}, {"message": "Hello", "voice": "unknown"},
])
async def test_rejects_invalid_text_messages(client, payload):
    response = await client.post("/api/text", json=payload)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "headers, audio, status, code",
    [
        ({"Content-Type": "audio/mpeg"}, b"bytes", 415, "unsupported_media_type"),
        ({**AUDIO_HEADERS, "Content-Length": str(MAX_WAV_BYTES + 1)}, b"", 413, "audio_too_large"),
        (AUDIO_HEADERS, b"", 422, "invalid_audio"),
        (AUDIO_HEADERS, b"not a wave file", 422, "invalid_audio"),
        (AUDIO_HEADERS, make_wav(8_000), 422, "invalid_audio"),
    ],
)
async def test_rejects_bad_audio(client, headers, audio, status, code):
    response = await client.post("/api/voice", headers=headers, content=audio)
    assert response.status_code == status
    assert response.json()["detail"]["code"] == code


async def test_rejects_oversized_stream_without_content_length(client):
    async def chunks():
        yield b"a" * MAX_WAV_BYTES
        yield b"b"

    response = await client.post("/api/voice", headers=AUDIO_HEADERS, content=chunks())
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "audio_too_large"


@pytest.mark.parametrize("query", ["speed=2.1", "voice=unknown", "extra=yes"])
async def test_rejects_bad_voice_options(client, query):
    response = await client.post(f"/api/voice?{query}", headers=AUDIO_HEADERS, content=make_wav())
    assert response.status_code == 422


async def test_empty_transcription_does_not_call_llama(client, monkeypatch):
    async def blank(_):
        return Transcription("[BLANK_AUDIO]", "en", 1.0, 0.2)

    async def unexpected_generation(*_):
        pytest.fail("The model received a request for blank audio")

    monkeypatch.setattr(voice_agent, "transcribe", blank)
    monkeypatch.setattr(LlamaClient, "complete", unexpected_generation)

    response = await client.post("/api/voice", headers=AUDIO_HEADERS, content=make_wav())
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "no_speech"


async def test_failed_llama_request_is_reported(client, monkeypatch):
    async def transcribe(_):
        return Transcription("Hello", "en", 1.0, 0.2)

    async def unavailable(*_, **_options):
        raise LlamaError("Could not connect to llama-server.")

    monkeypatch.setattr(voice_agent, "transcribe", transcribe)
    monkeypatch.setattr(LlamaClient, "complete", unavailable)

    response = await client.post("/api/voice", headers=AUDIO_HEADERS, content=make_wav())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "llama_unavailable"


@pytest.mark.parametrize(
    "models, status",
    [
        (ModelStatus("available", "ready", "missing", "available"), 200),
        (ModelStatus("available", "loading", "available", "available"), 503),
        (ModelStatus("available", "ready", "missing", "missing"), 503),
    ],
)
async def test_health_reports_pipeline_readiness(client, monkeypatch, models, status):
    async def model_status(self):
        return models

    monkeypatch.setattr(VoiceAgent, "model_status", model_status)

    response = await client.get("/api/health")
    assert response.status_code == status
    assert response.json()["models"]["llama"] == models.llama
    assert response.json()["busy"] is False


async def test_concurrent_voice_turn_is_rejected(client, monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()

    async def wait_before_transcribing(_):
        entered.set()
        await release.wait()
        return Transcription("", "en", 1.0, 0.2)

    monkeypatch.setattr(voice_agent, "transcribe", wait_before_transcribing)
    first = asyncio.create_task(client.post("/api/voice", headers=AUDIO_HEADERS, content=make_wav()))
    try:
        await asyncio.wait_for(entered.wait(), 2)
        second = await client.post("/api/voice", headers=AUDIO_HEADERS, content=make_wav())
        typed = await client.post("/api/text", json={"message": "Hello"})
    finally:
        release.set()
        await first
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "turn_in_progress"
    assert typed.status_code == 429
    assert typed.json()["detail"]["code"] == "turn_in_progress"


async def test_local_frontend_origin_and_host_checks(client):
    preflight = await client.options(
        "/api/voice",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert preflight.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    mismatched_host = await client.get("/api/health", headers={"Host": "example.com"})
    assert mismatched_host.status_code == 400
