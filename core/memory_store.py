import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DATABASE_PATH = Path("devready_memory.sqlite3")
MAX_MESSAGE_LENGTH = 20_000


@contextmanager
def _connect():
    """Open the local memory database and migrate older project-only history."""
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row

    try:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    conversation_id TEXT,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(messages)")
            }
            if "conversation_id" not in columns:
                connection.execute(
                    "ALTER TABLE messages ADD COLUMN conversation_id TEXT"
                )

            # Preserve conversations created by earlier DevReady versions.
            legacy_projects = connection.execute(
                """
                SELECT DISTINCT project_id
                FROM messages
                WHERE conversation_id IS NULL
                """
            ).fetchall()
            for row in legacy_projects:
                project_id = row["project_id"]
                legacy_id = f"legacy-{project_id}"
                now = datetime.now(UTC).isoformat()
                connection.execute(
                    """
                    INSERT OR IGNORE INTO conversations
                    (id, project_id, title, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (legacy_id, project_id, "Earlier conversation", now, now),
                )
                connection.execute(
                    """
                    UPDATE messages
                    SET conversation_id = ?
                    WHERE project_id = ? AND conversation_id IS NULL
                    """,
                    (legacy_id, project_id),
                )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_project_conversation
                ON messages(project_id, conversation_id, id)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_conversations_project_updated
                ON conversations(project_id, updated_at DESC)
                """
            )
            yield connection
    finally:
        connection.close()


def create_conversation(project_id, title="New conversation"):
    """Create an independent conversation for one uploaded project."""
    if not project_id:
        raise ValueError("A project ID is required.")

    conversation_id = uuid.uuid4().hex
    now = datetime.now(UTC).isoformat()
    clean_title = (title or "New conversation").strip()[:80] or "New conversation"

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO conversations (id, project_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, project_id, clean_title, now, now),
        )

    return conversation_id


def list_conversations(project_id):
    """List a project's conversations, newest activity first."""
    if not project_id:
        return []

    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT c.id, c.title, c.created_at, c.updated_at,
                   COUNT(m.id) AS message_count
            FROM conversations AS c
            LEFT JOIN messages AS m ON m.conversation_id = c.id
            WHERE c.project_id = ?
            GROUP BY c.id
            ORDER BY c.updated_at DESC, c.created_at DESC
            """,
            (project_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def _get_or_create_conversation(connection, project_id, conversation_id=None):
    if conversation_id:
        row = connection.execute(
            "SELECT id FROM conversations WHERE id = ? AND project_id = ?",
            (conversation_id, project_id),
        ).fetchone()
        if row:
            return row["id"]
        raise ValueError("The conversation does not belong to this project.")

    row = connection.execute(
        """
        SELECT id FROM conversations
        WHERE project_id = ?
        ORDER BY updated_at DESC, created_at DESC
        LIMIT 1
        """,
        (project_id,),
    ).fetchone()
    if row:
        return row["id"]

    new_id = uuid.uuid4().hex
    now = datetime.now(UTC).isoformat()
    connection.execute(
        """
        INSERT INTO conversations (id, project_id, title, created_at, updated_at)
        VALUES (?, ?, 'New conversation', ?, ?)
        """,
        (new_id, project_id, now, now),
    )
    return new_id


def save_message(project_id, role, content, conversation_id=None):
    """Persist a message within one project conversation."""
    if not project_id or role not in {"user", "assistant"}:
        raise ValueError("A project ID and valid message role are required.")
    if not isinstance(content, str) or not content.strip():
        return

    now = datetime.now(UTC).isoformat()
    with _connect() as connection:
        active_id = _get_or_create_conversation(
            connection, project_id, conversation_id
        )
        connection.execute(
            """
            INSERT INTO messages
            (project_id, conversation_id, role, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (project_id, active_id, role, content[:MAX_MESSAGE_LENGTH], now),
        )
        connection.execute(
            """
            UPDATE conversations SET updated_at = ?
            WHERE id = ? AND project_id = ?
            """,
            (now, active_id, project_id),
        )

        if role == "user":
            first_question = connection.execute(
                """
                SELECT content FROM messages
                WHERE conversation_id = ? AND role = 'user'
                ORDER BY id LIMIT 1
                """,
                (active_id,),
            ).fetchone()
            if first_question:
                title = first_question["content"].strip().replace("\n", " ")[:52]
                connection.execute(
                    "UPDATE conversations SET title = ? WHERE id = ?",
                    (title or "New conversation", active_id),
                )


def load_recent_messages(project_id, limit=20, conversation_id=None):
    """Load one conversation's recent turns in chronological order."""
    if not project_id:
        return []
    limit = max(1, min(int(limit), 100))

    with _connect() as connection:
        active_id = _get_or_create_conversation(
            connection, project_id, conversation_id
        )
        rows = connection.execute(
            """
            SELECT role, content FROM messages
            WHERE project_id = ? AND conversation_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (project_id, active_id, limit),
        ).fetchall()

    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


def delete_conversation(project_id, conversation_id):
    """Delete one conversation without affecting other project conversations."""
    if not project_id or not conversation_id:
        return 0

    with _connect() as connection:
        connection.execute(
            "DELETE FROM messages WHERE project_id = ? AND conversation_id = ?",
            (project_id, conversation_id),
        )
        cursor = connection.execute(
            "DELETE FROM conversations WHERE project_id = ? AND id = ?",
            (project_id, conversation_id),
        )
        return cursor.rowcount


def clear_project_memory(project_id):
    """Delete all conversations and messages belonging to one project."""
    if not project_id:
        return 0

    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM messages WHERE project_id = ?", (project_id,)
        )
        connection.execute(
            "DELETE FROM conversations WHERE project_id = ?", (project_id,)
        )
        return cursor.rowcount


def count_project_messages(project_id):
    """Return the total number of stored messages for one project."""
    if not project_id:
        return 0

    with _connect() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM messages WHERE project_id = ?", (project_id,)
        ).fetchone()
    return row[0] if row else 0
