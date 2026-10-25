"""Regression tests for production access boundaries and paid AI limits."""
from unittest.mock import patch
import pytest
from django.core.cache import cache
from django.http import JsonResponse
from django.test import RequestFactory
from core.throttles import reserve_ai_request, AIUnavailable
from mcp_server.middleware import MCPAuthenticationMiddleware
from portfolio.models import LearningEntry, KnowledgeChunk
from portfolio.utils.utils import public_knowledge_chunks


@pytest.fixture(autouse=True)
def isolated_security_settings(settings):
    settings.INTERNAL_API_KEY = "test-only-service-key"
    settings.MCP_API_KEY = "test-only-mcp-key"
    settings.MCP_API_KEYS = []
    cache.clear()
    yield
    cache.clear()


@pytest.mark.parametrize("debug", [True, False])
@pytest.mark.parametrize("key", ["", "arbitrary-invalid-key"])
def test_mcp_fails_closed_without_configured_keys(settings, debug, key):
    settings.DEBUG = debug
    settings.MCP_API_KEY = None
    settings.MCP_API_KEYS = []
    middleware = MCPAuthenticationMiddleware(lambda request: JsonResponse({"ok": True}))
    request = RequestFactory().post("/api/mcp/sse/", HTTP_X_API_KEY=key)
    assert middleware(request).status_code == 401


def test_mcp_accepts_header_but_does_not_mutate_configured_key_list(settings):
    middleware = MCPAuthenticationMiddleware(lambda request: JsonResponse({"ok": True}))
    for _ in range(3):
        request = RequestFactory().post("/api/mcp/sse/", HTTP_X_API_KEY=settings.MCP_API_KEY)
        assert middleware(request).status_code == 200
    assert settings.MCP_API_KEYS == []


def test_mcp_rejects_keys_in_query_string(settings):
    middleware = MCPAuthenticationMiddleware(lambda request: JsonResponse({"ok": True}))
    request = RequestFactory().get("/api/mcp/stream/", {"api_key": settings.MCP_API_KEY})
    assert middleware(request).status_code == 401


@pytest.mark.django_db
def test_anonymous_reads_exclude_private_entries(api_client, learning_entry, learning_entry_private):
    response = api_client.get("/api/roadmap/learning-entries/")
    assert response.status_code == 200
    assert [entry["id"] for entry in response.data] == [learning_entry.id]


@pytest.mark.django_db
@pytest.mark.parametrize("key", [None, "wrong-key"])
def test_untrusted_writes_are_rejected_without_creating_rows(api_client, key):
    headers = {"HTTP_X_SERVICE_KEY": key} if key else {}
    response = api_client.post("/api/roadmap/learning-entries/",
        {"title": "Unauthorized", "content": "Must not be saved"}, format="json", **headers)
    assert response.status_code in (401, 403)
    assert LearningEntry.objects.count() == 0


