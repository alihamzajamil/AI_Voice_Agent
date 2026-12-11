"""Configuration for the local API."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.services.llama import DEFAULT_PORT, SYSTEM_PROMPT


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        str_strip_whitespace=True,
    )

    backend_host: Literal["127.0.0.1", "localhost"] = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    llama_port: int = Field(default=DEFAULT_PORT, ge=1, le=65535)
    database_url: str = "sqlite+aiosqlite:///./data/voice_agent.db"
    voice_system_prompt: str = Field(
        default=f"{SYSTEM_PROMPT} Use plain text suitable for speaking.",
        min_length=1,
        max_length=1000,
    )
