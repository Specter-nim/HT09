"""Servicio de consulta dinámica de tickets en SQLite3 (Reto 02 — Solo lectura).

Herramientas exclusivas de GootWork Support:
- get_ticket
- list_tickets
- get_ticket_statistics

Reglas de seguridad:
- Abre la base de datos en modo estrictamente de solo lectura (?mode=ro).
- Todas las consultas son SQL parametrizadas.
- Argumentos validados con listas permitidas y expresiones regulares.
- Autorización por propietario (owner_email) aplicada desde el backend.
- Prohibida cualquier operación de escritura (INSERT, UPDATE, DELETE, DROP, ALTER).
"""

from __future__ import annotations

from contextlib import closing
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import DEFAULT_LAB_USER, SUPPORT_DB_PATH

ALLOWED_STATUSES = ("Pendiente", "En proceso", "En espera", "Resuelto", "Cerrado", "Reabierto")
ALLOWED_PRIORITIES = ("P1", "P2", "P3", "P4")
ALLOWED_TOOLS = ("get_ticket", "list_tickets", "get_ticket_statistics")
TICKET_CODE_REGEX = re.compile(r"^TK-\d{3,5}$", re.IGNORECASE)


def _connect_readonly(db_path: Path = SUPPORT_DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError("La base de datos de tickets no está disponible en este momento.")
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_support_tools_schema() -> List[Dict[str, Any]]:
    """Definición de herramientas de solo lectura para Function Calling de GootWork Support."""
    return [
        {
            "type": "function",
            "name": "get_ticket",
            "description": "Obtiene el estado y detalle actual de un ticket específico autorizado por código (ej. TK-001).",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_code": {
                        "type": "string",
                        "description": "Código del ticket en formato TK-XXX (ej. TK-001).",
                    }
                },
                "required": ["ticket_code"],
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "list_tickets",
            "description": "Lista tickets autorizados filtrados opcionalmente por estado, prioridad o categoría.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": list(ALLOWED_STATUSES),
                        "description": "Estado del ticket.",
                    },
                    "priority": {
                        "type": "string",
                        "enum": list(ALLOWED_PRIORITIES),
                        "description": "Prioridad del ticket (P1, P2, P3, P4).",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20,
                        "description": "Cantidad máxima de tickets a devolver (1 a 20).",
                    },
                },
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "get_ticket_statistics",
            "description": "Devuelve estadísticas actuales (conteos por estado y prioridad) de los tickets autorizados.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    ]


def get_ticket(
    ticket_code: str,
    owner_email: str = DEFAULT_LAB_USER,
    db_path: Path = SUPPORT_DB_PATH,
) -> Dict[str, Any]:
    code = (ticket_code or "").strip().upper()
    if not TICKET_CODE_REGEX.match(code):
        return {
            "ok": False,
            "error": "Formato de código de ticket inválido. Usa el formato TK-001.",
        }

    try:
        with closing(_connect_readonly(db_path)) as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_code = ?;",
                (code,),
            ).fetchone()
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    except sqlite3.Error:
        return {"ok": False, "error": "No fue posible consultar la base de datos de tickets."}

    if not row:
        return {
            "ok": False,
            "not_found": True,
            "error": f"No se encontró el ticket {code}.",
        }

    if row["owner_email"].lower() != owner_email.strip().lower():
        return {
            "ok": False,
            "unauthorized": True,
            "error": f"No tienes autorización para consultar el ticket {code}.",
        }

    return {"ok": True, "ticket": dict(row)}


def list_tickets(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 10,
    owner_email: str = DEFAULT_LAB_USER,
    db_path: Path = SUPPORT_DB_PATH,
) -> Dict[str, Any]:
    clauses = ["LOWER(owner_email) = LOWER(?)"]
    params: List[Any] = [owner_email.strip()]

    if status is not None:
        st = str(status).strip()
        if st not in ALLOWED_STATUSES:
            return {"ok": False, "error": f"Estado no permitido: '{st}'."}
        clauses.append("status = ?")
        params.append(st)

    if priority is not None:
        pr = str(priority).strip().upper()
        if pr not in ALLOWED_PRIORITIES:
            return {"ok": False, "error": f"Prioridad no permitida: '{pr}'."}
        clauses.append("priority = ?")
        params.append(pr)

    try:
        safe_limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError):
        safe_limit = 10

    query = (
        "SELECT ticket_code, subject, category, priority, status, assigned_technician, updated_at "
        f"FROM tickets WHERE {' AND '.join(clauses)} "
        "ORDER BY ticket_code ASC LIMIT ?;"
    )
    params.append(safe_limit)

    try:
        with closing(_connect_readonly(db_path)) as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    except sqlite3.Error:
        return {"ok": False, "error": "No fue posible consultar la base de datos de tickets."}

    return {
        "ok": True,
        "count": len(rows),
        "tickets": [dict(r) for r in rows],
    }


def get_ticket_statistics(
    owner_email: str = DEFAULT_LAB_USER,
    db_path: Path = SUPPORT_DB_PATH,
) -> Dict[str, Any]:
    try:
        with closing(_connect_readonly(db_path)) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE LOWER(owner_email) = LOWER(?);",
                (owner_email.strip(),),
            ).fetchone()[0]

            by_status = {
                row["status"]: row["cnt"]
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM tickets WHERE LOWER(owner_email) = LOWER(?) GROUP BY status;",
                    (owner_email.strip(),),
                ).fetchall()
            }

            by_priority = {
                row["priority"]: row["cnt"]
                for row in conn.execute(
                    "SELECT priority, COUNT(*) AS cnt FROM tickets WHERE LOWER(owner_email) = LOWER(?) GROUP BY priority;",
                    (owner_email.strip(),),
                ).fetchall()
            }
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    except sqlite3.Error:
        return {"ok": False, "error": "No fue posible consultar las estadísticas de tickets."}

    return {
        "ok": True,
        "total_authorized_tickets": total,
        "by_status": by_status,
        "by_priority": by_priority,
    }


def execute_support_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    owner_email: str = DEFAULT_LAB_USER,
    db_path: Path = SUPPORT_DB_PATH,
) -> Dict[str, Any]:
    """Despacha exclusivamente herramientas de la lista permitida de solo lectura."""
    if tool_name not in ALLOWED_TOOLS:
        return {"ok": False, "error": f"Herramienta no autorizada: '{tool_name}'."}

    args = arguments if isinstance(arguments, dict) else {}
    if tool_name == "get_ticket":
        return get_ticket(
            ticket_code=str(args.get("ticket_code", "")),
            owner_email=owner_email,
            db_path=db_path,
        )
    if tool_name == "list_tickets":
        return list_tickets(
            status=args.get("status"),
            priority=args.get("priority"),
            limit=args.get("limit", 10),
            owner_email=owner_email,
            db_path=db_path,
        )
    if tool_name == "get_ticket_statistics":
        return get_ticket_statistics(owner_email=owner_email, db_path=db_path)

    return {"ok": False, "error": "Herramienta no soportada."}
