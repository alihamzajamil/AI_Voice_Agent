from io import BytesIO
import wave

import numpy as np
import pytest

from backend.voice.tts import (
    KOKORO_MODEL,
    KOKORO_VOICE_PACK,
    MODELS_DIR,
    PIPER_CONFIG,
    PIPER_MODEL,
    PIPER_VOICE,
    SpeechSynthesisError,
    TextToSpeech,
)


@pytest.mark.parametrize(
    "text, options, message",
    [
        (" ", {}, "between 1 and 2000 characters"),
        ("Good morning", {"speed": 0.2}, "between 0.5 and 2.0"),
        ("Good morning", {"voice": "unknown"}, "Unknown Kokoro voice"),
    ],
)
def test_rejects_invalid_synthesis_input(text, options, message):
    with pytest.raises(ValueError, match=message):
        TextToSpeech().synthesize(text, **options)


def test_explicit_kokoro_reports_missing_model(tmp_path):
    with pytest.raises(SpeechSynthesisError, match="Missing kokoro/model.onnx"):
        TextToSpeech(tmp_path).synthesize("Good morning", engine="kokoro")


def assert_audible_pcm(audio, sample_rate):
    with wave.open(BytesIO(audio.wav), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, sample_rate)
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    assert samples.size > sample_rate * 0.25
    assert 1_000 < np.max(np.abs(samples.astype(np.int32))) < 32767


@pytest.mark.skipif(
    not all((MODELS_DIR / asset).is_file() for asset in (KOKORO_MODEL, KOKORO_VOICE_PACK)),
    reason="Requires the installed Kokoro files",
)
def test_kokoro_voice_and_speed():
    tts = TextToSpeech()
    text = "Good morning. Your voice assistant is ready."
    normal = tts.synthesize(text, engine="kokoro")
    faster = tts.synthesize(text, speed=1.25, engine="kokoro")
    alternate = tts.synthesize(text, voice="bf_emma", engine="kokoro")

    assert normal.engine == "kokoro"
    assert faster.audio_seconds < normal.audio_seconds
    assert alternate.voice == "bf_emma"
    assert alternate.wav != normal.wav
    for audio in (normal, faster, alternate):
        assert_audible_pcm(audio, 24_000)


@pytest.mark.skipif(
    not all((MODELS_DIR / asset).is_file() for asset in (PIPER_MODEL, PIPER_CONFIG)),
    reason="Requires the installed Piper files",
)
def test_falls_back_to_local_piper_when_kokoro_is_missing(tmp_path):
    (tmp_path / "piper").symlink_to(MODELS_DIR / "piper", target_is_directory=True)

    audio = TextToSpeech(tmp_path).synthesize("Good morning. Your voice assistant is ready.")

    assert audio.engine == "piper"
    assert audio.voice == PIPER_VOICE
    assert_audible_pcm(audio, 22_050)
