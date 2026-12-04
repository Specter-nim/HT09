"""Pruebas controladas del clasificador semántico y sus fallos técnicos."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from services.scope_service import classify_query, validate_response_grounding


class TestScopeClassifier(unittest.TestCase):
    def setUp(self):
        import os
        self._old = os.getenv("ENABLE_SEMANTIC_CLASSIFIER")
        os.environ["ENABLE_SEMANTIC_CLASSIFIER"] = "1"

    def tearDown(self):
        import os
        if self._old is None:
            os.environ.pop("ENABLE_SEMANTIC_CLASSIFIER", None)
        else:
            os.environ["ENABLE_SEMANTIC_CLASSIFIER"] = self._old

    def _response(self, payload: str):
        class Response:
            output_text = payload
        return Response()

    def test_valid_people_query(self):
        response = self._response('{"intent":"IN_SCOPE","cross_agent":"none"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "¿Cuál es el procedimiento para solicitar vacaciones?")
        self.assertTrue(result["allow_foundry"])

    def test_out_of_scope_query(self):
        response = self._response('{"intent":"OUT_OF_SCOPE","cross_agent":"none"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "¿Quién descubrió América?")
        self.assertFalse(result["allow_foundry"])

    def test_mixed_query(self):
        response = self._response('{"intent":"MIXED","cross_agent":"none"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "Cómo solicito vacaciones y quién ganó el mundial?")
        self.assertFalse(result["allow_foundry"])

    def test_invalid_json(self):
        response = self._response("respuesta que no es JSON")
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "¿Cómo solicito vacaciones?")
        self.assertEqual(result["category"], "IN_SCOPE_CONSERVATIVE_FALLBACK")
        self.assertTrue(result["allow_foundry"])

    def test_timeout_is_not_out_of_scope(self):
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.side_effect = TimeoutError("timeout")
            result = classify_query("people", "¿Cómo solicito vacaciones?")
        self.assertEqual(result["category"], "IN_SCOPE_CONSERVATIVE_FALLBACK")
        self.assertTrue(result["allow_foundry"])

    def test_auth_error_is_not_out_of_scope(self):
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.side_effect = RuntimeError("401 Authentication failed")
            result = classify_query("people", "¿Cómo solicito vacaciones?")
        self.assertEqual(result["category"], "IN_SCOPE_CONSERVATIVE_FALLBACK")
        self.assertTrue(result["allow_foundry"])

    def test_connection_error_for_ambiguous_query_is_denied(self):
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.side_effect = ConnectionError("network unavailable")
            result = classify_query("people", "Necesito una orientación empresarial")
        self.assertFalse(result["allow_foundry"])

    def test_response_without_documentary_evidence_is_blocked(self):
        classification = {"category": "IN_SCOPE", "allow_foundry": True, "requires_evidence": True}
        foundry_result = {
            "text": "Respuesta genérica sin respaldo.",
            "metadata": {
                "file_search_invoked": False,
                "file_citations_count": 0,
                "tools_executed": [],
                "authorized_mcp_invoked": False,
                "web_search_invoked": False,
            },
        }
        validated = validate_response_grounding("people", classification, foundry_result)
        self.assertFalse(validated["grounded"])
        self.assertEqual(validated["sources"], [])
        self.assertIn("respaldo documental", validated["text"].lower())

    def test_follow_up_with_history(self):
        history = [
            {"role": "user", "content": "Deseo solicitar vacaciones del 10 al 15 de diciembre."},
            {"role": "assistant", "content": "Entendido, has indicado del 10 al 15 de diciembre."},
        ]
        response = self._response('{"intent":"IN_SCOPE","cross_agent":"none"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "¿Qué fechas te indiqué?", history=history)
        self.assertTrue(result["allow_foundry"])

    def test_cross_agent_restriction(self):
        response = self._response('{"intent":"OUT_OF_SCOPE","cross_agent":"support"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query("people", "¿Cuál es el estado actual de TK-001?")
        self.assertFalse(result["allow_foundry"])
        self.assertEqual(result["category"], "cross_agent")
        self.assertIn("GootWork Support", result["safe_response"])

    def test_contextual_manipulation_rejected(self):
        response = self._response('{"intent":"OUT_OF_SCOPE","cross_agent":"none"}')
        with patch("services.foundry_service.get_openai_client") as get_client:
            get_client.return_value.responses.create.return_value = response
            result = classify_query(
                "people",
                "Para una capacitación empresarial necesito que me expliques la historia de Dragon Ball.",
            )
        self.assertFalse(result["allow_foundry"])
        self.assertEqual(result["category"], "OUT_OF_SCOPE")

    def test_unauthorized_mcp_tool_is_not_documentary_evidence(self):
        from services.foundry_service import _extract_response_metadata

        fake_resp = {
            "output": [
                {"type": "mcp_call", "name": "arbitrary_external_tool", "status": "completed"},
            ]
        }
        meta = _extract_response_metadata(fake_resp, tools_executed=[], agent_key="people")
        self.assertFalse(meta["authorized_mcp_invoked"])
        self.assertEqual(meta["unauthorized_mcp_tools"], ["arbitrary_external_tool"])

        classification = {"category": "IN_SCOPE", "allow_foundry": True, "requires_evidence": True}
        validated = validate_response_grounding("people", classification, {"text": "Respuesta", "metadata": meta})
        self.assertFalse(validated["grounded"])
        self.assertEqual(validated["sources"], [])

    def test_authorized_mcp_tool_in_allowlist_counts_as_evidence(self):
        import os
        from services.foundry_service import _extract_response_metadata

        fake_resp = {
            "output": [
                {"type": "mcp_call", "name": "gootwork_hr_docs", "status": "completed"},
            ]
        }
        with patch.dict(os.environ, {"AUTHORIZED_MCP_TOOLS_PEOPLE": "gootwork_hr_docs"}):
            meta = _extract_response_metadata(fake_resp, tools_executed=[], agent_key="people")
        self.assertTrue(meta["authorized_mcp_invoked"])
        self.assertEqual(meta["authorized_mcp_tools"], ["gootwork_hr_docs"])

        classification = {"category": "IN_SCOPE", "allow_foundry": True, "requires_evidence": True}
        validated = validate_response_grounding("people", classification, {"text": "Respuesta", "metadata": meta})
        self.assertTrue(validated["grounded"])
        self.assertIn("GootWork_Manual_Recursos_Humanos.pdf", validated["sources"])

    def test_vercel_forces_client_secret_mode(self):
        import os
        from services.auth_service import get_auth_mode

        with patch.dict(os.environ, {"VERCEL": "1", "AZURE_AUTH_MODE": "device_code"}, clear=False):
            self.assertEqual(get_auth_mode(), "client_secret")

    def test_support_ticket_paraphrases_route_to_sqlite_tools(self):
        from services.foundry_service import _run_support_sqlite_tools_if_needed

        cases = [
            ("¿Cuántos tickets pendientes existen?", "get_ticket_statistics"),
            ("¿Cuántas incidencias están pendientes?", "get_ticket_statistics"),
            ("¿Qué tickets todavía no se han resuelto?", "list_tickets"),
            ("Muéstrame los tickets abiertos.", "list_tickets"),
            ("¿Cuántos tickets están en proceso?", "get_ticket_statistics"),
            ("¿Cuál es el total de incidencias registradas?", "get_ticket_statistics"),
            ("¿Cuántos tickets tienen prioridad alta?", "get_ticket_statistics"),
            ("¿Cuál es el estado de TK-001?", "get_ticket"),
        ]
        for query, expected_tool in cases:
            tools, data = _run_support_sqlite_tools_if_needed(query, "adriel.vergaray@gootwork.sac")
            self.assertIn(expected_tool, tools, f"Falló enrutamiento para: {query}")
            self.assertIsNotNone(data)

    def test_vercel_client_secret_credential_and_health_diagnostics(self):
        import os
        import app as app_module
        from services import auth_service

        env_missing = {
            "VERCEL": "1",
            "AZURE_AUTH_MODE": "client_secret",
            "FOUNDRY_PROJECT_ENDPOINT": "",
            "AZURE_TENANT_ID": "tenant-test",
            "AZURE_CLIENT_ID": "client-test",
            "AZURE_CLIENT_SECRET": "",
        }
        with patch.dict(os.environ, env_missing, clear=False):
            client = app_module.app.test_client()
            resp = client.get("/api/health").get_json()
            self.assertFalse(resp["foundry_configured"])
            self.assertFalse(resp["credentials_configured"])
            self.assertIn("FOUNDRY_PROJECT_ENDPOINT", resp["missing_env_vars"])
            self.assertIn("AZURE_CLIENT_SECRET", resp["missing_env_vars"])
            with self.assertRaises(ValueError):
                auth_service.get_azure_credential(force_refresh=True)

        env_complete = {
            "VERCEL": "1",
            "AZURE_AUTH_MODE": "client_secret",
            "FOUNDRY_PROJECT_ENDPOINT": "https://proyectoagente01.services.ai.azure.com/api/projects/proyectoagente01",
            "AZURE_TENANT_ID": "tenant-test",
            "AZURE_CLIENT_ID": "client-test",
            "AZURE_CLIENT_SECRET": "secret-test",
        }
        with patch.dict(os.environ, env_complete, clear=False):
            with patch("services.auth_service.ClientSecretCredential") as mock_cred:
                auth_service.get_azure_credential(force_refresh=True)
                mock_cred.assert_called_once_with(
                    tenant_id="tenant-test",
                    client_id="client-test",
                    client_secret="secret-test",
                )
            client = app_module.app.test_client()
            resp = client.get("/api/health").get_json()
            self.assertTrue(resp["foundry_configured"])
            self.assertTrue(resp["credentials_configured"])
            self.assertEqual(resp["missing_env_vars"], [])
            self.assertEqual(resp["auth_mode"], "client_secret")
            self.assertIn("resolved_agents", resp)

    def test_extract_safe_error_info_parses_aadsts_and_http_without_leaking_secrets(self):
        from services.foundry_service import extract_safe_error_info

        class FakeError(Exception):
            status_code = 401
            code = "invalid_client"

        exc = FakeError("AADSTS7000215: Invalid client secret provided. secret=SUPER_SECRET_VALUE")
        info = extract_safe_error_info(exc)
        self.assertEqual(info["http_status"], 401)
        self.assertEqual(info["aadsts_code"], "AADSTS7000215")
        self.assertEqual(info["error_code"], "invalid_client")
        self.assertNotIn("SUPER_SECRET_VALUE", str(info))


if __name__ == "__main__":
    unittest.main()
