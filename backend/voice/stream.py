"""Collect one bounded PCM utterance, optionally using Silero to detect its endpoints."""

from collections import deque
from collections.abc import Callable
from io import BytesIO
import wave

from backend.voice.vad import FRAME_BYTES
from backend.voice.whisper import MAX_SECONDS, SAMPLE_RATE


MAX_PCM_BYTES = SAMPLE_RATE * MAX_SECONDS * 2
MAX_PACKET_BYTES = FRAME_BYTES * 4
PREVIEW_WINDOW_BYTES = SAMPLE_RATE * 8 * 2
PREVIEW_MIN_BYTES = FRAME_BYTES * 30
PREVIEW_INTERVAL_BYTES = FRAME_BYTES * 64


def pcm_wav(pcm: bytes | bytearray) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm)
    return buffer.getvalue()


class Utterance:
    def __init__(self, probability: Callable[[bytes], float] | None = None):
        self._probability = probability
        self.pcm = bytearray()
        self._lead = deque[bytes](maxlen=9)
        self._speech_run = 0
        self._silence_run = 0

    def append(self, packet: bytes) -> bool:
        if self._probability is None:
            remaining = MAX_PCM_BYTES - len(self.pcm)
            self.pcm.extend(packet[:remaining])
            return len(self.pcm) == MAX_PCM_BYTES

        for offset in range(0, len(packet), FRAME_BYTES):
            frame = packet[offset:offset + FRAME_BYTES]
            score = self._probability(frame)
            if not self.pcm:
                self._lead.append(frame)
                self._speech_run = self._speech_run + 1 if score >= 0.5 else 0
                if self._speech_run >= 3:
                    self.pcm.extend(b"".join(self._lead))
                continue

            self.pcm.extend(frame)
            self._silence_run = self._silence_run + 1 if score < 0.35 else 0
            if self._silence_run >= 20:
                del self.pcm[-15 * FRAME_BYTES:]
                return True
            if len(self.pcm) >= MAX_PCM_BYTES:
                return True
        return False
