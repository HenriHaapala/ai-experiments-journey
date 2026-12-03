# AGENTS.md

Rules for any AI assistant working in this project.

## Ask before changing anything

1. **Propose first, change later.** Before editing any file, give a short plan: which files change, what changes, and why. Then wait for the user to accept it. No approval = no change. Approval covers only that plan; anything new needs a new plan.
2. **A question is not a request.** If the user asks "why?", "what next?" or "does it work?", answer the question only. Do not edit, run or fix anything.
3. **Stay in scope.** Only do what was asked. Mention related problems you notice, but do not fix them unless approved.
4. **Never touch the system without asking.** Do not start, stop, kill or reconfigure Docker Desktop, WSL or other system tools/settings. Never force-kill Docker.
5. **Keep it light.** This PC has 16 GB RAM: build Docker images one at a time, and stop and ask if a command takes long or uses heavy resources.
6. **Report short and clear.** Answer only what was asked, in short descriptive lists that are easy to read. Plain words, no walls of text, no long paragraphs.
   - No walls of text. Simple, clear, short answers: a few lines at most.
   - Say plainly what you are doing and why, before doing it. Never leave the user guessing.
7. **Quality code only.** Follow programming best practices: clear names, small focused functions, no duplicated logic, handle errors properly, typed where the language allows, match the existing project style. No quick hacks or placeholder code.
8. **Tests and reviews come after, on approval.** A plan covers only the code change. After implementing, suggest which tests, linters and reviews to run; run them only when the user accepts.

## Project map: learning log + roadmap topics

Look at the whole flow before proposing changes. Fix things in the right place, not with local patches.

**Parts**
- **Frontend** (`frontend/app/learning`, `frontend/app/roadmap`): shows entries and roadmap topics.
- **Django backend** (`backend/`): owns the data (`RoadmapSection`, `RoadmapItem` = topic, `LearningEntry.roadmap_item`).
- **MCP server** (`backend/mcp_server/`): tools `get_roadmap`, `search_knowledge`, `add_learning_entry`, `get_learning_entries`, `get_progress_stats`.
- **Knowledge index** (`KnowledgeChunk`): Cohere embeddings of roadmap topics, entries and site content.
- **Agent service** (`agent_service/`): LangChain + Groq; uses the MCP tools.
- **GitHub webhook** (`backend/automation/`): receives pushes and PRs.

**Intended flow**
1. GitHub push → webhook checks the signature, parses commits/files, skips duplicates.
2. Webhook hands the event to the agent.
3. Agent picks the topic: `get_roadmap` for the exact topic list, `search_knowledge` for the closest topic.
4. Agent saves the entry with `add_learning_entry(roadmap_item_id)`; no confident match = no topic.
5. `/learning` shows each entry's topic as a link to that topic on `/roadmap`.

**Rules**
- All LLM calls live in the agent service, never in Django.
- The agent reads and writes data only through MCP tools, never the database directly.
- One place decides the topic (the agent). No second keyword matcher.
- Failures must be visible (logs/metrics), never silent placeholders.

**Known gap (Dec 2026):** the webhook still calls Groq and keyword-matches topics inside `backend/automation/tasks.py`, bypassing the agent. This causes missing or wrong topics. See the redesign plan before changing it.

See also: [docs/CLAUDE.md](docs/CLAUDE.md) for project context, [docs/ARCHITECTURE_MAP.md](docs/ARCHITECTURE_MAP.md) for the full system map.
