"""Verify exports against loopback in a fresh process with no provider credentials."""
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def emit():
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app import telemetry

    app = FastAPI()
    telemetry.configure(app)

    @app.get("/notebooks/{note}")
    async def get_one(note: str):
        telemetry.generation("json", "success", SimpleNamespace(prompt_token_count=15, candidates_token_count=2), model="fixture")
        return {}

    with TestClient(app) as client:
        assert client.get("/notebooks/private-id?x=private-query").status_code == 200


def verify():
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        env = {key: value for key, value in os.environ.items() if key in
               ("PATH", "HOME", "SYSTEMROOT", "PYTHONPATH", "TEMP", "TMP")}
        env["STUDYLM_USD_PER_MILLION"] = '{"fixture":{"input":1,"output":2}}'
        env.update(NO_PROXY="127.0.0.1", DATABASE_URL="postgresql://localhost/unused")
        for path in ("metrics", "traces"):
            env[f"OTEL_EXPORTER_OTLP_{path.upper()}_ENDPOINT"] = f"http://127.0.0.1:{server.server_port}/{path}"
        try:
            subprocess.run([sys.executable, __file__, "--emit"], env=env, check=True, timeout=60)
        finally:
            server.shutdown()
            thread.join()
    assert all(b"private-" not in payload for payload in received.values())
    assert b"/notebooks/{note}" in received["/traces"]
    for instrument in ("studylm_estimated_generation_usd", "studylm_requests", "studylm_generation_tokens",
                       "studylm_generation_attempts", "studylm_db_connections_in_use"):
        assert instrument.encode() in received["/metrics"], instrument
    print("Verified OTLP traces and metrics")


if __name__ == "__main__":
    if sys.argv[1:] == ["--emit"]:
        emit()
    else:
        verify()
