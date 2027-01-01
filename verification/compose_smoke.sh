#!/usr/bin/env bash
# Use a prebuilt studylm-qa:local image, unique project and isolated database.
# Run from the repository root. No external storage, frontend or vector service.
set -euo pipefail
project="studyqa$(openssl rand -hex 12)"
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 32)
export POSTGRES_PASSWORD SECRET_KEY
export R2_ACCOUNT_ID='' R2_ACCESS_KEY_ID='' R2_SECRET_ACCESS_KEY='' R2_ENDPOINT_URL=http://127.0.0.1:1

qa_stack() {
    docker compose --env-file /dev/null -p "$project" -f docker-compose.yml -f - "$@" <<'YAML'
services:
  postgres:
    container_name: ${COMPOSE_PROJECT_NAME}-db
    ports: !reset []
  backend:
    container_name: ${COMPOSE_PROJECT_NAME}-api
    image: studylm-qa:local
    ports: !reset []
    depends_on: !override
      postgres:
        condition: service_healthy
  worker:
    container_name: ${COMPOSE_PROJECT_NAME}-worker
    image: studylm-qa:local
YAML
}

qa_stack config -q
trap 'qa_stack down --volumes' EXIT
qa_stack up --wait --wait-timeout 100 --no-build postgres backend worker
qa_stack exec -T postgres psql -v ON_ERROR_STOP=1 -U studylm_user -d studylm_db \
    -c 'select count(*) from procrastinate_jobs;'
qa_stack exec -T backend curl -fsS localhost:8000/health
qa_stack exec -T backend curl -fsS localhost:8000/ready
qa_stack exec -T worker python -c 'import psycopg'
