// Czat z dokumentacją: wysyła pytanie do /api/ask i pokazuje odpowiedź z przypisami do źródeł.
const chat = document.getElementById("chat");
const form = document.getElementById("ask-form");
const input = document.getElementById("question");
const send = document.getElementById("send");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text; // textContent: odpowiedź modelu nigdy nie trafia do DOM jako HTML
  return node;
}

function addQuestion(text) {
  chat.append(el("div", "msg msg-user", text));
}

function addAnswer(data) {
  const box = el("div", "msg msg-bot");
  box.append(el("p", "answer", data.answer));

  if (data.sources.length) {
    const list = el("ol", "sources");
    for (const s of data.sources) {
      const item = el("li");
      item.value = s.n;
      item.append(el("span", "source-title", s.title));
      item.append(el("q", "source-quote", s.quote));
      list.append(item);
    }
    box.append(el("h2", "sources-label", "Źródła"));
    box.append(list);
  }

  const meta = data.model_called
    ? `Przeszukane fragmenty: ${data.retrieved.map((r) => r.title).join(", ")}`
    : "Żaden fragment nie pasował do pytania: model nie był pytany (bez kosztu).";
  box.append(el("p", "meta", meta));
  chat.append(box);
}

function addError(text) {
  chat.append(el("div", "msg msg-error", text));
}

async function ask(question) {
  addQuestion(question);
  send.disabled = true;
  const waiting = el("div", "msg msg-bot waiting", "Szukam w dokumentach…");
  chat.append(waiting);
  waiting.scrollIntoView({ behavior: "smooth" });
  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    waiting.remove();
    if (!res.ok) addError(data.error || `Błąd ${res.status}`);
    else addAnswer(data);
  } catch (err) {
    waiting.remove();
    addError("Brak połączenia z serwerem.");
  } finally {
    send.disabled = false;
    chat.lastElementChild?.scrollIntoView({ behavior: "smooth" });
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  input.value = "";
  ask(question);
});

document.getElementById("examples").addEventListener("click", (event) => {
  if (event.target.tagName === "BUTTON") ask(event.target.textContent);
});
