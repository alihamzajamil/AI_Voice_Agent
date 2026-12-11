# Local AI Voice Agent

A local-first voice assistant for Intel macOS. Model runtimes and weights are installed in their own development phases so each can be checked independently.

## Development environment

- Python 3.12 (`/usr/local/bin/python3.12` on the audited Mac)
- Node.js 20.9 or newer with npm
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

Native tools live in `.local/` and model weights live in `models/`. Git ignores downloaded artifacts.
