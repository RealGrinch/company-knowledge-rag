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
            json={
                "question": "Сколько дней ежегодного отпуска положено сотруднику?",
                "session_id": "api-1",
            },
        )
        assert asked.status_code == 200
        payload = asked.json()
        assert payload["refused"] is False
        assert "28" in payload["answer"]
        assert payload["citations"]
        assert payload["session_id"] == "api-1"
        assert payload["parts"]

        debug = client.post(
            "/api/ask",
            json={
                "question": "У меня принтер X; где версия прошивки и как сменить язык?",
                "session_id": "api-1",
                "debug": True,
            },
        )
        debug_payload = debug.json()
        assert debug_payload["trace"]["stages"]
        assert len(debug_payload["parts"]) == 2

        refused = client.post("/api/ask", json={"question": "Какой курс доллара будет завтра?"})
        assert refused.json()["refused"] is True

        sources = client.get("/api/sources")
        assert sources.status_code == 200
        assert sources.json()["sources"]
