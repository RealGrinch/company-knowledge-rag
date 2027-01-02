"""Run the offline evaluation fixture and print a metrics table."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from company_knowledge_rag.config import Settings, reset_settings  # noqa: E402
from company_knowledge_rag.evaluate import run_evaluation  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Офлайн-оценка базы знаний по фикстуре вопросов")
    parser.add_argument("--json", action="store_true", help="Печатать JSON вместо таблицы")
    parser.add_argument(
        "--fixture",
        default=str(ROOT / "data" / "eval" / "questions.json"),
        help="Путь к JSON-фикстуре",
    )
    args = parser.parse_args()
    reset_settings()
    settings = Settings()
    report = run_evaluation(settings, fixture_path=Path(args.fixture))
    if args.json:
        printable = {key: value for key, value in report.items() if key != "table"}
        print(json.dumps(printable, ensure_ascii=False, indent=2))
    else:
        print(f"Questions: {report['questions']}")
        print(report["table"])
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
