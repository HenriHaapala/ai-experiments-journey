"""
Saving a learning entry linked to a roadmap topic: the two write paths the AI uses.

- MCP server tool `add_learning_entry` (backend/mcp_server/handlers.py).
- REST endpoint the agent's MCP client calls (agent_service/mcp_tools.py posts
  `roadmap_item` with the service key).
"""
import pytest

from mcp_server.handlers import handle_add_learning_entry
from portfolio.models import LearningEntry

SERVICE_KEY = "test-only-service-key"


@pytest.mark.django_db
class TestMCPAddLearningEntry:
    def test_saves_entry_linked_to_topic(self, roadmap_item):
        result = handle_add_learning_entry(
            {"title": "Built vector search", "content": "pgvector + Cohere", "roadmap_item_id": roadmap_item.id}
        )

        assert result["success"] is True
        entry = LearningEntry.objects.get(id=result["entry"]["id"])
        assert entry.roadmap_item == roadmap_item

    def test_unknown_topic_saves_nothing(self, db):
        result = handle_add_learning_entry({"title": "T", "content": "C", "roadmap_item_id": 999999})

        assert result["success"] is False
        assert LearningEntry.objects.count() == 0


@pytest.mark.django_db
class TestAgentWritePath:
    @pytest.fixture(autouse=True)
    def service_key(self, settings):
        settings.INTERNAL_API_KEY = SERVICE_KEY

    def test_service_saves_entry_linked_to_topic(self, api_client, roadmap_item):
        response = api_client.post(
            "/api/roadmap/learning-entries/",
            {"title": "Built vector search", "content": "pgvector + Cohere", "roadmap_item": roadmap_item.id},
            format="json",
            HTTP_X_SERVICE_KEY=SERVICE_KEY,
        )

        assert response.status_code == 201
        entry = LearningEntry.objects.get(id=response.data["entry"]["id"])
        assert entry.roadmap_item == roadmap_item

    def test_saved_topic_is_listed_for_learning_page(self, api_client, roadmap_item):
        api_client.post(
            "/api/roadmap/learning-entries/",
            {"title": "Built vector search", "content": "pgvector + Cohere", "roadmap_item": roadmap_item.id},
            format="json",
            HTTP_X_SERVICE_KEY=SERVICE_KEY,
        )

        listed = api_client.get("/api/roadmap/learning-entries/").data[0]

        assert listed["roadmap_item"] == roadmap_item.id
        assert listed["roadmap_item_title"] == roadmap_item.title
