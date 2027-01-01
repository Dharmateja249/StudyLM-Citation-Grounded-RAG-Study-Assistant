"""Check the generated Next.js production routes and local HTML without hosted services."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen


def verify():
    build = Path("frontend/.next")
    rewrites = json.loads((build / "routes-manifest.json").read_text())["rewrites"]
    if isinstance(rewrites, dict):
        rewrites = [rule for phase in rewrites.values() for rule in phase]
    assert any(rule["source"] == "/api/:path*" and rule["destination"] == "http://backend:8000/:path*"
               for rule in rewrites), "Missing Compose backend rewrite. Build with BACKEND_URL=http://backend:8000"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen(["node", "server.js"], cwd=build / "standalone",
                              env={"PATH": os.environ["PATH"], "HOSTNAME": "127.0.0.1", "PORT": str(port),
                                   "NODE_ENV": "production", "NEXT_TELEMETRY_DISABLED": "1"})
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Standalone server exited")
            try:
                with urlopen(f"http://127.0.0.1:{port}/", timeout=10) as response:
                    assert response.status == 200 and b"StudyLM" in response.read()
                print("Standalone HTML and compiled Compose API destination verified")
                return
            except URLError:
                time.sleep(.1)
        raise TimeoutError("Standalone server did not become ready")
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    verify()
