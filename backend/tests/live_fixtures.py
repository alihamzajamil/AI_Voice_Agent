"""Generate short synthetic utterances for the opt-in local integration suite."""

from io import BytesIO
from pathlib import Path
import sys
import wave

import numpy as np

from backend.voice.stream import pcm_wav
from backend.voice.tts import TextToSpeech
from backend.voice.whisper import SAMPLE_RATE


def generate(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    tts = TextToSpeech()
    prompts = {
        "memory": "My dog's name is Maple. Remember that and answer with one full sentence.",
        "recall": "What is my dog's name?",
        "calculate": "Please use your calculator. What is one hundred thirty-seven times twenty-nine?",
        "question": "What is the capital of France?",
    }
    for name, text in prompts.items():
        result = tts.synthesize(text, voice="af_heart", speed=1.0)
        with wave.open(BytesIO(result.wav)) as wav:
            rate = wav.getframerate()
            pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        frame_count = round(len(pcm) * SAMPLE_RATE / rate)
        positions = np.arange(frame_count) * rate / SAMPLE_RATE
        samples = np.interp(positions, np.arange(len(pcm)), pcm).astype("<i2")
        (output / f"{name}.wav").write_bytes(pcm_wav(samples.tobytes()))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
