"""Prueba de conexión y auditoría en modo solo lectura de ambos agentes en Microsoft Foundry.

Uso:
    .venv/Scripts/python.exe -m tests.test_connection
"""

from __future__ import annotations

import json
import sys

from services.foundry_service import audit_agent, resolve_agent_name


def main() -> int:
    print("=== GootWork AI Hub — Auditoría de Agentes en Microsoft Foundry (Solo Lectura) ===\n")

    # 1. Validar lista cerrada de agentes
    try:
        resolve_agent_name("agente_arbitrario_no_permitido")
        print("[ERROR] Se permitió un agente arbitrario.")
        return 1
    except ValueError as exc:
        print(f"[OK] Lista cerrada verificada: {exc}\n")

    # 2. Auditar GootWorkPeople y GootWorkSupport
    results = {}
    exit_code = 0
    for key in ("people", "support"):
        try:
            audit = audit_agent(key)
            results[key] = audit
            print(f"--- Auditoría: {audit['agent_name']} ({key}) ---")
            print(json.dumps(audit, indent=2, ensure_ascii=False))
            print()
        except Exception as exc:
            exit_code = 1
            print(f"[ERROR] No se pudo auditar '{key}': {type(exc).__name__}: {exc}\n")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
