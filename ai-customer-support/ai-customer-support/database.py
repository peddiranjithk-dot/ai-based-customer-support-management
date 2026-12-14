"""SQLite persistence layer (standard library only)."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    role        TEXT NOT NULL,           -- 'user' or 'bot'
    text        TEXT NOT NULL,
    intent      TEXT,
    sentiment   TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);

CREATE TABLE IF NOT EXISTS tickets (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     TEXT,
    customer_name  TEXT,
    email          TEXT,
    subject        TEXT NOT NULL,
    description    TEXT NOT NULL,
    intent         TEXT,
    sentiment      TEXT,
    priority       TEXT NOT NULL DEFAULT 'low',
    status         TEXT NOT NULL DEFAULT 'open',
    agent_response TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_session ON tickets(session_id);
"""

PRIORITY_SORT = (
    "CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
    "WHEN 'medium' THEN 2 ELSE 3 END"
)


def db_path():
    return os.environ.get("SUPPORT_DB", str(BASE_DIR / "instance" / "support.db"))


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def connect():
    path = db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


# ----------------------------- messages ----------------------------------- #
def save_message(session_id, role, text, intent=None, sentiment=None):
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, text, intent, sentiment, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, role, text, intent, sentiment, now()),
        )


def get_messages(session_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def consecutive_fallbacks(session_id):
    """How many of the most recent bot replies in a row were 'unknown' fallbacks."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT intent FROM messages WHERE session_id = ? AND role = 'bot' "
            "ORDER BY id DESC LIMIT 5",
            (session_id,),
        ).fetchall()
    count = 0
    for row in rows:
        if row["intent"] != "unknown":
            break
        count += 1
    return count


# ----------------------------- tickets ------------------------------------ #
def create_ticket(subject, description, intent, sentiment, priority,
                  session_id=None, customer_name="", email=""):
    ts = now()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tickets (session_id, customer_name, email, subject, description, "
            "intent, sentiment, priority, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)",
            (session_id, customer_name, email, subject, description,
             intent, sentiment, priority, ts, ts),
        )
        return cur.lastrowid


def get_ticket(ticket_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row) if row else None


def open_ticket_for_session(session_id):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM tickets WHERE session_id = ? AND status IN ('open', 'in_progress') "
            "ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    return dict(row) if row else None


def list_tickets(status=None, priority=None):
    query, params = "SELECT * FROM tickets WHERE 1=1", []
    if status:
        query += " AND status = ?"
        params.append(status)
    if priority:
        query += " AND priority = ?"
        params.append(priority)
    query += f" ORDER BY {PRIORITY_SORT}, created_at DESC"
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def update_ticket(ticket_id, status=None, agent_response=None):
    fields, params = [], []
    if status is not None:
        fields.append("status = ?")
        params.append(status)
    if agent_response is not None:
        fields.append("agent_response = ?")
        params.append(agent_response)
    if not fields:
        return False
    fields.append("updated_at = ?")
    params.extend([now(), ticket_id])
    with connect() as conn:
        cur = conn.execute(f"UPDATE tickets SET {', '.join(fields)} WHERE id = ?", params)
        return cur.rowcount > 0


# ----------------------------- analytics ---------------------------------- #
def _group(conn, column, table="tickets"):
    rows = conn.execute(
        f"SELECT COALESCE({column}, 'unknown') AS k, COUNT(*) AS n FROM {table} "
        f"GROUP BY k ORDER BY n DESC"
    ).fetchall()
    return {r["k"]: r["n"] for r in rows}


def get_stats():
    with connect() as conn:
        total_tickets = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        sessions = conn.execute("SELECT COUNT(DISTINCT session_id) FROM messages").fetchone()[0]
        escalated = conn.execute(
            "SELECT COUNT(DISTINCT session_id) FROM tickets WHERE session_id IS NOT NULL"
        ).fetchone()[0]
        total_messages = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        stats = {
            "total_tickets": total_tickets,
            "total_messages": total_messages,
            "chat_sessions": sessions,
            "escalated_sessions": escalated,
            "by_status": _group(conn, "status"),
            "by_priority": _group(conn, "priority"),
            "by_intent": _group(conn, "intent"),
            "by_sentiment": _group(conn, "sentiment"),
        }
    stats["bot_resolution_rate"] = (
        round(100 * (1 - min(escalated, sessions) / sessions)) if sessions else 0
    )
    return stats
