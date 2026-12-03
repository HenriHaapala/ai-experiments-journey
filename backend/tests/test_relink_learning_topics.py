"""
Re-linking old GitHub entries: search filter validation, reading every stored
entry format, and applying only an unchanged, reviewed plan.
"""
import json

import pytest
from django.core.management import call_command

from portfolio.management.commands.relink_learning_topics import event_from_entry
from portfolio.models import LearningEntry
from portfolio.utils.utils import parse_source_type


# --- search_knowledge source filter -----------------------------------------

@pytest.mark.parametrize("value", [None, ""])
def test_source_type_is_optional(value):
    assert parse_source_type(value) is None


def test_source_type_accepts_roadmap_items():
    assert parse_source_type("roadmap_item") == "roadmap_item"


def test_source_type_rejects_unknown_values():
    with pytest.raises(ValueError, match="source_type must be one of"):
        parse_source_type("users")


@pytest.mark.django_db
def test_rag_search_rejects_unknown_source_type(api_client):
    response = api_client.post("/api/rag/search/", {"query": "rag", "source_type": "users"}, format="json")
    assert response.status_code == 400


# --- reading old entries ---------------------------------------------------------

def _entry(content, **kwargs):
    return LearningEntry(title="Learning update", content=content, **kwargs)


def test_placeholder_entry_gives_clean_file_list_and_marker():
    entry = _entry(
        "Learning update captured automatically; raw event stored separately.\n\n"
        "Related to: Image AI > SD tools\n\nFiles changed:\n\nfrontend/Dockerfile\n\n"
        "agent_service/__pycache__/api.cpython-311.pyc\n\nfrontend/app/page.tsx"
        "\n\n---\nRaw event:\nGitHub Delivery ID: abc-1"
    )

    event = event_from_entry(entry)

    assert event["files"] == ["frontend/Dockerfile", "frontend/app/page.tsx"]
    assert event["areas"] == ["Frontend"]
    assert event["description"] == ""
    assert event["dedup_marker"] == "GitHub Delivery ID: abc-1"
    assert event["save"] is False


def test_earliest_raw_entry_gives_commit_headlines():
    entry = _entry(
        "GitHub Delivery ID: abc-2\nRepository: someone/repo\nBranch: main\n\n"
        "Commits:\n- Add Groq summaries to webhook (by Someone, abc1234) https://example.test/c/1"
    )

    event = event_from_entry(entry)

    assert event["headlines"] == ["Add Groq summaries to webhook"]
    assert event["description"] == ""
    assert event["dedup_marker"] == "GitHub Delivery ID: abc-2"


def test_earlier_ai_summary_is_kept_as_context():
    entry = _entry("Roadmap mapping was improved with file hints.\n\n---\nRaw event:\nGitHub Delivery ID: abc-3")
    assert event_from_entry(entry)["description"] == "Roadmap mapping was improved with file hints."


def test_grouped_file_block_is_read_without_status_headers():
    entry = _entry(
        "Summary.\n\nFiles changed:\nAdded (1):\n  a.py\nModified (1):\n  b.py\n"
        "\n---\nRaw event:\nGitHub Delivery ID: abc-4"
    )
    assert event_from_entry(entry)["files"] == ["a.py", "b.py"]


# --- applying a plan ------------------------------------------------------------

@pytest.mark.django_db
def test_apply_updates_only_entries_unchanged_since_preview(tmp_path, roadmap_item):
    kept = LearningEntry.objects.create(title="Learning update", content="old")
    edited = LearningEntry.objects.create(title="Learning update", content="old", roadmap_item=roadmap_item)
    plan = [
        {"entry_id": kept.id, "old_roadmap_item_id": None, "roadmap_item_id": roadmap_item.id,
         "title": "1. New title", "content": "new content", "areas": ["Backend", "Tests"]},
        # Preview saw no topic, but someone linked one since: must be left alone.
        {"entry_id": edited.id, "old_roadmap_item_id": None, "roadmap_item_id": None,
         "title": "x", "content": "x"},
    ]
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")

    call_command("relink_learning_topics", apply=str(plan_file))

    kept.refresh_from_db()
    edited.refresh_from_db()
    assert (kept.title, kept.content, kept.roadmap_item_id) == ("1. New title", "new content", roadmap_item.id)
    assert kept.areas == ["Backend", "Tests"]
    assert (edited.content, edited.roadmap_item_id, edited.areas) == ("old", roadmap_item.id, [])
