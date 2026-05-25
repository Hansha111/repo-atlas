from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RepoAtlas"
    app_version: str = "0.1.0"
    data_dir: Path = Path(".repoatlas")
    max_file_bytes: int = 1_000_000
    supported_extensions: tuple[str, ...] = (
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".java",
        ".go",
        ".rs",
        ".cpp",
        ".c",
        ".h",
        ".hpp",
    )
    ignored_dirs: tuple[str, ...] = (
        ".git",
        "node_modules",
        "dist",
        "build",
        "vendor",
        "venv",
        ".venv",
        "__pycache__",
    )
    fallback_chunk_lines: int = 120
    embedding_model: str = "repoatlas-hash-v1"
    embedding_dimensions: int = 64
    query_default_top_k: int = 5
    query_vector_top_k: int = 8
    query_keyword_top_k: int = 8
    query_context_char_budget: int = 4000
    query_low_confidence_threshold: float = 0.2
    answer_timeout_ms: int = 3000
    cache_enabled: bool = True
    cache_ttl_seconds: int = 300
    error_budget_max_fail_rate: float = 0.05
    query_p95_target_ms: int = 5000
    retrieval_p95_target_ms: int = 1500
    llm_provider: str = "huggingface"
    hf_model_id: str = "mistralai/Mistral-7B-Instruct-v0.3"
    hf_api_token: str | None = None
    llm_temperature: float = 0.2
    llm_max_new_tokens: int = 512
    chat_memory_window: int = 4

    model_config = SettingsConfigDict(env_prefix="REPOATLAS_", env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
