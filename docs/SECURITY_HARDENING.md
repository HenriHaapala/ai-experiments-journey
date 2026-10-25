# Production security configuration

The base Compose file is for production. Debug is disabled, app ports bind only
to localhost, Redis/PostgreSQL have no published ports, and Adminer is opt-in.
Use docker-compose.yml plus docker-compose.dev.yml for development.

Set separate random DJANGO_SECRET_KEY, INTERNAL_API_KEY, MCP_API_KEY and
REDIS_PASSWORD values in the untracked .env. Never expose these in NEXT_PUBLIC
variables. The deployment script generates missing service/Redis credentials.
MCP accepts X-API-Key or Authorization: Bearer headers, never query-string keys.
Missing configured credentials always deny access, including in DEBUG mode.

Writes require an active staff session with CSRF protection or X-Service-Key.
Public reads and AI retrieval exclude private entries and unpublished content.
Uploaded RAG documents remain intended public knowledge. The agent is internal;
nginx denies /agent/ and /adminer/. Django admin remains at /admin/. Adminer can
be started with the tools Compose profile and reached through an SSH tunnel.

Public AI limits: 4000 input characters, at most 1024 output tokens, 6 requests
per minute and 50 per day per client, plus a shared cap of 500 requests per day.
Configure AI_BURST_RATE, AI_DAILY_RATE and AI_DAILY_REQUEST_LIMIT to tune limits.
Redis failures block paid calls. Provider-side budgets add another spending cap.
nginx replaces forwarded headers before the backend applies client-IP limits.

Run bash scripts/deploy-secure.sh from the production checkout. It privately
backs up environment/nginx configuration and tags old images for rollback,
builds and runs isolated regression/frontend tests, checks nginx syntax, then
replaces services without deleting volumes or flushing Redis. TLS certificates
must already exist. PRODUCTION_DOMAIN overrides the current default hostname.
The production workflow uses the same deployment script.

Backend security checks use core.test_settings and an in-memory SQLite database:
DJANGO_SETTINGS_MODULE=core.test_settings DJANGO_SECRET_KEY=test-only-key
python -m pytest tests/test_security.py tests/test_api.py
