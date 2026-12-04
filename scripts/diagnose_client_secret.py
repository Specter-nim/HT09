"""Prueba diagnóstica real en 5 etapas usando EXCLUSIVAMENTE ClientSecretCredential.

No utiliza DeviceCodeCredential ni InteractiveBrowserCredential.
No imprime secretos, tokens ni instrucciones internas.

Uso local (definiendo previamente AZURE_TENANT_ID, AZURE_CLIENT_ID y AZURE_CLIENT_SECRET en la sesión):
    .venv/Scripts/python.exe scripts/diagnose_client_secret.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from azure.ai.projects import AIProjectClient
from azure.identity import ClientSecretCredential, get_bearer_token_provider
from openai import OpenAI

from services.foundry_service import (
    _extract_response_metadata,
    extract_safe_error_info,
    get_allowed_agents,
    get_project_endpoint,
)


def main() -> int:
    tenant_id = os.getenv("AZURE_TENANT_ID", "").strip()
    client_id = os.getenv("AZURE_CLIENT_ID", "").strip()
    client_secret = os.getenv("AZURE_CLIENT_SECRET", "").strip()
    missing = [
        k
        for k, v in (
            ("AZURE_TENANT_ID", tenant_id),
            ("AZURE_CLIENT_ID", client_id),
            ("AZURE_CLIENT_SECRET", client_secret),
            ("FOUNDRY_PROJECT_ENDPOINT", os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip()),
        )
        if not v
    ]
    if missing:
        print(json.dumps({"ok": False, "missing_env_vars": missing}, ensure_ascii=False, indent=2))
        return 1

    endpoint = get_project_endpoint()
    agents = get_allowed_agents()
    report = {"resolved_agents": agents}

    cred = ClientSecretCredential(
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
    )

    # 1. Obtención del token
    try:
        tok = cred.get_token("https://ai.azure.com/.default")
        report["step_1_token"] = {"ok": bool(getattr(tok, "token", None))}
    except Exception as exc:
        report["step_1_token"] = {"ok": False, **extract_safe_error_info(exc)}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    # 2. Acceso al proyecto Foundry
    project_client = AIProjectClient(endpoint=endpoint, credential=cred)
    try:
        remote_names = [getattr(a, "name", None) for a in project_client.agents.list()]
        report["step_2_project"] = {"ok": True, "remote_agent_names": [n for n in remote_names if n]}
    except Exception as exc:
        report["step_2_project"] = {"ok": False, **extract_safe_error_info(exc)}

    # 3. Acceso a agente02 (people) y agente01 (support)
    report["step_3_agents"] = {}
    for key, name in agents.items():
        try:
            ag = project_client.agents.get(agent_name=name)
            report["step_3_agents"][key] = {"ok": True, "name": name, "id": getattr(ag, "id", None)}
        except Exception as exc:
            report["step_3_agents"][key] = {"ok": False, "name": name, **extract_safe_error_info(exc)}

    # 4 y 5. Ejecución de responses.create con agent_reference y acceso a MCP
    token_provider = get_bearer_token_provider(cred, "https://ai.azure.com/.default")
    oai = OpenAI(api_key=token_provider, base_url=f"{endpoint.rstrip('/')}/openai/v1", timeout=60.0, max_retries=0)
    queries = {
        "people": "¿Cuál es el procedimiento para solicitar vacaciones en GootWork?",
        "support": "¿Qué servicios tecnológicos ofrece GootWork?",
    }
    report["step_4_5_responses_and_mcp"] = {}
    for key, prompt in queries.items():
        name = agents[key]
        try:
            resp = oai.responses.create(
                input=prompt,
                timeout=60.0,
                extra_body={"agent_reference": {"name": name, "type": "agent_reference"}},
            )
            meta = _extract_response_metadata(resp, tools_executed=[], agent_key=key)
            text = (getattr(resp, "output_text", "") or "").strip()
            report["step_4_5_responses_and_mcp"][key] = {
                "ok": bool(text),
                "name": name,
                "output_types": meta.get("output_types"),
                "authorized_mcp_tools": meta.get("authorized_mcp_tools"),
                "authorized_toolbox_servers": meta.get("authorized_toolbox_servers"),
                "response_preview": text.replace("\n", " ")[:120],
            }
        except Exception as exc:
            report["step_4_5_responses_and_mcp"][key] = {"ok": False, "name": name, **extract_safe_error_info(exc)}

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
