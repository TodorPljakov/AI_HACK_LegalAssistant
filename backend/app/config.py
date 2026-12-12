from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_base_url: str = "https://litellm.vezilka.ai/v1"
    openai_api_key: str = ""
    llm_model: str = "qwen4-12"

    embedding_base_url: str = "https://litellm.vezilka.ai/v1"
    embedding_api_key: str = ""
    embedding_model: str = "qwen3-embedding-0.6b"

    corpus_dir: str = str(ROOT_DIR / "data" / "legal_corpus")
    uploads_dir: str = str(ROOT_DIR / "data" / "uploads")
    index_cache_path: str = str(ROOT_DIR / "data" / ".index_cache.json")
    top_k_results: int = 6
    app_title: str = "Право на дофат"

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if not path.is_absolute():
            path = (Path(__file__).resolve().parents[1] / path).resolve()
        return path

    @property
    def resolved_corpus_dir(self) -> Path:
        return self.resolve_path(self.corpus_dir)

    @property
    def resolved_uploads_dir(self) -> Path:
        return self.resolve_path(self.uploads_dir)

    @property
    def resolved_index_cache_path(self) -> Path:
        return self.resolve_path(self.index_cache_path)

    def is_llm_configured(self) -> bool:
        key = self.openai_api_key.strip()
        return bool(key) and key != "your-vezilka-or-openai-api-key"

    def effective_embedding_base_url(self) -> str:
        return (self.embedding_base_url or self.openai_base_url).strip()

    def effective_embedding_api_key(self) -> str:
        return (self.embedding_api_key or self.openai_api_key).strip()

    def is_embedding_configured(self) -> bool:
        model = self.embedding_model.strip()
        key = self.effective_embedding_api_key()
        return bool(model) and bool(key) and key != "your-vezilka-or-openai-api-key"


settings = Settings()
