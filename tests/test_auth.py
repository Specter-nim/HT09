"""Prueba de autenticación centralizada con Azure Identity (Fase 02).

Uso:
    .venv/Scripts/python.exe -m tests.test_auth
"""

from __future__ import annotations

import json
import sys

from services.auth_service import get_azure_credential, verify_authentication


def main() -> int:
    print("=== GootWork AI Hub — Prueba de Autenticación (Azure Identity) ===")
    try:
        cred1 = get_azure_credential()
        cred2 = get_azure_credential()
        reused = cred1 is cred2

        result = verify_authentication()
        result["credential_reused_in_process"] = reused

        print(json.dumps(result, indent=2, ensure_ascii=False))
        print("\n[OK] Autenticación verificada correctamente (sin exponer tokens).")
        return 0
    except Exception as exc:
        print(f"\n[ERROR] Falló la verificación de autenticación: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
