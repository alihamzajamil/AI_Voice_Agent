# Phase 10 · Integration and performance

## Repeat the integration checks

From the project root, [install the local engines and models](../README.md). Then run the suite.

```sh
bash scripts/verify-local.sh
```

The script synthesizes test utterances, runs llama-server and FastAPI on temporary loopback ports, and uses a fresh SQLite database. It prints the directory containing the fixtures and service logs. The default API and llama-server test ports are `18080` and `11931`. Override them using `VOICE_TEST_PORT` and `VOICE_TEST_LLAMA_PORT` if needed.

The suite exercises the production HTTP and WebSocket handlers with the installed engines. It checks PCM reply audio, conversation context across transports, Silero endpoint detection, a calculator result, and disconnect handling. The regular backend tests also cover model errors, speech synthesis, stored conversations, and the local clock tool.

Build and lint the frontend from the project root.

```sh
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Measure a voice turn

Start llama-server and FastAPI using the local setup. Choose a 16 kHz mono PCM WAV such as `question.wav` inside the integration suite’s printed `fixtures` directory. [Local API setup](../README.md#local-voice-api)

```sh
backend/.venv/bin/python scripts/benchmark_voice.py path/to/question.wav
```

By default the JSON report includes the first request and the median of seven repeats. It records each transcript and reply alongside transcription, generation, synthesis, and HTTP round-trip timings. Start fresh model processes to measure the first turn with unloaded speech synthesis. `--port` selects the FastAPI port and `--runs` sets the sample count.

## Performance on the Intel Mac

Measurements used the six-core Intel MacBook Pro with 16 GiB RAM, macOS 26.3, and the existing Whisper base, Qwen2.5, and Kokoro models.

Whisper now limits the encoder context for short live drafts using the clip duration and padding. Smaller contexts changed words in some synthetic multilingual samples, so final transcripts continue to use the full context and automatic language detection. Kokoro configures up to six inference threads, capped by the physical core count. The final Whisper and llama-server thread settings remain at four. [Whisper.cpp audio-context option](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/examples/cli/cli.cpp)

| Isolated measurement | Before | After |
| --- | ---: | ---: |
| Whisper draft, 1.56 s question | 1.86 s | 1.22 s |
| Whisper draft, 4.39 s utterance | 2.11 s | 1.47 s |
| Kokoro, short reply | 0.82 s | 0.71 s |
| Kokoro, longer reply | 3.89 s | 2.90 s |

Each row is a median of four runs. Whisper comparisons use two threads in both variants. Kokoro compares four and six threads after a warm-up request. The two English draft samples produced the same words in both variants.

The separate HTTP benchmark submitted “What is the capital of France?” eight times per build. Every request recognized the question and returned Paris. These round trips include operating system and model scheduling variation.

| HTTP voice request | Before | After |
| --- | ---: | ---: |
| First request | 9.34 s | 9.14 s |
| Repeat request median | 3.93 s | 2.67 s |
| Repeat synthesis median | 1.11 s | 0.77 s |

## Results on the Intel Mac

- All 66 backend tests passed, including live HTTP and WebSocket turns, calculator and clock calls, and Piper fallback. The installed Starlette test client emitted one `httpx` deprecation warning.
- Frontend lint and the production build passed. Chrome verified Space push-to-talk, live drafts, reply playback, and consecutive hands-free turns. A spoken interruption paused playback 0.45 seconds into a 2.05-second reply. The next turn recalled saved context, and the transcript survived a FastAPI restart. Chrome also verified conversation deletion and Mac resource readings.
- WebKit verified WAV upload and reply playback in the narrow layout. Browser microphone checks used simulated speech.
