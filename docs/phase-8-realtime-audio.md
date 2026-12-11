# Phase 8 · Real-time audio

The [Phase 9 guide](phase-9-memory-tools.md) describes the current hands-free playback behavior and conversation memory.

The browser streams short PCM packets to FastAPI as it records. The transcript shows provisional text during longer recordings and final text as soon as Whisper finishes. Qwen generates the reply and Kokoro or Piper returns a synthesized WAV on the same WebSocket.

## Install and launch

From the project root, install the [Silero v6.3 16 kHz ONNX model](https://github.com/snakers4/silero-vad/releases/tag/v6.3). The script verifies pinned SHA-256 checksums and saves the [MIT license](https://github.com/snakers4/silero-vad/blob/v6.3/LICENSE) alongside the weights. The existing ONNX Runtime runs it on the CPU.

```sh
bash scripts/setup-vad.sh
```

Start llama-server, FastAPI, and Next.js in separate terminals using the [browser setup](../README.md#browser-voice-console). Open `http://127.0.0.1:3000` and expand **Models ready** to check Silero. Restart FastAPI after installing the model. Push-to-talk and WAV uploads are available when Silero is missing.

## Use the microphone

- Hold **Space** and release to send, or click the microphone and click the square to send.
- Select your voice and speed, then turn on **Hands-free**. Speak and pause. Silero detects the end after about 640 ms of low speech probability. Listening resumes when reply playback ends. Stop hands-free with the square or the **Hands-free** toggle.
- Live drafts can change while you speak. The saved transcript uses the complete utterance. The assistant’s synthesized WAV starts playing after synthesis finishes.

The browser keeps microphone samples in memory and pauses transmission while the local models work and while a hands-free reply plays. Each turn uses its own WebSocket, and a hands-free session keeps the microphone open across turns.

## Local protocol

Connect to `/api/voice/stream` through the Next.js loopback origin or FastAPI directly. Send a JSON start message, for example `{"type":"start","mode":"manual","voice":"af_heart","speed":1}`.

| Step | Payload |
| --- | --- |
| Setup | Server sends `ready` after it validates the start message. |
| Recording | Client sends binary signed 16-bit little-endian mono PCM at 16 kHz. Each packet holds one to four 512-sample frames. |
| Speech preview | Server may send `transcript` with `text` and `final: false`. Whisper previews use at most the latest eight seconds. |
| Commit | Client sends `{"type":"end"}` for push-to-talk. Silero commits automatically in `hands_free` mode. Both modes are capped at 60 seconds of audio per turn. |
| Inference | Server sends `processing`, then `transcript` with `final: true`. |
| Playback | Server sends `reply` with response text, audio metadata, and timings, then sends the WAV in one binary message and closes the socket. |
| Error | Server sends `error` with `code` and `message` for a rejected turn. |

The [HTTP WAV endpoint](phase-6-voice-api.md) remains available for files. In the browser, the WebSocket and HTTP routes share the same local Next.js origin.

## Verified on the Intel Mac

- Chrome sent PCM frames and displayed a live draft before releasing **Space**. Final recognition correctly transcribed “What is the capital of France?” and the local models returned “The capital of France is Paris” with a playable Kokoro WAV. The test microphone used a simulated 48 kHz browser stream.
- Two hands-free turns ended on silence and resumed listening after playback. An isolated Silero check averaged about 0.21 ms per 32 ms frame on the same Mac.
- The Next.js development server also completed click-to-record and two hands-free turns. WebKit uploaded a WAV and played the reply at a narrow viewport. The production build and lint passed. All 50 backend tests passed with the live Qwen check enabled.
