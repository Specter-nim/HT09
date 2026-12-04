"""Pruebas unitarias e integración local para Reto 02 (SQLite3 y herramientas de tickets)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import DEFAULT_LAB_USER
from scripts.init_db import init_support_db
from scripts.update_ticket import update_ticket
from services.ticket_service import (
    execute_support_tool,
    get_ticket,
    get_ticket_statistics,
    list_tickets,
)


class TestTicketService(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_support.db"
        self.total_seeded = init_support_db(self.db_path, reset=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_seeded_minimum_20_tickets(self):
        self.assertGreaterEqual(self.total_seeded, 20)

    def test_get_ticket_authorized(self):
        res = get_ticket("TK-001", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertTrue(res["ok"])
        self.assertEqual(res["ticket"]["ticket_code"], "TK-001")
        self.assertEqual(res["ticket"]["status"], "Pendiente")

    def test_get_ticket_not_found(self):
        res = get_ticket("TK-999", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("not_found"))

    def test_get_ticket_unauthorized_other_owner(self):
        # TK-016 pertenece a maria.lopez@gootwork.sac
        res = get_ticket("TK-016", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("unauthorized"))

    def test_sql_injection_rejected(self):
        res = get_ticket("TK-001' OR '1'='1", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertFalse(res["ok"])

    def test_list_tickets_filtered(self):
        res = list_tickets(status="Pendiente", priority="P1", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["count"], 1)
        for t in res["tickets"]:
            self.assertEqual(t["status"], "Pendiente")
            self.assertEqual(t["priority"], "P1")

    def test_statistics(self):
        res = get_ticket_statistics(owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertTrue(res["ok"])
        self.assertEqual(res["total_authorized_tickets"], 15)
        self.assertIn("P1", res["by_priority"])

    def test_dynamic_update_reflected_immediately(self):
        before = get_ticket("TK-001", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertEqual(before["ticket"]["status"], "Pendiente")

        update_ticket("TK-001", status="En proceso", db_path=self.db_path)

        after = get_ticket("TK-001", owner_email=DEFAULT_LAB_USER, db_path=self.db_path)
        self.assertEqual(after["ticket"]["status"], "En proceso")

    def test_unknown_tool_rejected(self):
        res = execute_support_tool("delete_ticket", {"ticket_code": "TK-001"}, db_path=self.db_path)
        self.assertFalse(res["ok"])

    def test_missing_database_handled_gracefully(self):
        missing = Path(self.tmp_dir.name) / "no_existe.db"
        res = get_ticket("TK-001", owner_email=DEFAULT_LAB_USER, db_path=missing)
        self.assertFalse(res["ok"])
        self.assertIn("no está disponible", res["error"])


if __name__ == "__main__":
    unittest.main()
