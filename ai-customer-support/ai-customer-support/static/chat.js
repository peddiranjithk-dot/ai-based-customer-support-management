(function () {
  const log = document.getElementById("chat-log");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("message");
  const nameEl = document.getElementById("name");
  const emailEl = document.getElementById("email");

  function getSessionId() {
    let id = null;
    try { id = sessionStorage.getItem("support_sid"); } catch (e) {}
    if (!id) {
      id = (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID()
        : Date.now().toString(16) + Math.random().toString(16).slice(2);
      try { sessionStorage.setItem("support_sid", id); } catch (e) {}
    }
    return id;
  }
  const sessionId = getSessionId();

  function addMessage(role, text, meta) {
    const wrap = document.createElement("div");
    wrap.className = "msg " + role;
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;           // textContent: never interpret user/bot text as HTML
    wrap.appendChild(bubble);
    if (meta) {
      const m = document.createElement("div");
      m.className = "meta-line";
      m.textContent = meta;
      wrap.appendChild(m);
    }
    log.appendChild(wrap);
    log.scrollTop = log.scrollHeight;
    return wrap;
  }

  async function send(text) {
    addMessage("user", text);
    const typing = addMessage("bot", "…");
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          session_id: sessionId,
          name: nameEl.value,
          email: emailEl.value,
        }),
      });
      const data = await res.json();
      typing.remove();
      if (!res.ok) {
        addMessage("bot", data.error || "Something went wrong. Please try again.");
        return;
      }
      const meta = `intent: ${data.intent} · sentiment: ${data.sentiment.label} · confidence: ${data.confidence}`;
      addMessage("bot", data.reply, meta);
    } catch (err) {
      typing.remove();
      addMessage("bot", "Network error. Please check your connection and try again.");
    }
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    send(text);
  });

  document.querySelectorAll(".chip").forEach(function (chip) {
    chip.addEventListener("click", function () { send(chip.textContent); });
  });
})();
