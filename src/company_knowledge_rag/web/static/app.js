const form = document.getElementById("ask-form");
const questionEl = document.getElementById("question");
const resultEl = document.getElementById("result");
const statusEl = document.getElementById("status");
const sourceList = document.getElementById("source-list");
const askBtn = document.getElementById("ask-btn");
const reindexBtn = document.getElementById("reindex-btn");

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
  const body = document.createElement("div");
  body.className = "answer";
  body.textContent = payload.answer;
  resultEl.append(meta, body);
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
      body: JSON.stringify({ question }),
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

refreshStatus();
refreshSources();
