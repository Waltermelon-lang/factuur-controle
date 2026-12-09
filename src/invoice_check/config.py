"""Runtime configuration, read from environment variables (or a .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Shipped inside the package, so a plain `pip install .` works from any directory.
DATA_DIR = Path(__file__).resolve().parent / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Language model (ADR-0004). Off by default: the service is fully usable without one.
    llm_enabled: bool = False
    llm_provider: str = "ollama"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen3:4b"
    llm_api_key: str = ""
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    # Unknown words checked per invoice. Bounds the work per request (a word with no close
    # dictionary match costs ~0.5 s to search) and the size of the model call; above it the
    # invoice gets TOO_MANY_UNKNOWN_WORDS (review) instead of a partial check passing silently.
    max_typo_candidates: int = Field(default=25, ge=1)
    # Distinct words looked up per invoice. A lookup can cost a few milliseconds (compound
    # splitting), so this bounds the worst case to about 3 s; above it the invoice gets
    # TEXT_TOO_LONG_TO_CHECK (review). Real invoices use a few hundred distinct words.
    max_checked_words: int = Field(default=1000, ge=1)
    # Sent as `reasoning_effort` when set. "none" turns off Qwen3's thinking mode in
    # Ollama: 605 instead of 5,413 output tokens, 6 s instead of 37 s for 16 words.
    # Leave empty for providers or models that do not accept the parameter.
    llm_reasoning_effort: str | None = "none"

    data_dir: Path = DATA_DIR


@lru_cache
def get_settings() -> Settings:
    return Settings()
