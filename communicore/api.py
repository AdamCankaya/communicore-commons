"""Same-origin loopback API. All state changes are serialized on the event loop."""
import asyncio
import hashlib
import json
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import avatars, doctor, roster
from .bindings import Bindings
from .telemetry import Engine, replay

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures/sample_events.jsonl"
WEB = ROOT / "frontend/dist/communicore/browser"


def credential(directory):
    path = directory / ".ingest-token"
    if not path.exists():
        with path.open("x", encoding="ascii") as stream:
            path.chmod(0o600)
            stream.write(secrets.token_urlsafe(32))
    value = path.read_text(encoding="ascii").strip()
    if len(value) < 32:
        raise ValueError("Invalid .ingest-token")
    return value


def frame(sequence, kind, data):
    return f"id: {sequence}\nevent: {kind}\ndata: {json.dumps(data)}\n\n"


def create_app(config, directory: Path, demo=False):
    people = roster.load(config)
    clients = set()
    sequence = 0
    watcher_error = False
    token = "" if demo else credential(directory)

    def broadcast(data, kind="message"):
        nonlocal sequence
        sequence += 1
        for queue in clients:
            if queue.full():
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
            else:
                queue.put_nowait(frame(sequence, kind, data))

    live_slots = {}

    def publish(event):
        identity = (event["workspace"], event["agent_id"])
        previous = live_slots.get(identity)
        live_slots[identity] = event["runtime_id"]
        if previous is not None and previous != event["runtime_id"]:
            broadcast(engine.snapshot(), "snapshot")
        else:
            broadcast(event)


    async def watch():
        nonlocal watcher_error
        events = list(replay(FIXTURE)) if demo else []
        index = 0
        paths = []
        next_scan = 0
        while True:
            try:
                if demo:
                    item = events[index % len(events)]
                    engine.ingest(dict(item, workspace=str(config.workspaces[0]),
                                       ts=datetime.now(UTC).isoformat()))
                    index += 1
                else:
                    now = asyncio.get_running_loop().time()
                    if now >= next_scan:
                        paths = await asyncio.to_thread(engine.discover)
                        next_scan = now + 4
                    for start in range(0, len(paths), 32):
                        engine.poll(paths[start:start + 32])
                        await asyncio.sleep(0)
                engine.reap()
                watcher_error = False
            except (OSError, ValueError, UnicodeError):
                watcher_error = True
            await asyncio.sleep(1 if demo else 0.75)

    @asynccontextmanager
    async def lifespan(app):
        nonlocal engine
        bindings = Bindings(":memory:" if demo else directory / "bindings.sqlite")
        engine = Engine(config, bindings, [p["id"] for p in people], publish)
        worker = asyncio.create_task(watch())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
            bindings.close()

    engine = None
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    host = f"[{config.host}]" if ":" in config.host else config.host
    authority = host if config.port == 80 else f"{host}:{config.port}"

    @app.middleware("http")
    async def local(request, call_next):
        headers = request.headers
        if (headers.get("host") != authority or
                headers.get("origin", f"http://{authority}") != f"http://{authority}" or
                headers.get("sec-fetch-site") == "cross-site"):
            return Response(status_code=403)
        if request.method not in ("GET", "HEAD"):
            if request.url.path == "/api/ingest":
                if demo or not secrets.compare_digest(
                        headers.get("authorization", "").encode(), f"Bearer {token}".encode()):
                    return Response(status_code=401)
            elif headers.get("x-communicore") != "1":
                return Response(status_code=403)
        result = await call_next(request)
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["X-Frame-Options"] = "DENY"
        result.headers.setdefault("Cache-Control", "no-store")
        return result

    async def body(request):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 65536:
                raise HTTPException(413)
            data.extend(chunk)
        try:
            value = json.loads(data)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Invalid JSON") from None
        if not isinstance(value, dict):
            raise HTTPException(422)
        return value

    @app.get("/api/health")
    async def health():
        return {"ok": True, "service": "communicore"}

    @app.get("/api/config")
    async def summary():
        return dict(stale_timeout=config.stale_timeout, history_cap=config.history_cap, replay=demo)

    @app.get("/api/diagnostics")
    async def diagnostics():
        warnings = [] if demo else doctor.check(config)
        if watcher_error:
            warnings.append("Telemetry watcher encountered an unreadable source.")
        return {"warnings": warnings}

    @app.get("/api/roster")
    async def personas():
        return people

    @app.put("/api/roster/reload")
    async def reload_people():
        try:
            updated = roster.load(config)
        except (ValueError, OSError):
            raise HTTPException(422, "Check roster and portrait files.") from None
        engine.update_ids([p["id"] for p in updated])
        people[:] = updated
        broadcast(people, "roster")
        broadcast(engine.snapshot(), "snapshot")
        return people

    @app.get("/api/agents")
    async def snapshot():
        return engine.snapshot()

    @app.post("/api/ingest")
    async def ingest(request: Request):
        raw = await body(request)
        if not all(isinstance(raw.get(k), str) and raw[k].strip()
                   for k in ("workspace", "runtime_id", "status")):
            raise HTTPException(422)
        if raw["status"] not in ("idle", "thinking", "tool", "error", "done", "stale"):
            raise HTTPException(422)
        if not Path(raw["workspace"]).is_absolute() or "\0" in raw["workspace"]:
            raise HTTPException(422)
        event = {k: raw[k] for k in ("workspace", "runtime_id", "status", "current_task",
                                    "turn_count", "ts", "tool_name") if k in raw}
        if any(not isinstance(v, str) for k, v in event.items() if k != "turn_count"):
            raise HTTPException(422)
        turns = event.get("turn_count", 0)
        if type(turns) is not int or not 0 <= turns <= 2**53 - 1:
            raise HTTPException(422)
        try:
            result = engine.ingest(event)
        except (ValueError, OSError):
            raise HTTPException(422) from None
        if not result:
            raise HTTPException(422, "Event ignored. Check workspace and event fields.")
        return result

    @app.post("/api/bindings/{runtime_id}")
    async def bind(runtime_id: str, request: Request):
        data = await body(request)
        target = data.get("agent_id")
        workspace = data.get("workspace")
        if target not in [p["id"] for p in people] or not isinstance(workspace, str):
            raise HTTPException(422)
        try:
            return engine.rebind(workspace, runtime_id, target)
        except (ValueError, KeyError):
            raise HTTPException(409, "Runtime unavailable or character occupied.") from None

    @app.get("/api/events")
    async def events():
        async def stream():
            queue = asyncio.Queue(maxsize=64)
            clients.add(queue)
            try:
                yield frame(sequence, "roster", people)
                yield frame(sequence, "snapshot", engine.snapshot())
                while True:
                    try:
                        message = await asyncio.wait_for(queue.get(), 15)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    if message is None:
                        return
                    yield message
            finally:
                clients.discard(queue)
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    @app.get("/media/{agent_id}")
    async def media(agent_id: str, request: Request):
        try:
            person = next((p for p in people if p["id"] == agent_id), None)
            if person:
                payload, mime, version = avatars.read(config, person)
            elif agent_id.startswith("overflow-") and agent_id[9:].isdigit():
                payload = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                           b'<circle cx="32" cy="32" r="32" fill="#20343b"/>'
                           b'<circle cx="32" cy="24" r="11" fill="#f7f4eb"/>'
                           b'<path d="M12 54Q32 22 52 54" fill="#f7f4eb"/></svg>')
                mime, version = "image/svg+xml", hashlib.sha256(payload).hexdigest()
            else:
                raise HTTPException(404)
        except (StopIteration, OSError, ValueError):
            raise HTTPException(404) from None
        headers = {"ETag": f'"{version}"', "Cache-Control": "private, no-cache",
                   "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        return Response(payload, media_type=mime, headers=headers)

    @app.get("/sample_events.jsonl")
    async def fixture():
        return FileResponse(FIXTURE, media_type="application/x-ndjson")

    if (WEB / "index.html").is_file():
        app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
