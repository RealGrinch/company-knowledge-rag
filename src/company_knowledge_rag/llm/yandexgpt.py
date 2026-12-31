from __future__ import annotations

import httpx

from company_knowledge_rag.llm.base import LLMError


class YandexGPTProvider:
    name = "yandexgpt"

    def __init__(
        self,
        folder_id: str,
        api_key: str = "",
        iam_token: str = "",
        model: str = "yandexgpt-lite/latest",
        base_url: str = "https://ai.api.cloud.yandex.net/foundationModels/v1/completion",
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not folder_id:
            raise LLMError("Для YandexGPT задайте YANDEX_FOLDER_ID")
        if not api_key and not iam_token:
            raise LLMError("Для YandexGPT задайте YANDEX_API_KEY или YANDEX_IAM_TOKEN")
        self.folder_id = folder_id
        self.api_key = api_key
        self.iam_token = iam_token
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        self._client = client

    def complete(self, system: str, user: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self.iam_token:
            headers["Authorization"] = f"Bearer {self.iam_token}"
        else:
            headers["Authorization"] = f"Api-Key {self.api_key}"
        payload = {
            "modelUri": f"gpt://{self.folder_id}/{self.model}",
            "completionOptions": {"stream": False, "temperature": 0.1, "maxTokens": 1200},
            "messages": [
                {"role": "system", "text": system},
                {"role": "user", "text": user},
            ],
        }
        client = self._client or httpx.Client(timeout=self.timeout)
        close = self._client is None
        try:
            response = client.post(self.base_url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise LLMError(f"YandexGPT недоступен: {exc}") from exc
        finally:
            if close:
                client.close()
        try:
            return str(data["result"]["alternatives"][0]["message"]["text"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Некорректный ответ YandexGPT") from exc
