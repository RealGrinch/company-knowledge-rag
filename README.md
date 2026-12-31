# База знаний компании по своим документам

**Демонстрационный проект**, не готовый промышленный продукт.  
Корпус ООО «Ладога Сервис» вымышлен.

Сотрудник или клиент задаёт вопрос на русском языке и получает ответ **только по документам компании**, со ссылками на файл, страницу или раздел. Если в документах ответа нет, система отказывается отвечать и не выдумывает факты.

Проект показывает, что такой ассистент можно быстро поднять на своём сервере: без OpenAI и Azure, с GigaChat, YandexGPT или локальной моделью. Для проверки без ключей есть офлайн-режим.

Автор: [GitHub RealGrinch](https://github.com/RealGrinch) · [Telegram](https://t.me/The_RealGrinch)

English version: [README.en.md](README.en.md)

## Зачем это бизнесу

- Ответы по регламентам, прайсу, FAQ и сканам без ручного поиска по папкам.
- Данные остаются у заказчика: индекс и документы хранятся локально.
- Можно выбрать модель, которая доступна из России, или полностью локальный контур.
- Каждый ответ сопровождается источниками, поэтому его проще проверить.

## Что умеет демо

- Индексация PDF, DOCX, XLSX, TXT/MD и изображений-сканов.
- Разбор через [Docling](https://github.com/docling-project/docling), если пакет установлен; иначе встроенные парсеры. Для сканов нужен Docling или Tesseract.
- Чанки с метаданными: файл, страница, раздел.
- Гибридный поиск: BM25 + эмбеддинги, объединение Reciprocal Rank Fusion и лёгкое переранжирование.
- Локальные эмбеддинги `intfloat/multilingual-e5-small` (хорошо работают с русским) либо детерминированный hash-режим без скачивания модели.
- Один интерфейс к LLM: GigaChat (нативный API или прокси [gpt2giga](https://github.com/ai-forever/gpt2giga)), YandexGPT, любой OpenAI-совместимый endpoint (Ollama, vLLM).
- Офлайн-режим `extractive`: цитирует найденные фрагменты, ключи не нужны.
- CLI, HTTP API на FastAPI, простой веб-интерфейс и Telegram-бот на aiogram 3.
- Docker Compose.

LightRAG сознательно не используется: для демо устойчивее короткий конвейер «разбор → чанки → гибридный поиск → ответ со ссылками».

## Быстрый старт без API-ключей

Нужен Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
company-knowledge-rag demo
```

Команда `demo` индексирует вымышленный корпус и задаёт контрольные вопросы, включая отказ, когда ответа нет в документах.

Отдельные команды:

```bash
company-knowledge-rag index data/samples
company-knowledge-rag ask "Сколько дней ежегодного отпуска положено сотруднику?"
company-knowledge-rag sources
company-knowledge-rag serve
```

Веб-интерфейс: [http://127.0.0.1:8000](http://127.0.0.1:8000)

Docker:

```bash
docker compose up --build
```

## Примеры вопросов

| Вопрос | Ожидание |
| --- | --- |
| Сколько дней ежегодного отпуска положено сотруднику? | 28 календарных дней, источник — положение об отпусках |
| Сколько стоит внедрение базы знаний? | 180000 руб., источник — прайс-лист |
| Можно ли работать удалённо из другого города? | Только по письменному согласованию с руководителем |
| Какой курс доллара будет завтра? | Отказ: в документах нет достаточных сведений |

## Настройка провайдеров

Все параметры задаются через `.env`. Образец без секретов: [`.env.example`](.env.example).

По умолчанию:

```env
LLM_PROVIDER=extractive
EMBEDDING_BACKEND=auto
PARSER_BACKEND=auto
```

`EMBEDDING_BACKEND=auto` берёт локальную модель `intfloat/multilingual-e5-small`, если установлен extra `local`. Иначе используется детерминированный hash-режим, чтобы быстрый старт работал без скачивания весов.

Локальные эмбеддинги:

```bash
pip install -e ".[local]"
```

```env
EMBEDDING_BACKEND=local
EMBEDDING_MODEL=intfloat/multilingual-e5-small
```

Docling и OCR:

```bash
pip install -e ".[docling]"
```

GigaChat:

```env
LLM_PROVIDER=gigachat
GIGACHAT_CREDENTIALS=ключ_авторизации
GIGACHAT_SCOPE=GIGACHAT_API_PERS
```

Либо через OpenAI-совместимый прокси gpt2giga:

```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:8090/v1
OPENAI_MODEL=GigaChat
```

YandexGPT:

```env
LLM_PROVIDER=yandexgpt
YANDEX_API_KEY=ключ
YANDEX_FOLDER_ID=идентификатор_каталога
YANDEX_MODEL=yandexgpt-lite/latest
```

Ollama или vLLM:

```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:11434/v1
OPENAI_API_KEY=ollama
OPENAI_MODEL=llama3.1
```

Telegram-бот:

```bash
# TELEGRAM_BOT_TOKEN=...
company-knowledge-rag bot
# или: docker compose --profile telegram up --build
```

## Архитектура

```mermaid
flowchart LR
  docs[PDF DOCX XLSX TXT MD сканы] --> parse[Docling или встроенный разбор]
  parse --> chunk[Чанки: файл, страница, раздел]
  chunk --> index[SQLite-индекс]
  question[Вопрос] --> hybrid[BM25 + эмбеддинги]
  index --> hybrid
  hybrid --> rerank[Переранжирование]
  rerank --> gate{Хватает ли сведений?}
  gate -->|нет| refuse[Отказ]
  gate -->|да| llm[GigaChat / YandexGPT / локальная модель / extractive]
  llm --> answer[Ответ на русском со ссылками]
```

Каталоги:

- `src/company_knowledge_rag/ingest` — разбор и чанки
- `src/company_knowledge_rag/retrieval` — BM25, эмбеддинги, гибридный поиск
- `src/company_knowledge_rag/llm` — провайдеры моделей
- `data/samples` — вымышленный корпус

## Тесты

Тесты идут офлайн: hash-эмбеддинги, extractive-ответы, без ключей и без скачивания моделей.

```bash
pip install -e ".[dev]"
ruff check src tests scripts
pytest
```

## Ограничения демо

- Это витрина подхода, не внедрение под конкретного заказчика.
- Нет разграничения доступа по ролям, аудита и очереди документов.
- Качество ответа зависит от выбранной модели и полноты корпуса.
- Hash-эмбеддинги нужны для офлайн-запуска; в рабочем контуре лучше локальная multilingual-модель.
- Сканы без Docling/Tesseract пропускаются с предупреждением.
- GigaChat может требовать сертификаты НУЦ Минцифры.
- Вымышленные документы нельзя использовать как реальные регламенты.

## Лицензия

MIT, см. [LICENSE](LICENSE). Copyright 2026 Anton Rogachev.
