"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for FactoryPilot AI (database-free MVP phase)."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "FactoryPilot AI"
    app_env: str = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"
    storage_mode: str = "in_memory"

    # Security
    secret_key: str = Field(default="dev-only-insecure-secret-change-me")
    access_token_expire_minutes: int = 60
    demo_user_password: str = Field(default="factorypilot-demo")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Audio storage (temporary local storage for uploaded voice clips)
    audio_storage_dir: str = "./data/audio"
    max_audio_upload_mb: int = 15
    max_audio_duration_seconds: int = 30
    audio_retention_days: int = 30

    # Sarvam AI (wired in AI integration milestone)
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_llm_model: str = "sarvam-105b"
    sarvam_llm_conversations_model: str = "sarvam-105b-conversations"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_vision_model: str = "sarvam-vision-v1"
    sarvam_embedding_model: str = "embeddinggemma-2"
    sarvam_translate_model: str = "mayura:v1"
    sarvam_prism_model: str = "sarvam-prism"
    sarvam_request_timeout_seconds: float = 30.0
    sarvam_max_retries: int = 2

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key.strip())

    def ensure_local_dirs(self) -> None:
        target = (
            Path("/tmp/factorypilot-audio")
            if os.environ.get("VERCEL")
            else Path(self.audio_storage_dir)
        )
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


@lru_cache
def get_settings() -> Settings:
    return Settings()
