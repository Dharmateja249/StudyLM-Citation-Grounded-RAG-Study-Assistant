# Private release rehearsal

**Deployment pending.** This configuration targets one machine with an existing host TLS proxy. No domain, certificates, DNS or hosting account have been configured. The stack uses local PostgreSQL and Qdrant volumes plus hosted S3-compatible object storage, Google login and Gemini.

## Before rollout

1. On an isolated build host with modern Docker Compose (2.24.4 or newer), run the standard smoke test below. It creates and removes disposable volumes. Use a separate host or project for persistent data.
2. Keep credentials outside source control. Use a private, access-restricted environment file or host secret manager. Configure the settings in [.env.example](../.env.example). Generate separate random values for POSTGRES_PASSWORD and SECRET_KEY, for example by running `openssl rand -hex 48` independently for each. Set FRONTEND_URL to the exact HTTPS origin without a trailing slash. Register that origin plus `/api/auth/callback/google` with Google. Supply a private bucket and its HTTPS S3 endpoint in R2_ENDPOINT_URL.
3. Verify the provider accounts and quotas. Check backups and restore procedures for both database volumes and source objects. Changing the PostgreSQL environment variable alone cannot rotate an existing database password.
4. Configure the host TLS proxy to accept only the intended hostname and forward to 127.0.0.1 port 8080, preserving Host, Range and streaming responses. Ensure no other virtual hosts expose that upstream. Allow inbound HTTPS only as required. Do not expose Docker, PostgreSQL, Qdrant or app ports.

## Commands from the repository root

```bash
# Disposable runner with no live keys
python verification/production_config.py --fixture
python -m unittest discover -s verification -p test_production_config.py
bash verification/release_smoke.sh --config-only
bash verification/release_smoke.sh

# Approved target only, using configured secrets
python verification/production_config.py
docker compose -f docker-compose.yml -f ops/production.yml up --build --wait --wait-timeout 180
curl -fsS http://127.0.0.1:8080/api/ready
```

The preflight checks configuration shape and obvious placeholder values. It cannot check DNS, certificate ownership or provider permissions. Avoid logging expanded Compose configuration. The base Compose file publishes development ports, so keep both files in every production command.

## Acceptance and rollback

Before opening traffic, check the HTTPS homepage and readiness, complete Google login with a test account, upload a non-sensitive PDF, verify a citation against its page and delete the notebook. Confirm the queue drains and remote test data disappears. Monitor HTTP 5xx, p95, worker registrations and connection checkout waits. Include both the embedded and standalone workers in connection budgets.

If checks fail, keep traffic closed, retain diagnostic logs without credentials and restore the previous application images and configuration. Check schema compatibility first. Preserve volumes and never run the disposable cleanup command against the live project.

## Cloud evidence

The VFS disk started with 517 MiB free. The current frontend compiled with BACKEND_URL set to the internal backend and was packaged in a temporary image. The six-service rehearsal used the previous mounted backend runtime, a fresh disposable database, scratch runtime mounts, internal networking and generated credentials. The rehearsal copied restart and shutdown settings from the merged configuration and omitted all host ports. It did not test the public ingress or a clean standard Docker build.

The first attempt exited 1. Caddy returned 502 because an inherited proxy tried to route internal API traffic outside the isolated network. Both NO_PROXY variants now exclude backend and frontend service names. The rerun exited 0. Both readiness routes, Qdrant health, Caddy routing, CSS and CSP succeeded. Two workers registered. A seeded user signed in, created and read a notebook, received an empty-notebook SSE refusal and requested deletion. The database check confirmed removal. The temporary containers and network were removed.

Production fixture validation and isolated Compose configuration checks exited 0. Five configuration tests passed, including 12 negative subtests. The CI workflow includes these checks. Hosted CI, production secrets, persistent volumes, public HTTPS, hosted provider calls and deployment were excluded from this rehearsal.
