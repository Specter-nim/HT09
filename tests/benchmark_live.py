"""Benchmark real de 5 consultas consecutivas por agente a través de Flask (http://127.0.0.1:5000)."""

from __future__ import annotations

import json
import sys
import time
import urllib.request

BASE_URL = "http://127.0.0.1:5000"

PEOPLE_QUERIES = [
    "¿Cuál es el procedimiento para solicitar vacaciones en GootWork?",
    "¿Qué debo hacer si llego tarde a mi centro de trabajo?",
    "¿Qué beneficios laborales ofrece GootWork a sus trabajadores?",
    "¿Cómo puedo solicitar un permiso por motivos personales?",
    "¿Cuál es el proceso de incorporación de un nuevo trabajador?",
]

SUPPORT_QUERIES = [
    "¿Qué servicios tecnológicos ofrece GootWork?",
    "¿Qué debo hacer si no puedo iniciar sesión en mi cuenta?",
    "¿Cuál es el estado actual de TK-001?",
    "¿Qué tickets están pendientes?",
    "¿Cuántas incidencias P1 existen?",
]


def post_json(opener, path: str, payload: dict) -> tuple[int, dict, float]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with opener.open(req, timeout=120) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        return resp.status, body, elapsed_ms


def run_agent_benchmark(agent: str, queries: list[str]) -> list[dict]:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    results = []
    conv_id = None
    print(f"\n=== Benchmark {agent} (5 consultas consecutivas vía Flask) ===", flush=True)
    for i, q in enumerate(queries, start=1):
        try:
            status, body, ms = post_json(
                opener,
                "/api/chat",
                {"agent": agent, "conversation_id": conv_id, "message": q},
            )
            conv_id = body.get("conversation_id")
            msg = body.get("message", {})
            preview = (msg.get("content") or "").replace("\n", " ")[:120]
            sources = msg.get("sources", [])
            print(f"  [{i}/5] HTTP {status} | {ms} ms | sources={sources} | {preview}...", flush=True)
            results.append({"index": i, "query": q, "status": status, "ms": ms, "sources": sources, "ok": True})
        except Exception as exc:
            print(f"  [{i}/5] ERROR: {type(exc).__name__}: {exc}", flush=True)
            results.append({"index": i, "query": q, "ok": False, "error": str(exc)})
    return results


def main() -> int:
    p_res = run_agent_benchmark("people", PEOPLE_QUERIES)
    s_res = run_agent_benchmark("support", SUPPORT_QUERIES)
    print("\n=== Resumen JSON ===", flush=True)
    print(json.dumps({"people": p_res, "support": s_res}, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
