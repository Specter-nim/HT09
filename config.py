"""Configuración centralizada de GootWork AI Hub."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))

# Vercel monta el proyecto como solo lectura. Los archivos SQLite pueden escribirse
# únicamente en /tmp y no tienen persistencia garantizada entre invocaciones o instancias.
if IS_VERCEL:
    DATA_DIR = Path("/tmp/gootwork/data")
else:
    DATA_DIR = BASE_DIR / "data"

# Mantiene los nombres originales y permite configurar rutas personalizadas solo localmente.
if IS_VERCEL:
    CHAT_DB_PATH = DATA_DIR / "gootwork_chat.db"
    SUPPORT_DB_PATH = DATA_DIR / "gootwork_support.db"
else:
    CHAT_DB_PATH = Path(os.getenv("CHAT_DB_PATH", str(DATA_DIR / "gootwork_chat.db")))
    SUPPORT_DB_PATH = Path(os.getenv("SUPPORT_DB_PATH", str(DATA_DIR / "gootwork_support.db")))

AUTH_RECORD_PATH = DATA_DIR / ".auth_record.json"

FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "0").strip() == "1"
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "gootwork-dev-local-session-key")

FOUNDRY_PROJECT_ENDPOINT = os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip()
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "").strip() or None
AZURE_AUTH_MODE = os.getenv("AZURE_AUTH_MODE", "device_code").strip().lower()

MAX_MESSAGE_LENGTH = int(os.getenv("MAX_MESSAGE_LENGTH", "2000"))
MAX_FUNCTION_CALL_ROUNDS = int(os.getenv("MAX_FUNCTION_CALL_ROUNDS", "4"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "60"))

# Identidad ficticia de laboratorio para autorización de tickets en entorno local
# (No sustituye un sistema corporativo de autenticación empresarial real).
DEFAULT_LAB_USER = os.getenv("DEFAULT_LAB_USER", "adriel.vergaray@gootwork.sac")

AGENTS_CONFIG = {
    "people": {
        "key": "people",
        "name": "GootWork People",
        "foundry_name": (os.getenv("AGENT_PEOPLE_NAME") or os.getenv("AGENT_1_NAME") or "GootWorkPeople").strip(),
        "area": "Recursos Humanos",
        "slogan": "Tu bienestar laboral, nuestra prioridad.",
        "description": "Orientación sobre vacaciones, permisos, horarios, beneficios, incorporación y normativa interna de GootWork S.A.C.",
        "color": "#718B79",
        "manual": "GootWork_Manual_Recursos_Humanos.pdf",
        "instructions_file": str(BASE_DIR / "docs" / "instrucciones" / "GootWorkPeople.txt"),
        "suggested_questions": [
            "¿Cuál es el procedimiento para solicitar vacaciones en GootWork?",
            "¿Qué debo hacer si llego tarde a mi centro de trabajo?",
            "¿Qué beneficios laborales ofrece GootWork a sus trabajadores?",
            "¿Cómo puedo solicitar un permiso por motivos personales?",
            "¿Cuál es el proceso de incorporación de un nuevo trabajador?",
        ],
    },
    "support": {
        "key": "support",
        "name": "GootWork Support",
        "foundry_name": (os.getenv("AGENT_SUPPORT_NAME") or os.getenv("AGENT_2_NAME") or "GootWorkSupport").strip(),
        "area": "Soporte Técnico y Atención al Cliente",
        "slogan": "Soluciones inteligentes, soporte eficiente.",
        "description": "Asistencia sobre servicios tecnológicos, diagnóstico básico, accesos, incidencias y consulta dinámica de tickets.",
        "color": "#587487",
        "manual": "GootWork_Manual_Soporte_Tecnico.pdf",
        "instructions_file": str(BASE_DIR / "docs" / "instrucciones" / "GootWorkSupport.txt"),
        "suggested_questions": [
            "¿Qué servicios tecnológicos ofrece GootWork?",
            "¿Qué debo hacer si no puedo iniciar sesión en mi cuenta?",
            "¿Cómo se determina la prioridad de una incidencia informática?",
            "¿Cuál es el estado actual de TK-001?",
            "¿Qué tickets están pendientes y cuántas incidencias P1 existen?",
        ],
    },
}
