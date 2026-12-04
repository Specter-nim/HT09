"""Script administrativo local para actualizar un ticket en data/gootwork_support.db.

Uso (ejemplo para demostración en vivo del Reto 02):
    .venv/Scripts/python.exe scripts/update_ticket.py --code TK-001 --status "En proceso"
    .venv/Scripts/python.exe scripts/update_ticket.py --code TK-001 --status "Resuelto" --technician "Lucía Paredes"
"""

from __future__ import annotations

import argparse
from contextlib import closing
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import SUPPORT_DB_PATH

ALLOWED_STATUSES = ("Pendiente", "En proceso", "En espera", "Resuelto", "Cerrado", "Reabierto")
ALLOWED_PRIORITIES = ("P1", "P2", "P3", "P4")


def update_ticket(
    ticket_code: str,
    status: str | None = None,
    priority: str | None = None,
    technician: str | None = None,
    db_path: Path = SUPPORT_DB_PATH,
) -> dict:
    code = ticket_code.strip().upper()
    if status and status not in ALLOWED_STATUSES:
        raise ValueError(f"Estado inválido '{status}'. Permitidos: {', '.join(ALLOWED_STATUSES)}")
    if priority and priority not in ALLOWED_PRIORITIES:
        raise ValueError(f"Prioridad inválida '{priority}'. Permitidas: {', '.join(ALLOWED_PRIORITIES)}")
    if not any([status, priority, technician]):
        raise ValueError("Debes especificar al menos --status, --priority o --technician.")

    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM tickets WHERE ticket_code = ?;", (code,)).fetchone()
        if not row:
            raise LookupError(f"No existe el ticket '{code}' en {db_path}.")

        new_status = status or row["status"]
        new_priority = priority or row["priority"]
        new_technician = technician.strip() if technician else row["assigned_technician"]
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """
            UPDATE tickets
            SET status = ?, priority = ?, assigned_technician = ?, updated_at = ?
            WHERE ticket_code = ?;
            """,
            (new_status, new_priority, new_technician, now_str, code),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM tickets WHERE ticket_code = ?;", (code,)).fetchone()
        return dict(updated)


def main() -> int:
    parser = argparse.ArgumentParser(description="Actualización administrativa de tickets en GootWork Support DB.")
    parser.add_argument("--code", required=True, help="Código del ticket (ej. TK-001)")
    parser.add_argument("--status", choices=ALLOWED_STATUSES, help="Nuevo estado del ticket")
    parser.add_argument("--priority", choices=ALLOWED_PRIORITIES, help="Nueva prioridad (P1..P4)")
    parser.add_argument("--technician", help="Nuevo técnico responsable")
    args = parser.parse_args()

    try:
        updated = update_ticket(
            ticket_code=args.code,
            status=args.status,
            priority=args.priority,
            technician=args.technician,
        )
        print(
            f"[OK] Ticket {updated['ticket_code']} actualizado -> "
            f"Estado: {updated['status']} | Prioridad: {updated['priority']} | "
            f"Técnico: {updated['assigned_technician']} | Actualizado: {updated['updated_at']}"
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
