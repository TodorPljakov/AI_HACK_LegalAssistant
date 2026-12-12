const chatLog = document.getElementById("chat-log");
const askForm = document.getElementById("ask-form");
const questionInput = document.getElementById("question-input");
const submitBtn = document.getElementById("submit-btn");
const statusPill = document.getElementById("status-pill");
const examplesAssess = document.getElementById("examples-assess");
const examplesQa = document.getElementById("examples-qa");

let currentMode = "assess";

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderFormattedText(el, text) {
  // Safe bold rendering: escape HTML, then apply **bold** markers.
  const escaped = escapeHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  el.innerHTML = escaped;
}

function setMode(mode) {
  currentMode = mode === "qa" ? "qa" : "assess";
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-mode") === currentMode);
  });
  examplesAssess.classList.toggle("hidden", currentMode !== "assess");
  examplesQa.classList.toggle("hidden", currentMode !== "qa");

  if (currentMode === "assess") {
    questionInput.placeholder =
      "На пр.: Работодавецот не ми ја исплати платата 2 месеци и ми се заканува со отказ...";
    submitBtn.innerHTML = '<span class="btn-text">Добиј проценка</span>';
  } else {
    questionInput.placeholder =
      "На пр.: Колкав е законскиот минимум на платен годишен одмор?";
    submitBtn.innerHTML = '<span class="btn-text">Прашај</span>';
  }
}

async function loadHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    const mode = data.llm_configured ? "LLM + RAG" : "Екстрактивен RAG";
    statusPill.textContent = `${data.chunks_loaded} одредби • ${mode}`;
  } catch {
    statusPill.textContent = "Backend недостапен";
  }
}

function appendUserMessage(text, mode) {
  const empty = chatLog.querySelector(".empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = "msg user";
  const prefix = mode === "assess" ? "[Ситуација] " : "";
  renderFormattedText(div, prefix + text);
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function createListSection(title, items) {
  if (!Array.isArray(items) || items.length === 0) return null;
  const box = document.createElement("div");
  box.className = "assess-box";
  const h4 = document.createElement("h4");
  h4.textContent = title;
  const ul = document.createElement("ul");
  for (const item of items) {
    const li = document.createElement("li");
    renderFormattedText(li, item);
    ul.appendChild(li);
  }
  box.append(h4, ul);
  return box;
}

function appendAssistantMessage(payload) {
  const card = document.createElement("div");
  card.className = "msg assistant";

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  const label = document.createElement("span");
  label.textContent = payload.mode === "assess" ? "Правна проценка и совет" : "Правен одговор";
  const badge = document.createElement("span");
  badge.className = `badge ${payload.confidence}`;
  badge.textContent = `Сигурност: ${payload.confidence}`;
  meta.append(label, badge);

  const answerBody = document.createElement("div");
  answerBody.className = "answer-body";
  answerBody.style.whiteSpace = "pre-line";
  renderFormattedText(answerBody, payload.answer);

  card.append(meta);
  if (payload.mode === "assess") {
    const h = document.createElement("div");
    h.className = "section-label";
    h.textContent = "Моја проценка";
    card.appendChild(h);
  }
  card.append(answerBody);

  if (payload.assessment) {
    const grid = document.createElement("div");
    grid.className = "assessment-grid";

    const stepsBox = createListSection("Препорачани следни чекори", payload.assessment.recommended_steps);
    const issuesBox = createListSection("Поврзани законски одредби", payload.assessment.legal_issues);
    const missingBox = createListSection("Факти што треба да се проверат", payload.assessment.missing_facts);

    if (stepsBox) stepsBox.classList.add("primary");

    if (stepsBox) grid.appendChild(stepsBox);
    if (issuesBox) grid.appendChild(issuesBox);
    if (missingBox) grid.appendChild(missingBox);
    if (grid.childElementCount > 0) card.appendChild(grid);

    if (payload.assessment.disclaimer) {
      const disc = document.createElement("div");
      disc.className = "disclaimer";
      renderFormattedText(disc, "⚠ " + payload.assessment.disclaimer + " Ова не е професионален правен совет од адвокат.");
      card.appendChild(disc);
    }
  } else {
    const disc = document.createElement("div");
    disc.className = "disclaimer";
    renderFormattedText(disc, "⚠ Напомена: Овој одговор е информативен и автоматски генериран. Не е професионален правен совет од адвокат.");
    card.appendChild(disc);
  }

  if (Array.isArray(payload.citations) && payload.citations.length > 0) {
    const citTitle = document.createElement("div");
    citTitle.className = "citations-heading";
    citTitle.textContent = "Применливи закони и цитати";
    card.appendChild(citTitle);

    const citBox = document.createElement("div");
    citBox.className = "citations";

    for (const c of payload.citations) {
      const citCard = document.createElement("div");
      citCard.className = "citation-card";

      const header = document.createElement("div");
      header.className = "citation-header";
      const par = c.paragraph ? `, став ${c.paragraph}` : "";
      const jur = c.jurisdiction === "EU" ? "[ЕУ закон] " : (c.jurisdiction === "MK" ? "[Македонски закон] " : "");
      const artLabel = c.jurisdiction === "EU" ? "Article" : "Член";
      const articleText = String(c.article || "").toLowerCase().startsWith("article") ? c.article : `${artLabel} ${c.article}`;
      header.textContent = `${jur}${c.law} — ${articleText}${par}`;

      const quote = document.createElement("div");
      quote.className = "citation-quote";
      renderFormattedText(quote, `„${c.quoted_text}“`);

      const src = document.createElement("div");
      src.className = "citation-source";
      src.textContent = `Извор: ${c.source || "Непознат"} • Важи од: ${c.valid_from || "N/A"}`;

      citCard.append(header, quote, src);
      citBox.appendChild(citCard);
    }
    card.appendChild(citBox);
  }

  chatLog.appendChild(card);
  chatLog.scrollTop = chatLog.scrollHeight;
}

async function submitQuestion(question, mode = currentMode) {
  appendUserMessage(question, mode);
  submitBtn.disabled = true;
  submitBtn.innerHTML = '<span class="btn-text">Се обработува...</span>';
  try {
    const res = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, mode }),
    });
    const data = await res.json();
    appendAssistantMessage(data);
  } catch (err) {
    appendAssistantMessage({
      answer: `Грешка при поврзување со серверот: ${err.message}`,
      citations: [],
      confidence: "insufficient_evidence",
    });
  } finally {
    submitBtn.disabled = false;
    setMode(currentMode);
  }
}

document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    setMode(btn.getAttribute("data-mode"));
  });
});

askForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = questionInput.value.trim();
  if (!q) return;
  questionInput.value = "";
  submitQuestion(q, currentMode);
});

questionInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    askForm.requestSubmit();
  }
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.getAttribute("data-q");
    const chipMode = btn.getAttribute("data-mode") || currentMode;
    setMode(chipMode);
    if (q) submitQuestion(q, chipMode);
  });
});

setMode("assess");
loadHealth();
