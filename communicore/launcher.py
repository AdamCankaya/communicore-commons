"""Build once, then serve API and assets with one foreground process."""
import json
import hashlib
import shutil
import subprocess
import threading
import time
import webbrowser
from urllib.request import ProxyHandler, build_opener

import uvicorn

from .api import ROOT, WEB, create_app


def build():
    ui = ROOT / "frontend"
    index = WEB / "index.html"
    inputs = [*ui.glob("*.json"), *(ui / "src").rglob("*")]
    digest = hashlib.sha256()
    for path in sorted((p for p in inputs if p.is_file()), key=lambda p: p.as_posix()):
        digest.update(path.relative_to(ui).as_posix().encode())
        digest.update(path.read_bytes())
    build_id = digest.hexdigest()
    stamp = WEB / ".prebuilt"
    complete = index.is_file() and any(WEB.glob("main-*.js")) and any(WEB.glob("styles-*.css"))
    if complete and stamp.is_file() and stamp.read_bytes().strip() == build_id.encode():
        print(f"Dashboard is ready at {WEB}.")
        return
    if complete and not stamp.exists() and all(p.stat().st_mtime <= index.stat().st_mtime for p in inputs):
        stamp.write_text(build_id, encoding="ascii")
        print(f"Dashboard is ready at {WEB}.")
        return
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        raise RuntimeError("Install Node 24.15+ and npm to build the dashboard.")
    version = subprocess.check_output([node, "--version"], text=True).strip().lstrip("v")
    major, minor, patch = map(int, version.split("."))
    if not (major == 24 and minor >= 15 or major == 22 and (minor, patch) >= (22, 3) or major == 26):
        raise RuntimeError("Use Node 22.22.3+, 24.15+ or 26.x for Angular 22.")
    installed = ui / "node_modules/.package-lock.json"
    dependencies = [ui / "package.json", ui / "package-lock.json"]
    commands = [["run", "build"]]
    if (not installed.exists() or not (ui / "node_modules/@angular/cli/bin/ng.js").is_file()
            or any(p.stat().st_mtime > installed.stat().st_mtime for p in dependencies)):
        commands.insert(0, ["ci"])
    for args in commands:
        for attempt in range(1, 4):
            print(f"Preparing dashboard ({' '.join(args)}), attempt {attempt}/3...", flush=True)
            if subprocess.call([npm, *args], cwd=ui) == 0:
                break
            if attempt == 3:
                raise RuntimeError(
                    f"npm {' '.join(args)} failed after 3 attempts. Check your network connection and run the launcher again to retry."
                )
            time.sleep(attempt * 2)
    if not index.is_file():
        raise RuntimeError(f"Missing Angular build at {WEB}")
    stamp.write_text(build_id, encoding="ascii")


def serve(settings, directory, demo, open_browser):
    app = create_app(settings, directory, demo)
    host = settings.host
    authority = f"[{host}]" if ":" in host else host
    url = f"http://{authority}:{settings.port}"
    server = uvicorn.Server(uvicorn.Config(
        app, host=host, port=settings.port, proxy_headers=False, access_log=False,
        timeout_graceful_shutdown=2))

    def ready():
        local = build_opener(ProxyHandler({}))
        for _ in range(150):
            if server.started:
                try:
                    with local.open(url + "/api/health", timeout=1) as response:
                        if json.load(response).get("service") == "communicore":
                            webbrowser.open(url)
                            return
                except OSError:
                    pass
            time.sleep(0.2)
        print(f"Browser launch timed out. Check {url}/api/health")

    if open_browser:
        threading.Thread(target=ready, daemon=True).start()
    server.run()
