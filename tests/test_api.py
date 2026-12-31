from fastapi.testclient import TestClient

from company_knowledge_rag.api import create_app


def test_health_and_ask(settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["demo"] is True

        page = client.get("/")
        assert page.status_code == 200
        assert "Ладога Сервис" in page.text

        asked = client.post(
            "/api/ask",
            json={"question": "Сколько дней ежегодного отпуска положено сотруднику?"},
        )
        assert asked.status_code == 200
        payload = asked.json()
        assert payload["refused"] is False
        assert "28" in payload["answer"]
        assert payload["citations"]

        refused = client.post("/api/ask", json={"question": "Какой курс доллара будет завтра?"})
        assert refused.json()["refused"] is True

        sources = client.get("/api/sources")
        assert sources.status_code == 200
        assert sources.json()["sources"]
