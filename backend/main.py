"""Start the FastAPI voice backend on the local machine."""

from contextlib import asynccontextmanager
import logging

from anyio import to_thread
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from backend.agents.voice_agent import VoiceAgent
from backend.api.conversations import router as conversations_router
from backend.api.voice import router
from backend.api.voice_stream import router as stream_router
from backend.config.settings import PROJECT_ROOT, Settings
from backend.memory.store import ConversationStore
from backend.services.llama import LlamaClient
from backend.services.resources import ResourceMonitor
from backend.voice.tts import TextToSpeech
from backend.voice.vad import MODEL_PATH, SileroVad


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        config = settings or Settings()
        async with (
            LlamaClient(config.llama_port) as llama,
            ConversationStore(config.database_url, PROJECT_ROOT) as conversations,
        ):
            application.state.conversations = conversations
            application.state.resources = ResourceMonitor()
            application.state.vad = None
            application.state.vad_status = "missing"
            if MODEL_PATH.is_file():
                try:
                    application.state.vad = await to_thread.run_sync(SileroVad, MODEL_PATH)
                    application.state.vad_status = "ready"
                except Exception:
                    application.state.vad_status = "unavailable"
                    logging.getLogger(__name__).exception("Silero VAD could not load")
            application.state.voice_agent = VoiceAgent(llama, TextToSpeech(), config.voice_system_prompt, conversations)
            try:
                yield
            finally:
                del application.state.voice_agent

    application = FastAPI(
        title="Local AI Voice Agent",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    application.include_router(router)
    application.include_router(stream_router)
    application.include_router(conversations_router)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    return application


app = create_app()


if __name__ == "__main__":
    settings = Settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    uvicorn.run(
        create_app(settings),
        host=settings.backend_host,
        port=settings.backend_port,
        access_log=False,
        proxy_headers=False,
        ws="websockets-sansio",
        ws_max_size=16_384,
        ws_per_message_deflate=False,
    )
