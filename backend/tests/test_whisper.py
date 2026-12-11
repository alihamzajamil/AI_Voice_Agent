import io
from pathlib import Path
import sys
import wave

import pytest

from backend.voice import whisper
from backend.voice.whisper import (
    DEFAULT_EXECUTABLE,
    DEFAULT_MODEL,
    PROJECT_ROOT,
    WhisperError,
    transcribe,
)


def make_wav(*, channels=1, sample_rate=16_000, frames=1_600):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((channels, 2, sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(frames * channels * 2))
    return buffer.getvalue()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "audio, message",
    [
        (b"not a WAV", "Invalid PCM WAV"),
        (make_wav(channels=2), "16 kHz mono"),
        (make_wav(sample_rate=8_000), "16 kHz mono"),
        (make_wav(frames=0), "must contain audio"),
        (make_wav()[:-2], "truncated"),
        (make_wav(frames=60 * 16_000 + 1), "at most 60 seconds"),
    ],
)
async def test_rejects_invalid_audio(audio, message):
    with pytest.raises(ValueError, match=message):
        await transcribe(audio)


@pytest.mark.asyncio
async def test_reports_missing_model(tmp_path):
    with pytest.raises(WhisperError, match="model file is missing"):
        await transcribe(make_wav(), executable=Path(sys.executable), model=tmp_path / "missing.bin")


@pytest.mark.asyncio
@pytest.mark.parametrize("seconds, bundled, draft, context", [
    (1, True, True, "256"), (11, True, True, "678"), (29, True, True, None),
    (60, True, True, None), (1, False, True, None), (1, True, False, None),
])
async def test_reduced_context_is_reserved_for_short_bundled_drafts(monkeypatch, tmp_path, seconds, bundled, draft, context):
    class Process:
        returncode = 0

        async def communicate(self, _audio):
            return b'{"result":{"language":"en"},"transcription":[{"text":"Sample"}]}', b""

    async def start(*args, **_pipes):
        assert "--language" in args and args[args.index("--language") + 1] == "auto"
        if context is None:
            assert "--audio-ctx" not in args
        else:
            assert args[args.index("--audio-ctx") + 1] == context
        return Process()

    monkeypatch.setattr(whisper, "check_installation", lambda *_: None)
    monkeypatch.setattr(whisper.asyncio, "create_subprocess_exec", start)
    model = DEFAULT_MODEL if bundled else tmp_path / "custom.bin"
    result = await transcribe(make_wav(frames=seconds * 16_000), model=model, draft=draft)
    assert result.text == "Sample" and result.audio_seconds == seconds


@pytest.mark.asyncio
@pytest.mark.skipif(not DEFAULT_EXECUTABLE.is_file(), reason="Whisper.cpp is not installed")
async def test_reports_corrupt_model(tmp_path):
    model = tmp_path / "corrupt.bin"
    model.write_bytes(b"invalid model")

    with pytest.raises(WhisperError, match="Whisper exited with code"):
        await transcribe(make_wav(), model=model)


@pytest.mark.asyncio
async def test_transcribes_upstream_sample():
    sample = PROJECT_ROOT / ".local/src/whisper.cpp-1.9.6/samples/jfk.wav"
    if not all(path.is_file() for path in (DEFAULT_EXECUTABLE, DEFAULT_MODEL, sample)):
        pytest.skip("Run bash scripts/setup-whisper.sh to install the local engine and sample.")

    result = await transcribe(sample.read_bytes())

    assert "what you can do for your country" in result.text.lower()
    assert result.language == "en"
    assert 10 < result.audio_seconds < 12
    assert 0 < result.elapsed_seconds
