from __future__ import annotations

import time
import uuid

import httpx

from company_knowledge_rag.llm.base import LLMError


class GigaChatProvider:
    """Native GigaChat client: OAuth token + /chat/completions."""

    name = "gigachat"

    def __init__(
        self,
        credentials: str,
        scope: str = "GIGACHAT_API_PERS",
        model: str = "GigaChat",
        base_url: str = "https://api.giga.chat/v1",
        auth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        verify_ssl: bool = True,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not credentials:
            raise LLMError("Для GigaChat задайте GIGACHAT_CREDENTIALS")
        self.credentials = credentials
        self.scope = scope
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.auth_url = auth_url
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self._client = client
        self._token = ""
        self._expires_at = 0.0

    def complete(self, system: str, user: str) -> str:
        token = self._access_token()
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        client = self._client or httpx.Client(timeout=self.timeout, verify=self.verify_ssl)
        close = self._client is None
        try:
            response = client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise LLMError(f"GigaChat недоступен: {exc}") from exc
        finally:
            if close:
                client.close()
        try:
            return str(data["choices"][0]["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Некорректный ответ GigaChat") from exc

    def _access_token(self) -> str:
        if self._token and time.time() < self._expires_at - 30:
            return self._token
        client = self._client or httpx.Client(timeout=self.timeout, verify=self.verify_ssl)
        close = self._client is None
        try:
            response = client.post(
                self.auth_url,
                headers={
                    "Authorization": f"Basic {self.credentials}",
                    "RqUID": str(uuid.uuid4()),
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
                data={"scope": self.scope},
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise LLMError(f"Не удалось получить токен GigaChat: {exc}") from exc
        finally:
            if close:
                client.close()
        token = data.get("access_token")
        if not token:
            raise LLMError("GigaChat не вернул access_token")
        self._token = str(token)
        expires_at = data.get("expires_at")
        # GigaChat returns milliseconds since epoch.
        if isinstance(expires_at, (int, float)) and expires_at > 10_000_000_000:
            self._expires_at = float(expires_at) / 1000.0
        elif isinstance(expires_at, (int, float)):
            self._expires_at = float(expires_at)
        else:
            self._expires_at = time.time() + 25 * 60
        return self._token
