"""Persistent, bounded conversation history backed by SQLite."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import TypedDict


class Message(TypedDict):
    role: str
    content: str
    created_at: str


class SQLiteConversationMemory:
    """Store conversation turns on disk, retaining a bounded history per session.

    The database path is supplied by the application. Keep it in a user-data
    directory and out of source control; do not store API keys or credentials
    in conversation memory.
    """

    def __init__(self, database_path: str | Path, *, max_messages: int = 30) -> None:
        if isinstance(max_messages, bool) or not isinstance(max_messages, int) or max_messages < 1:
            raise ValueError("max_messages must be a positive integer.")
        self.database_path = Path(database_path).expanduser()
        self.max_messages = max_messages
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection and always close it, including on Windows."""

        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.database_path), timeout=5.0)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_conversation_session_id
                ON conversation_messages(session_id, id)
                """
            )

    def add_message(self, session_id: str, role: str, content: str) -> None:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string.")
        if not isinstance(role, str) or not role.strip():
            raise ValueError("role must be a non-empty string.")
        if not isinstance(content, str):
            raise TypeError("content must be a string.")

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversation_messages(session_id, role, content)
                VALUES (?, ?, ?)
                """,
                (session_id.strip(), role.strip(), content),
            )
            connection.execute(
                """
                DELETE FROM conversation_messages
                WHERE session_id = ?
                  AND id NOT IN (
                      SELECT id
                      FROM conversation_messages
                      WHERE session_id = ?
                      ORDER BY id DESC
                      LIMIT ?
                  )
                """,
                (session_id.strip(), session_id.strip(), self.max_messages),
            )

    def recent_messages(self, session_id: str, *, limit: int | None = None) -> list[Message]:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string.")
        requested_limit = self.max_messages if limit is None else limit
        if isinstance(requested_limit, bool) or not isinstance(requested_limit, int) or requested_limit < 1:
            raise ValueError("limit must be a positive integer.")

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT role, content, created_at
                FROM conversation_messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id.strip(), requested_limit),
            ).fetchall()

        return [
            {
                "role": row["role"],
                "content": row["content"],
                "created_at": row["created_at"],
            }
            for row in reversed(rows)
        ]

    def clear_session(self, session_id: str) -> None:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string.")
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM conversation_messages WHERE session_id = ?",
                (session_id.strip(),),
            )
