(function () {
  const updateForm = document.getElementById("update-form");
  if (updateForm) {
    updateForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      const msg = document.getElementById("update-msg");
      const body = {
        status: updateForm.status.value,
        agent_response: updateForm.agent_response.value,
      };
      const res = await fetch("/api/tickets/" + updateForm.dataset.ticket, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      msg.textContent = res.ok ? "Saved." : (data.error || "Could not save.");
      if (res.ok) setTimeout(function () { location.reload(); }, 600);
    });
  }

  const newForm = document.getElementById("new-ticket-form");
  if (newForm) {
    newForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      const msg = document.getElementById("new-ticket-msg");
      const res = await fetch("/api/tickets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: newForm.name.value,
          email: newForm.email.value,
          subject: newForm.subject.value,
          description: newForm.description.value,
        }),
      });
      const data = await res.json();
      if (res.ok) {
        location.href = "/tickets/" + data.id;
      } else {
        msg.textContent = data.error || "Could not create ticket.";
      }
    });
  }
})();
