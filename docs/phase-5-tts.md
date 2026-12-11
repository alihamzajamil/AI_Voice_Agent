# Phase 5 · Local speech synthesis

The default engine is Kokoro-82M v1.0 with the 326 MB full precision ONNX export. It generated speech faster on this Intel Mac than the 92 MB 8-bit export. The adapter selects the CPU provider explicitly and uses four inference threads. Piper 1.9.0 loads its English fallback voice when needed. Both engines run with ONNX Runtime 1.23.2 in the Intel Python 3.12 environment. [Kokoro ONNX export](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX), [Intel ONNX Runtime wheel](https://pypi.org/project/onnxruntime/1.23.2/), [Piper Python API](https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.0/docs/API_PYTHON.md)

## Run locally

```sh
bash scripts/setup-tts.sh
mkdir -p .local/samples
backend/.venv/bin/python -m backend.voice.tts "Good morning. Your voice assistant is ready." \
  --engine kokoro --voice bf_emma --speed 1.25 --output .local/samples/emma-fast.wav
afplay .local/samples/emma-fast.wav
backend/.venv/bin/python -m pytest -q backend/tests/test_tts.py
```

The synthesis adapter returns WAV bytes, the selected engine and voice, the sample rate, and timing. Kokoro produces 24 kHz mono PCM and the Piper fallback produces 22.05 kHz mono PCM. Only the preview command writes a WAV file. The public adapter takes up to 2,000 characters per call. Play the example with a local audio player to judge the voice and pacing.

## Intel Mac baseline

Each engine spoke the same 18-word English passage on the audited six-core Intel Core i7 MacBook Pro. Warm times are medians of three repeats in the same process after the initial request.

| Engine | Audio length | Warm generation time |
| --- | ---: | ---: |
| Kokoro full precision, Heart voice | 6.19 s | 2.53 s |
| Kokoro 8-bit comparison, Heart voice | 6.21 s | 7.09 s |
| Piper fallback | about 6.53 s | 0.28 s |

The first Kokoro preview took 5.79 seconds including model loading. The adapter reuses the loaded model for subsequent requests. The times measure synthesis of the complete WAV from text.

Whisper recognized all 18 words from the Heart preview, the faster Emma preview, and the Piper preview. Increasing Emma's speed from 1.0 to 1.25 shortened the clip from 5.53 to 4.89 seconds. These checks measure intelligibility on one English passage. Play the previews to compare tone and pacing.

The final Heart preview kept its peaks below the PCM limit. The backend suite passed 21 tests, including both speech engines and automatic fallback. The optional live llama.cpp test was skipped during this phase.

## Model credits

- Hexgrad's Kokoro-82M model and the ONNX export use Apache 2.0. The `kokoro-onnx` Python wrapper uses MIT and loads eSpeak NG for phonemes. [Kokoro model](https://huggingface.co/hexgrad/Kokoro-82M), [wrapper and voice pack](https://github.com/thewh1teagle/kokoro-onnx)
- The Piper engine uses GPL-3.0-or-later. The selected voice `en_US-hifi_tts_92-medium` was trained from scratch on recordings by Cori Samuel, reader 92 in the Hi-Fi Multi-Speaker English TTS Dataset from NVIDIA, licensed CC BY 4.0. The installer keeps the exact upstream voice card alongside its configuration and weights. [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md), [Hi-Fi TTS dataset](https://www.openslr.org/109/)
