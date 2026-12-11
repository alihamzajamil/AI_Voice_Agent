# Local AI Voice Agent

Local Voice is a voice assistant built to run on an Intel Mac. Ask a question out loud or type it, hear the reply, and pick up the conversation later. After the initial downloads, speech recognition, response generation, tool calls, and speech synthesis all run on your machine.

![Local Voice in dark mode, speaking a calculator reply beside the conversation history and response timings](docs/images/desktop-calculator.png)

*The desktop app reads back the result of 137 × 29. The expanded timings show that Qwen used the calculator.*

[Get started](#getting-started) · [See the app](#app-demo) · [How it works](#how-it-works) · [Tests and performance](#tests-and-performance)

## App demo

| Saved conversations and model health | Light theme at a narrow viewport |
| --- | --- |
| <img src="docs/images/saved-conversation.png" width="640" alt="The assistant recalls Maple from the previous turn, with model status and Mac CPU and RAM readings visible"> | <img src="docs/images/mobile-light.png" width="235" alt="The light-theme voice console at a narrow viewport with a transcript and reply about Paris"> |

<details>
<summary>See a live transcript while recording</summary>

![The microphone is listening and a provisional Whisper transcript appears below the waveform](docs/images/live-transcript.png)

</details>

These screenshots show the running app with demo conversations. The mobile layout is a narrow browser view of the assistant running on the Mac.

## What you can do

- **Talk, type, or upload a recording.** Hold **Space** to talk, click the microphone to record, type a message, or upload a WAV file. The assistant answers aloud, and the browser can show a live draft while you record.
- **Go hands-free.** Silero detects when you pause and sends the turn. Speak again during playback to interrupt the reply.
- **Continue a conversation.** Reopen a thread from the sidebar. Ask the assistant to remember a name, then ask for it in a follow-up.
- **Ask for a calculation or the time.** Qwen can call a local calculator or read the Mac’s clock. The expanded reply timing shows which tool it used.
- **Adjust playback and see the work.** Choose a voice and speed, replay a reply, switch themes, or check model readiness and Mac CPU and RAM usage.

## Getting started

The setup scripts target **Intel macOS (`x86_64`)**. The full stack was tested on a six-core Intel MacBook Pro with 16 GiB RAM and macOS 26.3.

### 1. Check your tools

- Python 3.12 and `uv` for the backend. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)
- Node.js and npm for the frontend. Next.js requires Node.js 20.9 or later. The build and lint checks ran on Node.js 24. [Next.js requirements](https://nextjs.org/docs/app/getting-started/installation)
- Xcode Command Line Tools and CMake to build Whisper.cpp.
- A browser with Web Audio and AudioWorklet support for microphone recording. WAV upload is a quick way to try the app before granting microphone access.

### 2. Install the project

```sh
git clone https://github.com/alihamzajamil/AI_Voice_Agent.git
cd AI_Voice_Agent

uv sync --project backend --locked --python 3.12
npm --prefix frontend ci
```

### 3. Download the local engines and weights

Run these from the project root. The Whisper script builds the Intel executable. The other scripts install the pinned llama.cpp binary, Qwen weights, speech voices, and the Silero model.

```sh
bash scripts/setup-whisper.sh
bash scripts/setup-llama.sh
bash scripts/setup-tts.sh
bash scripts/setup-vad.sh
```

Setup uses the internet to fetch dependencies and model files. Native tools and samples go into `.local/`, and weights go into `models/`. Git ignores the downloaded assets.

### Local voice API

Open two terminals in the project root. Start the language model in the first.

```sh
bash scripts/start-llama.sh
```

Start FastAPI in the second.

```sh
backend/.venv/bin/python -m backend.main
```

Use the health endpoint to check engine readiness.

```sh
curl -sS http://127.0.0.1:8000/api/health
```

### Browser voice console

In a third terminal, start Next.js from the project root.

```sh
npm --prefix frontend run dev
```

Go to `http://127.0.0.1:3000` and wait for **Models ready**. For a first turn, hold **Space** and ask “What is the capital of France?” Release **Space** when you finish. You can also click the microphone to start and click **Send** when you finish speaking.

To write instead, enter a message in **Type a message** and press **Enter** or click the adjacent **Send** button. The assistant replies in the selected voice and saves the turn in the same conversation.

To try the same flow with a file, click **Upload WAV** and select `.local/src/whisper.cpp-1.9.6/samples/jfk.wav` from the Whisper installation. The upload route accepts mono, 16 kHz, 16-bit PCM WAV clips up to 60 seconds.

## How it works

The browser turns microphone input into mono PCM and sends it to FastAPI over a local WebSocket. In hands-free mode, Silero detects speech and decides when a turn is ready. Whisper produces a provisional transcript while you speak and a final transcript once the turn ends. Qwen builds a reply using recent conversation history, then Kokoro or Piper returns a WAV for the browser to play.

```mermaid
flowchart LR
    Browser["Next.js and Web Audio"] -->|"Microphone or WAV upload"| API["FastAPI"]
    API -->|"Hands-free audio"| VAD["Silero VAD"]
    VAD -->|"Completed turn"| ASR["Whisper.cpp"]
    API -->|"Manual turn"| ASR
    ASR -->|"Transcript"| LLM["Qwen2.5 via llama.cpp"]
    LLM -->|"Reply"| TTS["Kokoro or Piper"]
    TTS -->|"WAV playback"| Browser
    API <-->|"Saved conversations"| Database[(SQLite)]
```

| Layer | Implementation |
| --- | --- |
| Browser | Next.js, React, TypeScript, Tailwind CSS, and Web Audio |
| Local server | FastAPI, Uvicorn, HTTP, and WebSockets |
| Recognition | Whisper.cpp with the multilingual base model and Silero for speech detection |
| Conversation | Qwen2.5 1.5B Instruct in Q4_K_M format, served by llama.cpp on the CPU |
| Speech synthesis | Kokoro through ONNX Runtime, with Piper as a fallback |
| Storage | SQLite through SQLAlchemy and aiosqlite |

### Where conversations go

FastAPI creates `data/voice_agent.db` on first startup. Completed turns save text, response timings, and tool names. Each conversation has its own recent context, and you can remove it with **Delete conversation**. Recording data stays in memory while a turn runs, and reply audio is available for replay in the current browser tab.

## Configuration and API

The services bind to loopback. Use the defaults below to get started. For backend settings, create `.env` from [`.env.example`](.env.example) and edit the values you need.

| Setting | Default | Purpose |
| --- | --- | --- |
| Browser URL | `http://127.0.0.1:3000` | Next.js voice console |
| `BACKEND_PORT` | `8000` | FastAPI port. Export the same value in the FastAPI and Next.js terminals if you change it. Set it at build time for a production frontend build. |
| `LLAMA_PORT` | `9931` | llama-server port. Export the same value for `start-llama.sh` and FastAPI if you change it. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/voice_agent.db` | Conversation database. Relative paths resolve from the project root. |
| `VOICE_SYSTEM_PROMPT` | A short conversational voice prompt | Set the assistant’s tone and reply style. |

| Endpoint | What it does |
| --- | --- |
| `GET /api/health` | Reports readiness, model status, and Mac CPU and RAM |
| `POST /api/voice` | Accepts a WAV and returns the transcript, reply, timings, and base64-encoded speech |
| `POST /api/text` | Accepts a JSON `message` and returns the written message and a spoken reply in the same response format |
| `WS /api/voice/stream` | Accepts microphone PCM frames and returns draft text, final text, and a binary WAV reply |
| `GET /api/conversations` | Lists saved conversations |
| `POST /api/conversations` | Creates a conversation ID that can be passed with a voice turn |
| `GET` or `DELETE /api/conversations/{id}` | Reads saved turns or deletes the conversation |

For a worked WAV request, see the [HTTP API guide](docs/phase-6-voice-api.md). For binary frames and streaming events, see the [WebSocket guide](docs/phase-8-realtime-audio.md#local-protocol).

### If you get stuck

- **The app says the models are unavailable.** Open the status panel to see which engine is waiting or missing. Check the FastAPI and llama-server terminals. After installing Silero, restart FastAPI so it loads the model.
- **The Whisper setup can’t find CMake.** Set `CMAKE_BIN` to the full path of your CMake executable and run `bash scripts/setup-whisper.sh` again.
- **The browser blocks the microphone.** Open the browser’s site settings for `127.0.0.1` and allow microphone access. WAV upload gives you another way to use the local pipeline.
- **The models are ready and the first reply takes a few seconds.** Kokoro loads on first use. Open the response timing to see which stage took the time.
- **A WAV upload fails.** Check that the file is mono, 16 kHz, and 16-bit PCM, and that it contains at most 60 seconds of audio. The bundled Whisper sample is a known input to try.

## Tests and performance

Run the integration suite after installing the engines. It generates synthetic fixtures, starts a temporary loopback stack with a fresh database, and exercises real HTTP and WebSocket turns.

```sh
bash scripts/verify-local.sh
npm --prefix frontend run lint
npm --prefix frontend run build
```

All **66 backend tests**, frontend lint, and the production build passed on the Intel Mac. Chrome verified recording, live drafts, saved conversations, and hands-free interruption. WebKit verified upload and playback at a narrow viewport. The microphone checks used simulated speech.

| Measurement | Before tuning | After tuning |
| --- | ---: | ---: |
| Median repeat HTTP turn on a 1.56-second question | 3.93 s | 2.67 s |
| Whisper live-draft recognition on that question | 1.86 s | 1.22 s |
| Kokoro synthesis on a longer reply | 3.89 s | 2.90 s |

These figures describe the tested workloads on one Mac. Live drafts use a shorter Whisper context, and final transcripts use the full context. Kokoro uses up to six inference threads based on the physical core count. See the [Phase 10 report](docs/phase-10-verification.md) for the benchmark commands and measurement details.

## Project layout

```text
frontend/       Browser UI, microphone capture, and local API proxy
backend/        FastAPI routes, voice agent, engine adapters, and SQLite storage
backend/tests/  Unit tests and opt-in live pipeline checks
scripts/        Engine setup, local launch, integration tests, and benchmarks
docs/           Architecture notes, phase reports, and demo screenshots
```

For individual engine checks and model credits, see the [Whisper.cpp setup](docs/phase-3-whisper.md), [llama.cpp and Qwen setup](docs/phase-4-llama.md), [Kokoro and Piper voice credits](docs/phase-5-tts.md), and [Silero setup and license](docs/phase-8-realtime-audio.md#install-and-launch). The [memory and interruption guide](docs/phase-9-memory-tools.md) covers saved context and tool calling in more detail.
