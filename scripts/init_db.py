"""Script de inicialización de bases de datos SQLite3 para GootWork AI Hub.

Crea las bases de datos en las rutas centralizadas de config.py:
- entorno local: data/gootwork_chat.db y data/gootwork_support.db
- Vercel: /tmp/gootwork/data/gootwork_chat.db y /tmp/gootwork/data/gootwork_support.db

El almacenamiento temporal de Vercel no garantiza persistencia entre reinicios o instancias.
"""

from __future__ import annotations

from contextlib import closing
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import CHAT_DB_PATH, DATA_DIR, DEFAULT_LAB_USER, SUPPORT_DB_PATH


SEED_TICKETS = [
    ("TK-001", "Falla de conexión Wi-Fi en oficina piso 2", "El equipo pierde conectividad intermitente con la red corporativa GootWork-Corp.", "Redes y Conectividad", "P1", "Pendiente", "Carlos Mendoza", DEFAULT_LAB_USER, "2026-11-28 08:30:00", "2026-11-28 08:30:00"),
    ("TK-002", "Bloqueo de cuenta de correo corporativo", "Usuario reporta bloqueo tras intentos fallidos de inicio de sesión en Outlook.", "Accesos y Cuentas", "P1", "En proceso", "Lucía Paredes", DEFAULT_LAB_USER, "2026-11-28 09:15:00", "2026-11-28 10:00:00"),
    ("TK-003", "Error al generar reportes en sistema ERP", "Al exportar el reporte mensual el sistema muestra error de tiempo de espera.", "Software Corporativo", "P2", "En espera", "Diego Rojas", DEFAULT_LAB_USER, "2026-11-29 11:00:00", "2026-11-29 14:20:00"),
    ("TK-004", "Impresora multifuncional sin respuesta en Administración", "La impresora de red no recibe trabajos desde equipos con Windows 11.", "Hardware y Periféricos", "P3", "Pendiente", "Carlos Mendoza", DEFAULT_LAB_USER, "2026-11-29 13:45:00", "2026-11-29 13:45:00"),
    ("TK-005", "Solicitud de instalación de cliente VPN", "Requiere acceso VPN corporativo para trabajo híbrido autorizado.", "Redes y Conectividad", "P2", "Resuelto", "Sofía Quispe", DEFAULT_LAB_USER, "2026-11-25 10:10:00", "2026-11-26 16:40:00"),
    ("TK-006", "Lentitud extrema en laptop asignada", "El equipo tarda más de 5 minutos en iniciar sesión y abrir aplicaciones ofimáticas.", "Hardware y Periféricos", "P3", "En proceso", "Diego Rojas", DEFAULT_LAB_USER, "2026-11-30 09:00:00", "2026-12-01 09:30:00"),
    ("TK-007", "Activación de autenticación multifactor (MFA)", "Configuración inicial de Microsoft Authenticator para cuenta corporativa.", "Seguridad Informática", "P2", "Cerrado", "Lucía Paredes", DEFAULT_LAB_USER, "2026-11-20 08:00:00", "2026-11-20 11:15:00"),
    ("TK-008", "Caída de acceso a carpeta compartida de Finanzas", "Muestra mensaje de acceso denegado al intentar abrir el recurso de red.", "Accesos y Cuentas", "P1", "Reabierto", "Sofía Quispe", DEFAULT_LAB_USER, "2026-12-01 08:20:00", "2026-12-02 10:05:00"),
    ("TK-009", "Actualización de licencia de Microsoft 365", "Aviso de licencia próxima a vencer en Word y Excel.", "Software Corporativo", "P3", "Pendiente", "Lucía Paredes", DEFAULT_LAB_USER, "2026-12-01 14:10:00", "2026-12-01 14:10:00"),
    ("TK-010", "Falla de audio en reuniones de Microsoft Teams", "El micrófono integrado no es detectado durante videollamadas.", "Hardware y Periféricos", "P4", "Resuelto", "Carlos Mendoza", DEFAULT_LAB_USER, "2026-11-27 15:00:00", "2026-11-28 11:30:00"),
    ("TK-011", "Alerta de correo sospechoso (posible phishing)", "Se recibió correo externo solicitando validación urgente de credenciales.", "Seguridad Informática", "P1", "En proceso", "Sofía Quispe", DEFAULT_LAB_USER, "2026-12-02 09:40:00", "2026-12-02 10:15:00"),
    ("TK-012", "Error de sincronización en OneDrive", "Los archivos locales no se suben a la nube desde hace dos días.", "Software Corporativo", "P3", "En espera", "Diego Rojas", DEFAULT_LAB_USER, "2026-12-02 11:25:00", "2026-12-02 16:00:00"),
    ("TK-013", "Cambio de monitor con parpadeo intermitente", "La pantalla secundaria presenta líneas horizontales al conectar por HDMI.", "Hardware y Periféricos", "P3", "Pendiente", "Carlos Mendoza", DEFAULT_LAB_USER, "2026-12-03 08:50:00", "2026-12-03 08:50:00"),
    ("TK-014", "Restablecimiento de acceso al portal interno", "Error de credenciales inválidas en la intranet corporativa.", "Accesos y Cuentas", "P2", "Resuelto", "Lucía Paredes", DEFAULT_LAB_USER, "2026-11-26 10:00:00", "2026-11-26 12:00:00"),
    ("TK-015", "Desconexión frecuente de VPN desde domicilio", "La sesión VPN se cierra cada 15 minutos con error de tiempo de espera.", "Redes y Conectividad", "P2", "Pendiente", "Sofía Quispe", DEFAULT_LAB_USER, "2026-12-03 14:00:00", "2026-12-03 14:00:00"),
    ("TK-016", "Solicitud de permiso de lectura en repositorio interno", "Acceso requerido para consulta de manuales técnicos del área.", "Accesos y Cuentas", "P4", "Cerrado", "Lucía Paredes", "maria.lopez@gootwork.sac", "2026-11-22 09:30:00", "2026-11-22 15:10:00"),
    ("TK-017", "Falla en lector de código de barras de almacén", "El escáner USB no registra lecturas en el sistema de inventario.", "Hardware y Periféricos", "P2", "En proceso", "Carlos Mendoza", "jorge.ramirez@gootwork.sac", "2026-12-01 16:20:00", "2026-12-02 09:00:00"),
    ("TK-018", "Error al firmar documentos PDF corporativos", "El certificado digital muestra advertencia de cadena no verificada.", "Seguridad Informática", "P2", "En espera", "Sofía Quispe", "maria.lopez@gootwork.sac", "2026-12-02 13:15:00", "2026-12-02 17:30:00"),
    ("TK-019", "Configuración de firma corporativa en Outlook", "Asistencia para aplicar plantilla oficial de firma institucional.", "Software Corporativo", "P4", "Cerrado", "Diego Rojas", "jorge.ramirez@gootwork.sac", "2026-11-24 10:45:00", "2026-11-24 11:20:00"),
    ("TK-020", "Corte total de red cableada en módulo de atención", "Tres estaciones de trabajo sin enlace Ethernet en zona de recepción.", "Redes y Conectividad", "P1", "Pendiente", "Carlos Mendoza", "ana.torres@gootwork.sac", "2026-12-03 17:10:00", "2026-12-03 17:10:00"),
]


