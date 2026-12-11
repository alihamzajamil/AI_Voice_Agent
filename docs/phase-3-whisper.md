# Phase 3 · Local speech recognition

Whisper.cpp 1.9.6 was built from its tagged source release for macOS x86_64. It uses the CPU with Apple's Accelerate framework and has Metal disabled. The setup script verifies the SHA-256 digest of the 148 MB multilingual base model. The engine and Whisper weights are MIT licensed. [Whisper.cpp release](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6), [engine license](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/LICENSE), [model file and license](https://huggingface.co/ggerganov/whisper.cpp/blob/fb5ed9369c26eaf08392504d8446da431e0fffb9/ggml-base.bin)

## Reproduce

Run these commands from the project root after installing the Python dependencies.

```sh
bash scripts/setup-whisper.sh
backend/.venv/bin/python -m backend.voice.whisper .local/src/whisper.cpp-1.9.6/samples/jfk.wav
backend/.venv/bin/python -m pytest -q backend/tests/test_whisper.py
```

The setup script uses CMake from `PATH` or the audited Mac's Homebrew location. Set `CMAKE_BIN` if CMake is installed elsewhere. The script reuses an existing archive, build directory, and model.

The Python runner accepts a mono 16 kHz, 16-bit PCM WAV file up to 60 seconds and detects the spoken language automatically. Its async adapter accepts WAV bytes and reads the transcription from Whisper's JSON output. Each call starts a fresh process and loads the model. Audio and results travel through pipes, with no intermediate files.

## Intel Mac baseline

Measured on the six-core Intel Core i7 MacBook Pro using four inference threads and the upstream 11.00-second English JFK sample.

| Measurement | Result |
| --- | --- |
| Detected language | English |
| First run | 1.94 s |
| Three repeats | 1.777 s, 1.676 s, 1.739 s |
| Median repeat | 1.739 s, about 6.3× faster than the clip's playback speed |

The transcript matched the expected JFK quote. Timings include child process startup, model loading, language detection, and decoding. This is a baseline for one clean English recording. Microphone conditions, other languages, and latency through the full conversation pipeline remain to be measured.

All nine tests passed, including local transcription and checks for invalid audio, missing weights, and corrupt weights. A separate run with a forced timeout returned the expected error.
