# Local AI Voice Agent

A local-first voice assistant for Intel macOS. Model runtimes and weights are installed in their own development phases so each can be checked independently.

## Development environment

- Python 3.12 (`/usr/local/bin/python3.12` on the audited Mac)
- Node.js 20.9 or newer with npm for Next.js (Node.js 24 was used for the frontend build and lint checks)
- CMake and Xcode command-line tools for native inference engines

The audited Intel Mac already has Python 3.12, Node.js, npm, Xcode, and CMake. CMake is installed under `/usr/local/opt/cmake/bin` but is not on the default `PATH`.

## Install the application dependencies

```sh
cd backend
uv sync --python /usr/local/bin/python3.12

cd ../frontend
npm ci
```

The backend uses FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, and SQLite. The frontend dependencies include Next.js, React, TypeScript, and Tailwind CSS.

## Local speech recognition

From the project root, build Whisper.cpp for Intel macOS, download the multilingual base model, and transcribe the included sample.

```sh
bash scripts/setup-whisper.sh
backend/.venv/bin/python -m backend.voice.whisper .local/src/whisper.cpp-1.9.6/samples/jfk.wav
```

You can also pass your own 16 kHz mono, 16-bit PCM WAV file, up to 60 seconds. The runner uses local CPU inference and passes audio to Whisper.cpp through memory pipes. See the [Phase 3 report](docs/phase-3-whisper.md) for the benchmark and test command.

## Local text chat

Install the Intel macOS llama.cpp binary and Qwen2.5 model, then start the server from the project root.

```sh
bash scripts/setup-llama.sh
bash scripts/start-llama.sh
```

In a second terminal, open a chat session.

```sh
backend/.venv/bin/python -m backend.services.llama
```

The server listens at `127.0.0.1:9931` and uses the CPU. The terminal client keeps the conversation in memory until it exits. See the [Phase 4 report](docs/phase-4-llama.md) for timings and the live test command.

## Local text to speech

Install the speech models and generate a WAV file from the project root.

```sh
bash scripts/setup-tts.sh
mkdir -p .local/samples
backend/.venv/bin/python -m backend.voice.tts "Good morning. Your voice assistant is ready." \
  --voice af_heart --speed 1.0 --output .local/samples/voice-demo.wav
afplay .local/samples/voice-demo.wav
```

Choose `af_heart`, `am_michael`, or `bf_emma` and set a speed between `0.5` and `2.0`. The default mode tries Kokoro first and uses Piper if Kokoro fails. Pass `--engine piper` to hear Piper directly. See the [Phase 5 report](docs/phase-5-tts.md) for benchmarks and voice credits.

## Local voice API

After installing the engines, run `bash scripts/start-llama.sh` in one terminal. Start FastAPI from the project root in a second terminal.

```sh
backend/.venv/bin/python -m backend.main
```

Check readiness at `http://127.0.0.1:8000/api/health`.

Send a mono 16 kHz, 16-bit PCM WAV to `POST /api/voice`. The response includes the transcript, Qwen's reply, and a playable WAV encoded as base64. See the [Phase 6 API guide](docs/phase-6-voice-api.md) for a working request and playback example.

## Browser voice console

With llama-server and FastAPI running, start Next.js from the project root.

```sh
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000`. When the models are ready, click the microphone and click again to send, or hold **Space** and release to send. The console shows the transcript, assistant reply, playback controls, and response timings. Voice and speed apply to the next recording or WAV upload. See the [Phase 7 frontend guide](docs/phase-7-frontend.md) for setup and browser checks.

## Real-time audio and hands-free mode

Microphone audio streams over a local WebSocket and the transcript can update while you speak. To enable automatic turn detection, install Silero from the project root and restart FastAPI.

```sh
bash scripts/setup-vad.sh
```

Choose **Hands-free**, speak, and pause to send. Click **Stop hands-free** to release the microphone. See the [Phase 8 guide](docs/phase-8-realtime-audio.md) for the local protocol and verification steps.

## Saved conversations and tools

Restart llama-server with `bash scripts/start-llama.sh`, then start FastAPI and Next.js as before. FastAPI creates the local SQLite database on startup. Completed transcripts and replies reopen from the sidebar, and the assistant uses recent turns from the selected conversation. The calculator and local clock are available to Qwen. During hands-free playback, speak again to interrupt the reply.

Open **Models ready** to see Mac CPU and RAM alongside model status. See the [Phase 9 guide](docs/phase-9-memory-tools.md) for database settings, saved data, tools, and interruption behavior.

Native tools live in `.local/` and model weights live in `models/`. Git ignores downloaded artifacts.
