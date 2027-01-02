const form = document.getElementById("ask-form");
const questionEl = document.getElementById("question");
const resultEl = document.getElementById("result");
const statusEl = document.getElementById("status");
const sourceList = document.getElementById("source-list");
const askBtn = document.getElementById("ask-btn");
const reindexBtn = document.getElementById("reindex-btn");
const debugFlag = document.getElementById("debug-flag");
const sessionLabel = document.getElementById("session-label");

function sessionId() {
  const key = "ladoga-rag-session";
  let value = window.localStorage.getItem(key);
  if (!value) {
    value = `web-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(key, value);
  }
  return value;
}

async function refreshStatus() {
  const health = await fetch("/health").then((r) => r.json());
  statusEl.textContent = health.indexed
    ? `Готово · ${health.provider}`
    : "Индекс пуст";
}

async function refreshSources() {
  const data = await fetch("/api/sources").then((r) => r.json());
  sourceList.replaceChildren();
  for (const item of data.sources) {
    const li = document.createElement("li");
    const title = document.createElement("strong");
    title.textContent = item.filename;
    const meta = document.createElement("span");
    const pages = item.pages.length ? `стр. ${item.pages.join(", ")}` : "без страниц";
    meta.textContent = `${item.chunks} фрагм. · ${pages}`;
    li.append(title, meta);
    sourceList.append(li);
  }
}

function statusLabel(status) {
  if (status === "answered") return "есть ответ";
  if (status === "conflicting") return "противоречие";
  return "нет в документах";
}

function renderAnswer(payload) {
  resultEl.classList.remove("hidden", "refused");
  if (payload.refused) {
    resultEl.classList.add("refused");
  }
  resultEl.replaceChildren();
  const meta = document.createElement("p");
  meta.className = "meta";
  meta.textContent = payload.refused
    ? "Ответа в документах нет"
    : `Ответ · ${payload.provider}`;
  resultEl.append(meta);

  const entities = payload.entities || {};
  const entityKeys = Object.keys(entities);
  if (entityKeys.length) {
    const remembered = document.createElement("p");
    remembered.className = "entities";
    remembered.textContent = `Сессия помнит: ${entityKeys
      .map((key) => `${key} = ${entities[key]}`)
      .join(", ")}`;
    resultEl.append(remembered);
  }

  if (payload.parts && payload.parts.length > 1) {
    for (const part of payload.parts) {
      const block = document.createElement("section");
      block.className = `part part-${part.status}`;
      const heading = document.createElement("h3");
      heading.textContent = part.question;
      const badge = document.createElement("span");
      badge.className = "part-status";
      badge.textContent = statusLabel(part.status);
      heading.append(badge);
      const body = document.createElement("div");
      body.className = "answer";
      body.textContent = part.text;
      block.append(heading, body);
      resultEl.append(block);
    }
  } else {
    const body = document.createElement("div");
    body.className = "answer";
    body.textContent = payload.answer;
    resultEl.append(body);
  }

  const multi = payload.parts && payload.parts.length > 1;
  if (!multi && payload.citations && payload.citations.length) {
    const cites = document.createElement("ol");
    cites.className = "citations";
    for (const citation of payload.citations) {
      const item = document.createElement("li");
      const path = (citation.heading_path || []).join(" > ");
      item.textContent = `${citation.filename}${path ? " · " + path : ""} — ${citation.excerpt}`;
      cites.append(item);
    }
    resultEl.append(cites);
  }

  if (payload.trace) {
    const trace = document.createElement("pre");
    trace.className = "trace";
    const lost = payload.trace.lost_at ? `Потеря сведений: ${payload.trace.lost_at}` : "Потеря сведений не зафиксирована";
    trace.textContent = `${lost}\n${JSON.stringify(payload.trace, null, 2)}`;
    resultEl.append(trace);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionEl.value.trim();
  if (!question) return;
  askBtn.disabled = true;
  askBtn.textContent = "Ищем…";
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        session_id: sessionId(),
        debug: Boolean(debugFlag && debugFlag.checked),
      }),
    });
    const payload = await response.json();
    renderAnswer(payload);
  } catch (error) {
    renderAnswer({
      refused: true,
      answer: "Не удалось получить ответ. Проверьте, что сервис запущен.",
      provider: "ui",
    });
  } finally {
    askBtn.disabled = false;
    askBtn.textContent = "Спросить";
  }
});

document.querySelectorAll(".examples button").forEach((button) => {
  button.addEventListener("click", () => {
    questionEl.value = button.dataset.q;
    form.requestSubmit();
  });
});

reindexBtn.addEventListener("click", async () => {
  reindexBtn.disabled = true;
  reindexBtn.textContent = "Индексация…";
  try {
    await fetch("/api/index", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    await refreshStatus();
    await refreshSources();
  } finally {
    reindexBtn.disabled = false;
    reindexBtn.textContent = "Переиндексировать";
  }
});

sessionLabel.textContent = `Сессия: ${sessionId()}`;
refreshStatus();
refreshSources();
