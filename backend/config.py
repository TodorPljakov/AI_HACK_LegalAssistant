"""Application configuration loaded from environment variables and optional .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> None:
    """Load key=value pairs from .env into os.environ if not already set."""
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_path, override=False)
        return
    except ImportError:
        pass

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_file(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    """Runtime settings for retrieval, LLM generation, and the API server."""

    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float

    embedding_base_url: str
    embedding_api_key: str
    embedding_model: str

    data_processed_path: Path
    top_k: int
    min_retrieval_score: float

    host: str
    port: int
    llm_disable_thinking: bool = False

    @property
    def llm_configured(self) -> bool:
        """Return True when a real API key (or local unauthenticated endpoint) is configured."""
        key = self.llm_api_key.strip()
        return bool(key and key != "your-api-key-here")

    @property
    def embeddings_configured(self) -> bool:
        """Return True when an embedding model is configured."""
        return bool(self.embedding_model.strip())


def get_settings() -> Settings:
    """Build a Settings object from current environment variables."""
    raw_data_path = os.getenv("DATA_PROCESSED_PATH", "data/processed/laws.jsonl")
    data_path = Path(raw_data_path)
    if not data_path.is_absolute():
        data_path = PROJECT_ROOT / data_path

    llm_base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    llm_api_key = os.getenv("LLM_API_KEY", "")

    embedding_base_url = os.getenv("EMBEDDING_BASE_URL", "").strip().rstrip("/") or llm_base_url
    embedding_api_key = os.getenv("EMBEDDING_API_KEY", "").strip() or llm_api_key

    disable_thinking_raw = os.getenv("LLM_DISABLE_THINKING", "").strip().lower()
    llm_disable_thinking = disable_thinking_raw in {"1", "true", "yes", "on"}

    return Settings(
        llm_base_url=llm_base_url,
        llm_api_key=llm_api_key,
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
        llm_disable_thinking=llm_disable_thinking,
        embedding_base_url=embedding_base_url,
        embedding_api_key=embedding_api_key,
        embedding_model=os.getenv("EMBEDDING_MODEL", "").strip(),
        data_processed_path=data_path,
        top_k=int(os.getenv("TOP_K", "5")),
        min_retrieval_score=float(os.getenv("MIN_RETRIEVAL_SCORE", "0.15")),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
    )
