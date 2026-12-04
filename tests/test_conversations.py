"""Pruebas unitarias para Reto 01 (Memoria conversacional, persistencia y aislamiento)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services import conversation_service


class TestConversationService(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_chat.db"

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_isolation_between_sessions_and_agents(self):
        c_people = conversation_service.create_conversation("sess-A", "people", "Consulta vacaciones", db_path=self.db_path)
        c_support = conversation_service.create_conversation("sess-A", "support", "Falla Wi-Fi", db_path=self.db_path)

        # Sesión B no debe ver ni acceder a conversaciones de Sesión A
        self.assertEqual(conversation_service.list_conversations("sess-B", "people", db_path=self.db_path), [])
        self.assertIsNone(conversation_service.get_conversation("sess-B", c_people["id"], db_path=self.db_path))

        # Aislamiento entre agentes en la misma sesión
        self.assertIsNone(
            conversation_service.get_conversation("sess-A", c_people["id"], expected_agent_key="support", db_path=self.db_path)
        )
        self.assertIsNotNone(
            conversation_service.get_conversation("sess-A", c_support["id"], expected_agent_key="support", db_path=self.db_path)
        )

    def test_messages_persistence_and_rename_delete(self):
        conv = conversation_service.create_conversation("sess-A", "people", "Vacaciones diciembre", db_path=self.db_path)
        conversation_service.add_message("sess-A", conv["id"], "user", "Deseo vacaciones del 10 al 15", db_path=self.db_path)
        conversation_service.add_message(
            "sess-A",
            conv["id"],
            "assistant",
            "Debes presentar tu solicitud con anticipación.",
            sources=["GootWork_Manual_Recursos_Humanos.pdf"],
            last_response_id="resp_test_01",
            db_path=self.db_path,
        )

        loaded = conversation_service.get_conversation("sess-A", conv["id"], db_path=self.db_path)
        self.assertEqual(len(loaded["messages"]), 2)
        self.assertEqual(loaded["last_response_id"], "resp_test_01")
        self.assertEqual(loaded["messages"][1]["sources"], ["GootWork_Manual_Recursos_Humanos.pdf"])

        renamed = conversation_service.rename_conversation("sess-A", conv["id"], "Trámite vacaciones", db_path=self.db_path)
        self.assertEqual(renamed["title"], "Trámite vacaciones")

        # Sesión B no puede eliminar conversación de Sesión A
        self.assertFalse(conversation_service.delete_conversation("sess-B", conv["id"], db_path=self.db_path))
        self.assertTrue(conversation_service.delete_conversation("sess-A", conv["id"], db_path=self.db_path))


if __name__ == "__main__":
    unittest.main()
