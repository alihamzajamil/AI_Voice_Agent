"""Synthesize local speech with Kokoro and a Piper fallback."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
import logging
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal
import wave

from kokoro_onnx import Kokoro
import numpy as np
import onnxruntime as ort
from piper_tts import PiperVoice, SynthesisConfig
from psutil import cpu_count


MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
KOKORO_MODEL = Path("kokoro/model.onnx")
KOKORO_VOICE_PACK = Path("kokoro/voices-v1.0.bin")
KOKORO_VOICES = {"af_heart": "en-us", "am_michael": "en-us", "bf_emma": "en-gb"}
DEFAULT_VOICE = "af_heart"
PIPER_VOICE = "en_US-hifi_tts_92-medium"
PIPER_MODEL = Path("piper") / f"{PIPER_VOICE}.onnx"
PIPER_CONFIG = PIPER_MODEL.with_suffix(".onnx.json")
MAX_TEXT_LENGTH = 2_000
Engine = Literal["kokoro", "piper"]
SpeechModelStatus = Literal["available", "loaded", "missing"]

logger = logging.getLogger(__name__)


class SpeechSynthesisError(RuntimeError):
    """A local speech model failed to load or produce audio."""


@dataclass(frozen=True)
class SpeechAudio:
    wav: bytes
    engine: Engine
    voice: str
    sample_rate: int
    audio_seconds: float
    elapsed_seconds: float


class TextToSpeech:
    """Reuse local CPU sessions and load the fallback on first use."""

    def __init__(self, models_dir: Path = MODELS_DIR):
        self._models_dir = models_dir
        self._kokoro: Kokoro | None = None
        self._piper: PiperVoice | None = None
        self._lock = Lock()

    def model_status(self) -> dict[Engine, SpeechModelStatus]:
        return {
            "kokoro": self._model_status(self._kokoro is not None, KOKORO_MODEL, KOKORO_VOICE_PACK),
            "piper": self._model_status(self._piper is not None, PIPER_MODEL, PIPER_CONFIG),
        }

    def _model_status(self, loaded: bool, *assets: Path) -> SpeechModelStatus:
        if loaded:
            return "loaded"
        return "available" if all((self._models_dir / path).is_file() for path in assets) else "missing"

    def synthesize(
        self,
        text: str,
        *,
        voice: str = DEFAULT_VOICE,
        speed: float = 1.0,
        engine: Literal["auto", "kokoro", "piper"] = "auto",
    ) -> SpeechAudio:
        text = text.strip()
        if not 1 <= len(text) <= MAX_TEXT_LENGTH:
            raise ValueError(f"Enter between 1 and {MAX_TEXT_LENGTH} characters of text.")
        if not 0.5 <= speed <= 2.0:
            raise ValueError("Speech speed must be between 0.5 and 2.0.")
        if engine not in ("auto", "kokoro", "piper"):
            raise ValueError(f"Unknown speech engine {engine!r}.")
        if engine != "piper" and voice not in KOKORO_VOICES:
            raise ValueError(f"Unknown Kokoro voice {voice!r}.")

        started_at = perf_counter()
        with self._lock:
            if engine == "piper":
                return self._render("piper", text, PIPER_VOICE, speed, started_at)
            try:
                return self._render("kokoro", text, voice, speed, started_at)
            except SpeechSynthesisError as kokoro_error:
                if engine == "kokoro":
                    raise
                logger.warning("Kokoro failed. Trying Piper. %s", kokoro_error)
                try:
                    return self._render("piper", text, PIPER_VOICE, speed, started_at)
                except SpeechSynthesisError as piper_error:
                    raise SpeechSynthesisError(
                        f"Kokoro and Piper failed. {kokoro_error} {piper_error}"
                    ) from piper_error

    def _require_asset(self, asset: Path) -> Path:
        path = self._models_dir / asset
        if not path.is_file():
            raise SpeechSynthesisError(f"Missing {asset}. Run bash scripts/setup-tts.sh.")
        return path

    def _render(
        self, engine: Engine, text: str, voice: str, speed: float, started_at: float
    ) -> SpeechAudio:
        try:
            wav = (
                self._kokoro_wav(text, voice, speed)
                if engine == "kokoro"
                else self._piper_wav(text, speed)
            )
            with wave.open(BytesIO(wav), "rb") as output:
                rate = output.getframerate()
                frames = output.getnframes()
                pcm = output.readframes(frames)
        except SpeechSynthesisError:
            raise
        except Exception as error:
            raise SpeechSynthesisError(f"{engine.capitalize()} could not synthesize the text.") from error

        if not pcm or not any(pcm):
            raise SpeechSynthesisError(f"{engine.capitalize()} produced no audible samples.")
        return SpeechAudio(wav, engine, voice, rate, frames / rate, perf_counter() - started_at)

    def _kokoro_wav(self, text: str, voice: str, speed: float) -> bytes:
        if self._kokoro is None:
            model = self._require_asset(KOKORO_MODEL)
            voices = self._require_asset(KOKORO_VOICE_PACK)
            options = ort.SessionOptions()
            options.intra_op_num_threads = min(6, cpu_count(logical=False) or 4)
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(
                str(model), sess_options=options, providers=["CPUExecutionProvider"]
            )
            self._kokoro = Kokoro.from_session(session, str(voices))

        samples, rate = self._kokoro.create(text, voice, speed=speed, lang=KOKORO_VOICES[voice])
        if not np.isfinite(samples).all():
            raise SpeechSynthesisError("Kokoro produced invalid audio samples.")
        peak = float(np.max(np.abs(samples), initial=0.0))
        gain = 0.98 / max(0.98, peak)
        pcm = (samples * (32767 * gain)).astype("<i2")
        buffer = BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        return buffer.getvalue()

    def _piper_wav(self, text: str, speed: float) -> bytes:
        if self._piper is None:
            model = self._require_asset(PIPER_MODEL)
            voice_config = self._require_asset(PIPER_CONFIG)
            self._piper = PiperVoice.load(model, config_path=voice_config, use_cuda=False)

        buffer = BytesIO()
        with wave.open(buffer, "wb") as wav:
            settings = SynthesisConfig(length_scale=1.0 / speed, sentence_silence=0.25, volume=0.85)
            self._piper.synthesize_wav(text, wav, syn_config=settings)
        return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", help="Text to speak")
    parser.add_argument("--output", required=True, type=Path, help="Path for a new WAV file")
    parser.add_argument("--engine", choices=("auto", "kokoro", "piper"), default="auto")
    parser.add_argument("--voice", choices=KOKORO_VOICES, default=DEFAULT_VOICE, help="Kokoro voice")
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args()
    try:
        audio = TextToSpeech().synthesize(args.text, voice=args.voice, speed=args.speed, engine=args.engine)
        with args.output.open("xb") as output:
            output.write(audio.wav)
    except (OSError, ValueError, SpeechSynthesisError) as error:
        parser.exit(1, f"Speech synthesis: {error}\n")

    print(
        f"{audio.engine} ({audio.voice}) made {audio.audio_seconds:.2f} s of speech "
        f"in {audio.elapsed_seconds:.2f} s. Saved to {args.output}."
    )


if __name__ == "__main__":
    main()
