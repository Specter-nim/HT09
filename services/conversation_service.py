"""Servicio de memoria conversacional y persistencia SQLite3 (Reto 01).

Garantiza:
- Aislamiento estricto por session_id y agent_key ('people' | 'support').
- Creación diferida de conversaciones (al enviar el primer mensaje válido, sin duplicados vacíos).
- Persistencia de mensajes, fuentes consultadas y last_response_id.
- Renombrado y eliminación exclusiva de conversaciones propias de la sesión.
"""

from __future__ import annotations

from contextlib import closing
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import CHAT_DB_PATH
from scripts.init_db import init_chat_db

ALLOWED_AGENTS = ("people", "support")


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect(db_path: Path = CHAT_DB_PATH) -> sqlite3.Connection:
    init_chat_db(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _validate_agent(agent_key: str) -> str:
    key = (agent_key or "").strip().lower()
    if key not in ALLOWED_AGENTS:
        raise ValueError(f"Agente inválido: '{agent_key}'.")
    return key


def _make_title(first_message: str) -> str:
    cleaned = " ".join((first_message or "").strip().split())
    if not cleaned:
        return "Nueva conversación"
    return cleaned[:56] + ("..." if len(cleaned) > 56 else "")


def create_conversation(
    session_id: str,
    agent_key: str,
    first_message: str,
    db_path: Path = CHAT_DB_PATH,
) -> Dict[str, Any]:
    key = _validate_agent(agent_key)
    conv_id = uuid.uuid4().hex
    now = _now_iso()
    title = _make_title(first_message)

    with closing(_connect(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, session_id, agent_key, title, last_response_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, NULL, ?, ?);
            """,
            (conv_id, session_id, key, title, now, now),
        )
        conn.commit()

    return {
        "id": conv_id,
        "session_id": session_id,
        "agent_key": key,
        "title": title,
        "last_response_id": None,
        "created_at": now,
        "updated_at": now,
    }


def list_conversations(
    session_id: str,
    agent_key: str,
    db_path: Path = CHAT_DB_PATH,
) -> List[Dict[str, Any]]:
    key = _validate_agent(agent_key)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT id, agent_key, title, created_at, updated_at
            FROM conversations
            WHERE session_id = ? AND agent_key = ?
            ORDER BY updated_at DESC, rowid DESC;
            """,
            (session_id, key),
        ).fetchall()
    return [dict(r) for r in rows]


def get_conversation(
    session_id: str,
    conversation_id: str,
    expected_agent_key: Optional[str] = None,
    db_path: Path = CHAT_DB_PATH,
) -> Optional[Dict[str, Any]]:
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            """
            SELECT id, session_id, agent_key, title, last_response_id, created_at, updated_at
            FROM conversations
            WHERE id = ? AND session_id = ?;
            """,
            (conversation_id, session_id),
        ).fetchone()
        if not row:
            return None
        conv = dict(row)
        if expected_agent_key and conv["agent_key"] != _validate_agent(expected_agent_key):
            return None

        msg_rows = conn.execute(
            """
            SELECT id, role, content, sources_json, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC;
            """,
            (conversation_id,),
        ).fetchall()

        messages = []
        for m in msg_rows:
            sources = []
            if m["sources_json"]:
                try:
                    sources = json.loads(m["sources_json"])
                except Exception:
                    sources = []
            messages.append(
                {
                    "id": m["id"],
                    "role": m["role"],
                    "content": m["content"],
                    "sources": sources,
                    "created_at": m["created_at"],
                }
            )
        conv["messages"] = messages
        return conv


def add_message(
    session_id: str,
    conversation_id: str,
    role: str,
    content: str,
    sources: Optional[List[str]] = None,
    last_response_id: Optional[str] = None,
    db_path: Path = CHAT_DB_PATH,
) -> Dict[str, Any]:
    if role not in ("user", "assistant"):
        raise ValueError("Rol inválido.")
    now = _now_iso()
    sources_json = json.dumps(sources or [], ensure_ascii=False)

    with closing(_connect(db_path)) as conn:
        owner_check = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND session_id = ?;",
            (conversation_id, session_id),
        ).fetchone()
        if not owner_check:
            raise PermissionError("La conversación no pertenece a la sesión actual.")

        cur = conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, sources_json, created_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (conversation_id, role, content, sources_json, now),
        )
        if last_response_id is not None:
            conn.execute(
                "UPDATE conversations SET last_response_id = ?, updated_at = ? WHERE id = ?;",
                (last_response_id, now, conversation_id),
            )
        else:
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                (now, conversation_id),
            )
        conn.commit()
        return {
            "id": cur.lastrowid,
            "role": role,
            "content": content,
            "sources": sources or [],
            "created_at": now,
        }


def rename_conversation(
    session_id: str,
    conversation_id: str,
    new_title: str,
    db_path: Path = CHAT_DB_PATH,
) -> Optional[Dict[str, Any]]:
    cleaned = " ".join((new_title or "").strip().split())
    if not cleaned:
        raise ValueError("El título no puede estar vacío.")
    cleaned = cleaned[:80]
    now = _now_iso()

    with closing(_connect(db_path)) as conn:
        cur = conn.execute(
            """
            UPDATE conversations
            SET title = ?, updated_at = ?
            WHERE id = ? AND session_id = ?;
            """,
            (cleaned, now, conversation_id, session_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT id, agent_key, title, created_at, updated_at FROM conversations WHERE id = ?;",
            (conversation_id,),
        ).fetchone()
        return dict(row) if row else None


def delete_conversation(
    session_id: str,
    conversation_id: str,
    db_path: Path = CHAT_DB_PATH,
) -> bool:
    with closing(_connect(db_path)) as conn:
        cur = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND session_id = ?;",
            (conversation_id, session_id),
        )
        conn.commit()
        return cur.rowcount > 0
