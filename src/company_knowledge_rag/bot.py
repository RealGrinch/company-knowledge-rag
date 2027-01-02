from __future__ import annotations

import asyncio
import logging

from company_knowledge_rag.config import Settings
from company_knowledge_rag.rag import KnowledgeBase

logger = logging.getLogger(__name__)

START_TEXT = (
    "Это демонстрационный бот базы знаний ООО «Ладога Сервис». "
    "Документы вымышлены.\n\n"
    "Напишите вопрос по отпускам, командировкам, ценам, принтерам или регламентам. "
    "Можно задать несколько вопросов сразу. "
    "Я запоминаю модель устройства и отдел в рамках чата, "
    "отвечаю только по документам и указываю источники.\n"
    "Команда /sources покажет список файлов."
)


def run_bot(settings: Settings) -> None:
    if not settings.telegram_bot_token:
        raise SystemExit("Задайте TELEGRAM_BOT_TOKEN, чтобы запустить бота.")
    asyncio.run(_run(settings))


async def _run(settings: Settings) -> None:
    from aiogram import Bot, Dispatcher, F
    from aiogram.filters import Command, CommandStart
    from aiogram.types import Message

    kb = KnowledgeBase(settings)
    kb.ensure_index()
    bot = Bot(settings.telegram_bot_token)
    dispatcher = Dispatcher()

    @dispatcher.message(CommandStart())
    async def start(message: Message) -> None:
        await message.answer(START_TEXT)

    @dispatcher.message(Command("sources"))
    async def sources(message: Message) -> None:
        lines = ["Документы в индексе:"]
        for item in kb.sources():
            lines.append(f"• {item['filename']} ({item['chunks']} фрагм.)")
        await message.answer("\n".join(lines))

    @dispatcher.message(F.text)
    async def ask(message: Message) -> None:
        question = (message.text or "").strip()
        if not question:
            return
        session_id = f"tg:{message.chat.id}"
        answer = kb.ask(question, session_id=session_id)
        await message.answer(answer.text)

    logger.info("Telegram bot started")
    await dispatcher.start_polling(bot)
