"use strict";
const $ = (id) => document.getElementById(id);
const log = $("log"), input = $("input");
let card = null;
let busy = false;

// The session id is the backend's thread_id. It is kept so a reload continues the same chat.
function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}
function save(id) { try { localStorage.setItem("session_id", id); } catch { /* storage blocked */ } }
let sessionId;
try { sessionId = localStorage.getItem("session_id"); } catch { /* storage blocked */ }
sessionId = sessionId || newId();
save(sessionId);

// textContent only: replies and documents are never treated as HTML.
function add(kind, text) {
  const el = document.createElement("div");
  el.className = kind;
  el.textContent = text;
  log.append(el);
  el.scrollIntoView({ block: "nearest" });
  return el;
}

function setBusy(on) {
  busy = on;
  $("status").hidden = !on;
  for (const b of document.querySelectorAll("button")) b.disabled = on;
}

function show(out) {
  if (card) { card.remove(); card = null; }
  if (!out.pending_action) {
    const el = add(out.status === "error" ? "error" : "bot", out.reply);
    if (out.sources && out.sources.length) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "Source text";
      details.append(summary, out.sources.map((s) => `${s.source}\n${s.text}`).join("\n\n"));
      el.append(details);
    }
    return;
  }
  const actionId = out.pending_action.id;
  card = add("approval", "");
  const title = document.createElement("strong");
  title.textContent = "Waiting for your approval";
  const text = document.createElement("p");
  text.textContent = out.reply;
  const row = document.createElement("div");
  for (const [label, approve] of [["Approve", true], ["Reject", false]]) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = approve ? "yes" : "no";
    button.textContent = label;
    button.onclick = () => call("/approve", { thread_id: sessionId, approve, action_id: actionId });
    row.append(button);
  }
  card.append(title, text, row);
  card.scrollIntoView({ block: "nearest" });
}

async function call(url, body) {
  if (busy) return false;
  setBusy(true);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(90000),
    });
    if (!response.ok) throw new Error(String(response.status));
    show(await response.json());
    return true;
  } catch {
    add("error", url === "/approve"
      ? "No answer from the server, so the result is unknown. Check the records before doing this again."
      : "Couldn't get a reply. Check that the server is running, then send your message again.");
    return false;
  } finally {
    setBusy(false);
    input.focus();
  }
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message || busy) return;
  add("user", message);
  input.value = "";
  if (!(await call("/chat", { thread_id: sessionId, message }))) input.value = message;
});

$("new").addEventListener("click", () => {
  sessionId = newId();
  save(sessionId);
  card = null;
  log.replaceChildren();
  add("bot", "New chat started.");
});
