# Phase 1: System Compatibility and Project Plan

Audited: 2026-12-10

## System compatibility report

| Item | Observed |
| --- | --- |
| Computer | MacBook Pro (MacBookPro16,1) |
| Processor | Intel Core i7, 2.6 GHz, 6 cores |
| Architecture | macOS x86_64 |
| macOS | 26.3 |
| Memory | 16 GB |
| Free disk space | 86 GiB (81% of the data volume is used after Homebrew refreshed its metadata) |
| Python | 3.14.4 by default; Python 3.12.13 is also installed |
| Node.js / npm | 24.15.0 / 11.12.1 |
| Build tools | Homebrew 7.0.20, Apple Clang, Xcode command-line tools, and CMake 4.4.3 are installed; CMake is outside `PATH` |
| Repository | Empty directory; no Git metadata or project files present |

**Assessment:** The hardware can run the small CPU-first models in this plan, but response speed must be measured on this machine before enabling hands-free interaction or promising real-time performance. llama.cpp publishes Intel macOS builds and its server exposes a local API. whisper.cpp documents Intel Mac and x86 CPU support. Homebrew now marks Intel macOS as Tier 3 and may build formulas from source; its proposed install here would also upgrade many unrelated dependencies. Use the existing Python 3.12/CMake and build llama.cpp and whisper.cpp locally instead of upgrading Homebrew packages.

Python 3.14.4 should not be used for the project environment. Kokoro's current Python package requires Python below 3.14. Use a project-local Python 3.12 environment and run Kokoro and Silero through ONNX Runtime. Silero documents an ONNX-only route; this avoids the PyTorch wrapper dependency on Intel macOS. PyPI provides a macOS x86_64 wheel for ONNX Runtime 1.23.2 with Python 3.12; newer releases no longer provide that Intel Mac wheel. Pinning this version is also relevant to Piper.

At the initial audit, no project dependencies or models were installed. No inference speed or audio quality has been measured.

## Architecture

```text
Browser microphone (Web Audio API)
  → local WebSocket audio frames
  → FastAPI connection manager and Silero VAD endpointing
  → whisper.cpp transcription
  → local llama-server with Qwen2.5 1.5B Instruct (GGUF)
  → Kokoro-82M ONNX speech synthesis (Piper fallback)
  → streamed text/audio back to the browser

FastAPI ↔ SQLite / SQLAlchemy for sessions, transcripts, settings, and memory
```

Keep the ASR, LLM, VAD, and TTS behind separate backend adapters so each can be replaced independently. Bind local services to loopback. Store transcripts and conversation metadata in SQLite, and avoid keeping raw audio after processing. Start with push-to-talk; add hands-free endpointing and interruption once each local model is working reliably.

## Dependency and model installation plan

Use the existing Python 3.12.13 and CMake 4.4.3. Install the native engines in an ignored local tools directory. Phase 3 built Whisper.cpp with the existing Xcode compiler, and Phase 4 installed the official llama.cpp binary for Intel macOS. Node.js and npm are already available. Browser PCM capture can avoid an FFmpeg dependency.

Create an isolated Python 3.12 environment for FastAPI, Pydantic, SQLAlchemy, and the general backend services now. Install model-specific runtimes during their dedicated integration phases. For the Intel speech stack, pin ONNX Runtime to 1.23.2 for Kokoro ONNX, Silero VAD ONNX, and Piper on x86_64. Load model files from `models/`, keep downloaded binaries out of Git, and expose only loopback endpoints. Model downloads will be stored locally; inference will not call a hosted service.

| Component | Initial choice | Compatibility / license note |
| --- | --- | --- |
| STT | whisper.cpp, multilingual `base` model | MIT for whisper.cpp and the Whisper code/weights; x86 CPU path is supported. |
| LLM | Official Qwen2.5-1.5B-Instruct GGUF, `Q4_K_M` | Apache-2.0; the published quantized file is about 1.12 GB. |
| Primary TTS | Kokoro-82M through `kokoro-onnx` | Model Apache-2.0; ONNX wrapper MIT. Use the ONNX path to avoid depending on a modern PyTorch Intel build. |
| Fallback TTS | Piper with `en_US-hifi_tts_92-medium` | Piper engine GPL-3.0-or-later; this voice's dataset is CC BY 4.0, so retain its model card and attribution. Review the exact downloaded voice card during setup. |
| VAD | Silero VAD | MIT; run locally. |
| Persistence | SQLite + SQLAlchemy | Local database; no separate database service. |

