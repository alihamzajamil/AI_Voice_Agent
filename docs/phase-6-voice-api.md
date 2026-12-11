# Phase 6 · Local voice API

See the [Phase 9 guide](phase-9-memory-tools.md) for the optional conversation ID and saved history.

Send a WAV file to FastAPI and receive a transcript, a Qwen reply, and synthesized speech. Whisper.cpp, llama-server, and Kokoro run on the Intel CPU. The Piper fallback is available through the existing speech adapter. The API processes audio in memory and keeps each request independent.

## Start the services

Run these in separate terminals from the project root after [installing the engines](../README.md).

```sh
bash scripts/start-llama.sh
```

```sh
backend/.venv/bin/python -m backend.main
```

Check `GET http://127.0.0.1:8000/api/health` for readiness. The API returns HTTP 503 while an essential engine is unavailable. Kokoro and Piper report `available` when their files are present and `loaded` after the first use. The API is ready with either speech engine. The full OpenAPI schema is available at `/openapi.json`.

The backend reads the root `.env` if it exists. Set `VOICE_SYSTEM_PROMPT` to customize replies or `BACKEND_PORT` to change the API port. To change the llama-server port, export the same `LLAMA_PORT` in both terminals. The start commands bind both services to loopback.

## Send a voice turn

`POST /api/voice?voice=af_heart&speed=1.0` accepts raw `audio/wav` containing mono 16 kHz, 16-bit PCM audio up to 60 seconds and 1,985,536 bytes. Voice and speed are optional. The selectable voices are `af_heart`, `am_michael`, and `bf_emma`, with speeds between `0.5` and `2.0`.

Try the WAV sample from the Whisper checkout.

```sh
backend/.venv/bin/python - <<'PY'
from base64 import b64decode
from pathlib import Path

import httpx

sample = Path(".local/src/whisper.cpp-1.9.6/samples/jfk.wav")
with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120, trust_env=False) as client:
    response = client.post(
        "/api/voice",
        content=sample.read_bytes(),
        headers={"Content-Type": "audio/wav"},
    )
    response.raise_for_status()
    result = response.json()

print(result["transcript"])
print(result["reply"])
print(result["latency_ms"])
Path(".local/api-reply.wav").write_bytes(b64decode(result["audio"]["data_base64"], validate=True))
PY
afplay .local/api-reply.wav
```

The response identifies the detected input language, the voice and engine that produced the WAV, and the output sample rate. Latencies are milliseconds for transcription, generation, synthesis, and the time spent processing all three stages before sending the response. Each process handles one voice turn at a time. Health checks remain available while speech synthesis runs on a worker thread. API logs record turn IDs and timings without storing audio or transcribed text.

| HTTP status | Meaning |
| --- | --- |
| 413 | WAV exceeds the byte limit. |
| 415 | Content type is unsupported. |
| 422 | Audio or voice options are invalid, or no speech was recognized. |
| 429 | A voice turn is already in progress. |
| 503 | A model could not serve the turn. Inspect `detail.code` and the local service terminal. |

Run the automated checks with `backend/.venv/bin/python -m pytest -q backend/tests`. Set `RUN_LOCAL_LLM_TESTS=1` while llama-server is running to include the live Qwen test.

## Verified on the Intel Mac

FastAPI accepted a 1.56-second recording of “What is the capital of France?” Whisper returned the question and Qwen answered “The capital of France is Paris.” Kokoro produced a 1.71-second, 24 kHz mono WAV. Whisper transcribed that WAV back to the same reply.

| Request | Transcription | Generation | Synthesis | Total |
| --- | ---: | ---: | ---: | ---: |
| First turn | 1,496.5 ms | 739.2 ms | 3,806.3 ms | 6,042.8 ms |
| Repeat turn | 1,594.3 ms | 350.0 ms | 802.1 ms | 2,747.0 ms |

The first turn includes loading Kokoro. The numbers describe this short test question. Both services listened only on loopback. Readiness changed from HTTP 503 to 200 when llama-server became available, and a silent recording returned HTTP 422. All 42 backend tests passed with the live Qwen test enabled.
