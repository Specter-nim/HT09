"""Servicio centralizado de autenticación con Azure Identity para GootWork AI Hub.

Optimizaciones de rendimiento:
- Reutiliza una única instancia de DeviceCodeCredential / InteractiveBrowserCredential.
- Utiliza TokenCachePersistenceOptions (Windows DPAPI) + AuthenticationRecord local (sin tokens)
  para que Flask y scripts posteriores obtengan tokens silenciosamente en milisegundos sin pedir
  nuevos códigos de dispositivo.
- No imprime ni almacena tokens en texto plano.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from azure.identity import (
    AuthenticationRecord,
    ClientSecretCredential,
    DeviceCodeCredential,
    InteractiveBrowserCredential,
    TokenCachePersistenceOptions,
)
from dotenv import load_dotenv

load_dotenv()

ALLOWED_AUTH_MODES = ("interactive_browser", "device_code", "client_secret")
AUTH_RECORD_PATH = None


def _get_auth_record_path():
    global AUTH_RECORD_PATH
    if AUTH_RECORD_PATH is None:
        from config import AUTH_RECORD_PATH as configured_path

        AUTH_RECORD_PATH = configured_path
    return AUTH_RECORD_PATH


_credential_lock = threading.Lock()
_token_lock = threading.Lock()
_cached_credential: Optional[object] = None
_cached_auth_mode: Optional[str] = None
_pending_device_code: Optional[Dict[str, str]] = None


def get_auth_mode() -> str:
    mode = os.getenv("AZURE_AUTH_MODE", "device_code").strip().lower()
    is_vercel = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    if is_vercel and all((os.getenv("AZURE_TENANT_ID"), os.getenv("AZURE_CLIENT_ID"), os.getenv("AZURE_CLIENT_SECRET"))):
        return "client_secret"
    if is_vercel:
        mode = "client_secret"
    if mode not in ALLOWED_AUTH_MODES:
        raise ValueError(
            f"AZURE_AUTH_MODE inválido: '{mode}'. Valores permitidos: {', '.join(ALLOWED_AUTH_MODES)}."
        )
    return mode


def get_tenant_id() -> Optional[str]:
    tenant_id = os.getenv("AZURE_TENANT_ID", "").strip()
    return tenant_id or None


def get_pending_device_code() -> Optional[Dict[str, str]]:
    return _pending_device_code


def _load_auth_record() -> Optional[AuthenticationRecord]:
    path = _get_auth_record_path()
    if not path.exists():
        return None
    try:
        return AuthenticationRecord.deserialize(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _save_auth_record(record: AuthenticationRecord) -> None:
    path = _get_auth_record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.serialize(), encoding="utf-8")


def _device_code_prompt(verification_uri: str, user_code: str, message: str) -> None:
    global _pending_device_code
    _pending_device_code = {
        "verification_uri": verification_uri,
        "user_code": user_code,
    }
    print("\n[GootWork AI Hub - Autenticación Manual Requerida]", flush=True)
    print(f"Abre en tu navegador: {verification_uri}", flush=True)
    print(f"Ingresa el código: {user_code}", flush=True)
    print("Completa el inicio de sesión con tu cuenta institucional autorizada.\n", flush=True)


def get_client_secret() -> Optional[str]:
    return os.getenv("AZURE_CLIENT_SECRET", "").strip() or None


def get_client_id() -> Optional[str]:
    return os.getenv("AZURE_CLIENT_ID", "").strip() or None


def get_azure_credential(force_refresh: bool = False):
    """Obtiene y reutiliza la credencial de Azure Identity con caché persistente y AuthenticationRecord."""
    global _cached_credential, _cached_auth_mode

    mode = get_auth_mode()
    tenant_id = get_tenant_id()

    with _credential_lock:
        if _cached_credential is not None and _cached_auth_mode == mode and not force_refresh:
            return _cached_credential

        if mode == "client_secret":
            tenant_id = tenant_id or os.getenv("AZURE_TENANT_ID", "").strip()
            client_id = get_client_id()
            client_secret = get_client_secret()
            if not tenant_id or not client_id or not client_secret:
                raise ValueError("Se requieren AZURE_TENANT_ID, AZURE_CLIENT_ID y AZURE_CLIENT_SECRET para client_secret.")
            _cached_credential = ClientSecretCredential(
                tenant_id=tenant_id,
                client_id=client_id,
                client_secret=client_secret,
            )
        elif mode == "interactive_browser":
            cache_options = TokenCachePersistenceOptions(
                name="gootwork_ai_hub_token_cache",
                allow_unencrypted_storage=False,
            )
            auth_record = _load_auth_record()
            kwargs: Dict[str, Any] = {"cache_persistence_options": cache_options}
            if tenant_id:
                kwargs["tenant_id"] = tenant_id
            if auth_record:
                kwargs["authentication_record"] = auth_record
            _cached_credential = InteractiveBrowserCredential(**kwargs)
        elif mode == "device_code":
            cache_options = TokenCachePersistenceOptions(
                name="gootwork_ai_hub_token_cache",
                allow_unencrypted_storage=False,
            )
            auth_record = _load_auth_record()
            kwargs = {
                "prompt_callback": _device_code_prompt,
                "cache_persistence_options": cache_options,
            }
            if tenant_id:
                kwargs["tenant_id"] = tenant_id
            if auth_record:
                kwargs["authentication_record"] = auth_record
            _cached_credential = DeviceCodeCredential(**kwargs)
        else:
            raise ValueError(f"Modo de autenticación no soportado: {mode}")

        _cached_auth_mode = mode
        return _cached_credential


def verify_authentication(scope: str = "https://ai.azure.com/.default") -> Dict[str, Any]:
    """Autentica (si es necesario), guarda AuthenticationRecord (sin tokens) y verifica el token."""
    global _pending_device_code
    t0 = time.perf_counter()
    credential = get_azure_credential()
    auth_record_path = _get_auth_record_path()
    with _token_lock:
        if not auth_record_path.exists() and hasattr(credential, "authenticate"):
            record = credential.authenticate(scopes=[scope])
            if record:
                _save_auth_record(record)
        token = credential.get_token(scope)
        _pending_device_code = None
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    if not token or not getattr(token, "token", None):
        raise RuntimeError("No se pudo obtener un token válido desde Azure Identity.")

    return {
        "authenticated": True,
        "auth_mode": get_auth_mode(),
        "tenant_id": get_tenant_id(),
        "scope": scope,
        "expires_on": getattr(token, "expires_on", None),
        "auth_ms": elapsed_ms,
        "auth_record_saved": auth_record_path.exists(),
    }
