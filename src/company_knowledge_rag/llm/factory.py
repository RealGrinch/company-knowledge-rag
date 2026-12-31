from __future__ import annotations

from company_knowledge_rag.config import Settings
from company_knowledge_rag.llm.base import LLMError, LLMProvider
from company_knowledge_rag.llm.extractive import ExtractiveProvider
from company_knowledge_rag.llm.gigachat import GigaChatProvider
from company_knowledge_rag.llm.openai_compat import OpenAICompatProvider
from company_knowledge_rag.llm.yandexgpt import YandexGPTProvider


def build_provider(settings: Settings) -> LLMProvider:
    name = settings.llm_provider.lower().strip()
    if name == "extractive":
        return ExtractiveProvider()
    if name == "gigachat":
        return GigaChatProvider(
            credentials=settings.gigachat_credentials,
            scope=settings.gigachat_scope,
            model=settings.gigachat_model,
            base_url=settings.gigachat_base_url,
            auth_url=settings.gigachat_auth_url,
            verify_ssl=settings.gigachat_verify_ssl,
            timeout=settings.request_timeout,
        )
    if name in {"yandexgpt", "yandex"}:
        return YandexGPTProvider(
            folder_id=settings.yandex_folder_id,
            api_key=settings.yandex_api_key,
            iam_token=settings.yandex_iam_token,
            model=settings.yandex_model,
            base_url=settings.yandex_base_url,
            timeout=settings.request_timeout,
        )
    if name in {"openai", "ollama", "vllm", "openai_compat"}:
        return OpenAICompatProvider(
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            timeout=settings.request_timeout,
        )
    raise LLMError(
        "Неизвестный LLM_PROVIDER. Допустимо: extractive, gigachat, yandexgpt, openai."
    )
