from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_provider: str = "extractive"
    embedding_backend: str = "auto"
    embedding_model: str = "intfloat/multilingual-e5-small"
    parser_backend: str = "auto"
    retrieval_top_k: int = 4
    retrieval_candidates: int = 12
    rerank: bool = True
    min_answer_coverage: float = 0.34
    data_dir: Path = Path("data/samples")
    storage_dir: Path = Path("storage")

    gigachat_credentials: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat"
    gigachat_base_url: str = "https://api.giga.chat/v1"
    gigachat_auth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    gigachat_verify_ssl: bool = True

    yandex_api_key: str = ""
    yandex_iam_token: str = ""
    yandex_folder_id: str = ""
    yandex_model: str = "yandexgpt-lite/latest"
    yandex_base_url: str = "https://ai.api.cloud.yandex.net/foundationModels/v1/completion"

    openai_base_url: str = "http://127.0.0.1:11434/v1"
    openai_api_key: str = ""
    openai_model: str = "llama3.1"

    telegram_bot_token: str = ""
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    request_timeout: float = Field(default=60.0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings() -> None:
    get_settings.cache_clear()
