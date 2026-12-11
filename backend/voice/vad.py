"""Stateful Silero v6.3 speech detection on the local CPU."""

from pathlib import Path

import numpy as np
import onnxruntime as ort

from backend.voice.whisper import PROJECT_ROOT, SAMPLE_RATE


MODEL_PATH = PROJECT_ROOT / "models/silero/silero_vad_16k_op15.onnx"
FRAME_SAMPLES = 512
FRAME_BYTES = FRAME_SAMPLES * 2
CONTEXT_SAMPLES = 64


class SileroVad:
    def __init__(self, model: Path = MODEL_PATH):
        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(model), sess_options=options, providers=["CPUExecutionProvider"]
        )

    def stream(self) -> "SileroStream":
        return SileroStream(self.session)


class SileroStream:
    def __init__(self, session: ort.InferenceSession):
        self._session = session
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._input = np.zeros((1, CONTEXT_SAMPLES + FRAME_SAMPLES), dtype=np.float32)
        self._sample_rate = np.asarray(SAMPLE_RATE, dtype=np.int64)

    def probability(self, pcm: bytes) -> float:
        self._input[0, CONTEXT_SAMPLES:] = np.frombuffer(pcm, dtype="<i2") / 32768.0
        score, self._state = self._session.run(
            None, {"input": self._input, "state": self._state, "sr": self._sample_rate}
        )
        self._input[0, :CONTEXT_SAMPLES] = self._input[0, -CONTEXT_SAMPLES:]
        return float(score[0, 0])
