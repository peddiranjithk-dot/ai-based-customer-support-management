# AI-Based Customer Support Management

A simple Flask web app that answers customer questions with an AI chatbot, detects
intent / sentiment / priority, and automatically escalates hard or urgent cases to a
human by creating support tickets.

## Features

- **Chatbot** - answers FAQs using TF-IDF + cosine-similarity retrieval (pure Python, no ML libraries needed).
- **Intent detection** - billing, refund, shipping, account, technical, cancellation, product, small-talk, "talk to a human".
- **Sentiment analysis** - lexicon-based, with negation and intensifier handling.
- **Priority scoring** - low / medium / high / critical (fraud, double charges, lock-outs, angry customers...).
- **Auto-escalation** - creates a ticket when the customer asks for a human, the issue is urgent, or the bot cannot answer.
- **Ticket management** - filter, view the chat transcript, change status, write agent responses, create tickets manually.
- **Dashboard** - ticket counts by status / priority / intent / sentiment and the share of chats resolved by the bot.
- SQLite storage, REST API, unit tests.

## Project structure

```
ai-customer-support/
├── app.py              # Flask routes + REST API
├── ai_engine.py        # NLP: FAQ retrieval, intent, sentiment, priority, escalation
├── database.py         # SQLite layer
├── seed_demo.py        # optional demo tickets
├── data/faqs.json      # knowledge base (edit this to teach the bot)
├── templates/          # Jinja2 pages (chat, tickets, ticket detail, dashboard)
├── static/             # CSS + JavaScript
├── tests/              # unittest suites
└── requirements.txt
```

## Setup

Requires Python 3.9+.

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

Optional demo data: `python seed_demo.py`

Run the tests: `python -m unittest discover -s tests -v`

## Pages

| URL | Purpose |
|-----|---------|
| `/` | Customer chat |
| `/tickets` | Ticket list, filters, manual ticket form |
| `/tickets/<id>` | Ticket details, transcript, agent response |
| `/dashboard` | Analytics |

## REST API

| Method | Endpoint | Body / params |
|--------|----------|---------------|
| POST | `/api/chat` | `{message, session_id, name?, email?}` |
| GET | `/api/tickets` | `?status=&priority=` |
| POST | `/api/tickets` | `{subject, description, name?, email?}` |
| PATCH | `/api/tickets/<id>` | `{status?, agent_response?}` |
| GET | `/api/stats` | - |

Example:

```bash
curl -X POST http://127.0.0.1:5000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "I was charged twice!", "session_id": "demo-1"}'
```

## Customising

- **Add answers:** edit `data/faqs.json` (`category`, `question`, `keywords`, `answer`).
- **Tune matching:** change `FAQ_THRESHOLD` in `ai_engine.py` (higher = stricter, more escalations).
- **Change urgency rules:** edit `CRITICAL_TERMS` / `HIGH_TERMS` in `ai_engine.py`.
- **Database location:** set the `SUPPORT_DB` environment variable.

## Notes for production

This is a starter project. Before deploying publicly, add authentication for the
`/tickets`, `/dashboard` and `/api/tickets*` routes (they are open here), run behind a
production WSGI server (e.g. gunicorn), add rate limiting, and consider swapping the
rule-based engine for an LLM or a trained classifier (the `SupportBot.respond()`
interface can stay the same).
