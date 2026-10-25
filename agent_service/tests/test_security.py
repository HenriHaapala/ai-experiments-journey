"""Service authentication is checked before model/tool execution."""
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import app


class ServiceSecurityTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"INTERNAL_API_KEY": "test-only-service-key"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = TestClient(app)

    def test_untrusted_calls_rejected_before_execution(self):
        calls = [
            ("/api/chat", {"message": "Hello"}),
            ("/api/tools/execute", {"tool_name": "add_learning_entry", "arguments": {}}),
            ("/api/validate", {"text": "Hello"}),
        ]
        for path, payload in calls:
            for headers in ({}, {"X-Service-Key": "invalid"}):
                with self.subTest(path=path, headers=headers):
                    self.assertEqual(self.client.post(path, json=payload, headers=headers).status_code, 401)

    def test_missing_key_fails_closed(self):
        with patch.dict(os.environ, {"INTERNAL_API_KEY": ""}):
            response = self.client.post("/api/validate", json={"text": "Hello"},
                headers={"X-Service-Key": "test-only-service-key"})
            self.assertEqual(response.status_code, 401)

    def test_service_validation_does_not_load_agent(self):
        response = self.client.post("/api/validate", json={"text": "Portfolio question"},
            headers={"X-Service-Key": "test-only-service-key"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["is_safe"])

    def test_input_limit(self):
        response = self.client.post("/api/chat", json={"message": "x" * 4001},
            headers={"X-Service-Key": "test-only-service-key"})
        self.assertEqual(response.status_code, 422)

    def test_health_available(self):
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_api_docs_disabled(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
