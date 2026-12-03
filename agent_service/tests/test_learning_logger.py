"""
Learning log from GitHub activity: the agent links entries to roadmap topics
through MCP tools. Fake MCP executor and fake LLM, so no network is used.
"""
import json
from pathlib import Path

import pytest

from learning_logger import (
    GitHubEvent,
    LearningLogError,
    LearningLogger,
    TopicDecision,
    compose_content,
)

ROADMAP = [
    {"id": 1, "title": "RAG Systems", "order": 3, "items": [
        {"id": 10, "title": "Embeddings, vector DBs, chunking", "description": "Vector stores", "is_active": True},
        {"id": 11, "title": "Old topic", "description": "", "is_active": False},
    ]},
    {"id": 2, "title": "Image AI", "order": 5, "items": [
        {"id": 20, "title": "SD tools, ControlNet, LoRA usage", "description": "Stable Diffusion", "is_active": True},
    ]},
]


class FakeExecutor:
    """Records MCP tool calls and returns canned JSON like MCPToolExecutor."""

    def __init__(self, roadmap=None, search=None):
        self.roadmap = ROADMAP if roadmap is None else roadmap
        self.search = search if search is not None else {
            "success": True, "results": [{"source_id": 10, "similarity": 0.81234}, {"source_id": 999}],
        }
        self.search_calls, self.saved = [], []

    def get_roadmap(self):
        return json.dumps(self.roadmap)

    def search_knowledge(self, query, top_k=5, source_type=None):
        self.search_calls.append({"query": query, "top_k": top_k, "source_type": source_type})
        return json.dumps(self.search)

    def add_learning_entry(self, title, content, roadmap_item_id=None, is_public=True, areas=None):
        self.saved.append({"title": title, "content": content, "roadmap_item_id": roadmap_item_id, "areas": areas})
        return json.dumps({"success": True, "entry": {"id": 42}})


class FakeLLM:
    def __init__(self, decision=None, error=None):
        self.decision, self.error, self.messages = decision, error, None

    def with_structured_output(self, schema, method):
        assert schema is TopicDecision and method == "json_mode"
        return self

    def invoke(self, messages):
        self.messages = messages
        if self.error:
            raise self.error
        return self.decision


def _event(**overrides):
    data = {
        "event_type": "push",
        "headlines": ["feat: add pgvector search"],
        "commit_messages": ["feat: add pgvector search"],
        "files": ["backend/rag.py"],
        "areas": ["Backend"],
        "dedup_marker": "GitHub Delivery ID: d1",
    }
    data.update(overrides)
    return GitHubEvent(**data)


def test_confident_topic_is_linked_and_saved_through_mcp():
    executor = FakeExecutor()
    llm = FakeLLM(TopicDecision(summary="Built vector search.", topic_id=10, confidence=0.9))

    result = LearningLogger(executor, llm).process(_event())

    assert executor.search_calls[0]["source_type"] == "roadmap_item"
    assert executor.saved == [
        {"title": "3. RAG Systems", "content": result.content, "roadmap_item_id": 10, "areas": ["Backend"]}
    ]
    assert result.entry_id == 42
    assert result.content == (
        "Built vector search.\n\nRelated to: RAG Systems > Embeddings, vector DBs, chunking\n\n"
        "Vector stores\n\n"
        "---\nRaw event:\nGitHub Delivery ID: d1"
    )


def test_llm_sees_exact_topic_list_and_search_hints_only_for_active_topics():
    llm = FakeLLM(TopicDecision(summary="S.", topic_id=None, confidence=0.0))

    LearningLogger(FakeExecutor(), llm).process(_event())

    prompt = llm.messages[1].content
    assert "id 10: RAG Systems > Embeddings, vector DBs, chunking" in prompt
    assert "id 20: Image AI > SD tools, ControlNet, LoRA usage" in prompt
    assert "Old topic" not in prompt
    assert "Closest topics by embedding similarity: id 10 (0.812)" in prompt


@pytest.mark.parametrize("decision", [
    TopicDecision(summary="S.", topic_id=20, confidence=0.4),   # not confident
    TopicDecision(summary="S.", topic_id=999, confidence=0.95),  # not in the topic list
    TopicDecision(summary="S.", topic_id=None, confidence=0.0),  # nothing fits
])
def test_unsure_or_invalid_choice_gives_no_topic(decision):
    executor = FakeExecutor()

    result = LearningLogger(executor, FakeLLM(decision)).process(_event())

    assert result.topic is None
    assert result.title == "Learning update"
    assert executor.saved[0]["roadmap_item_id"] is None
    assert "Related to:" not in result.content


