# AGENTS.md

Rules and map for any AI assistant in this project. Kept short on purpose: it loads every session.

## How to work

1. **Plan first.** Before editing, list the files, the change and why. Wait for approval. Approval covers only that plan.
2. **A question is not a request.** "Why?", "what next?", "does it work?" → answer only.
3. **Stay in scope.** Mention related problems; fix them only when approved.
4. **Hands off the system.** Never start, stop, kill or reconfigure Docker Desktop, WSL or system settings. Never force-kill anything. Don't start dev servers unless asked.
5. **Keep it light.** 16 GB RAM: one Docker build at a time; ask before long or heavy commands.
6. **Report short.** A few lines, plain words. Say what you will do before doing it.
7. **Tests and reviews after, on approval.** After a change, suggest which checks to run (see Commands).

## Code quality

- KISS and YAGNI: the simplest code that solves today's need. No speculative features or abstractions.
- DRY, small single-purpose functions, clear names, type hints / strict TS.
- Fix things where they belong (see the map), never with a local patch.
- Errors are handled and visible (log, metric or failed response). No silent fallbacks or placeholders.
- Secure by default: no secrets in code, validate input at boundaries, least privilege.
- Small changes with tests. A change that alters a cross-service payload updates `contracts/` and both sides' tests.
- AI-written code gets the same checks as any code: lint, tests, review.

## Map

| Part | Path | Owns |
|---|---|---|
| Frontend | `frontend/app` | Next.js pages: `/` (chat), `/learning`, `/roadmap` |
| Backend | `backend/` | Django + DRF. All data. Postgres + pgvector |
| MCP server | `backend/mcp_server/` | Tools the agent uses: `get_roadmap`, `search_knowledge`, `add_learning_entry`, `get_learning_entries`, `get_progress_stats` |
| Webhook | `backend/automation/` | GitHub push/PR → parse → forward to agent |
| Agent | `agent_service/` | FastAPI + LangChain + Groq. All LLM work |
| Contracts | `contracts/` | Shared payload examples both sides test against |

Details, flows and key files: [docs/ARCHITECTURE_MAP.md](docs/ARCHITECTURE_MAP.md). Each part also has its own short `CLAUDE.md`.

## Architecture rules

- LLM calls live in the agent service, never in Django.
- The agent reads and writes data only through MCP tools, never the database.
- One place decides a learning entry's topic: `agent_service/learning_logger.py`. No second matcher.
- Failures are visible, never silent.

## Known gaps (Dec 2026)

- `/api/ai/chat/` (`backend/portfolio/views.py: AIChatView`) calls Groq inside Django. Breaks the LLM rule.
- CI `code-quality` runs Black and isort, but the project uses ruff only. Root `package.json` `format:backend` also calls black.
- CI frontend tests can't fail (`|| echo` + `continue-on-error`).

## Commands

Run from the repo root (Windows, PowerShell).

| Check | Command |
|---|---|
| Python lint / format | `python -m ruff check backend agent_service` / `python -m ruff format --check backend agent_service` |
| Backend tests (no DB) | `cd backend; venv\Scripts\python -m pytest tests/test_security.py tests/test_api.py --override-ini DJANGO_SETTINGS_MODULE=core.test_settings -q` |
| Backend tests (all) | Need Postgres + pgvector (Docker). Ask first. |
| Agent tests | `cd agent_service; python -m pytest tests -q` |
| Frontend lint / tests / types | `cd frontend; npx biome check .` / `npm test` / `npx tsc --noEmit` |
| Pre-commit hooks | `npx lefthook run pre-commit` (gitleaks, biome, ruff) |

## Done means

- Lint and the relevant tests pass (or failures are reported as they are).
- Map, known gaps and contracts updated in the same change if structure or flows changed.
- Routine procedures (deploy, migration, new endpoint): follow `.agents/workflows/`.
