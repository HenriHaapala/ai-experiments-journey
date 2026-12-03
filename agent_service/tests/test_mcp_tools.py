"""
MCP client used by the chat agent and the learning logger.

The backend is replaced by an httpx MockTransport, so these tests check the exact
requests the agent sends and how it reads the answers, without a network.
"""
import json
from typing import Callable, Dict, List

import httpx
import pytest

import mcp_tools
from mcp_tools import MCPToolExecutor, create_langchain_tools

SERVICE_KEY = "test-only-service-key"
BACKEND = "http://backend.test"

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def backend(monkeypatch):
    """Returns a factory: give it a request handler, get an executor wired to it, plus the requests it saw."""
    monkeypatch.setenv("INTERNAL_API_KEY", SERVICE_KEY)
    real_client = httpx.Client

    def make(handler: Handler):
        seen: List[httpx.Request] = []

        def record(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return handler(request)

        monkeypatch.setattr(
            mcp_tools.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(record), **kwargs)
        )
        return MCPToolExecutor(backend_url=BACKEND), seen

    return make


def _body(request: httpx.Request) -> Dict:
    return json.loads(request.content)


def _tool(executor: MCPToolExecutor, name: str):
    return next(tool for tool in create_langchain_tools(executor) if tool.name == name)


def test_chat_tool_adds_entry_linked_to_topic(backend):
    executor, seen = backend(lambda r: httpx.Response(201, json={"success": True, "entry": {"id": 42}}))

    result = json.loads(
        _tool(executor, "add_learning_entry").invoke(
            {"title": "Built vector search", "content": "pgvector + Cohere", "roadmap_item_id": 10}
        )
    )

    request = seen[0]
    assert (request.method, request.url.path) == ("POST", "/api/roadmap/learning-entries/")
    assert request.headers["X-Service-Key"] == SERVICE_KEY
    assert _body(request) == {
        "title": "Built vector search", "content": "pgvector + Cohere", "is_public": True, "roadmap_item": 10,
    }
    assert result["entry"]["id"] == 42


def test_backend_error_is_reported_not_hidden(backend):
    executor, _ = backend(lambda r: httpx.Response(500, text="Internal Server Error"))

    result = json.loads(executor.add_learning_entry(title="T", content="C", roadmap_item_id=10))

    assert result["success"] is False
    assert "500" in result["error"]


def test_topic_search_is_limited_to_roadmap_topics(backend):
    executor, seen = backend(lambda r: httpx.Response(200, json={"success": True, "results": []}))

    executor.search_knowledge("pgvector search", top_k=5, source_type="roadmap_item")

    assert seen[0].url.path == "/api/rag/search/"
    assert _body(seen[0]) == {"query": "pgvector search", "top_k": 5, "source_type": "roadmap_item"}


def test_roadmap_is_returned_as_backend_list(backend):
    sections = [{"id": 1, "title": "RAG Systems", "items": [{"id": 10, "title": "Embeddings"}]}]
    executor, seen = backend(lambda r: httpx.Response(200, json=sections))

    assert json.loads(executor.get_roadmap()) == sections
    assert seen[0].url.path == "/api/roadmap/sections/"


def test_chat_agent_gets_all_mcp_tools(backend):
    executor, _ = backend(lambda r: httpx.Response(200, json={}))

    names = {tool.name for tool in create_langchain_tools(executor)}

    assert names == {
        "get_roadmap", "get_learning_entries", "search_knowledge", "add_learning_entry", "get_progress_stats",
    }
