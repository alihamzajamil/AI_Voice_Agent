"""WebSocket audio transport for one manual or hands-free voice turn."""

import asyncio
from contextlib import suppress
import json
import logging
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from backend.agents.voice_agent import TurnTarget, VoiceAgent, VoiceInputError
from backend.api.local import local_headers
from backend.api.voice import VOICE_ERRORS, VoiceOptions, describe_turn, turn_error
from backend.voice.stream import (
    MAX_PACKET_BYTES, PREVIEW_INTERVAL_BYTES, PREVIEW_MIN_BYTES, PREVIEW_WINDOW_BYTES, Utterance, pcm_wav,
)
from backend.voice.vad import FRAME_BYTES
from backend.voice.whisper import Transcription, WhisperError


router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


class StreamStart(VoiceOptions):
    type: Literal["start"]
    mode: Literal["manual", "hands_free"]


async def collect_audio(websocket: WebSocket, agent: VoiceAgent, utterance: Utterance, *, hands_free: bool) -> bytes:
    next_preview = PREVIEW_MIN_BYTES
    preview_task: asyncio.Task[None] | None = None
    last_preview = ""
    speech_started = False

    async def preview(wav: bytes) -> None:
        nonlocal last_preview
        try:
            text = await agent.preview(wav)
        except WhisperError:
            return  # A draft must not prevent final recognition.
        if text and text != last_preview:
            last_preview = text
            await websocket.send_json({"type": "transcript", "text": text, "final": False})

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(message["code"])
            command = message.get("text")
            if command is not None:
                with suppress(json.JSONDecodeError):
                    if len(command) <= 256 and json.loads(command) == {"type": "end"}:
                        break
            packet = message.get("bytes")
            if not packet or len(packet) > MAX_PACKET_BYTES or len(packet) % FRAME_BYTES:
                raise VoiceInputError("invalid_frame", "Send 1 to 4 complete PCM frames or end the recording.")
            if utterance.append(packet):
                break
            if hands_free and utterance.pcm and not speech_started:
                speech_started = True
                await websocket.send_json({"type": "speech_started"})
            if len(utterance.pcm) >= next_preview and (preview_task is None or preview_task.done()):
                if preview_task is not None:
                    preview_task.result()
                next_preview = len(utterance.pcm) + PREVIEW_INTERVAL_BYTES
                preview_task = asyncio.create_task(preview(pcm_wav(utterance.pcm[-PREVIEW_WINDOW_BYTES:])))
    finally:
        if preview_task is not None:
            preview_task.cancel()
            with suppress(asyncio.CancelledError, WebSocketDisconnect):
                await preview_task

    if not utterance.pcm:
        raise VoiceInputError("no_speech", "No speech was captured. Try a new recording.")
    return pcm_wav(utterance.pcm)


@router.websocket("/voice/stream")
async def voice_stream(websocket: WebSocket) -> None:
    if not local_headers(websocket.headers):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    agent = websocket.app.state.voice_agent
    turn_id = uuid4().hex
    disconnected = asyncio.Event()
    try:
        try:
            start = StreamStart.model_validate_json(await asyncio.wait_for(websocket.receive_text(), 8))
        except (TimeoutError, KeyError, ValidationError) as error:
            raise VoiceInputError("invalid_start", "Start the stream with a valid mode, voice, and speed.") from error

        vad = websocket.app.state.vad
        if start.mode == "hands_free" and vad is None:
            raise VoiceInputError("vad_unavailable", "Install Silero VAD and restart FastAPI to use hands-free mode.")
        detector = vad.stream().probability if start.mode == "hands_free" else None
        await websocket.send_json({"type": "ready"})
        audio = await collect_audio(websocket, agent, Utterance(detector), hands_free=start.mode == "hands_free")
        await websocket.send_json({"type": "processing"})

        async def send_transcript(result: Transcription) -> None:
            await websocket.send_json({"type": "transcript", "text": result.text, "final": True})

        async def watch_disconnect():
            while (await websocket.receive())["type"] != "websocket.disconnect":
                pass
            disconnected.set()

        connection = asyncio.create_task(watch_disconnect())
        target = TurnTarget(str(start.conversation_id), turn_id) if start.conversation_id else None
        try:
            turn = await agent.respond(audio, voice=start.voice, speed=start.speed, on_transcription=send_transcript,
                                       target=target, disconnected=disconnected)
        finally:
            connection.cancel()
            with suppress(asyncio.CancelledError):
                await connection
        if disconnected.is_set():
            return
        await websocket.send_json({"type": "reply", **describe_turn(turn_id, turn).model_dump()})
        await websocket.send_bytes(turn.speech.wav)
        await websocket.close()
    except WebSocketDisconnect:
        return
    except VOICE_ERRORS as error:
        if disconnected.is_set():
            return
        with suppress(WebSocketDisconnect):
            await websocket.send_json({"type": "error", **turn_error(turn_id, error).detail})
            await websocket.close()
    except Exception:
        logger.exception("Voice stream failed (%s)", turn_id)
        with suppress(WebSocketDisconnect):
            await websocket.send_json({"type": "error", "code": "stream_failed", "message": "The voice stream failed. Check the FastAPI terminal."})
            await websocket.close(code=1011)
