"""
Django side of the GitHub learning log: skip redeliveries and housekeeping,
map parsed events to the agent payload, and fail loudly when the agent is down.
Topic choice itself lives in the agent (agent_service/tests/test_learning_logger.py).
"""
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from automation import tasks
from automation.parsers import parse_pull_request_event, parse_push_event
from portfolio.models import LearningEntry

AGENT_EVENT_CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "github_event.json"


def _push(message="feat: add RAG eval", **files):
    return {
        "ref": "refs/heads/main",
        "repository": {"full_name": "someone/repo"},
        "commits": [{"id": "abc1234def", "message": message, "author": {"name": "Someone"}, **files}],
    }


@pytest.fixture
def agent(monkeypatch):
    """Fake agent endpoint; records what Django sends."""
    response = MagicMock()
    response.json.return_value = {"entry_id": 7, "roadmap_item_id": 3, "topic": "RAG > Embeddings", "confidence": 0.9}
    post = MagicMock(return_value=response)
    monkeypatch.setattr(tasks.requests, "post", post)
    return post


@pytest.mark.django_db
def test_push_is_sent_to_agent_with_clean_payload(agent, settings):
    settings.INTERNAL_API_KEY = "test-only-service-key"
    entries = parse_push_event(
        _push(added=["backend/rag/eval.py"], removed=["x/__pycache__/a.pyc"]), delivery_id="d1"
    )

    result = tasks.forward_events_to_agent(entries, delivery_id="d1")

    event = agent.call_args.kwargs["json"]
    assert agent.call_args.args[0].endswith("/api/learning/github-event")
    assert agent.call_args.kwargs["headers"] == {"X-Service-Key": "test-only-service-key"}
    assert event["event_type"] == "push"
    assert event["headlines"] == ["feat: add RAG eval"]
    assert event["files"] == ["backend/rag/eval.py"]
    assert event["areas"] == ["Backend"]
    assert event["dedup_marker"] == "GitHub Delivery ID: d1"
    assert event["save"] is True
    assert result["created"] == 1
    assert result["entries"][0]["roadmap_item_id"] == 3


@pytest.mark.django_db
def test_pull_request_sends_description_and_labels(agent):
    entries = parse_pull_request_event(
        {
            "action": "opened",
            "repository": {"full_name": "someone/repo"},
            "pull_request": {"number": 4, "title": "Add pgvector search", "body": "Uses cosine distance.",
                             "labels": [{"name": "rag"}]},
        },
        delivery_id="d2",
    )

    tasks.forward_events_to_agent(entries, delivery_id="d2")

    event = agent.call_args.kwargs["json"]
    assert event["event_type"] == "pull_request"
    assert event["headlines"] == ["Add pgvector search"]
    assert event["description"] == "Uses cosine distance."
    assert event["labels"] == ["rag"]
    assert event["commit_messages"] == []


@pytest.mark.django_db
def test_redelivery_is_skipped_without_calling_agent(agent):
    LearningEntry.objects.create(title="x", content="...\n---\nRaw event:\nGitHub Delivery ID: d3")
    entries = parse_push_event(_push(added=["a.py"]), delivery_id="d3")

    result = tasks.forward_events_to_agent(entries, delivery_id="d3")

    assert result == {"created": 0, "skipped": 1, "reason": "duplicate_delivery"}
    agent.assert_not_called()


@pytest.mark.django_db
def test_housekeeping_push_is_skipped_without_calling_agent(agent):
    entries = parse_push_event(_push(removed=["old.md"]), delivery_id="d4")

    result = tasks.forward_events_to_agent(entries, delivery_id="d4")

    assert result["created"] == 0
    assert result["skip_reasons"] == {"housekeeping_only": 1}
    agent.assert_not_called()


@pytest.mark.django_db
def test_agent_failure_raises(monkeypatch):
    monkeypatch.setattr(tasks.requests, "post", MagicMock(side_effect=requests.ConnectionError("down")))
    entries = parse_push_event(_push(added=["a.py"]), delivery_id="d5")

    with pytest.raises(tasks.AgentUnavailable):
        tasks.forward_events_to_agent(entries, delivery_id="d5")


@pytest.mark.django_db
def test_agent_payload_matches_shared_contract(agent):
    """The agent validates this payload as GitHubEvent; see contracts/github_event.json."""
    contract = json.loads(AGENT_EVENT_CONTRACT.read_text(encoding="utf-8"))
    entries = parse_push_event(_push(message="feat: add pgvector search", added=["backend/rag.py"]), delivery_id="d1")

    tasks.forward_events_to_agent(entries, delivery_id="d1")

    assert agent.call_args.kwargs["json"] == contract
