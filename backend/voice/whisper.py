"""Transcribe a short WAV clip with the locally installed Whisper.cpp CLI."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
import json
from math import ceil
import os
from pathlib import Path
from time import perf_counter
import wave


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXECUTABLE = PROJECT_ROOT / ".local/tools/whisper.cpp-1.9.6/bin/whisper-cli"
DEFAULT_MODEL = PROJECT_ROOT / "models/ggml-base.bin"
SAMPLE_RATE = 16_000
MAX_SECONDS = 60
MAX_WAV_BYTES = SAMPLE_RATE * MAX_SECONDS * 2 + 64 * 1024
BASE_AUDIO_CONTEXT = 1500


class WhisperError(RuntimeError):
    """The local engine could not complete transcription."""


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str
    audio_seconds: float
    elapsed_seconds: float


def check_installation(
    executable: Path = DEFAULT_EXECUTABLE, model: Path = DEFAULT_MODEL
) -> None:
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise WhisperError(f"Whisper executable is missing or cannot run: {executable}")
    if not model.is_file():
        raise WhisperError(f"Whisper model file is missing: {model}")


def _wav_duration(audio: bytes) -> float:
    if len(audio) > MAX_WAV_BYTES:
        raise ValueError("WAV file exceeds the size limit for a single voice turn.")

    try:
        with wave.open(BytesIO(audio), "rb") as wav:
            audio_format = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
            if audio_format != (1, 2, SAMPLE_RATE):
                raise ValueError("Expected a 16 kHz mono, 16-bit PCM WAV file.")
            frames = wav.getnframes()
            if not 0 < frames <= SAMPLE_RATE * MAX_SECONDS:
                raise ValueError(f"WAV clip must contain audio and be at most {MAX_SECONDS} seconds.")
            if len(wav.readframes(frames)) != frames * 2:
                raise ValueError("WAV sample data is truncated.")
    except (wave.Error, EOFError) as error:
        raise ValueError("Invalid PCM WAV file.") from error

    return frames / SAMPLE_RATE


async def transcribe(
    audio: bytes,
    *,
    executable: Path = DEFAULT_EXECUTABLE,
    model: Path = DEFAULT_MODEL,
    threads: int = 4,
    timeout_seconds: float = 60.0,
    draft: bool = False,
) -> Transcription:
    """Run CPU inference with automatic language detection and no audio files."""
    duration = _wav_duration(audio)
    if threads < 1 or timeout_seconds <= 0:
        raise ValueError("Threads and timeout must be positive.")
    check_installation(executable, model)

    model_path = model.resolve()
    audio_context = []
    if draft and model_path == DEFAULT_MODEL:
        # The bundled base uses 50 encoder positions per second. Keep 128
        # positions of tail padding. Final recognition keeps the full context.
        positions = max(256, ceil(duration * 50) + 128)
        if positions < BASE_AUDIO_CONTEXT:
            audio_context = ["--audio-ctx", str(positions)]

    started_at = perf_counter()
    try:
        process = await asyncio.create_subprocess_exec(
            str(executable.resolve()), "--model", str(model_path),
            "--file", "-", "--language", "auto", "--threads", str(threads),
            "--no-gpu", "--no-prints", "--output-json", "--output-file", "-",
            *audio_context,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        raise WhisperError(f"Could not start Whisper: {error}") from error

    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(audio), timeout_seconds)
    except (TimeoutError, asyncio.CancelledError) as error:
        with suppress(ProcessLookupError):
            process.kill()
        await process.communicate()
        if isinstance(error, TimeoutError):
            raise WhisperError(f"Whisper timed out after {timeout_seconds:g} seconds.") from error
        raise
    elapsed = perf_counter() - started_at

    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip().splitlines()
        message = detail[-1] if detail else "No diagnostics from Whisper."
        raise WhisperError(f"Whisper exited with code {process.returncode}: {message}")

    try:
        result = json.loads(stdout)
        language = result["result"]["language"]
        text = "".join(segment["text"] for segment in result["transcription"]).strip()
    except (ValueError, KeyError, TypeError) as error:
        raise WhisperError("Whisper emitted an invalid JSON transcription.") from error
    if not isinstance(language, str) or not language:
        raise WhisperError("Whisper did not report the detected language.")

    return Transcription(text, language, duration, elapsed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="16 kHz mono, 16-bit PCM WAV (up to 60 seconds)")
    parser.add_argument("--threads", type=int, default=4, help="inference threads (default: 4)")
    args = parser.parse_args()

    try:
        with args.audio.open("rb") as wav:
            audio = wav.read(MAX_WAV_BYTES + 1)
        result = asyncio.run(transcribe(audio, threads=args.threads))
    except (OSError, ValueError, WhisperError) as error:
        parser.exit(1, f"Whisper: {error}\n")

    print(result.text)
    print(
        f"Detected {result.language}. {result.audio_seconds:.2f} s of audio "
        f"transcribed in {result.elapsed_seconds:.2f} s."
    )


if __name__ == "__main__":
    main()
