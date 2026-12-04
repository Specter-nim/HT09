"""Descubrimiento en modo solo lectura + validación completa en vivo de agentes en Microsoft Foundry."""

from __future__ import annotations

import json
import os
import sys
import time

from services.auth_service import verify_authentication
from services.foundry_service import get_openai_client, invoke_agent, list_remote_agents


def _ts() -> str:
    return time.strftime("%H:%M:%S")


def _format_exc(exc: Exception) -> str:
    parts = [f"{type(exc).__name__}: {exc}"]
    status = getattr(exc, "status_code", None)
    if status is not None:
        parts.append(f"HTTP status={status}")
    body = getattr(exc, "body", None)
    if body is not None:
        parts.append(f"body={body}")
    return " | ".join(parts)


def main() -> int:
    print(f"[{_ts()}] === 0. Autenticación Azure Identity ===")
    auth_info = verify_authentication()
    print(f"[{_ts()}] [OK] Autenticación completada (modo={auth_info['auth_mode']})\n")

    print(f"[{_ts()}] === 1. Listado de agentes reales en proyectoagente01 (client.agents.list) ===")
    agents = list_remote_agents()
    print(json.dumps(agents, indent=2, ensure_ascii=False))
    print()

    if not agents:
        print("[AVISO] No se encontraron agentes en el proyecto configurado.")
        return 0

    # Detectar automáticamente cuál corresponde a People (RR. HH.) y cuál a Support (Soporte)
    people_name = None
    support_name = None
    for a in agents:
        name = a.get("name") or ""
        blob = f"{name} {a.get('instructions_preview', '')}".lower()
        if any(k in blob for k in ("people", "recursos humanos", "rrhh", "vacacion")):
            people_name = name
        elif any(k in blob for k in ("support", "soporte", "ticket", "incidencia", "técnico")):
            support_name = name

    if people_name:
        os.environ["AGENT_PEOPLE_NAME"] = people_name
    if support_name:
        os.environ["AGENT_SUPPORT_NAME"] = support_name
    print(f"[{_ts()}] Agentes detectados -> people={people_name} | support={support_name}\n")

    oc = get_openai_client()
    print(f"[{_ts()}] === 2. Cliente OpenAI directo inicializado -> base_url={oc.base_url} ===\n")

    if people_name:
        print(f"[{_ts()}] === 3. Consulta real a People ({people_name}) ===")
        try:
            res_p = invoke_agent("people", "¿Cuál es el procedimiento para solicitar vacaciones en GootWork?")
            print(f"[{_ts()}] [OK] model={res_p['model']} | response_id={res_p['response_id']}")
            print(f"     metadata={json.dumps(res_p['metadata'], ensure_ascii=False)}")
            print(f"     respuesta={res_p['text'][:400]}\n")
        except Exception as exc:
            print(f"[{_ts()}] [ERROR] People falló: {_format_exc(exc)}\n")

    if support_name:
        print(f"[{_ts()}] === 4. Consulta real a Support ({support_name}) + Function Calling (TK-001) ===")
        try:
            res_s = invoke_agent("support", "¿Cuál es el estado actual del ticket TK-001?")
            print(f"[{_ts()}] [OK] model={res_s['model']} | response_id={res_s['response_id']}")
            print(f"     metadata={json.dumps(res_s['metadata'], ensure_ascii=False)}")
            print(f"     respuesta={res_s['text'][:400]}\n")
        except Exception as exc:
            print(f"[{_ts()}] [ERROR] Support falló: {_format_exc(exc)}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
