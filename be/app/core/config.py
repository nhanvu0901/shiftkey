import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import ConfigurationError


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEMO_NOW = "2026-10-23T09:00:00-03:00"
CacheMode = Literal["readwrite", "readonly", "off"]


class Settings(BaseModel):
    api_key: str = Field(default="", repr=False)
    cache_mode: CacheMode = "readwrite"
    cache_dir: Path = PROJECT_ROOT / "var" / "cache"
    jev_model: str = "perplexity/pplx-decider-flash-v1.3:free"
    chat_model: str = "nvidia/nemotron-3-ultra-550b-a55b:free"
    confidence_min: float = Field(default=0.60, ge=0, le=1)
    request_timeout: float = Field(default=60, gt=0)


def get_settings() -> Settings:
    try:
        load_dotenv(PROJECT_ROOT / ".env")
        cache_dir = Path(os.getenv("CACHE_DIR", str(PROJECT_ROOT / "var" / "cache")))
        if not cache_dir.is_absolute():
            cache_dir = PROJECT_ROOT / cache_dir
        return Settings(
            api_key=os.getenv("OPENROUTER_API_KEY", ""),
            cache_mode=os.getenv("CACHE_MODE", "readwrite"),
            cache_dir=cache_dir,
            jev_model=os.getenv("JEV_MODEL", "perplexity/pplx-decider-flash-v1.3:free"),
            chat_model=os.getenv("CHAT_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"),
        )
    except (ValidationError, OSError):
        raise ConfigurationError("Invalid application configuration. Check .env and set CACHE_MODE to readwrite, readonly or off.") from None
