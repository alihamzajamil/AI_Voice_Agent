"""HTTP routes for recorded audio and typed messages with spoken replies."""

from base64 import b64encode
import json
import logging
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from starlette.requests import ClientDisconnect

from backend.agents.voice_agent import ModelStatus, TurnTarget, VoiceAgent, VoiceAgentBusy, VoiceInputError, VoiceTurn
from backend.api.local import require_local
from backend.services.llama import LlamaError
from backend.voice.tts import DEFAULT_VOICE, KOKORO_VOICES, Engine, SpeechSynthesisError
from backend.voice.whisper import MAX_WAV_BYTES, WhisperError


router = APIRouter(prefix="/api", dependencies=[Depends(require_local)])
logger = logging.getLogger(__name__)
WAV_MEDIA_TYPE = "audio/wav"


class VoiceOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice: str = Field(default=DEFAULT_VOICE, json_schema_extra={"enum": list(KOKORO_VOICES)})
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    conversation_id: UUID | None = None

    @field_validator("voice")
    @classmethod
    def validate_voice(cls, voice: str) -> str:
        if voice not in KOKORO_VOICES:
            raise ValueError(f"Choose one of: {', '.join(KOKORO_VOICES)}")
        return voice


class TextMessage(VoiceOptions):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


class ReplyAudioDetails(BaseModel):
    content_type: Literal["audio/wav"] = WAV_MEDIA_TYPE
    engine: Engine
    voice: str
    sample_rate: int
    duration_seconds: float


class ReplyAudio(ReplyAudioDetails):
    data_base64: str


class TurnLatency(BaseModel):
    transcription: float
    generation: float
    synthesis: float
    total: float


class VoiceResult(BaseModel):
    turn_id: str
    transcript: str
    language: str
    reply: str
    completion_tokens: int
    audio: ReplyAudioDetails
    latency_ms: TurnLatency
    tools: tuple[str, ...] = ()


class VoiceResponse(VoiceResult):
    audio: ReplyAudio


class Resources(BaseModel):
    cpu_percent: float | None
    ram_used_bytes: int
    ram_total_bytes: int


class HealthResponse(BaseModel):
    status: Literal["ready", "unavailable"]
    busy: bool
    models: ModelStatus
    vad: Literal["ready", "missing", "unavailable"]
    resources: Resources


def get_voice_agent(request: Request) -> VoiceAgent:
    return request.app.state.voice_agent


@router.get("/health", responses={503: {"model": HealthResponse}})
async def health(
    request: Request, response: Response, agent: Annotated[VoiceAgent, Depends(get_voice_agent)]
) -> HealthResponse:
    models = await agent.model_status()
    response.status_code = 200 if models.ready else 503
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(
        status="ready" if models.ready else "unavailable", busy=agent.busy, models=models,
        vad=request.app.state.vad_status,
        resources=Resources(**request.app.state.resources.snapshot()),
    )


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code, detail={"code": code, "message": message})


async def _read_audio(request: Request) -> bytes:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in (WAV_MEDIA_TYPE, "audio/x-wav"):
        raise _error(415, "unsupported_media_type", "Send the WAV file with Content-Type: audio/wav.")

    too_large = f"Keep the WAV file at or below {MAX_WAV_BYTES} bytes."
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            length = int(content_length)
        except ValueError as error:
            raise _error(400, "invalid_content_length", "Content-Length must be a byte count.") from error
        if length < 0:
            raise _error(400, "invalid_content_length", "Content-Length cannot be negative.")
        if length > MAX_WAV_BYTES:
            raise _error(413, "audio_too_large", too_large)

    audio = bytearray()
    try:
        async for chunk in request.stream():
            if len(audio) + len(chunk) > MAX_WAV_BYTES:
                raise _error(413, "audio_too_large", too_large)
            audio.extend(chunk)
    except ClientDisconnect as error:
        raise _error(400, "incomplete_audio", "The WAV upload ended early.") from error
    if not audio:
        raise _error(422, "invalid_audio", "Send a WAV recording in the request body.")
    return bytes(audio)


def _engine_error(turn_id: str, stage: str, message: str) -> HTTPException:
    logger.warning(json.dumps({"event": "voice_turn_failed", "turn_id": turn_id, "stage": stage}))
    return _error(503, f"{stage}_unavailable", message)


VOICE_ERRORS = (VoiceInputError, VoiceAgentBusy, WhisperError, LlamaError, SpeechSynthesisError)


def turn_error(turn_id: str, error: Exception) -> HTTPException:
    if isinstance(error, VoiceInputError):
        return _error(404 if error.code == "conversation_missing" else 422, error.code, str(error))
    if isinstance(error, VoiceAgentBusy):
        return _error(429, "turn_in_progress", str(error))
    if isinstance(error, WhisperError):
        return _engine_error(turn_id, "whisper", "Whisper failed. Check the local speech recognition setup.")
    if isinstance(error, LlamaError):
        return _engine_error(turn_id, "llama", str(error))
    return _engine_error(turn_id, "tts", str(error))


@router.post(
    "/voice",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {WAV_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
async def voice(
    request: Request,
    response: Response,
    options: Annotated[VoiceOptions, Query()],
    agent: Annotated[VoiceAgent, Depends(get_voice_agent)],
) -> VoiceResponse:
    return await _spoken_reply(await _read_audio(request), response, options, agent)


@router.post("/text")
async def text(
    options: TextMessage,
    response: Response,
    agent: Annotated[VoiceAgent, Depends(get_voice_agent)],
) -> VoiceResponse:
    return await _spoken_reply(options.message, response, options, agent)


async def _spoken_reply(
    content: bytes | str, response: Response, options: VoiceOptions, agent: VoiceAgent,
) -> VoiceResponse:
    turn_id = uuid4().hex
    target = TurnTarget(str(options.conversation_id), turn_id) if options.conversation_id else None
    try:
        turn = await agent.respond(content, voice=options.voice, speed=options.speed, target=target)
    except VOICE_ERRORS as error:
        raise turn_error(turn_id, error) from error

    result = describe_turn(turn_id, turn)
    response.headers["Cache-Control"] = "no-store"
    return VoiceResponse(
        **result.model_dump(exclude={"audio"}),
        audio=ReplyAudio(**result.audio.model_dump(), data_base64=b64encode(turn.speech.wav).decode("ascii")),
    )


def describe_turn(turn_id: str, turn: VoiceTurn) -> VoiceResult:
    timings = TurnLatency(**turn.timings())
    logger.info(json.dumps({
        "event": "voice_turn_completed",
        "turn_id": turn_id,
        "engine": turn.speech.engine,
        "latency_ms": timings.model_dump(),
        "tools": turn.tools,
    }))
    return VoiceResult(
        turn_id=turn_id,
        transcript=turn.content if isinstance(turn.content, str) else turn.content.text,
        language="und" if isinstance(turn.content, str) else turn.content.language,
        reply=turn.reply.text,
        completion_tokens=turn.reply.completion_tokens,
        audio=ReplyAudioDetails(
            engine=turn.speech.engine,
            voice=turn.speech.voice,
            sample_rate=turn.speech.sample_rate,
            duration_seconds=turn.speech.audio_seconds,
        ),
        latency_ms=timings,
        tools=turn.tools,
    )
