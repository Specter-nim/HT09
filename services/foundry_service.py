"""Servicio de conexión, auditoría (solo lectura) e invocación de agentes en Microsoft Foundry.

Reglas de diseño:
- Lista cerrada de agentes: 'people' -> GootWorkPeople, 'support' -> GootWorkSupport.
- No permite nombres arbitrarios de agentes enviados por el usuario.
- Invoca exclusivamente agentes existentes mediante agent_reference (no sustituye agentes con el modelo base).
- Reutiliza AIProjectClient y el cliente OpenAI durante el mismo proceso.
- Integra Function Calling real de solo lectura exclusivamente para GootWorkSupport.
- No modifica recursos remotos en Microsoft Foundry.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from azure.ai.projects import AIProjectClient
from azure.identity import get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

from config import DEFAULT_LAB_USER, MAX_FUNCTION_CALL_ROUNDS
from services.auth_service import get_azure_credential
from services.ticket_service import execute_support_tool, get_support_tools_schema

load_dotenv()

_client_lock = threading.Lock()
_cached_project_client: Optional[AIProjectClient] = None
_cached_openai_client: Optional[Any] = None

WEB_TOOL_TYPES = {
    "web_search",
    "web_search_preview",
    "bing_grounding",
    "bing_custom_search",
    "browser_automation",
}


def extract_safe_error_info(exc: Exception) -> Dict[str, Any]:
    """Extrae metadatos seguros de diagnóstico (HTTP status, código AADSTS, tipo) sin exponer secretos ni tokens."""
    text = str(exc) or ""
    http_status = getattr(exc, "status_code", None)
    if http_status is None:
        resp = getattr(exc, "response", None)
        http_status = getattr(resp, "status_code", None)
    if http_status is None:
        m_http = re.search(r"\b(400|401|403|404|408|429|500|502|503|504)\b", text)
        if m_http:
            http_status = int(m_http.group(1))

    aadsts_match = re.search(r"\b(AADSTS\d+)\b", text)
    aadsts_code = aadsts_match.group(1) if aadsts_match else None

    error_code = getattr(exc, "code", None)
    if error_code is None:
        body = getattr(exc, "body", None)
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                error_code = err.get("code") or err.get("type")
            elif isinstance(err, str):
                error_code = err

    return {
        "error_type": type(exc).__name__,
        "http_status": http_status,
        "aadsts_code": aadsts_code,
        "error_code": str(error_code)[:64] if error_code else None,
    }


def diagnose_foundry_connectivity() -> Dict[str, Any]:
    """Diagnóstico seguro de solo lectura: token, acceso al proyecto y existencia de agentes."""
    result: Dict[str, Any] = {
        "resolved_agents": get_allowed_agents(),
        "step_1_token": {"ok": False},
        "step_2_project": {"ok": False},
        "step_3_agents": {},
    }
    try:
        cred = get_azure_credential()
        token = cred.get_token("https://ai.azure.com/.default")
        result["step_1_token"] = {"ok": bool(getattr(token, "token", None))}
    except Exception as exc:
        result["step_1_token"] = {"ok": False, **extract_safe_error_info(exc)}
        return result

    try:
        client = get_project_client()
        names = [getattr(a, "name", None) for a in client.agents.list()]
        result["step_2_project"] = {"ok": True, "remote_agent_names": [n for n in names if n]}
    except Exception as exc:
        result["step_2_project"] = {"ok": False, **extract_safe_error_info(exc)}

    for key, name in get_allowed_agents().items():
        try:
            info = audit_agent(key)
            result["step_3_agents"][key] = {
                "ok": True,
                "name": name,
                "latest_version": info.get("latest_version"),
                "model": info.get("model"),
                "tool_types": info.get("tool_types"),
            }
        except Exception as exc:
            result["step_3_agents"][key] = {"ok": False, "name": name, **extract_safe_error_info(exc)}

    return result


def get_project_endpoint() -> str:
    endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip()
    if not endpoint:
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT no está configurado en .env.")
    return endpoint


def get_allowed_agents() -> Dict[str, str]:
    return {
        "people": (os.getenv("AGENT_PEOPLE_NAME") or os.getenv("AGENT_1_NAME") or "GootWorkPeople").strip(),
        "support": (os.getenv("AGENT_SUPPORT_NAME") or os.getenv("AGENT_2_NAME") or "GootWorkSupport").strip(),
    }


def resolve_agent_name(agent_key: str) -> str:
    if not isinstance(agent_key, str):
        raise ValueError("El identificador del agente debe ser una cadena de texto.")
    normalized = agent_key.strip().lower()
    allowed = get_allowed_agents()
    if normalized not in allowed:
        raise ValueError(
            f"Agente no autorizado: '{agent_key}'. Identificadores permitidos: {', '.join(allowed.keys())}."
        )
    return allowed[normalized]


def get_project_client() -> AIProjectClient:
    global _cached_project_client
    with _client_lock:
        if _cached_project_client is None:
            credential = get_azure_credential()
            _cached_project_client = AIProjectClient(
                endpoint=get_project_endpoint(),
                credential=credential,
            )
        return _cached_project_client


def get_openai_client() -> OpenAI:
    """Inicializa directamente openai.OpenAI contra el Project Endpoint con Azure Identity (sin bloqueos)."""
    global _cached_openai_client
    with _client_lock:
        if _cached_openai_client is None:
            credential = get_azure_credential()
            token_provider = get_bearer_token_provider(credential, "https://ai.azure.com/.default")
            base_url = f"{get_project_endpoint().rstrip('/')}/openai/v1"
            _cached_openai_client = OpenAI(
                api_key=token_provider,
                base_url=base_url,
                timeout=120.0,
                max_retries=0,
            )
        return _cached_openai_client


def list_remote_agents() -> List[Dict[str, Any]]:
    """Lista en modo solo lectura los agentes existentes en el proyecto de Microsoft Foundry."""
    client = get_project_client()
    items: List[Dict[str, Any]] = []
    for ag in client.agents.list():
        d = _as_dict(ag)
        latest = d.get("versions", {}).get("latest", {}) if isinstance(d, dict) else {}
        defn = latest.get("definition", {}) if isinstance(latest, dict) else {}
        tools = defn.get("tools", []) if isinstance(defn, dict) else []
        items.append(
            {
                "name": d.get("name"),
                "id": d.get("id"),
                "latest_version": latest.get("version"),
                "model": defn.get("model"),
                "tool_types": [t.get("type") for t in tools if isinstance(t, dict)],
                "instructions_preview": (defn.get("instructions") or "")[:160],
            }
        )
    return items


def _as_dict(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, list):
        return [_as_dict(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _as_dict(v) for k, v in obj.items()}
    if hasattr(obj, "as_dict") and callable(obj.as_dict):
        return _as_dict(obj.as_dict())
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return _as_dict(obj.model_dump())
    return str(obj)


def audit_agent(agent_key: str) -> Dict[str, Any]:
    """Audita en modo de solo lectura un agente existente en Microsoft Foundry."""
    agent_name = resolve_agent_name(agent_key)
    client = get_project_client()

    agent_details = client.agents.get(agent_name=agent_name)
    agent_dict = _as_dict(agent_details)

    versions_list: List[Dict[str, Any]] = []
    try:
        for ver in client.agents.list_versions(agent_name=agent_name):
            versions_list.append(_as_dict(ver))
    except Exception as exc:
        versions_list = [{"error": f"No se pudieron listar versiones: {type(exc).__name__}: {exc}"}]

    latest_version_obj = agent_dict.get("versions", {}).get("latest", {}) if isinstance(agent_dict, dict) else {}
    definition = latest_version_obj.get("definition", {}) if isinstance(latest_version_obj, dict) else {}

    tools = definition.get("tools", []) if isinstance(definition, dict) else []
    tool_types = [t.get("type", "unknown") for t in tools if isinstance(t, dict)]

    has_file_search = any(t == "file_search" for t in tool_types)
    web_tools_found = [
        t for t in tool_types
        if t in WEB_TOOL_TYPES or "web" in str(t).lower() or "bing" in str(t).lower()
    ]
    function_tools_found = [
        t.get("name", t.get("function", {}).get("name", "unnamed"))
        for t in tools
        if isinstance(t, dict) and t.get("type") == "function"
    ]

    vector_store_ids: List[str] = []
    for t in tools:
        if isinstance(t, dict) and t.get("type") == "file_search":
            vs_ids = t.get("vector_store_ids") or []
            if isinstance(vs_ids, list):
                vector_store_ids.extend(vs_ids)

    version_numbers = [
        v.get("version") for v in versions_list if isinstance(v, dict) and "version" in v
    ]

    return {
        "agent_key": agent_key,
        "agent_name": agent_name,
        "exists": True,
        "id": agent_dict.get("id") if isinstance(agent_dict, dict) else None,
        "latest_version": latest_version_obj.get("version") if isinstance(latest_version_obj, dict) else None,
        "available_versions": version_numbers,
        "model": definition.get("model") if isinstance(definition, dict) else None,
        "instructions": definition.get("instructions") if isinstance(definition, dict) else None,
        "tools_count": len(tools),
        "tool_types": tool_types,
        "tools_raw": tools,
        "has_file_search": has_file_search,
        "vector_store_ids": vector_store_ids,
        "web_tools_found": web_tools_found,
        "has_web_search": len(web_tools_found) > 0,
        "function_tools_found": function_tools_found,
        "has_dynamic_tools": len(function_tools_found) > 0,
    }


DEFAULT_AUTHORIZED_MCP_TOOLS: Dict[str, set[str]] = {
    "people": {"indice_shy_arch_zd61bvgnjf"},
    "support": {"indice_blue_pipe_mjrs9xy2y3"},
}

DEFAULT_AUTHORIZED_MCP_SERVERS: Dict[str, set[str]] = {
    "people": {"agente02-toolbox-kt50"},
    "support": {"agente01-toolbox-mmqb"},
}


def _get_authorized_mcp_tools(agent_key: Optional[str]) -> set[str]:
    """Devuelve la lista explícita de herramientas MCP autorizadas para el agente."""
    if not agent_key:
        return set()
    key = agent_key.strip().lower()
    env_var = f"AUTHORIZED_MCP_TOOLS_{key.upper()}"
    raw = os.getenv(env_var, "").strip()
    if raw:
        return {item.strip().lower() for item in raw.split(",") if item.strip()}
    return set(DEFAULT_AUTHORIZED_MCP_TOOLS.get(key, set()))


def _get_authorized_mcp_servers(agent_key: Optional[str]) -> set[str]:
    if not agent_key:
        return set()
    return set(DEFAULT_AUTHORIZED_MCP_SERVERS.get(agent_key.strip().lower(), set()))


def _extract_response_metadata(
    response: Any,
    tools_executed: Optional[List[str]] = None,
    agent_key: Optional[str] = None,
) -> Dict[str, Any]:
    raw = _as_dict(response)
    output_items = raw.get("output", []) if isinstance(raw, dict) else []

    output_types: List[str] = []
    tool_calls: List[Dict[str, Any]] = []
    annotations: List[Dict[str, Any]] = []

    for item in output_items:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type", "unknown")
        output_types.append(item_type)

        if item_type in ("file_search_call", "mcp_call", "web_search_call", "function_call"):
            tool_calls.append(
                {
                    "type": item_type,
                    "status": item.get("status"),
                    "queries": item.get("queries"),
                    "name": item.get("name"),
                }
            )

        if item_type == "message":
            for content in item.get("content", []):
                if isinstance(content, dict):
                    for ann in content.get("annotations", []) or []:
                        if isinstance(ann, dict):
                            annotations.append(ann)

    file_search_invoked = any(tc.get("type") == "file_search_call" for tc in tool_calls)
    mcp_calls = [tc for tc in tool_calls if tc.get("type") == "mcp_call"]
    allowed_mcp = _get_authorized_mcp_tools(agent_key)
    allowed_servers = _get_authorized_mcp_servers(agent_key)
    authorized_mcp_tools = [
        str(tc.get("name")).strip()
        for tc in mcp_calls
        if tc.get("name")
        and str(tc.get("name")).strip().lower() in allowed_mcp
        and tc.get("status") not in ("failed", "cancelled", "incomplete")
    ]
    unauthorized_mcp_tools = [
        str(tc.get("name") or "unnamed").strip()
        for tc in mcp_calls
        if str(tc.get("name") or "").strip().lower() not in allowed_mcp
    ]
    authorized_toolbox_servers = [
        str(item.get("server_label")).strip()
        for item in output_items
        if isinstance(item, dict)
        and item.get("type") == "mcp_list_tools"
        and not item.get("error")
        and str(item.get("server_label") or "").strip().lower() in allowed_servers
    ]
    web_search_invoked = any(tc.get("type") == "web_search_call" for tc in tool_calls)
    file_citations = [
        {
            "type": a.get("type"),
            "file_id": a.get("file_id"),
            "filename": a.get("filename"),
            "index": a.get("index"),
        }
        for a in annotations
        if a.get("type") == "file_citation"
    ]

    return {
        "output_types": output_types,
        "tool_calls": tool_calls,
        "tools_executed": tools_executed or [],
        "file_search_invoked": file_search_invoked,
        "mcp_calls": mcp_calls,
        "authorized_mcp_tools": authorized_mcp_tools,
        "unauthorized_mcp_tools": unauthorized_mcp_tools,
        "authorized_toolbox_servers": authorized_toolbox_servers,
        "authorized_mcp_invoked": len(authorized_mcp_tools) > 0 or len(authorized_toolbox_servers) > 0,
        "web_search_invoked": web_search_invoked,
        "file_citations_count": len(file_citations),
        "file_citations": file_citations,
        "all_annotations_count": len(annotations),
    }


def _extract_function_calls(response: Any) -> List[Dict[str, Any]]:
    raw = _as_dict(response)
    output_items = raw.get("output", []) if isinstance(raw, dict) else []
    calls = []
    for item in output_items:
        if isinstance(item, dict) and item.get("type") == "function_call":
            calls.append(
                {
                    "call_id": item.get("call_id"),
                    "name": item.get("name"),
                    "arguments": item.get("arguments", "{}"),
                }
            )
    return calls


def _run_support_sqlite_tools_if_needed(user_message: str, owner_email: str) -> tuple[List[str], Optional[Dict[str, Any]]]:
    """Ejecuta herramientas de solo lectura en SQLite3 cuando la consulta de Support solicita tickets o estadísticas."""
    import re

    text = user_message.strip()
    low = text.lower()
    tools_executed: List[str] = []
    results: Dict[str, Any] = {}

    ticket_match = re.search(r"\b(TK-\d{3,5})\b", text, re.IGNORECASE)
    if ticket_match:
        code = ticket_match.group(1).upper()
        results["get_ticket"] = execute_support_tool("get_ticket", {"ticket_code": code}, owner_email=owner_email)
        tools_executed.append("get_ticket")

    if any(
        k in low
        for k in (
            "estadístic",
            "estadistic",
            "cuántas incidencias",
            "cuantas incidencias",
            "cuántos tickets",
            "cuantos tickets",
            "total de incidencias",
            "total de tickets",
            "resumen de tickets",
            "resumen de incidencias",
            "prioridad alta",
            "prioridad crítica",
            "prioridad critica",
        )
    ):
        results["get_ticket_statistics"] = execute_support_tool("get_ticket_statistics", {}, owner_email=owner_email)
        tools_executed.append("get_ticket_statistics")

    if any(
        k in low
        for k in (
            "lista",
            "listar",
            "qué tickets",
            "que tickets",
            "muéstrame los tickets",
            "muestrame los tickets",
            "tickets pendientes",
            "incidencias pendientes",
            "están pendientes",
            "estan pendientes",
            "tickets abiertos",
            "tickets en proceso",
            "están en proceso",
            "estan en proceso",
            "no se han resuelto",
            "sin resolver",
            "mis tickets",
            "incidencias p1",
            "incidencias p2",
            "incidencias p3",
            "incidencias p4",
        )
    ):
        args: Dict[str, Any] = {}
        for st in ("Pendiente", "En proceso", "En espera", "Resuelto", "Cerrado", "Reabierto"):
            if st.lower() in low:
                args["status"] = st
                break
        for pr in ("P1", "P2", "P3", "P4"):
            if re.search(rf"\b{pr}\b", text, re.IGNORECASE):
                args["priority"] = pr
                break
        results["list_tickets"] = execute_support_tool("list_tickets", args, owner_email=owner_email)
        tools_executed.append("list_tickets")

    return tools_executed, (results if tools_executed else None)


def invoke_agent(
    agent_key: str,
    user_message: str,
    previous_response_id: Optional[str] = None,
    owner_email: str = DEFAULT_LAB_USER,
    reinforcement_note: Optional[str] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Invoca un agente existente en Microsoft Foundry con medición de tiempos por etapa."""
    timings: Dict[str, float] = {}
    t_total = time.perf_counter()

    agent_name = resolve_agent_name(agent_key)
    if not isinstance(user_message, str) or not user_message.strip():
        raise ValueError("El mensaje del usuario no puede estar vacío.")

    t0 = time.perf_counter()
    openai_client = get_openai_client()
    timings["client_init_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    normalized_key = agent_key.strip().lower()
    effective_input = user_message.strip()
    tools_executed: List[str] = []

    # Solo GootWork Support consulta SQLite3 en modo solo lectura
    t_sql = time.perf_counter()
    if normalized_key == "support":
        if progress_callback:
            progress_callback("Consultando base de datos SQLite3...")
        tools_executed, sqlite_data = _run_support_sqlite_tools_if_needed(effective_input, owner_email)
        if sqlite_data is not None:
            effective_input = (
                f"{effective_input}\n\n"
                "[Datos reales actualizados consultados en SQLite3 (solo lectura). "
                "Responde en lenguaje natural usando exclusivamente estos datos sin inventar nada:]\n"
                f"{json.dumps(sqlite_data, ensure_ascii=False)}"
            )
    timings["sqlite_tools_ms"] = round((time.perf_counter() - t_sql) * 1000, 1)

    if reinforcement_note:
        effective_input = f"{effective_input}\n\n[Nota de control interno: {reinforcement_note}]"

    request_kwargs: Dict[str, Any] = {
        "input": effective_input,
        "timeout": 90.0,
        "extra_body": {
            "agent_reference": {
                "name": agent_name,
                "type": "agent_reference",
            }
        },
    }
    if previous_response_id:
        request_kwargs["previous_response_id"] = previous_response_id

    if progress_callback:
        progress_callback("Consultando agente especializado en Microsoft Foundry...")

    t_foundry = time.perf_counter()
    response = openai_client.responses.create(**request_kwargs)
    timings["foundry_ms"] = round((time.perf_counter() - t_foundry) * 1000, 1)

    t_meta = time.perf_counter()
    metadata = _extract_response_metadata(response, tools_executed=tools_executed, agent_key=normalized_key)
    response_text = getattr(response, "output_text", "") or ""

    # Reintento controlado (máximo 1) si el agente respondió "no dispongo de información suficiente"
    # sin haber invocado su herramienta documental (MCP o file_search) ni herramientas SQLite3.
    if (
        not tools_executed
        and not metadata.get("mcp_calls")
        and not metadata.get("file_search_invoked")
        and "no dispongo de información suficiente" in response_text.lower()
    ):
        retry_kwargs = dict(request_kwargs)
        retry_kwargs["input"] = (
            f"{effective_input}\n\n"
            "[Nota de control interno: Antes de indicar que no dispones de información suficiente, "
            "consulta obligatoriamente tu herramienta documental autorizada (manual interno) buscando "
            "los términos clave y sinónimos de la consulta.]"
        )
        t_retry = time.perf_counter()
        response = openai_client.responses.create(**retry_kwargs)
        timings["foundry_retry_ms"] = round((time.perf_counter() - t_retry) * 1000, 1)
        metadata = _extract_response_metadata(response, tools_executed=tools_executed, agent_key=normalized_key)
        response_text = getattr(response, "output_text", "") or ""

    timings["response_parse_ms"] = round((time.perf_counter() - t_meta) * 1000, 1)
    timings["invoke_total_ms"] = round((time.perf_counter() - t_total) * 1000, 1)

    return {
        "agent_key": normalized_key,
        "agent_name": agent_name,
        "response_id": getattr(response, "id", None),
        "model": getattr(response, "model", None),
        "text": response_text,
        "metadata": metadata,
        "timings": timings,
    }
