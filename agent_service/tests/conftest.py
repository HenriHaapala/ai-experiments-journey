"""
Pytest configuration and fixtures for agent service tests
"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def test_client(monkeypatch):
    """FastAPI test client that sends the internal service key."""
    from api import app
    monkeypatch.setenv("INTERNAL_API_KEY", "test-only-service-key")
    return TestClient(app, headers={"X-Service-Key": "test-only-service-key"})
