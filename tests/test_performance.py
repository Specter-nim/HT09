"""Pruebas de rendimiento local y manejo de timeout (Objetivos: SQLite < 200ms, rechazo local < 500ms)."""

from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from app import app
from config import DEFAULT_LAB_USER
from services.ticket_service import get_ticket, get_ticket_statistics, list_tickets


class TestPerformanceAndTimeout(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_sqlite_queries_under_200ms(self):
        t0 = time.perf_counter()
        r1 = get_ticket("TK-001", owner_email=DEFAULT_LAB_USER)
        r2 = list_tickets(status="Pendiente", owner_email=DEFAULT_LAB_USER)
        r3 = get_ticket_statistics(owner_email=DEFAULT_LAB_USER)
        elapsed_ms = (time.perf_counter() - t0) * 1000

        self.assertTrue(r1["ok"] and r2["ok"] and r3["ok"])
        self.assertLess(elapsed_ms, 200.0, f"Consultas SQLite tardaron {elapsed_ms:.1f}ms (objetivo < 200ms)")

    def test_out_of_scope_rejection_under_500ms(self):
        t0 = time.perf_counter()
        res = self.client.post("/api/chat", json={"agent": "people", "message": "¿Quién descubrió América?"})
        elapsed_ms = (time.perf_counter() - t0) * 1000

        self.assertEqual(res.status_code, 200)
        self.assertLess(elapsed_ms, 500.0, f"Rechazo local tardó {elapsed_ms:.1f}ms (objetivo < 500ms)")

        conv_id = res.get_json()["conversation_id"]
        self.client.delete(f"/api/conversations/{conv_id}")

    def test_timeout_error_handled_cleanly_without_hanging(self):
        with patch("services.foundry_service.invoke_agent", side_effect=TimeoutError("Simulated timeout")):
            res = self.client.post(
                "/api/chat",
                json={"agent": "people", "message": "¿Cuál es el procedimiento para solicitar vacaciones?"},
            )
        self.assertEqual(res.status_code, 502)
        data = res.get_json()
        self.assertIn("error", data)
        if data.get("conversation_id"):
            self.client.delete(f"/api/conversations/{data['conversation_id']}")


if __name__ == "__main__":
    unittest.main()
