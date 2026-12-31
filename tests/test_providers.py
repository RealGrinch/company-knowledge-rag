import json

import httpx
import pytest

from company_knowledge_rag.config import Settings
from company_knowledge_rag.llm.base import LLMError
from company_knowledge_rag.llm.factory import build_provider
from company_knowledge_rag.llm.gigachat import GigaChatProvider
from company_knowledge_rag.llm.openai_compat import OpenAICompatProvider
from company_knowledge_rag.llm.yandexgpt import YandexGPTProvider


def test_factory_extractive(settings: Settings) -> None:
    provider = build_provider(settings)
    assert provider.name == "extractive"


def test_factory_unknown_provider(settings: Settings) -> None:
    settings.llm_provider = "openai-cloud"
    with pytest.raises(LLMError):
        build_provider(settings)


def test_openai_compat_provider() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        payload = json.loads(request.content)
        assert payload["messages"][0]["role"] == "system"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Ответ из локальной модели [1]"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://llm.test")
    provider = OpenAICompatProvider(
        base_url="http://llm.test/v1",
        model="llama3.1",
        api_key="ollama",
        client=client,
    )
    assert "локальной модели" in provider.complete("sys", "вопрос")


def test_gigachat_provider_oauth_and_chat() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth"):
            assert request.headers["Authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "tok", "expires_at": 9_999_999_999_000})
        assert request.headers["Authorization"] == "Bearer tok"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Ответ GigaChat [1]"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GigaChatProvider(
        credentials="Zg==",
        base_url="https://api.giga.chat/v1",
        auth_url="https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        client=client,
    )
    assert provider.complete("sys", "вопрос") == "Ответ GigaChat [1]"


def test_yandexgpt_provider() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Api-Key test-key"
        payload = json.loads(request.content)
        assert payload["modelUri"] == "gpt://folder/yandexgpt-lite/latest"
        return httpx.Response(
            200,
            json={"result": {"alternatives": [{"message": {"text": "Ответ YandexGPT [1]"}}]}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = YandexGPTProvider(
        folder_id="folder",
        api_key="test-key",
        client=client,
    )
    assert provider.complete("sys", "вопрос") == "Ответ YandexGPT [1]"
