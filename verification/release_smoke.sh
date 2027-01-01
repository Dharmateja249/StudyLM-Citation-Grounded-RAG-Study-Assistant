#!/usr/bin/env bash
# Full local stack, fresh project volumes and no published ports or hosted credentials.
set -euo pipefail
project="studylmrelease$(openssl rand -hex 10)"
export POSTGRES_PASSWORD SECRET_KEY
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 48)
export GOOGLE_CLIENT_ID='' GOOGLE_CLIENT_SECRET='' GEMINI_API_KEY=''
export R2_ACCESS_KEY_ID='' R2_SECRET_ACCESS_KEY='' R2_ACCOUNT_ID='' R2_ENDPOINT_URL=http://127.0.0.1:1
stack() {
    docker compose --env-file /dev/null -p "$project" -f docker-compose.yml -f - "$@" <<'YAML'
services:
  postgres:
    container_name: ${COMPOSE_PROJECT_NAME}-postgres
    ports: !reset []
  backend:
    container_name: ${COMPOSE_PROJECT_NAME}-backend
    ports: !reset []
  worker:
    container_name: ${COMPOSE_PROJECT_NAME}-worker
  qdrant:
    container_name: ${COMPOSE_PROJECT_NAME}-qdrant
    ports: !reset []
  frontend:
    container_name: ${COMPOSE_PROJECT_NAME}-frontend
    ports: !reset []
  caddy:
    container_name: ${COMPOSE_PROJECT_NAME}-caddy
    ports: !reset []
YAML
}
stack config -q
if [[ ${1:-} == --config-only ]]; then
    stack config --format json | python -c '
import json, sys
services = json.load(sys.stdin)["services"]
assert len(services) == 6
assert not any(s.get("ports") for s in services.values())
assert all(s["container_name"].startswith(sys.argv[1]+"-") for s in services.values())
' "$project"
    exit 0
fi
trap 'stack down --volumes --rmi local' EXIT
stack up --build --wait --wait-timeout 180
stack exec -T postgres psql -v ON_ERROR_STOP=1 -U studylm_user -d studylm_db -c 'SELECT count(*) FROM procrastinate_jobs;'
stack exec -T backend curl --retry 10 --retry-all-errors --retry-delay 1 -fsS http://caddy/api/ready | grep -q '"ready"'
stack exec -T backend curl -fsS http://frontend:3000/api/ready | grep -q '"ready"'
stack exec -T backend curl -fsS http://caddy/ | grep 'StudyLM' >/dev/null
stack exec -T backend curl -fsS http://qdrant:6333/healthz
