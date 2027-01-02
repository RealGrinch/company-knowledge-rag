from pathlib import Path

from company_knowledge_rag.evaluate import run_evaluation

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "eval" / "questions.json"


def test_offline_evaluation_metrics(settings) -> None:
    report = run_evaluation(settings, fixture_path=FIXTURE)
    assert report["questions"] >= 15
    assert report["coverage"] >= 0.7
    assert report["abstention"] >= 0.7
    assert report["citation_support"] >= 0.7
    assert "Answer coverage" in report["table"]
