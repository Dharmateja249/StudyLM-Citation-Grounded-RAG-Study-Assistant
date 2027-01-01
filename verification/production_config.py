"""Check the resolved production Compose configuration without printing secrets."""
import argparse
import json
import os
import re
import secrets
import subprocess
from urllib.parse import urlsplit


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def resolve(env, fixture=False):
    command = ["docker", "compose"]
    if fixture:
        command += ["--env-file", "/dev/null"]
    command += ["-f", "docker-compose.yml", "-f", "ops/production.yml", "config", "--format", "json"]
    result = subprocess.run(command, env=env, capture_output=True)
    require(result.returncode == 0, "Compose resolution failed. Check required settings and Compose version.")
    return json.loads(result.stdout)["services"]


def validate(services):
    require(set(services) == {"postgres", "qdrant", "backend", "worker", "frontend", "caddy"},
            "Unexpected services")
    for name, service in services.items():
        ports = service.get("ports", [])
        if name == "caddy":
            require(len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1"
                    and str(ports[0]["published"]) == "8080" and ports[0]["target"] == 80,
                    "Caddy must listen on loopback port 8080")
        else:
            require(not ports, f"Unexpected published ports on {name}")
        require(service.get("restart") == "unless-stopped", f"Missing restart policy on {name}")
    password = services["postgres"]["environment"]["POSTGRES_PASSWORD"]
    require(re.fullmatch(r"[A-Za-z0-9_-]{24,}", password), "Use a long URL-safe PostgreSQL password")
    api = services["backend"]["environment"]
    require(api == services["worker"]["environment"], "Worker and API environments differ")
    require(api["ENVIRONMENT"] == "production" and api["DEBUG"] == "false", "Unsafe app mode")
    require(len(api["SECRET_KEY"].strip().encode()) >= 32 and api["SECRET_KEY"] != password,
            "Use independent signing and database secrets")
    for key in ("GEMINI_API_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
                "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME"):
        value = api[key].strip()
        require(value and not value.lower().startswith(("your-", "mock-")), f"Replace placeholder {key}")
    for key in ("FRONTEND_URL", "R2_ENDPOINT_URL"):
        value = api[key]
        try:
            parsed = urlsplit(value)
            _ = parsed.port
        except ValueError:
            raise SystemExit(f"Invalid URL for {key}") from None
        require(parsed.scheme == "https" and parsed.hostname and not parsed.username
                and not parsed.password and not parsed.query and not parsed.fragment
                and not any(c.isspace() for c in value), f"Invalid HTTPS setting for {key}")
        if key == "FRONTEND_URL":
            require(not parsed.path and parsed.hostname not in {"localhost", "127.0.0.1", "::1"},
                    "Use a public HTTPS origin without a trailing slash")


def fixture_env():
    env = dict(os.environ, FRONTEND_URL="https://study.example.org",
               R2_ENDPOINT_URL="https://storage.example.org", R2_BUCKET_NAME="qa-private")
    for key in ("SECRET_KEY", "POSTGRES_PASSWORD", "GEMINI_API_KEY", "GOOGLE_CLIENT_ID",
                "GOOGLE_CLIENT_SECRET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
        env[key] = secrets.token_hex(32)
    return env


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help="Use generated values for CI")
    fixture = parser.parse_args().fixture
    validate(resolve(fixture_env() if fixture else os.environ, fixture))
    print("Production Compose configuration valid", "(fixture)" if fixture else "(configured values)")
