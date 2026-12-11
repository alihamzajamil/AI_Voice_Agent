# Phase 7 · Browser voice console

The [Phase 8 guide](phase-8-realtime-audio.md) describes the current microphone path and hands-free mode.
The [Phase 9 guide](phase-9-memory-tools.md) covers saved conversations and the current playback controls.

Local Voice connects a Next.js interface to the FastAPI voice endpoint. Web Audio captures microphone input and converts it to mono 16 kHz, 16-bit PCM WAV. The console sends the completed recording to FastAPI, then displays the transcript and reply and plays the synthesized audio.

## Run on your Mac

Install the application dependencies and local models using the [setup instructions](../README.md). From the project root, run the first two commands in separate terminals.

```sh
bash scripts/start-llama.sh
```

```sh
backend/.venv/bin/python -m backend.main
```

In a third terminal, start the frontend.

```sh
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000` in a browser that supports AudioWorklet. The **Models ready** control shows the status of all four local engines. For a custom API port, export the same `BACKEND_PORT` for FastAPI and Next.js. A production build needs that value when running `npm run build`.

## Record or upload a turn

- Click the microphone to record and click the square to send. On a keyboard, hold **Space** outside a form control to record, then release to send. Allow microphone access when your browser asks.
- **Upload WAV** accepts mono 16 kHz, 16-bit PCM clips up to 60 seconds. To try the app without a microphone, use `.local/src/whisper.cpp-1.9.6/samples/jfk.wav` from the Whisper installation.
- Select the voice and speed before recording or uploading. When a reply arrives, use **Play** or **Pause** to control it. Open the response time to see the recognition, generation, and synthesis timings.
- Start or switch conversations in the sidebar. The browser keeps transcripts and reply audio in the current tab. The color theme is saved in the browser.

Each completed clip is an independent request to the [Phase 6 API](phase-6-voice-api.md). All voice traffic stays on loopback. Next.js uses same-origin rewrites for the two voice API routes and disables Next.js telemetry in the project scripts. See the [Next.js rewrite documentation](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites) and [telemetry settings](https://nextjs.org/telemetry).

## Check the frontend

Run these commands from `frontend/`.

```sh
npm run lint
npm run build
```

For a browser smoke test, upload the Whisper sample and confirm that the transcript, reply, and playable audio appear. Record another turn using the microphone, then try a new conversation and switch back to verify session history. Use a narrow browser window to check that the conversations drawer and voice controls fit.

## Verified on the Intel Mac

- Chrome exercised desktop and 390 px touch layouts, voice and speed selection, WAV upload, reply playback and pause, timing details, theme persistence, and switching between conversations. Click and Space recording used a simulated 48 kHz MediaStream. The live waveform updated, each recording reached FastAPI as a valid WAV, and the audio track ended after capture.
- With “What is the capital of France?” as input, Whisper transcribed the question, Qwen answered “The capital of France is Paris,” and Kokoro returned playable speech. The API reported 6.50 seconds for the first upload and 2.92 and 2.78 seconds for subsequent recorded turns.
- Chrome showed the offline API state, recovered when the services started, and handled a malformed WAV and simulated microphone permission denial. WebKit verified upload, transcript rendering, and reply playback. Browser requests in both engines stayed on loopback.
- `npm run lint`, `npm run build`, and the development server smoke test passed. All 42 backend tests passed with the live Qwen test enabled.
