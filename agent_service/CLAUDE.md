# agent_service/ (FastAPI + LangChain + Groq)

All LLM work lives here. Map: `docs/ARCHITECTURE_MAP.md`.

- Data access only through `mcp_tools.py: MCPToolExecutor` (HTTP to Django with `X-Service-Key`). Never connect to the database.
- `learning_logger.py` is the only place that picks a learning entry's topic. Low confidence → no topic.
- `api.py` middleware requires `X-Service-Key` on every request.
- Payload from the webhook: `GitHubEvent` must match `contracts/github_event.json`.
- LLM or tool failure: log it and return a visible warning or error. Never invent data.
- Style: ruff, full type hints, Pydantic models at API boundaries.
- Tests: `tests/` (fixtures in `tests/conftest.py`). Mock the LLM and the backend (`USE_MOCK` → `mock_backend.py`); no real API calls in tests.
