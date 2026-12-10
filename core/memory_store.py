import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DATABASE_PATH = Path("devready_memory.sqlite3")
MAX_MESSAGE_LENGTH = 20_000


@contextmanager
def _connect():
    """Open, transact and safely close the local memory database."""
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)

    try:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_project_id
                ON messages(project_id, id)
                """
            )
            yield connection
    finally:
        connection.close()


def save_message(project_id, role, content):
    """Persist one conversation message for the uploaded project."""
    if not project_id or role not in {"user", "assistant"}:
        raise ValueError("A project ID and valid message role are required.")

    if not isinstance(content, str) or not content.strip():
        return

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO messages (project_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                project_id,
                role,
                content[:MAX_MESSAGE_LENGTH],
                datetime.now(UTC).isoformat(),
            ),
        )


def load_recent_messages(project_id, limit=20):
    """Load recent conversation turns in chronological order."""
    if not project_id:
        return []

    limit = max(1, min(int(limit), 100))

    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE project_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (project_id, limit),
        ).fetchall()

    return [{"role": role, "content": content} for role, content in reversed(rows)]


def clear_project_memory(project_id):
    """Delete stored conversation messages for one project only."""
    if not project_id:
        return 0

    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM messages WHERE project_id = ?",
            (project_id,),
        )
        return cursor.rowcount


def count_project_messages(project_id):
    """Return the number of stored messages for one project."""
    if not project_id:
        return 0

    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM messages WHERE project_id = ?",
            (project_id,),
        ).fetchone()

    return row[0] if row else 0
