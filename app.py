"""Aplicación web Flask — GootWork AI Hub.

Ejecución local:
    .venv/Scripts/python.exe app.py
Disponible en:
    http://127.0.0.1:5000
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from flask import Flask, Response, jsonify, request, send_from_directory, session, stream_with_context

logger = logging.getLogger("gootwork.app")

from config import (
    AGENTS_CONFIG,
    AZURE_AUTH_MODE,
    CHAT_DB_PATH,
    DATA_DIR,
    DEFAULT_LAB_USER,
    FLASK_DEBUG,
    FLASK_HOST,
    FLASK_PORT,
    FLASK_SECRET_KEY,
    FOUNDRY_PROJECT_ENDPOINT,
    IS_VERCEL,
    MAX_MESSAGE_LENGTH,
    SUPPORT_DB_PATH,
)
from scripts.init_db import init_chat_db, init_support_db
from services import auth_service, conversation_service, foundry_service, scope_service

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.secret_key = FLASK_SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Inicializar bases de datos locales al arrancar
init_chat_db(CHAT_DB_PATH)
init_support_db(SUPPORT_DB_PATH)


def _get_session_id() -> str:
    if "gw_session_id" not in session:
        session["gw_session_id"] = uuid.uuid4().hex
    return session["gw_session_id"]


@app.route("/")
def index():
    _get_session_id()
    return send_from_directory(app.static_folder, "index.html")


def _get_missing_env_vars(effective_auth_mode: str) -> list[str]:
    """Devuelve únicamente los NOMBRES de variables requeridas faltantes (nunca valores)."""
    missing: list[str] = []
    if not os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip():
        missing.append("FOUNDRY_PROJECT_ENDPOINT")
    if effective_auth_mode == "client_secret":
        for var_name in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"):
            if not os.getenv(var_name, "").strip():
                missing.append(var_name)
    return missing


@app.route("/api/health", methods=["GET"])
def health():
    try:
        effective_auth_mode = auth_service.get_auth_mode()
    except ValueError:
        effective_auth_mode = AZURE_AUTH_MODE
    endpoint_configured = bool(os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip())
    missing_env = _get_missing_env_vars(effective_auth_mode)
    payload = {
        "status": "ok",
        "chat_db_ready": CHAT_DB_PATH.exists(),
        "support_db_ready": SUPPORT_DB_PATH.exists(),
        "foundry_configured": endpoint_configured,
        "credentials_configured": len(missing_env) == 0,
        "missing_env_vars": missing_env,
        "auth_mode": effective_auth_mode,
        "is_vercel": IS_VERCEL,
        "pending_device_code": auth_service.get_pending_device_code(),
        "agents": list(AGENTS_CONFIG.keys()),
        "resolved_agents": foundry_service.get_allowed_agents(),
    }
    if request.args.get("diag") == "1" and endpoint_configured and not missing_env:
        payload["diagnostics"] = foundry_service.diagnose_foundry_connectivity()
    return jsonify(payload)


@app.route("/api/agents", methods=["GET"])
def get_agents():
    _get_session_id()
    public_agents = {}
    for key, cfg in AGENTS_CONFIG.items():
        public_agents[key] = {
            "key": cfg["key"],
            "name": cfg["name"],
            "area": cfg["area"],
            "slogan": cfg["slogan"],
            "description": cfg["description"],
            "color": cfg["color"],
            "suggested_questions": cfg["suggested_questions"],
        }
    return jsonify({"agents": public_agents})


@app.route("/api/conversations", methods=["GET"])
def list_conversations():
    sid = _get_session_id()
    agent_key = (request.args.get("agent") or "").strip().lower()
    if agent_key not in AGENTS_CONFIG:
        return jsonify({"error": "Agente no válido."}), 400
    items = conversation_service.list_conversations(sid, agent_key)
    return jsonify({"conversations": items})


@app.route("/api/conversations/<conversation_id>", methods=["GET"])
def get_conversation(conversation_id: str):
    sid = _get_session_id()
    agent_key = (request.args.get("agent") or "").strip().lower() or None
    conv = conversation_service.get_conversation(sid, conversation_id, expected_agent_key=agent_key)
    if not conv:
        return jsonify({"error": "Conversación no encontrada."}), 404
    return jsonify(
        {
            "conversation": {
                "id": conv["id"],
                "agent_key": conv["agent_key"],
                "title": conv["title"],
                "created_at": conv["created_at"],
                "updated_at": conv["updated_at"],
                "messages": conv["messages"],
            }
        }
    )


@app.route("/api/conversations/<conversation_id>", methods=["PATCH"])
def rename_conversation(conversation_id: str):
    sid = _get_session_id()
    payload = request.get_json(silent=True) or {}
    new_title = payload.get("title", "")
    try:
        updated = conversation_service.rename_conversation(sid, conversation_id, new_title)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not updated:
        return jsonify({"error": "Conversación no encontrada."}), 404
    return jsonify({"conversation": updated})


@app.route("/api/conversations/<conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id: str):
    sid = _get_session_id()
    deleted = conversation_service.delete_conversation(sid, conversation_id)
    if not deleted:
        return jsonify({"error": "Conversación no encontrada."}), 404
    return jsonify({"deleted": True})


@app.route("/api/chat", methods=["POST"])
def chat():
    sid = _get_session_id()
    payload = request.get_json(silent=True) or {}

    agent_key = (payload.get("agent") or "").strip().lower()
    if agent_key not in AGENTS_CONFIG:
        return jsonify({"error": "Agente no autorizado."}), 400

    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "El mensaje no puede estar vacío."}), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({"error": f"El mensaje excede el límite de {MAX_MESSAGE_LENGTH} caracteres."}), 400

    conversation_id = (payload.get("conversation_id") or "").strip() or None
    existing_conv = None
    history = []

    if conversation_id:
        existing_conv = conversation_service.get_conversation(sid, conversation_id, expected_agent_key=agent_key)
        if not existing_conv:
            return jsonify({"error": "Conversación no válida para esta sesión o agente."}), 404
        history = existing_conv.get("messages", [])

    # Crear conversación persistente solo cuando se envía el primer mensaje válido
    if existing_conv is None:
        created = conversation_service.create_conversation(sid, agent_key, message)
        conversation_id = created["id"]
        last_response_id = None
    else:
        last_response_id = existing_conv.get("last_response_id")

    # Guardar mensaje del usuario
    conversation_service.add_message(sid, conversation_id, "user", message)

    # Capa 2: Validación contextual de alcance temático
    classification = scope_service.classify_query(agent_key, message, history=history)

    if not classification.get("allow_foundry", False):
        assistant_text = classification["safe_response"]
        sources = []
        saved = conversation_service.add_message(
            sid,
            conversation_id,
            "assistant",
            assistant_text,
            sources=sources,
        )
        return jsonify(
            {
                "conversation_id": conversation_id,
                "message": saved,
            }
        )

    # Capa 3: Invocación real al agente en Microsoft Foundry (con Function Calling solo para Support)
    try:
        foundry_result = foundry_service.invoke_agent(
            agent_key=agent_key,
            user_message=message,
            previous_response_id=last_response_id,
            owner_email=DEFAULT_LAB_USER,
            reinforcement_note=classification.get("reinforcement_note"),
        )
    except Exception as exc:
        try:
            mode = auth_service.get_auth_mode()
        except ValueError:
            mode = AZURE_AUTH_MODE
        err_info = foundry_service.extract_safe_error_info(exc)
        logger.error(
            "chat_invoke endpoint=/api/chat agent=%s resolved_agent=%s stage=foundry status=failed error_type=%s http_status=%s aadsts=%s error_code=%s missing_env=%s",
            agent_key,
            foundry_service.get_allowed_agents().get(agent_key),
            err_info["error_type"],
            err_info["http_status"],
            err_info["aadsts_code"],
            err_info["error_code"],
            _get_missing_env_vars(mode),
        )
        return (
            jsonify(
                {
                    "error": (
                        "No fue posible obtener respuesta del servicio de inteligencia artificial en este momento. "
                        "Verifica la autenticación y los permisos de Microsoft Foundry e intenta nuevamente."
                    ),
                    "conversation_id": conversation_id,
                    "diagnostic": err_info,
                }
            ),
            502,
        )

    # Capa 4: Validación de respaldo y fuentes reales
    t_val = time.perf_counter()
    validated = scope_service.validate_response_grounding(agent_key, classification, foundry_result)
    val_ms = round((time.perf_counter() - t_val) * 1000, 1)
    assistant_text = validated["text"] or "No se recibió contenido en la respuesta del asistente."
    sources = validated["sources"]

    t_save = time.perf_counter()
    saved = conversation_service.add_message(
        sid,
        conversation_id,
        "assistant",
        assistant_text,
        sources=sources,
        last_response_id=foundry_result.get("response_id"),
    )
    save_ms = round((time.perf_counter() - t_save) * 1000, 1)

    timings = dict(foundry_result.get("timings") or {})
    timings["validation_ms"] = val_ms
    timings["db_save_ms"] = save_ms
    print(f"[PERF] /api/chat agent={agent_key} timings={json.dumps(timings)}", flush=True)

    return jsonify(
        {
            "conversation_id": conversation_id,
            "message": saved,
        }
    )


@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    """Endpoint SSE para transmitir estados de progreso y entregar la respuesta validada."""
    sid = _get_session_id()
    payload = request.get_json(silent=True) or {}

    agent_key = (payload.get("agent") or "").strip().lower()
    if agent_key not in AGENTS_CONFIG:
        return jsonify({"error": "Agente no autorizado."}), 400

    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "El mensaje no puede estar vacío."}), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({"error": f"El mensaje excede el límite de {MAX_MESSAGE_LENGTH} caracteres."}), 400

    conversation_id = (payload.get("conversation_id") or "").strip() or None

    def _sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    @stream_with_context
    def generate():
        t_req = time.perf_counter()
        yield _sse("status", {"stage": "Recuperando historial y validando alcance..."})

        t_hist = time.perf_counter()
        existing_conv = None
        history = []
        cid = conversation_id
        if cid:
            existing_conv = conversation_service.get_conversation(sid, cid, expected_agent_key=agent_key)
            if not existing_conv:
                yield _sse("error", {"error": "Conversación no válida para esta sesión o agente."})
                return
            history = existing_conv.get("messages", [])

        if existing_conv is None:
            created = conversation_service.create_conversation(sid, agent_key, message)
            cid = created["id"]
            last_response_id = None
        else:
            last_response_id = existing_conv.get("last_response_id")

        conversation_service.add_message(sid, cid, "user", message)
        hist_ms = round((time.perf_counter() - t_hist) * 1000, 1)

        t_scope = time.perf_counter()
        classification = scope_service.classify_query(agent_key, message, history=history)
        scope_ms = round((time.perf_counter() - t_scope) * 1000, 1)

        if not classification.get("allow_foundry", False):
            saved = conversation_service.add_message(sid, cid, "assistant", classification["safe_response"], sources=[])
            total_ms = round((time.perf_counter() - t_req) * 1000, 1)
            print(f"[PERF] /api/chat/stream local-reject agent={agent_key} hist_ms={hist_ms} scope_ms={scope_ms} total_ms={total_ms}", flush=True)
            yield _sse("done", {"conversation_id": cid, "message": saved})
            return

        yield _sse("status", {"stage": "Consultando agente especializado en Microsoft Foundry..."})

        try:
            foundry_result = foundry_service.invoke_agent(
                agent_key=agent_key,
                user_message=message,
                previous_response_id=last_response_id,
                owner_email=DEFAULT_LAB_USER,
                reinforcement_note=classification.get("reinforcement_note"),
            )
        except Exception as exc:
            try:
                mode = auth_service.get_auth_mode()
            except ValueError:
                mode = AZURE_AUTH_MODE
            err_info = foundry_service.extract_safe_error_info(exc)
            logger.error(
                "chat_invoke endpoint=/api/chat/stream agent=%s resolved_agent=%s stage=foundry status=failed error_type=%s http_status=%s aadsts=%s error_code=%s missing_env=%s",
                agent_key,
                foundry_service.get_allowed_agents().get(agent_key),
                err_info["error_type"],
                err_info["http_status"],
                err_info["aadsts_code"],
                err_info["error_code"],
                _get_missing_env_vars(mode),
            )
            yield _sse(
                "error",
                {
                    "error": (
                        "No fue posible obtener respuesta del servicio de inteligencia artificial en este momento. "
                        "Verifica la autenticación de Azure Identity e intenta nuevamente."
                    ),
                    "conversation_id": cid,
                    "diagnostic": err_info,
                },
            )
            return

        yield _sse("status", {"stage": "Validando respaldo documental..."})
        t_val = time.perf_counter()
        validated = scope_service.validate_response_grounding(agent_key, classification, foundry_result)
        val_ms = round((time.perf_counter() - t_val) * 1000, 1)

        t_save = time.perf_counter()
        saved = conversation_service.add_message(
            sid,
            cid,
            "assistant",
            validated["text"] or "No se recibió contenido en la respuesta del asistente.",
            sources=validated["sources"],
            last_response_id=foundry_result.get("response_id"),
        )
        save_ms = round((time.perf_counter() - t_save) * 1000, 1)
        total_ms = round((time.perf_counter() - t_req) * 1000, 1)

        timings = dict(foundry_result.get("timings") or {})
        timings.update({"history_ms": hist_ms, "scope_ms": scope_ms, "validation_ms": val_ms, "db_save_ms": save_ms, "total_ms": total_ms})
        print(f"[PERF] /api/chat/stream agent={agent_key} timings={json.dumps(timings)}", flush=True)

        yield _sse("done", {"conversation_id": cid, "message": saved})

    return Response(generate(), mimetype="text/event-stream")


if __name__ == "__main__":
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
