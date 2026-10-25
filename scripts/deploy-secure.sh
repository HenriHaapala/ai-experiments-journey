#!/usr/bin/env bash
# Run from the production checkout after uploading/reviewing the security changes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
domain="${PRODUCTION_DOMAIN:-wwwportfolio.henrihaapala.com}"
[[ "$domain" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "Invalid production domain"; exit 1; }
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="$PWD/.security-backups/$stamp"
mkdir -p "$backup"
chmod 700 "$PWD/.security-backups" "$backup"
cp -p .env "$backup/env"
chmod 600 "$backup/env" .env
[ ! -f .env.save ] || chmod 600 .env.save
sudo -n cat /etc/nginx/sites-available/aiportfolio > "$backup/nginx.conf"
project="$(docker inspect aiportfolio-postgres --format '{{ index .Config.Labels "com.docker.compose.project" }}')"
if docker compose version >/dev/null 2>&1; then
    compose() { docker compose -p "$project" "$@"; }
else
    legacy_compose=1
    compose() { docker-compose -p "$project" "$@"; }
fi
for service in backend frontend agent; do
    image="$(docker inspect "aiportfolio-$service" --format '{{.Image}}')"
    docker tag "$image" "aiportfolio-$service:rollback-$stamp"
done

# Keep existing credentials; generate missing service keys without logging values.
PRODUCTION_DOMAIN="$domain" python3 - <<'PY'
from pathlib import Path
import os, secrets
path = Path(".env")
lines = path.read_text().splitlines()
values = {}
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
updates = {"DEBUG": "False", "DJANGO_ENV": "production",
           "CSRF_TRUSTED_ORIGINS": "https://" + os.environ["PRODUCTION_DOMAIN"]}
for key in ("INTERNAL_API_KEY", "MCP_API_KEY", "REDIS_PASSWORD"):
    existing = values.get(key, "")
    if len(existing) < 32 or existing.startswith(("your", "replace")):
        updates[key] = secrets.token_hex(32)
for key, value in updates.items():
    found = False
    for i, line in enumerate(lines):
        if line.startswith(key + "="):
            lines[i] = key + "=" + value
            found = True
    if not found:
        lines.append(key + "=" + value)
path.write_text("\n".join(lines) + "\n")
path.chmod(0o600)
PY
compose config --quiet

# Build and test before switching running services. Retain old images for rollback.
if [ "${SECURITY_PREBUILT:-0}" != "1" ]; then
    compose build --pull backend frontend agent
    docker run --rm --network none \
        -e DJANGO_SETTINGS_MODULE=core.test_settings \
        -e DJANGO_SECRET_KEY=test-only-deployment-regression-secret \
        -e COHERE_API_KEY=test-only-not-a-real-api-key \
        aiportfolio-backend:latest python -B -m pytest tests/test_security.py tests/test_api.py -q
    docker run --rm --network none aiportfolio-frontend:latest npm test -- --runInBand
    docker run --rm --network none aiportfolio-agent:latest python -B -m unittest tests.test_security -v
fi

# Check nginx syntax before applying it, retaining the previous config on failure.
sed "s/__DOMAIN__/$domain/g" infra/nginx/aiportfolio.conf > "$backup/nginx.new"
sudo -n cp "$backup/nginx.new" /etc/nginx/sites-available/aiportfolio
if ! sudo -n nginx -t; then
    sudo -n cp "$backup/nginx.conf" /etc/nginx/sites-available/aiportfolio
    exit 1
fi
mkdir -p backend/staticfiles
sudo -n chown -R 1000:1000 backend/staticfiles
sudo -n chmod 755 backend/staticfiles
docker stop aiportfolio-adminer >/dev/null 2>&1 || true
# Compose v1 cannot recreate containers reliably with recent Docker engines.
# Removing only these service containers preserves their named data volumes.
if [ "${legacy_compose:-0}" = "1" ]; then
    compose stop backend frontend agent postgres redis
    compose rm -f backend frontend agent postgres redis
fi
compose up -d postgres redis
compose run --rm --no-deps backend python manage.py migrate --noinput
compose run --rm --no-deps backend python manage.py collectstatic --noinput
compose up -d --no-build backend frontend agent
sudo -n systemctl reload nginx

# Health requests do not call paid AI providers.
for attempt in $(seq 1 30); do
    if curl -fsS -H "Host: $domain" http://127.0.0.1:8000/api/health/ >/dev/null \
        && curl -fsS -H "Host: $domain" http://127.0.0.1:3000/ >/dev/null; then
        echo "Production services healthy. Private backup: $backup"
        exit 0
    fi
    sleep 2
done
echo "Production health check failed; rollback images are tagged rollback-$stamp"
exit 1
