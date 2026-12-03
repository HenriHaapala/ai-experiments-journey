"""
Tests for agent service FastAPI endpoints
"""
import pytest


@pytest.mark.asyncio
class TestHealthEndpoint:
    """Test health check endpoint"""

    def test_health_check(self, test_client):
        """Test GET /health returns healthy status"""
        response = test_client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data


class FakeAgent:
    """Stands in for PortfolioAgent; records what the endpoint passes to it."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def chat(self, message, conversation_id):
        self.calls.append((message, conversation_id))
        return self.result


@pytest.fixture
def fake_agent(monkeypatch):
    """Importing the real agent module also proves its LangChain imports still work."""
    import agent

    def install(result):
        fake = FakeAgent(result)
        monkeypatch.setattr(agent, "get_agent", lambda: fake)
        return fake

    return install


class TestChatEndpoint:
    def test_answer_is_returned_in_same_conversation(self, test_client, fake_agent):
        agent = fake_agent({"success": True, "response": "You have finished 3 RAG topics."})

        response = test_client.post("/api/chat", json={"message": "What have I learned?", "conversation_id": "c1"})

        assert response.status_code == 200
        assert response.json()["response"] == "You have finished 3 RAG topics."
        assert response.json()["conversation_id"] == "c1"
        assert agent.calls == [("What have I learned?", "c1")]

    def test_new_conversation_gets_an_id(self, test_client, fake_agent):
        agent = fake_agent({"success": True, "response": "Hi"})

        response = test_client.post("/api/chat", json={"message": "Hello"})

        conversation_id = response.json()["conversation_id"]
        assert conversation_id.startswith("conv_")
        assert agent.calls == [("Hello", conversation_id)]

    def test_agent_failure_is_an_error_not_an_answer(self, test_client, fake_agent):
        fake_agent({"success": False, "error": "LLM timeout"})

        response = test_client.post("/api/chat", json={"message": "Hello"})

        assert response.status_code == 500

    @pytest.mark.parametrize("body", [{}, {"message": ""}])
    def test_missing_message_is_rejected(self, test_client, body):
        assert test_client.post("/api/chat", json=body).status_code == 422


@pytest.mark.asyncio
class TestToolsEndpoint:
    """Test tools listing endpoint"""

    def test_list_tools(self, test_client):
        """Test GET /api/tools returns available tools"""
        response = test_client.get("/api/tools")

        assert response.status_code == 200
        data = response.json()
        assert "tools" in data
        assert isinstance(data["tools"], list)

        # Check expected tools are present
        tool_names = [tool["name"] for tool in data["tools"]]
        expected_tools = [
            "get_roadmap",
            "get_learning_entries",
            "search_knowledge",
            "add_learning_entry",
            "get_progress_stats"
        ]

        for expected in expected_tools:
            assert expected in tool_names, f"Missing tool: {expected}"

    def test_tools_have_descriptions(self, test_client):
        """Test tools have required fields"""
        response = test_client.get("/api/tools")
        data = response.json()

        for tool in data["tools"]:
            assert "name" in tool
            assert "description" in tool
            # Optional: check for parameters field
