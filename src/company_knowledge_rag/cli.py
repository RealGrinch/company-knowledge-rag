from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from company_knowledge_rag.config import Settings, reset_settings
from company_knowledge_rag.rag import KnowledgeBase

DEMO_QUESTIONS = [
    "Сколько дней ежегодного отпуска положено сотруднику?",
    "Сколько стоит внедрение базы знаний?",
    "Можно ли работать удалённо из другого города?",
    "Какой курс доллара будет завтра?",
    "У меня принтер X; где версия прошивки и как сменить язык?",
    "Сколько дней отпуска и какой курс доллара будет завтра?",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="company-knowledge-rag",
        description="Демонстрационная база знаний компании: индексация документов и ответы со ссылками.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    index = sub.add_parser("index", help="Разобрать документы и построить индекс")
    index.add_argument("path", nargs="?", default=None, help="Каталог с документами")

    ask = sub.add_parser("ask", help="Задать вопрос по индексу")
    ask.add_argument("question", nargs="+", help="Текст вопроса")
    ask.add_argument("--json", action="store_true", help="Печатать JSON")
    ask.add_argument("--trace", action="store_true", help="Показать отладочную трассу пайплайна")
    ask.add_argument("--session", default="cli", help="Идентификатор сессии для памяти сущностей")

    sub.add_parser("sources", help="Показать проиндексированные документы")
    sub.add_parser("demo", help="Проиндексировать примеры и задать контрольные вопросы")
    sub.add_parser("evaluate", help="Прогнать офлайн-оценку по фикстуре вопросов")

    serve = sub.add_parser("serve", help="Запустить HTTP API и веб-интерфейс")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)

    sub.add_parser("bot", help="Запустить Telegram-бота")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    reset_settings()
    settings = Settings()

    if args.command == "index":
        kb = KnowledgeBase(settings)
        path = Path(args.path) if args.path else settings.data_dir
        stats = kb.reindex(path)
        print(
            f"Проиндексировано файлов: {stats['files']}, "
            f"фрагментов: {stats['chunks']}"
        )
        for warning in stats["warnings"]:
            print(f"Предупреждение: {warning}", file=sys.stderr)
        return 0

    if args.command == "ask":
        kb = KnowledgeBase(settings)
        answer = kb.ask(
            " ".join(args.question),
            session_id=args.session,
            debug=args.trace or args.json,
        )
        if args.json:
            print(json.dumps(answer.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(answer.text)
            if args.trace and answer.trace:
                print()
                print("Трасса:")
                print(json.dumps(answer.trace, ensure_ascii=False, indent=2))
        return 0

    if args.command == "sources":
        kb = KnowledgeBase(settings)
        kb.ensure_index()
        for item in kb.sources():
            pages = ",".join(str(page) for page in item["pages"]) or "—"
            print(f"{item['filename']}: чанков {item['chunks']}, страницы {pages}")
        return 0

    if args.command == "demo":
        kb = KnowledgeBase(settings)
        stats = kb.reindex(settings.data_dir)
        print(f"Демо-корпус: {stats['files']} файлов, {stats['chunks']} фрагментов.\n")
        session_id = "demo"
        for question in DEMO_QUESTIONS:
            answer = kb.ask(question, session_id=session_id)
            print(f"Вопрос: {question}")
            print(answer.text)
            print("-" * 60)
        return 0

    if args.command == "evaluate":
        from company_knowledge_rag.evaluate import run_evaluation

        report = run_evaluation(settings)
        print(report["table"])
        return 0 if report["ok"] else 1

    if args.command == "serve":
        import uvicorn

        from company_knowledge_rag.api import create_app

        host = args.host or settings.api_host
        port = args.port or settings.api_port
        uvicorn.run(create_app(settings), host=host, port=port)
        return 0

    if args.command == "bot":
        from company_knowledge_rag.bot import run_bot

        run_bot(settings)
        return 0

    parser.error("Неизвестная команда")
    return 2
