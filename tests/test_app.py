"""Pruebas de integración de endpoints Flask (app.py)."""

from __future__ import annotations

import unittest

from app import app


class TestFlaskApp(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_index_and_health(self):
        r_index = self.client.get("/")
        self.assertEqual(r_index.status_code, 200)
        self.assertIn(b"GOOTWORK AI HUB", r_index.data)

        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        data = r_health.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["chat_db_ready"])
        self.assertTrue(data["support_db_ready"])

    def test_agents_endpoint_closed_list(self):
        r = self.client.get("/api/agents")
        self.assertEqual(r.status_code, 200)
        agents = r.get_json()["agents"]
        self.assertEqual(set(agents.keys()), {"people", "support"})

    def test_chat_rejects_invalid_agent_and_empty_message(self):
        r1 = self.client.post("/api/chat", json={"agent": "hacker", "message": "Hola"})
        self.assertEqual(r1.status_code, 400)

        r2 = self.client.post("/api/chat", json={"agent": "people", "message": "   "})
        self.assertEqual(r2.status_code, 400)

    def test_chat_blocks_out_of_scope_and_persists_conversation(self):
        r = self.client.post("/api/chat", json={"agent": "people", "message": "¿Quién descubrió América?"})
        self.assertEqual(r.status_code, 200)
        payload = r.get_json()
        conv_id = payload["conversation_id"]
        self.assertIn("Recursos Humanos", payload["message"]["content"])

        # Verificar que quedó persistida en el historial de people y NO en support
        r_hist_p = self.client.get("/api/conversations?agent=people").get_json()["conversations"]
        self.assertTrue(any(c["id"] == conv_id for c in r_hist_p))

        r_hist_s = self.client.get("/api/conversations?agent=support").get_json()["conversations"]
        self.assertFalse(any(c["id"] == conv_id for c in r_hist_s))

        # Limpiar conversación de prueba
        r_del = self.client.delete(f"/api/conversations/{conv_id}")
        self.assertEqual(r_del.status_code, 200)


if __name__ == "__main__":
    unittest.main()