@pytest.mark.django_db
def test_nonstaff_user_cannot_write_or_read_private(api_client, authenticated_user, learning_entry_private):
    api_client.force_authenticate(user=authenticated_user)
    assert api_client.get("/api/roadmap/learning-entries/").data == []
    response = api_client.post("/api/roadmap/learning-entries/",
        {"title": "Unauthorized", "content": "Must not be saved"}, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_service_can_create_and_read_private_entries(api_client, settings):
    response = api_client.post("/api/roadmap/learning-entries/",
        {"title": "Internal entry", "content": "Private", "is_public": False},
        format="json", HTTP_X_SERVICE_KEY=settings.INTERNAL_API_KEY)
    assert response.status_code == 201
    private_id = response.data["entry"]["id"]
    response = api_client.get("/api/roadmap/learning-entries/", HTTP_X_SERVICE_KEY=settings.INTERNAL_API_KEY)
    assert response.status_code == 200
    assert [entry["id"] for entry in response.data] == [private_id]
    assert api_client.get("/api/roadmap/learning-entries/").data == []


@pytest.mark.django_db
def test_staff_can_manage_entries(api_client, authenticated_user):
    authenticated_user.is_staff = True
    authenticated_user.save()
    api_client.force_authenticate(user=authenticated_user)
    response = api_client.post("/api/roadmap/learning-entries/",
        {"title": "Staff entry", "content": "Allowed"}, format="json")
    assert response.status_code == 201


@pytest.mark.django_db
@pytest.mark.parametrize("limit", ["-1", "101", "garbage"])
def test_entry_limits_are_bounded(api_client, limit):
    assert api_client.get("/api/roadmap/learning-entries/", {"limit": limit}).status_code == 400


@pytest.mark.django_db
def test_security_audit_requires_internal_key(api_client):
    response = api_client.post("/api/security/audit/", {}, format="json")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_private_entry_is_removed_from_retrieval_even_with_stale_index(learning_entry):
    chunk = KnowledgeChunk.objects.create(source_type="learning_entry",
        source_id=learning_entry.id, title="Indexed", content="Private content",
        vector=[0.0] * 1024)
    assert public_knowledge_chunks().filter(pk=chunk.pk).exists()
    learning_entry.is_public = False
    learning_entry.save()
    assert not public_knowledge_chunks().filter(pk=chunk.pk).exists()


def test_global_ai_cap_is_shared_and_enforced(settings):
    settings.AI_DAILY_REQUEST_LIMIT = 2
    assert reserve_ai_request()
    assert reserve_ai_request()
    assert not reserve_ai_request()


def test_cache_failure_blocks_paid_calls():
    with patch("core.throttles.cache.add", side_effect=ConnectionError):
        with pytest.raises(AIUnavailable):
            reserve_ai_request()


@pytest.mark.parametrize("payload", [{"question": "x" * 4001}, {"question": ["invalid"]}])
def test_chat_input_rejected_before_provider_call(api_client, payload):
    with patch("portfolio.views.Groq") as provider:
        assert api_client.post("/api/ai/chat/", payload, format="json").status_code == 400
        provider.assert_not_called()


@pytest.mark.parametrize("top_k", [-1, 0, 11, "100", True])
def test_search_limits_checked_before_paid_embedding(api_client, top_k):
    with patch("portfolio.views.cohere.Client") as provider:
        response = api_client.post("/api/rag/search/",
            {"query": "test", "top_k": top_k}, format="json")
        assert response.status_code == 400
        provider.assert_not_called()


def test_public_ai_burst_limit_returns_429(api_client):
    with patch("portfolio.views.Groq") as provider:
        for _ in range(6):
            assert api_client.post("/api/ai/chat/", {}, format="json").status_code == 400
        assert api_client.post("/api/ai/chat/", {}, format="json").status_code == 429
        provider.assert_not_called()


def test_forwarded_ip_cannot_be_spoofed_behind_production_proxy(api_client, settings):
    from rest_framework.settings import api_settings
    with patch.object(api_settings, "NUM_PROXIES", 1):
        for _ in range(6):
            response = api_client.post("/api/ai/chat/", {}, format="json",
                HTTP_X_FORWARDED_FOR="spoofed, 198.51.100.10")
            assert response.status_code == 400
        response = api_client.post("/api/ai/chat/", {}, format="json",
            HTTP_X_FORWARDED_FOR="different-spoof, 198.51.100.10")
        assert response.status_code == 429


def test_exhausted_global_budget_rejects_before_provider(api_client):
    with patch("core.throttles.reserve_ai_request", return_value=False):
        with patch("portfolio.views.cohere.Client") as provider:
            response = api_client.post("/api/rag/search/", {"query": "test"}, format="json")
            assert response.status_code == 429
            provider.assert_not_called()


def test_rejected_input_does_not_consume_global_budget(api_client):
    with patch("core.throttles.reserve_ai_request") as reserve:
        assert api_client.post("/api/ai/chat/", {}, format="json").status_code == 400
        reserve.assert_not_called()
