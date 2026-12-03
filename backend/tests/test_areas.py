"""
Area tags on learning entries: path rules, validation, and both write paths
(MCP server tool and the REST endpoint the agent calls).
"""
import pytest

from automation.areas import area_for_path, areas_for_paths
from mcp_server.handlers import handle_add_learning_entry
from portfolio.models import LearningEntry
from portfolio.utils.utils import parse_areas

SERVICE_KEY = "test-only-service-key"


# --- path rules ------------------------------------------------------------------

@pytest.mark.parametrize("path, area", [
    ("backend/tests/test_api.py", "Tests"),
    ("agent_service/tests/conftest.py", "Tests"),
    ("frontend/__tests__/components/Card.test.tsx", "Tests"),
    ("test_deps.py", "Tests"),
    ("backend/mcp_server/handlers.py", "MCP"),
    ("agent_service/mcp_tools.py", "MCP"),
    ("backend/portfolio/utils/utils.py", "RAG"),
    ("agent_service/evaluate_rag.py", "RAG"),
    ("agent_service/learning_logger.py", "AI"),
    ("frontend/app/learning/page.tsx", "Frontend"),
    ("backend/automation/tasks.py", "Backend"),
    (".github/workflows/ci.yml", "Config"),
    ("docker-compose.yml", "Config"),
    ("ruff.toml", "Config"),
    ("docs/ARCHITECTURE_MAP.md", "Docs"),
    ("AGENTS.md", "Docs"),
])
def test_path_maps_to_area(path, area):
    assert area_for_path(path) == area


def test_unknown_paths_have_no_area():
    assert area_for_path("LICENSE") is None


def test_areas_are_distinct_and_in_fixed_order():
    paths = ["backend/tests/test_api.py", "frontend/app/page.tsx", "backend/core/settings.py", "frontend/x.ts"]
    assert areas_for_paths(paths) == ["Frontend", "Backend", "Tests"]


def test_no_paths_no_areas():
    assert areas_for_paths([]) == []


# --- validation -------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    (None, []),
    ([], []),
    (["RAG", "Backend", "RAG"], ["RAG", "Backend"]),
])
def test_parse_areas_accepts_known_values(value, expected):
    assert parse_areas(value) == expected


@pytest.mark.parametrize("value, message", [
    ("Backend", "areas must be a list"),
    (["Backend", "Blockchain"], "Unknown areas"),
])
def test_parse_areas_rejects_bad_input(value, message):
    with pytest.raises(ValueError, match=message):
        parse_areas(value)


# --- write paths --------------------------------------------------------------------

@pytest.mark.django_db
def test_mcp_tool_saves_areas():
    result = handle_add_learning_entry({"title": "T", "content": "C", "areas": ["MCP", "Tests"]})

    assert result["success"] is True
    assert LearningEntry.objects.get(id=result["entry"]["id"]).areas == ["MCP", "Tests"]


@pytest.mark.django_db
def test_mcp_tool_rejects_unknown_area():
    result = handle_add_learning_entry({"title": "T", "content": "C", "areas": ["Blockchain"]})

    assert result["success"] is False
    assert LearningEntry.objects.count() == 0


@pytest.mark.django_db
class TestAgentWritePath:
    @pytest.fixture(autouse=True)
    def service_key(self, settings):
        settings.INTERNAL_API_KEY = SERVICE_KEY

    def _post(self, api_client, areas):
        return api_client.post(
            "/api/roadmap/learning-entries/",
            {"title": "T", "content": "C", "areas": areas},
            format="json",
            HTTP_X_SERVICE_KEY=SERVICE_KEY,
        )

    def test_areas_are_saved_and_listed_for_learning_page(self, api_client):
        assert self._post(api_client, ["Frontend", "AI"]).status_code == 201

        assert api_client.get("/api/learning/public/").data[0]["areas"] == ["Frontend", "AI"]

    def test_unknown_area_is_rejected(self, api_client):
        assert self._post(api_client, ["Blockchain"]).status_code == 400
        assert LearningEntry.objects.count() == 0