The Kokoro model card also identifies eSpeak-NG as a GPLv3 dependency. Record third-party notices when dependencies are installed. The Piper project makes clear that voice rights are separate from the engine license; retain the voice's own provenance and license information.

## Initial project directory structure

```text
ai-voice-agent/
├── frontend/
│   ├── app/
│   ├── components/
│   ├── hooks/
│   ├── lib/
│   └── types/
├── backend/
│   ├── api/
│   ├── agents/
│   ├── voice/
│   ├── models/
│   ├── memory/
│   ├── services/
│   ├── config/
│   ├── tests/
│   └── main.py
├── models/             # downloaded weights; ignored by Git
├── docs/
├── scripts/
├── README.md
└── .env.example
```

## Phase 2 setup status

Installed the base FastAPI/SQLite Python environment in `backend/.venv` and locked it in `backend/uv.lock`. Installed the Next.js, React, TypeScript, Tailwind, and ESLint packages in `frontend/` and recorded exact package versions in `frontend/package-lock.json`. Python and Node import/version checks passed.

At the end of Phase 2, the native builds were pending. Homebrew treated this Intel macOS setup as Tier 3 and proposed a large source build plus unrelated upgrades. Direct connections to GitHub's clone and archive endpoints timed out during that phase.

Phase 3 installed and tested Whisper.cpp on the Intel CPU. See the [Phase 3 report](phase-3-whisper.md) for the setup and measured timings.

Phase 4 installed and tested Qwen2.5 1.5B with the local llama.cpp server. See the [Phase 4 report](phase-4-llama.md) for the setup and measured timings.

Phase 5 installed and tested CPU synthesis with Kokoro and the Piper fallback. See the [Phase 5 report](phase-5-tts.md) for the voice credits and measured timings.

Phase 6 connected the three engines through a local FastAPI endpoint and verified a complete voice turn. See the [Phase 6 API guide](phase-6-voice-api.md) for setup and measured timings.

Phase 7 added the Next.js voice console and verified upload, microphone capture with simulated input, and playback through the local models. See the [Phase 7 frontend guide](phase-7-frontend.md) for browser checks and launch commands.

Phase 8 added local WebSocket audio streaming and Silero voice activity detection using the installed Intel ONNX Runtime. See the [Phase 8 guide](phase-8-realtime-audio.md) for setup and the audio protocol.

Phase 9 added SQLite conversation memory, Qwen tool calls, hands-free playback interruption, and Mac resource monitoring. See the [Phase 9 guide](phase-9-memory-tools.md).

Phase 10 added a repeatable integration suite and tuned live transcription drafts and Kokoro synthesis for the Intel Mac. See the [Phase 10 verification report](phase-10-verification.md).

## Sources checked

- [llama.cpp install instructions](https://github.com/ggml-org/llama.cpp/blob/master/docs/install.md) and [server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- [whisper.cpp README](https://github.com/ggml-org/whisper.cpp/blob/master/README.md) and [license](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE)
- [OpenAI Whisper model and code license](https://github.com/openai/whisper/blob/main/README.md#license)
- [PyTorch macOS x86 build deprecation](https://dev-discuss.pytorch.org/t/pytorch-macos-x86-builds-deprecation-starting-january-2024/1690)
- [Kokoro Python package requirements](https://github.com/hexgrad/kokoro/blob/main/pyproject.toml), [Kokoro ONNX setup and licenses](https://github.com/thewh1teagle/kokoro-onnx), and [Kokoro model card](https://huggingface.co/hexgrad/Kokoro-82M)
- [ONNX Runtime 1.23.2 x86_64 macOS wheels](https://pypi.org/project/onnxruntime/1.23.2/)
- [Qwen2.5 1.5B GGUF files and license](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/main)
- [Silero VAD license](https://github.com/snakers4/silero-vad/blob/master/LICENSE)
- [Piper install instructions](https://github.com/OHF-Voice/piper1-gpl) and [engine/voice licensing guidance](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md)
- [Homebrew support tiers](https://docs.brew.sh/Support-Tiers#tier-3)
