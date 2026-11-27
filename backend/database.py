from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any
import uuid


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "app.db"


def utcNowIso() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolveDbPath(rawPath: str | Path | None = None) -> Path:
    if rawPath is None:
        return DEFAULT_DB_PATH
    path = Path(rawPath)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def getConnection(dbPath: str | Path | None = None) -> sqlite3.Connection:
    resolvedPath = resolveDbPath(dbPath)
    resolvedPath.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolvedPath)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def initDb(dbPath: str | Path | None = None) -> None:
    with getConnection(dbPath) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                slot TEXT NOT NULL,
                title TEXT NOT NULL,
                createdAt TEXT NOT NULL,
                updatedAt TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idxConversationsSlotUpdated
            ON conversations (slot, updatedAt DESC);

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversationId TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('system', 'user', 'assistant')),
                content TEXT NOT NULL,
                createdAt TEXT NOT NULL,
                FOREIGN KEY (conversationId) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idxMessagesConversationId
            ON messages (conversationId, id ASC);
            """
        )


def buildTitleFromPrompt(promptText: str, maxLen: int = 48) -> str:
    cleaned = " ".join(promptText.strip().split())
    if not cleaned:
        return "New Chat"
    if len(cleaned) <= maxLen:
        return cleaned
    return f"{cleaned[: maxLen - 3].rstrip()}..."


def createConversation(
    slotName: str,
    title: str = "New Chat",
    dbPath: str | Path | None = None,
) -> dict[str, Any]:
    initDb(dbPath)
    conversationId = str(uuid.uuid4())
    now = utcNowIso()
    cleanTitle = title.strip() or "New Chat"

    with getConnection(dbPath) as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, slot, title, createdAt, updatedAt)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversationId, slotName, cleanTitle, now, now),
        )
        row = conn.execute(
            """
            SELECT id, slot, title, createdAt, updatedAt
            FROM conversations
            WHERE id = ?
            """,
            (conversationId,),
        ).fetchone()

    return dict(row) if row else {
        "id": conversationId,
        "slot": slotName,
        "title": cleanTitle,
        "createdAt": now,
        "updatedAt": now,
    }


def listConversations(
    slotName: str | None = None,
    dbPath: str | Path | None = None,
) -> list[dict[str, Any]]:
    initDb(dbPath)
    with getConnection(dbPath) as conn:
        if slotName:
            rows = conn.execute(
                """
                SELECT id, slot, title, createdAt, updatedAt
                FROM conversations
                WHERE slot = ?
                ORDER BY updatedAt DESC
                """,
                (slotName,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, slot, title, createdAt, updatedAt
                FROM conversations
                ORDER BY updatedAt DESC
                """
            ).fetchall()

    return [dict(row) for row in rows]


def getConversation(
    conversationId: str,
    dbPath: str | Path | None = None,
) -> dict[str, Any] | None:
    initDb(dbPath)
    with getConnection(dbPath) as conn:
        row = conn.execute(
            """
            SELECT id, slot, title, createdAt, updatedAt
            FROM conversations
            WHERE id = ?
            """,
            (conversationId,),
        ).fetchone()

    return dict(row) if row else None


def getMessages(
    conversationId: str,
    dbPath: str | Path | None = None,
) -> list[dict[str, Any]]:
    initDb(dbPath)
    with getConnection(dbPath) as conn:
        rows = conn.execute(
            """
            SELECT id, conversationId, role, content, createdAt
            FROM messages
            WHERE conversationId = ?
            ORDER BY id ASC
            """,
            (conversationId,),
        ).fetchall()

    return [dict(row) for row in rows]


def addMessage(
    conversationId: str,
    role: str,
    content: str,
    dbPath: str | Path | None = None,
    autoTitleFromUser: bool = True,
) -> dict[str, Any]:
    initDb(dbPath)
    if role not in ("system", "user", "assistant"):
        raise ValueError(f"Invalid message role '{role}'.")

    now = utcNowIso()
    with getConnection(dbPath) as conn:
        conv = conn.execute(
            "SELECT id, title FROM conversations WHERE id = ?",
            (conversationId,),
        ).fetchone()
        if not conv:
            raise KeyError(f"Conversation '{conversationId}' not found.")

        cursor = conn.execute(
            """
            INSERT INTO messages (conversationId, role, content, createdAt)
            VALUES (?, ?, ?, ?)
            """,
            (conversationId, role, content, now),
        )
        messageId = cursor.lastrowid

        nextTitle = conv["title"]
        if role == "user" and autoTitleFromUser and conv["title"] == "New Chat":
            nextTitle = buildTitleFromPrompt(content)

        conn.execute(
            """
            UPDATE conversations
            SET title = ?, updatedAt = ?
            WHERE id = ?
            """,
            (nextTitle, now, conversationId),
        )

        row = conn.execute(
            """
            SELECT id, conversationId, role, content, createdAt
            FROM messages
            WHERE id = ?
            """,
            (messageId,),
        ).fetchone()

    return dict(row) if row else {
        "id": messageId,
        "conversationId": conversationId,
        "role": role,
        "content": content,
        "createdAt": now,
    }


def deleteConversation(
    conversationId: str,
    dbPath: str | Path | None = None,
) -> bool:
    initDb(dbPath)
    with getConnection(dbPath) as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversationId,),
        )
        return cursor.rowcount > 0