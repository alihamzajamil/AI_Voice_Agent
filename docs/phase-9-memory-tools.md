# Phase 9 · Memory, tools, interruption, and monitoring

## Start the local stack

Run `bash scripts/start-llama.sh` from the project root. The script enables the Qwen chat template for native function calls and uses a 4,096-token context. Then start FastAPI and Next.js using the [browser setup](../README.md#browser-voice-console). FastAPI uses the installed SQLAlchemy, aiosqlite, and psutil packages.

## Saved conversations

FastAPI creates `data/voice_agent.db` on first startup. Set `DATABASE_URL` to another local `sqlite+aiosqlite:///` path to choose a different file. Relative paths resolve from the project root.

The sidebar opens saved conversations after reload or restart. A conversation is created when its first turn starts. Completed turns save the transcript, reply, response timings, and tool names. Audio is kept in the current browser tab for playback. The model receives up to six recent turn pairs from the selected conversation, subject to a 2,800-byte history budget.

Use **Delete conversation** to remove a conversation and its saved turns. The HTTP voice and WebSocket endpoints accept an optional `conversation_id` from `POST /api/conversations`. Requests without a conversation ID process each turn independently. `GET /api/conversations` lists conversations, and `GET /api/conversations/{id}` reads the saved turns.

## Local tools

Try “What is 137 times 29?” or “What time is it?” Qwen can call `calculate` for two numbers or `get_local_datetime` for the Mac’s local date and time. FastAPI validates the call, runs the selected function in process, and gives the result back to Qwen before synthesizing the response. A turn can use one round of up to two calls. Open its response timing to see the tools it used.

## Interrupt playback and monitor resources

In hands-free mode, the microphone listens during reply playback. When Silero detects new speech, the browser pauses the reply and sends the new utterance after you pause. The recording includes a short lead-in so the beginning of the interruption reaches Whisper.

Open **Models ready** to see engine readiness, Mac-wide CPU utilization, and RAM in use. The CPU reading uses the time between samples. Expand a reply time for transcription, generation, synthesis, and tool details.

## Verified on the Intel Mac

- Chrome paused a 1.88-second reply at 0.76 seconds when a simulated microphone stream began a new utterance. The next reply remembered a name from the previous turn in the same conversation.
- The transcript survived both a FastAPI restart and a browser reload. A separate calculator conversation returned 3,973 for 137 × 29, and deleting it left the first conversation intact. Chrome rendered live Mac CPU and RAM readings.
- The production build, lint, and all 57 backend tests passed. The backend suite used the live Qwen server to verify both the calculator and local clock.
