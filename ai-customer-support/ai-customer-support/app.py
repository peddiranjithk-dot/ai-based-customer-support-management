"""Flask application: chat widget, ticket management and analytics dashboard."""
import os
import re

from flask import Flask, abort, jsonify, render_template, request

import database as db
from ai_engine import SupportBot

VALID_STATUSES = ["open", "in_progress", "resolved", "closed"]
VALID_PRIORITIES = ["critical", "high", "medium", "low"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_email(value):
    value = (value or "").strip()[:150]
    return value if EMAIL_RE.match(value) else ""


def create_app():
    app = Flask(__name__)
    bot = SupportBot()
    db.init_db()

    # ------------------------------ pages -------------------------------- #
    @app.route("/")
    def chat_page():
        return render_template("chat.html")

    @app.route("/tickets")
    def tickets_page():
        status = request.args.get("status") or None
        priority = request.args.get("priority") or None
        return render_template(
            "tickets.html",
            tickets=db.list_tickets(status, priority),
            statuses=VALID_STATUSES,
            priorities=VALID_PRIORITIES,
            current_status=status,
            current_priority=priority,
        )

    @app.route("/tickets/<int:ticket_id>")
    def ticket_detail(ticket_id):
        ticket = db.get_ticket(ticket_id)
        if not ticket:
            abort(404)
        transcript = db.get_messages(ticket["session_id"]) if ticket["session_id"] else []
        return render_template(
            "ticket_detail.html", ticket=ticket, transcript=transcript, statuses=VALID_STATUSES
        )

    @app.route("/dashboard")
    def dashboard():
        return render_template("dashboard.html", stats=db.get_stats())

    # ------------------------------- API --------------------------------- #
    @app.post("/api/chat")
    def api_chat():
        data = request.get_json(silent=True) or {}
        message = (data.get("message") or "").strip()
        session_id = (data.get("session_id") or "").strip()[:64]
        if not session_id:
            return jsonify(error="session_id is required."), 400
        if not message:
            return jsonify(error="Message is required."), 400
        if len(message) > 1000:
            return jsonify(error="Message too long (max 1000 characters)."), 400

        name = (data.get("name") or "").strip()[:100]
        email = clean_email(data.get("email"))

        result = bot.respond(message, previous_fallbacks=db.consecutive_fallbacks(session_id))
        db.save_message(session_id, "user", message, result["intent"], result["sentiment"]["label"])

        reply = result["reply"]
        ticket_id = None
        if result["escalate"]:
            existing = db.open_ticket_for_session(session_id)
            if existing:
                ticket_id = existing["id"]
                reply += f"\n\nYour open ticket #{ticket_id} is already with our team, and they will follow up."
            else:
                ticket_id = db.create_ticket(
                    subject=message[:80],
                    description=message,
                    intent=result["intent"],
                    sentiment=result["sentiment"]["label"],
                    priority=result["priority"],
                    session_id=session_id,
                    customer_name=name,
                    email=email,
                )
                reply += (
                    f"\n\nI've opened ticket #{ticket_id} ({result['priority']} priority). "
                    "A support agent will follow up with you."
                )

        db.save_message(session_id, "bot", reply, result["intent"], result["sentiment"]["label"])
        return jsonify(
            reply=reply,
            intent=result["intent"],
            sentiment=result["sentiment"],
            priority=result["priority"],
            confidence=result["confidence"],
            escalated=ticket_id is not None,
            ticket_id=ticket_id,
        )

    @app.get("/api/tickets")
    def api_list_tickets():
        return jsonify(db.list_tickets(request.args.get("status"), request.args.get("priority")))

    @app.post("/api/tickets")
    def api_create_ticket():
        data = request.get_json(silent=True) or {}
        subject = (data.get("subject") or "").strip()[:120]
        description = (data.get("description") or "").strip()[:2000]
        if not subject or not description:
            return jsonify(error="Subject and description are required."), 400
        analysis = bot.analyze(f"{subject}. {description}")
        ticket_id = db.create_ticket(
            subject=subject,
            description=description,
            intent=analysis["intent"],
            sentiment=analysis["sentiment"]["label"],
            priority=analysis["priority"],
            customer_name=(data.get("name") or "").strip()[:100],
            email=clean_email(data.get("email")),
        )
        return jsonify(db.get_ticket(ticket_id)), 201

    @app.patch("/api/tickets/<int:ticket_id>")
    def api_update_ticket(ticket_id):
        data = request.get_json(silent=True) or {}
        status = data.get("status")
        response = data.get("agent_response")
        if status is not None and status not in VALID_STATUSES:
            return jsonify(error=f"status must be one of {VALID_STATUSES}"), 400
        if response is not None:
            response = str(response).strip()[:2000]
        if status is None and response is None:
            return jsonify(error="Nothing to update."), 400
        if not db.update_ticket(ticket_id, status, response):
            return jsonify(error="Ticket not found."), 404
        return jsonify(db.get_ticket(ticket_id))

    @app.get("/api/stats")
    def api_stats():
        return jsonify(db.get_stats())

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
