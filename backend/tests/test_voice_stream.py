from io import BytesIO
import wave

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from backend.agents.voice_agent import VoiceAgent, VoiceTurn
from backend.config.settings import Settings
from backend.main import create_app
from backend.services.llama import ChatReply
from backend.voice.stream import MAX_PCM_BYTES, Utterance, pcm_wav
from backend.voice.tts import SpeechAudio
from backend.voice.vad import FRAME_BYTES
from backend.voice.whisper import Transcription


STREAM_URL = "ws://127.0.0.1/api/voice/stream"


@pytest.fixture
def client():
    with TestClient(create_app(Settings(_env_file=None, database_url="sqlite+aiosqlite:///:memory:")), base_url="http://127.0.0.1") as client:
        yield client


def test_stream_sends_final_text_before_reply_audio(client, monkeypatch):
    packet = b"\x00\x10" * (FRAME_BYTES // 2)
    synthesized = pcm_wav(packet)

    async def respond(self, audio, *, voice, speed, on_transcription, **_):
        assert (voice, speed) == ("bf_emma", 1.25)
        with wave.open(BytesIO(audio)) as wav:
            assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16_000, 1, 2)
            assert wav.readframes(wav.getnframes()) == packet
        transcript = Transcription("Hello", "en", 0.032, 0.1)
        await on_transcription(transcript)
        return VoiceTurn(transcript, ChatReply("Hi", "stop", 1, 0.2),
                         SpeechAudio(synthesized, "kokoro", voice, 16_000, 0.032, 0.1), 0.4)

    monkeypatch.setattr(VoiceAgent, "respond", respond)
    with client.websocket_connect(STREAM_URL, headers={"origin": "http://127.0.0.1:3000"}) as socket:
        socket.send_json({"type": "start", "mode": "manual", "voice": "bf_emma", "speed": 1.25})
        assert socket.receive_json() == {"type": "ready"}
        socket.send_bytes(packet)
        socket.send_text('{ "type": "end" }')
        assert socket.receive_json() == {"type": "processing"}
        assert socket.receive_json() == {"type": "transcript", "text": "Hello", "final": True}
        result = socket.receive_json()
        assert result["type"] == "reply" and result["reply"] == "Hi"
        assert socket.receive_bytes() == synthesized


@pytest.mark.parametrize("packet", [b"", b"odd", bytes(FRAME_BYTES * 5)])
def test_stream_rejects_invalid_packets(client, packet):
    with client.websocket_connect(STREAM_URL) as socket:
        socket.send_json({"type": "start", "mode": "manual"})
        assert socket.receive_json()["type"] == "ready"
        socket.send_bytes(packet)
        assert socket.receive_json()["code"] == "invalid_frame"


def test_stream_rejects_nonlocal_browser_origin(client):
    with pytest.raises(WebSocketDisconnect) as failure:
        with client.websocket_connect(STREAM_URL, headers={"origin": "https://example.org"}):
            pytest.fail("A nonlocal browser origin connected")
    assert failure.value.code == 1008


def test_missing_vad_leaves_manual_stream_available(client):
    client.app.state.vad = None
    with client.websocket_connect(STREAM_URL) as socket:
        socket.send_json({"type": "start", "mode": "hands_free"})
        assert socket.receive_json()["code"] == "vad_unavailable"
    with client.websocket_connect(STREAM_URL) as socket:
        socket.send_json({"type": "start", "mode": "manual"})
        assert socket.receive_json()["type"] == "ready"


def test_utterance_keeps_lead_in_and_ends_after_sustained_silence():
    silence = bytes(FRAME_BYTES)
    speech = b"\xff" * FRAME_BYTES
    utterance = Utterance(lambda frame: 0.9 if frame == speech else 0.01)
    for _ in range(40):
        assert not utterance.append(silence)
    assert not utterance.pcm
    for _ in range(4):
        assert not utterance.append(speech)
    for _ in range(19):
        assert not utterance.append(silence)
    assert utterance.append(silence)
    assert utterance.pcm == silence * 6 + speech * 4 + silence * 5


def test_manual_recording_caps_at_sixty_seconds():
    utterance = Utterance()
    packet = bytes(FRAME_BYTES * 4)
    for _ in range(MAX_PCM_BYTES // len(packet)):
        assert not utterance.append(packet)
    assert utterance.append(packet)
    assert len(utterance.pcm) == MAX_PCM_BYTES