def _ensure_parent(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)


def init_chat_db(db_path: Path = CHAT_DB_PATH) -> None:
    _ensure_parent(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                agent_key TEXT NOT NULL CHECK(agent_key IN ('people', 'support')),
                title TEXT NOT NULL,
                last_response_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                sources_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_conv_session_agent ON conversations(session_id, agent_key, updated_at DESC);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, id ASC);"
        )
        conn.commit()


def init_support_db(db_path: Path = SUPPORT_DB_PATH, reset: bool = False) -> int:
    _ensure_parent(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        if reset:
            conn.execute("DROP TABLE IF EXISTS tickets;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_code TEXT PRIMARY KEY,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL CHECK(priority IN ('P1', 'P2', 'P3', 'P4')),
                status TEXT NOT NULL CHECK(status IN ('Pendiente', 'En proceso', 'En espera', 'Resuelto', 'Cerrado', 'Reabierto')),
                assigned_technician TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_priority ON tickets(priority);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_owner ON tickets(owner_email);")

        existing_count = conn.execute("SELECT COUNT(*) FROM tickets;").fetchone()[0]
        if existing_count == 0:
            conn.executemany(
                """
                INSERT INTO tickets (
                    ticket_code, subject, description, category, priority,
                    status, assigned_technician, owner_email, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                SEED_TICKETS,
            )
            conn.commit()
            return len(SEED_TICKETS)
        return existing_count


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    init_chat_db()
    total_tickets = init_support_db()
    print(f"[OK] Base de chat inicializada en: {CHAT_DB_PATH}")
    print(f"[OK] Base de soporte inicializada en: {SUPPORT_DB_PATH} ({total_tickets} tickets disponibles)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
