"""Pruebas controladas del clasificador semántico y sus fallos técnicos."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from services.scope_service import classify_query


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


if __name__ == "__main__":
    unittest.main()
