import logging
import sys
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    """Settings read from environment variables or a local .env file."""

    database_url: str = "postgresql://postgres:postgres@localhost:5432/ai_prototype"

    # Any OpenAI-compatible endpoint. The default is a local Ollama server.
    openai_api_base: str = "http://localhost:11434/v1"
    openai_api_key: str = "ollama"
    target_model: str = "qwen3.5:latest"
    llm_timeout_seconds: float = 120.0
    # Optional. Sent as `reasoning_effort` when set; "none" turns thinking off
    # on Ollama reasoning models. Leave empty for endpoints that reject it.
    reasoning_effort: str = ""
    max_retries: int = 3

    # Upper bound for the EXPLAIN planning step.
    statement_timeout_ms: int = 5000

    app_host: str = "127.0.0.1"
    app_port: int = 8001
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache()
def load_config() -> AppConfig:
    return AppConfig()


def setup_logger():
    config = load_config()
    level = getattr(logging, config.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(module)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


setup_logger()
logger = logging.getLogger("pg_ai_query")
