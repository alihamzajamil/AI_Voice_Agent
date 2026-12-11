"""Run a voice turn through the three local engines."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from time import perf_counter
from typing import Literal

from anyio import to_thread

from backend.agents.tools import reply_with_tools
from backend.memory.store import ConversationMissing, ConversationStore
from backend.services.llama import ChatMessage, ChatReply, LlamaClient, LlamaStatus
from backend.voice.tts import SpeechAudio, SpeechModelStatus, SpeechSynthesisError, TextToSpeech
from backend.voice.whisper import Transcription, WhisperError, check_installation, transcribe


class VoiceAgentBusy(RuntimeError):
    """A voice turn is already using the local models."""


class VoiceInputError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ModelStatus:
    whisper: Literal["available", "missing"]
    llama: LlamaStatus
    kokoro: SpeechModelStatus
    piper: SpeechModelStatus

    @property
    def ready(self) -> bool:
        return (
            self.whisper == "available"
            and self.llama == "ready"
            and (self.kokoro != "missing" or self.piper != "missing")
        )


@dataclass(frozen=True)
class VoiceTurn:
    content: Transcription | str
    reply: ChatReply
    speech: SpeechAudio
    elapsed_seconds: float
    tools: tuple[str, ...] = ()

    def timings(self) -> dict[str, float]:
        return {
            "transcription": round(self.content.elapsed_seconds * 1000, 1) if isinstance(self.content, Transcription) else 0.0,
            "generation": round(self.reply.elapsed_seconds * 1000, 1),
            "synthesis": round(self.speech.elapsed_seconds * 1000, 1),
            "total": round(self.elapsed_seconds * 1000, 1),
        }


@dataclass(frozen=True)
class TurnTarget:
    conversation_id: str
    turn_id: str


class VoiceAgent:
    """Reuse the language model client and synthesis engines across turns."""

    def __init__(self, llama: LlamaClient, tts: TextToSpeech, system_prompt: str, memory: ConversationStore):
        self._llama = llama
        self._tts = tts
        self._system = ChatMessage(role="system", content=f"{system_prompt}\nUse calculate for arithmetic and get_local_datetime for the current local date or time.")
        self._memory = memory
        self._turn_lock = asyncio.Lock()
        self._recognition_lock = asyncio.Lock()

    @property
    def busy(self) -> bool:
        return self._turn_lock.locked()

    async def model_status(self) -> ModelStatus:
        try:
            check_installation()
        except WhisperError:
            whisper_status = "missing"
        else:
            whisper_status = "available"
        speech_status = self._tts.model_status()
        return ModelStatus(
            whisper=whisper_status,
            llama=await self._llama.health(),
            kokoro=speech_status["kokoro"],
            piper=speech_status["piper"],
        )

    async def preview(self, audio: bytes) -> str | None:
        if self.busy or self._recognition_lock.locked():
            return None
        async with self._recognition_lock:
            result = await transcribe(audio, threads=2, timeout_seconds=10, draft=True)
        return result.text if _has_speech(result.text) else None

    async def respond(
        self, content: bytes | str, *, voice: str, speed: float,
        on_transcription: Callable[[Transcription], Awaitable[None]] | None = None,
        target: TurnTarget | None = None,
        disconnected: asyncio.Event | None = None,
    ) -> VoiceTurn:
        if self.busy:
            raise VoiceAgentBusy("Another voice turn is in progress. Try again when it finishes.")

        async with self._turn_lock:
            started_at = perf_counter()
            messages = [self._system]
            if target:
                messages.extend(await self._context(target.conversation_id))
            if isinstance(content, str):
                message = content.strip()
                if not message:
                    raise VoiceInputError("empty_message", "Enter a message to send.")
                turn_content: Transcription | str = message
            else:
                try:
                    async with self._recognition_lock:
                        transcription = await transcribe(content)
                except ValueError as error:
                    raise VoiceInputError("invalid_audio", str(error)) from error
                if not _has_speech(transcription.text):
                    raise VoiceInputError("no_speech", "No speech was recognized. Try a new recording.")
                if on_transcription is not None:
                    await on_transcription(transcription)
                message = transcription.text
                turn_content = transcription

            _check_connection(disconnected)
            messages.append(ChatMessage(role="user", content=message))
            reply, tools = await reply_with_tools(self._llama, messages)
            _check_connection(disconnected)
            try:
                speech = await to_thread.run_sync(
                    partial(self._tts.synthesize, reply.text, voice=voice, speed=speed)
                )
            except ValueError as error:
                raise SpeechSynthesisError("The model reply could not be sent to speech synthesis.") from error

            _check_connection(disconnected)
            turn = VoiceTurn(turn_content, reply, speech, perf_counter() - started_at, tools)
            if target:
                try:
                    await self._memory.append(target.conversation_id, target.turn_id, message,
                                              reply.text, turn.timings(), list(tools))
                except ConversationMissing as error:
                    raise VoiceInputError("conversation_missing", "This conversation was removed.") from error
            return turn

    async def _context(self, conversation_id: str) -> list[ChatMessage]:
        try:
            turns = await self._memory.turns(conversation_id, recent=True)
        except ConversationMissing as error:
            raise VoiceInputError("conversation_missing", "This conversation was removed.") from error
        context = []
        remaining_bytes = 2800
        for turn in reversed(turns):
            remaining_bytes -= len(turn.transcript.encode()) + len(turn.reply.encode())
            if remaining_bytes < 0:
                break
            context[0:0] = [ChatMessage(role="user", content=turn.transcript), ChatMessage(role="assistant", content=turn.reply)]
        return context


def _check_connection(disconnected: asyncio.Event | None) -> None:
    if disconnected and disconnected.is_set():
        raise VoiceInputError("interrupted", "The voice stream ended.")


def _has_speech(text: str) -> bool:
    return text.strip().casefold() not in {"", "[blank_audio]", "[silence]", "(silence)"}
