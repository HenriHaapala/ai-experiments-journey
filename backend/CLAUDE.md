# backend/ (Django + DRF)

Owns all data. Map: `docs/ARCHITECTURE_MAP.md`.

- Apps: `portfolio/` (models, REST views, RAG search), `mcp_server/` (MCP tools for external clients), `automation/` (GitHub webhook), `core/` (settings, URLs, security, throttles).
- No LLM calls here. Embeddings via Cohere are allowed (indexing and search).
- Model change → migration in `portfolio/migrations/` (see `.agents/workflows/database_migration_steps.md`). pgvector must stay enabled.
- MCP tool change → update `mcp_server/tools.py` + `handlers.py` and `agent_service/mcp_tools.py`.
- Webhook → agent payload change → update `contracts/github_event.json` and both sides' tests.
- Style: ruff (`ruff.toml`, line 100), type hints on functions, UTC-aware datetimes, ORM only (no raw SQL with input).
- Tests: `tests/` (pytest-django, fixtures in `tests/conftest.py`). Quick run without Postgres: `core.test_settings` (SQLite); full suite needs Postgres + pgvector.
- Python: `venv\Scripts\python`.
