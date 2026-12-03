# Architecture map

How the system works today. Read the part you are changing. Update this file in the same change when structure or flows change.

## Services (docker-compose.yml)

| Service | Port (localhost) | Code | Notes |
|---|---|---|---|
| postgres | internal | — | pgvector/pg16 |
| backend | 8000 | `backend/` | Django + DRF |
| agent | 8001 | `agent_service/` | FastAPI; every request needs `X-Service-Key` |
| frontend | 3000 | `frontend/` | Next.js App Router |
| redis | internal | — | |
| adminer | 8080 | — | DB admin UI |

Service-to-service auth: `X-Service-Key` = `INTERNAL_API_KEY` (both directions).
Env keys: `.env.example`. Never commit real values.

## Data (backend/portfolio/models.py)

- `RoadmapSection` → many `RoadmapItem` (a "topic").
- `LearningEntry`: one learning-log post. `roadmap_item` (nullable FK = topic), `areas` (list).
- `KnowledgeChunk` + `KnowledgeSource`: Cohere embeddings in pgvector. `source_type` is `roadmap_item`, a learning entry, or site content.
- `SiteContent`, `DocumentUpload`, `Media`, `Embedding`: content and uploads feeding the index.
- `SecurityAudit`: blocked or suspicious prompts.

Index commands (`backend/portfolio/management/commands/`): `build_knowledge_index`, `generate_embeddings`, `populate_roadmap`, `update_roadmap_descriptions`, `relink_learning_topics`.

## Backend API (backend/core/urls.py)

| Path | View | Used by |
|---|---|---|
| `/api/health/` | `core/views.py` | frontend, monitoring |
| `/api/roadmap/sections/` | `RoadmapSectionListView` | `/roadmap`, agent `get_roadmap` |
| `/api/roadmap/progress/` | `RoadmapProgressView` | agent `get_progress_stats` |
| `/api/roadmap/learning-entries/` | `LearningEntryListCreateView` | agent `get_learning_entries`, `add_learning_entry` |
| `/api/learning/public/` | `PublicLearningEntryListView` | `/`, `/learning` |
| `/api/rag/search/` | `RAGSearchView` | agent `search_knowledge` |
| `/api/ai/chat/` | `AIChatView` | site chat on `/` |
| `/api/security/audit/` | `LogSecurityEventView` | agent guardrails |
| `/api/mcp/sse/`, `/api/mcp/stream/` | `mcp_server/transports.py` | external MCP clients (JSON-RPC / SSE) |
| `/api/automation/github-webhook/` | `automation/github_webhook.py` | GitHub |

## MCP tools

Defined once in `backend/mcp_server/tools.py` (schemas) + `handlers.py` (logic) for external MCP clients.
The agent does **not** use `/api/mcp/`: `agent_service/mcp_tools.py: MCPToolExecutor` calls the REST endpoints above with the same tool names. Change a tool → check both.

## Flow 1: GitHub activity → learning log

1. `automation/github_webhook.py`: verify HMAC signature.
2. `automation/parsers.py`: parse push/PR, drop noise files, mark housekeeping-only events as skipped. `areas.py` maps paths → areas.
3. `automation/tasks.py: forward_events_to_agent`: skip duplicate deliveries (marker in content), POST each event to agent `/api/learning/github-event`. Agent failure → `AgentUnavailable` → webhook returns error so GitHub shows it and can redeliver.
4. `agent_service/learning_logger.py: LearningLogger.process`:
   `get_roadmap` (topic list) → `search_knowledge(source_type="roadmap_item")` (candidates) → LLM picks summary + topic → accept only if confidence ≥ 0.6 → `add_learning_entry`.
   LLM failure → entry saved without topic, with a warning.
5. `frontend/app/learning/page.tsx` links a topic to `/roadmap#topic-<id>`; `roadmap/page.tsx` scrolls to it.

Payload contract: `contracts/github_event.json` (tested on both sides).

## Flow 2: site chat (/)

1. `frontend/app/page.tsx` → POST `/api/ai/chat/`.
2. `AIChatView`: agent `/api/validate` (guardrails; agent down → 503) → Cohere embed → pgvector search → **Groq called in Django** → answer.
3. Known gap: should move to the agent (`/api/chat`, `agent.py: PortfolioAgent`), which already has tools, memory and guardrails.

## Agent service files

- `api.py`: endpoints `/health`, `/api/chat`, `/api/validate`, `/api/tools`, `/api/tools/execute`, `/api/learning/github-event`, `/metrics`; service-key middleware.
- `agent.py`: `PortfolioAgent` (LangChain + `ChatGroq`, model `openai/gpt-oss-120b`).
- `mcp_tools.py`: tool executor + LangChain tool wrappers. `USE_MOCK` → `mock_backend.py`.
- `learning_logger.py`: Flow 1 topic decision. `prompts.py`, `memory.py`, `guardrails_config.py`.

## Frontend files

- `app/page.tsx`: home + chat. `app/learning/page.tsx`, `app/roadmap/page.tsx`.
- `app/proxy/agent/metrics/route.ts`: server-side proxy to agent `/metrics` (`AGENT_INTERNAL_URL`), used by `NeuralHealthWidget`.
- `app/components/`: layout, UI, background effects.
- Backend URL: `NEXT_PUBLIC_API_BASE_URL`.

## Quality gates

- Pre-commit (`lefthook.yml`): gitleaks, biome, ruff format + check. Pre-push: backend pytest, gitleaks.
- CI (`.github/workflows/ci.yml`): backend tests (Postgres), agent tests, frontend build + jest, bandit/safety/npm audit, Docker build, lint.
- Deploy: `.github/workflows/deploy.yml`, steps in `.agents/workflows/deploy.md`.

## Other docs

- `docs/API_CONTRACTS.md`, `docs/DATABASE_SCHEMA.md`: detail on payloads and RAG tables.
- `docs/TECH_STACK_AND_CONVENTIONS.md`: style conventions.
- `docs/archive/`: old status notes. History only; may be wrong.
