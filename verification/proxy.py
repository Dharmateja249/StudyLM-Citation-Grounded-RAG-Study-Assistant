"""Exercise the real Caddy routes with a local Next standalone build and disposable API."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import re
import shutil
import socket
import tempfile

import httpx


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@asynccontextmanager
async def proxy(api):
    build = Path(os.getenv("STUDYLM_NEXT_BUILD", "frontend/.next")).resolve()
    caddy = os.environ.get("CADDY_BIN", "caddy")
    processes = []
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        app = root / "app"
        shutil.copytree(build / "standalone", app, symlinks=True)
        shutil.copytree(build / "static", app / ".next/static", dirs_exist_ok=True)
        shutil.copytree("frontend/public", app / "public", dirs_exist_ok=True)
        env = {"PATH": os.environ["PATH"], "HOME": temp, "HOSTNAME": "127.0.0.1",
               "PORT": str(port()), "NEXT_TELEMETRY_DISABLED": "1"}
        config = (Path("frontend/docker/Caddyfile").read_text()
                  .replace("backend:8000", api).replace("frontend:3000", "127.0.0.1:" + env["PORT"]))
        try:
            processes.append(await asyncio.create_subprocess_exec("node", "server.js", cwd=app, env=env))
            address = f"127.0.0.1:{port()}"
            path = root / "Caddyfile"
            path.write_text(config.replace(":80 {", f"http://{address} {{"))
            processes.append(await asyncio.create_subprocess_exec(caddy, "run", "--config", str(path), env=env))
            base = f"http://{address}"
            async with httpx.AsyncClient(base_url=base, trust_env=False) as client:
                async with asyncio.timeout(45):
                    while True:
                        assert all(p.returncode is None for p in processes)
                        try:
                            page = await client.get("/")
                            if page.status_code == 200:
                                break
                        except httpx.ConnectError:
                            pass
                        await asyncio.sleep(.25)
                assert "StudyLM" in page.text and "content-security-policy" in page.headers
                css = re.search(r'href="(/_next/static/[^"]+\.css[^"]*)"', page.text)
                assert css and (await client.get(css[1])).status_code == 200
                assert (await client.get("/api/ready")).json()["status"] == "ready"
                print("Caddy served standalone HTML, CSS, security policy and API readiness")
            yield base + "/api/"
        finally:
            for process in reversed(processes):
                if process.returncode is None:
                    process.terminate()
                    try:
                        await asyncio.wait_for(process.wait(), 10)
                    except TimeoutError:
                        process.kill()
                        await process.wait()
