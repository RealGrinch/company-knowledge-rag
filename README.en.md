# Company knowledge base over your own documents

**Demo project**, not a production system.  
The ООО «Ладога Сервис» corpus is fictional.

An employee or customer asks a question in Russian and gets an answer **only from the company's documents**, with citations to file, page, or section. If the documents do not contain the answer, the system refuses instead of inventing facts.

The demo shows that this assistant can run on the customer's own server: no OpenAI or Azure required, with GigaChat, YandexGPT, or a local model. An offline mode works without API keys.

Author: [GitHub RealGrinch](https://github.com/RealGrinch) · [Telegram](https://t.me/The_RealGrinch)

Russian version: [README.md](README.md)

## Why a business would want this

- Answers from policies, price lists, FAQs, and scans without searching shared folders by hand.
- Documents and the index stay on the customer's server.
- The model can be one that is reachable from Russia, or a fully local stack.
- Every answer includes sources, so it is easier to check.

## What the demo does

- Ingests PDF, DOCX, XLSX, TXT/MD, and scanned images.
- Uses [Docling](https://github.com/docling-project/docling) when installed; otherwise built-in parsers. Scans need Docling or Tesseract.
- Chunks keep metadata: file, page, section, and heading path.
- Hybrid retrieval: BM25 + embeddings, Reciprocal Rank Fusion, and light reranking.
- Local embeddings with `intfloat/multilingual-e5-small`, or a deterministic hash backend that needs no model download.
- One LLM interface: GigaChat (native API or the [gpt2giga](https://github.com/ai-forever/gpt2giga) proxy), YandexGPT, and any OpenAI-compatible endpoint (Ollama, vLLM).
- Offline `extractive` mode quotes retrieved passages and needs no keys.
- Multi-part questions, per-part abstention, session memory, citation checks, and a debug trace.
- CLI, FastAPI, a small web UI, and an aiogram 3 Telegram bot.
- Docker Compose.

LightRAG is intentionally not used: a short pipeline is more reliable for this demo.

## Quick start without API keys

Python 3.11+ is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
company-knowledge-rag demo
```

`demo` indexes the fictional corpus and asks sample questions, including a refusal when the documents have no answer.

Other commands:

```bash
company-knowledge-rag index data/samples
company-knowledge-rag ask "Сколько дней ежегодного отпуска положено сотруднику?"
company-knowledge-rag ask --trace "У меня принтер X; где версия прошивки и как сменить язык?"
company-knowledge-rag sources
company-knowledge-rag evaluate
company-knowledge-rag serve
```

Web UI: [http://127.0.0.1:8000](http://127.0.0.1:8000)

Docker:

```bash
docker compose up --build
```

## Sample Q&A

| Question | Expected |
| --- | --- |
| Сколько дней ежегодного отпуска положено сотруднику? | 28 calendar days, cited from the vacation policy |
| Сколько стоит внедрение базы знаний? | 180000 RUB, cited from the price list |
| Можно ли работать удалённо из другого города? | Only with written approval from the manager |
| Какой курс доллара будет завтра? | Refusal: the documents do not contain enough information |
| У меня принтер X; где версия прошивки и как сменить язык? | Two parts: firmware 3.4.1 and language change via Settings → Language |
| Сколько дней отпуска и какой курс доллара будет завтра? | Vacation is answered; the exchange-rate part abstains |

## New capabilities

### Multi-part questions

A question is split into parts. When an LLM provider is configured, the model does the split. Offline mode uses a deterministic splitter on `?`, `;`, `и`, `а также`, and enumerations. Each part is retrieved and answered separately, then composed into one reply.

Example:

```text
У меня принтер X; где версия прошивки и как сменить язык?
```

The system remembers model «Ладога Принт X», answers firmware 3.4.1, and separately explains how to change the language. The «Ладога Принт 200» manual is filtered out.

### Per-part abstention

If the documents cover only some parts, the system abstains only for the missing part: «В документах нет ответа на эту часть.» The other parts are still answered.

### Session memory

Recognized entities such as printer model, product, and department are stored per Telegram chat and API `session_id`. The assistant does not ask again unless the value is missing or ambiguous. When chunk metadata exists, it is used as a filter, and the trace logs chunk counts before and after the filter.

### Headings, citations, and tracing

DOCX/MD/PDF heading paths are stored in chunk text and metadata. Each answer part has a status (`answered` / `not_found` / `conflicting`) and citations. Code checks that a cited chunk exists and supports the claim with a lexical or embedding overlap test; weak citations are dropped. A model `NOT_FOUND` string is not treated as proof by itself.

The pipeline trace shows which stage lost evidence: extraction, chunking, retrieval, filter, rerank, generation. CLI: `company-knowledge-rag ask --trace "…"`. API: `trace` field when `"debug": true`.

### Evaluation

```bash
python3 scripts/evaluate.py
# or: company-knowledge-rag evaluate
```

Fixture: [`data/eval/questions.json`](data/eval/questions.json), 15 questions over the fictional corpus, including multi-part items and deliberately unanswerable parts. Offline run (`extractive` + hash):

| Metric | Count | Value |
| --- | --- | --- |
| Answer coverage (answerable parts) | 16/16 | 100% |
| Correct abstention | 4/4 | 100% |
| Citation support rate | 31/31 | 100% |

## Provider configuration

All settings come from `.env`. The template without secrets is [`.env.example`](.env.example).

Defaults:

```env
LLM_PROVIDER=extractive
EMBEDDING_BACKEND=auto
PARSER_BACKEND=auto
```

`EMBEDDING_BACKEND=auto` uses the local `intfloat/multilingual-e5-small` model when the `local` extra is installed. Otherwise it falls back to deterministic hash vectors so the quick start needs no model download.

Local embeddings:

```bash
pip install -e ".[local]"
```

```env
EMBEDDING_BACKEND=local
EMBEDDING_MODEL=intfloat/multilingual-e5-small
```

Docling and OCR:

```bash
pip install -e ".[docling]"
```

GigaChat:

```env
LLM_PROVIDER=gigachat
GIGACHAT_CREDENTIALS=authorization_key
GIGACHAT_SCOPE=GIGACHAT_API_PERS
```

Or via the OpenAI-compatible gpt2giga proxy:

```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:8090/v1
OPENAI_MODEL=GigaChat
```

YandexGPT:

```env
LLM_PROVIDER=yandexgpt
YANDEX_API_KEY=key
YANDEX_FOLDER_ID=folder_id
YANDEX_MODEL=yandexgpt-lite/latest
```

Ollama or vLLM:

```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:11434/v1
OPENAI_API_KEY=ollama
OPENAI_MODEL=llama3.1
```

Telegram bot:

```bash
# TELEGRAM_BOT_TOKEN=...
company-knowledge-rag bot
# or: docker compose --profile telegram up --build
```

## Architecture

```mermaid
flowchart LR
  docs[PDF DOCX XLSX TXT MD scans] --> parse[Docling or built-in parsers]
  parse --> chunk[Chunks: file, page, heading path]
  chunk --> index[SQLite index]
  question[Question] --> split[Split into parts]
  split --> session[Session memory: model, department]
  session --> hybrid[BM25 + embeddings]
  index --> hybrid
  hybrid --> filter[Metadata filter]
  filter --> rerank[Rerank]
  rerank --> gate{Enough evidence for this part?}
  gate -->|no| refuse[Abstain only for this part]
  gate -->|yes| llm[GigaChat / YandexGPT / local model / extractive]
  llm --> cite[Citation check]
  cite --> answer[Composed answer with part statuses]
```

## Tests

Tests run offline: hash embeddings, extractive answers, no keys, no model downloads.

```bash
pip install -e ".[dev]"
ruff check src tests scripts
pytest
```

## Limitations

- This is a portfolio demo, not a customer rollout.
- No role-based access control, audit log, or document queue.
- Answer quality depends on the chosen model and the corpus.
- Hash embeddings exist for offline runs; a local multilingual model is better in a real deployment.
- Scans are skipped with a warning if neither Docling nor Tesseract is available.
- GigaChat may require Russian trusted CA certificates.
- The fictional documents must not be treated as real policies.

## License

MIT, see [LICENSE](LICENSE). Copyright 2026 Anton Rogachev.