def test_llm_failure_saves_headlines_without_topic_and_warns():
    executor = FakeExecutor()

    result = LearningLogger(executor, FakeLLM(error=TimeoutError("groq"))).process(
        _event(headlines=["feat: a", "feat: a", "fix: b"])
    )

    assert result.topic is None
    assert result.summary_source == "headlines"
    assert result.warning == "AI step failed, saved without topic: TimeoutError"
    assert result.content.startswith("What changed:\n- feat: a\n- fix: b\n\n---\nRaw event:")
    assert executor.saved[0]["areas"] == ["Backend"]


def test_search_unavailable_still_lets_llm_choose():
    executor = FakeExecutor(search={"success": False, "error": "rate limited"})
    llm = FakeLLM(TopicDecision(summary="S.", topic_id=10, confidence=0.8))

    result = LearningLogger(executor, llm).process(_event())

    assert result.topic.id == 10
    assert "Closest topics by embedding similarity: none" in llm.messages[1].content


def test_preview_does_not_save():
    executor = FakeExecutor()
    llm = FakeLLM(TopicDecision(summary="S.", topic_id=10, confidence=0.9))

    result = LearningLogger(executor, llm).process(_event(save=False))

    assert executor.saved == []
    assert result.as_dict()["saved"] is False
    assert result.as_dict()["topic"] == "RAG Systems > Embeddings, vector DBs, chunking"


def test_roadmap_failure_is_an_error():
    executor = FakeExecutor(roadmap={"success": False, "error": "backend down"})

    with pytest.raises(LearningLogError, match="get_roadmap failed: backend down"):
        LearningLogger(executor, FakeLLM()).process(_event())


def test_save_failure_is_an_error():
    executor = FakeExecutor()
    executor.add_learning_entry = lambda **kwargs: json.dumps({"success": False, "error": "403"})
    llm = FakeLLM(TopicDecision(summary="S.", topic_id=10, confidence=0.9))

    with pytest.raises(LearningLogError, match="add_learning_entry failed: 403"):
        LearningLogger(executor, llm).process(_event())


def test_no_headlines_and_no_summary_has_neutral_text():
    content = compose_content(None, None, _event(headlines=[], dedup_marker=None))
    assert content == "Learning update captured automatically from GitHub activity."


# --- endpoint ------------------------------------------------------------------

def test_endpoint_returns_result(test_client, monkeypatch):
    import learning_logger

    llm = FakeLLM(TopicDecision(summary="S.", topic_id=10, confidence=0.9))
    monkeypatch.setattr(learning_logger, "_learning_logger", LearningLogger(FakeExecutor(), llm))

    response = test_client.post("/api/learning/github-event", json=_event().model_dump())

    assert response.status_code == 200
    assert response.json()["roadmap_item_id"] == 10
    assert response.json()["saved"] is True


def test_endpoint_reports_mcp_failure_as_502(test_client, monkeypatch):
    import learning_logger

    broken = LearningLogger(FakeExecutor(roadmap={"success": False, "error": "down"}), FakeLLM())
    monkeypatch.setattr(learning_logger, "_learning_logger", broken)

    response = test_client.post("/api/learning/github-event", json=_event().model_dump())

    assert response.status_code == 502


def test_endpoint_requires_service_key(monkeypatch):
    from fastapi.testclient import TestClient
    from api import app

    monkeypatch.setenv("INTERNAL_API_KEY", "test-only-service-key")
    response = TestClient(app).post("/api/learning/github-event", json=_event().model_dump())

    assert response.status_code == 401


# --- contract with the Django webhook -------------------------------------------

AGENT_EVENT_CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "github_event.json"


def test_django_payload_contract_is_accepted_field_for_field():
    """Django sends exactly contracts/github_event.json (checked in backend/tests/test_tasks.py)."""
    contract = json.loads(AGENT_EVENT_CONTRACT.read_text(encoding="utf-8"))

    assert set(contract) == set(GitHubEvent.model_fields)
    assert GitHubEvent(**contract).model_dump() == contract
