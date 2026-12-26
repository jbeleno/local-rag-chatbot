"""Settings read from environment variables or the ``.env`` at the root of the repo."""

from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND = Path(__file__).resolve().parents[2]
_REPO = _BACKEND.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # A .env in the working directory overrides the one at the root
        env_file=(_REPO / ".env", ".env"),
        env_nested_delimiter="__",
        extra="ignore",
    )

    # Ollama
    llm_model: str = "qwen2.5:7b"
    ollama_base_url: str = "http://localhost:11434"
    llm_temperature: float = 0.2
    llm_top_p: float = 0.9
    llm_max_tokens: int = Field(default=800, gt=0)
    llm_num_ctx: int = Field(default=8192, gt=0)
    llm_keep_alive: str = "30m"

    # The other providers, for servers without a keychain: PROVIDER_KEYS__DEEPSEEK=…
    provider_keys: dict[str, SecretStr] = {}
    provider_urls: dict[str, str] = {}
    # It includes what a model writes to itself while it reasons
    provider_max_tokens: int = Field(default=8000, gt=0)

    # Search
    enable_reranking: bool = True
    chunk_size: int = Field(default=800, ge=200, le=4000)
    top_k_results: int = Field(default=5, ge=1, le=20)
    search_candidates: int = Field(default=12, ge=1, le=100)
    min_relevance: float = Field(default=0.06, ge=0, le=1)

    # Web search, only in hybrid mode
    web_search_enabled: bool = True
    web_search_max_results: int = Field(default=4, ge=1, le=20)

    # Storage. Relative paths start at backend/
    documents_dir: Path = _REPO / "data" / "documents"
    memory_db_path: Path = _REPO / "data" / "memory.db"
    chroma_persist_dir: Path = _REPO / "data" / "chroma_db"
    database_url_setting: str | None = Field(default=None, validation_alias="DATABASE_URL")
    max_upload_mb: int = Field(default=50, gt=0)

    # Conversation
    memory_enabled: bool = True
    max_history_length: int = Field(default=4, ge=0)

    # Names this server answers to. Add yours to open it from another device
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "[::1]"]

    api_title: str = "Local RAG Chatbot"
    api_version: str = "2.0.0"

    @model_validator(mode="after")
    def _anchor_paths(self) -> Self:
        for name in ("documents_dir", "memory_db_path", "chroma_persist_dir"):
            setattr(self, name, (_BACKEND / getattr(self, name)).resolve())
        return self

    @property
    def database_url(self) -> str:
        return self.database_url_setting or f"sqlite:///{self.memory_db_path}"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
