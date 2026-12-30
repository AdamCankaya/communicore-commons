"""Same-origin loopback API. All state changes are serialized on the event loop."""
import asyncio
import hashlib
import json
import secrets
import shutil
import sqlite3
import time
from contextlib import asynccontextmanager, closing, suppress
from datetime import UTC, datetime
from dataclasses import replace
from pathlib import Path
from threading import Lock
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import avatars, doctor, folder_picker, roster
from .agents_md import load_project_guide, map_guide_to_characters
from .bindings import Bindings
from .library import Library, character_id
from .config import load as load_config, save_runtime_settings
from .projects import load_settings, save_settings
from .telemetry.engine import workspace_label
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
    # Demo mode is isolated from the user's saved project and telemetry paths.
    # It uses only bundled assets and an in-memory workspace/bindings database.
    if demo:
        bundled_rosters = {ROOT / name for name in
                           ("agents.roster.json", "agents.pavilion.roster.json", "agents.basil.roster.json")}
        selected_roster = config.roster if config.roster in bundled_rosters else ROOT / "agents.roster.json"
        config = replace(
            config,
            roster=selected_roster,
            avatars=ROOT / "assets/avatars",
            codex_paths=[],
            idea_paths=[],
            workspaces=[Path(ROOT.anchor) / "CommuniCore Demo" / "Studio"],
        )
    choices = {
        key: replace(config, roster=ROOT / filename, avatars=ROOT / "assets/avatars")
        for key, filename in (("classic", "agents.roster.json"), ("pavilion", "agents.pavilion.roster.json"),
                              ("basil", "agents.basil.roster.json"))
    }
    active = next((key for key, candidate in choices.items()
                   if (candidate.roster, candidate.avatars) == (config.roster, config.avatars)), "custom")
    if active == "custom":
        choices["custom"] = config
    elif not demo:
        # A CLI preset must not displace a custom profile pinned by a project.
        saved = load_config(config.source)
        if not any((saved.roster, saved.avatars) == (c.roster, c.avatars) for c in choices.values()):
            choices["custom"] = saved
    if demo:
        overrides, named = {}, {}
    else:
        overrides, named = load_settings(config)
        choices.update(named)

    def load_profiles(default, assigned, fallback=None):
        profiles = {}
        for key in dict.fromkeys([default, *assigned.values(), *choices]):
            if key not in choices:
                raise ValueError("Unknown project roster")
            encoded = quote(key, safe="")
            try:
                members = roster.load(choices[key])
            except (OSError, ValueError):
                if fallback and key in fallback and key != default and key not in assigned.values():
                    profiles[key] = fallback[key]
                    continue
                raise
            sheet = avatars.portrait_sprite(choices[key], members)
            for person in members:
                person["avatar_url"] = f"/media/{person['id']}?profile={encoded}&v={person['avatar_version']}"
                if "avatar_sprite" in person:
                    person["avatar_sprite"] = person["avatar_sprite"].replace("?v=", f"?profile={encoded}&v=")
            profiles[key] = members, sheet
        return profiles

    def public_members(members):
        return [{k: v for k, v in p.items() if not k.startswith(("match_", "_")) and k not in {"portrait", "legacy_id", "team_aliases"}} for p in members]

    profiles = load_profiles(active, overrides)
    library = Library(directory, demo)
    library.reload(profiles)
    library_warning = False

    def _compute_stamp(paths_set, workspaces, teams, redact_env, redact_paths):
        paths = set(paths_set)
        for root in workspaces:
            guide = load_project_guide(
                root,
                teams=teams,
                redact_env=redact_env,
                redact_paths=redact_paths,
            )
            if guide is not None:
                paths.update(guide.source_files)
        return {path: (stat.st_mtime_ns, stat.st_size) for path in paths
                if path.is_file() and (stat := path.stat())}

    def source_stamp_inputs():
        paths = {library.path}
        for key, (members, _) in profiles.items():
            paths.add(choices[key].roster)
            paths.update(choices[key].avatars / member["avatar"] for member in members)
        teams = library.teams(profiles) if not demo else None
        workspaces = [] if demo else list(config.workspaces)
        return paths, workspaces, teams, config.redact_env, config.redact_paths

    def source_stamp():
        return _compute_stamp(*source_stamp_inputs())

    stamp = {} if demo else source_stamp()

    people = public_members(profiles[active][0])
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


    def demo_event(item):
        # Use the fictional fixture slot to select a name without exposing live settings.
        member = next((p for p in profiles[active][0] if p["id"] == item.get("agent_id")), None)
        return dict(item, workspace=str(config.workspaces[0]), ts=datetime.now(UTC).isoformat(),
                    agent_nickname=member["name"] if member else "")

    async def watch():
        nonlocal watcher_error, stamp, library_warning
        events = list(replay(FIXTURE)) if demo else []
        index = 1 if demo else 0
        paths = []
        next_scan = 0
        while True:
            try:
                if demo:
                    item = events[index % len(events)]
                    engine.ingest(demo_event(item))
                    index += 1
                else:
                    now = asyncio.get_running_loop().time()
                    if now >= next_scan:
                        try:
                            current = await asyncio.to_thread(_compute_stamp, *source_stamp_inputs())
                            if current != stamp:
                                updated = await asyncio.to_thread(load_profiles, active, overrides)
                                library.reload(updated)
                                install_profiles(updated)
                                stamp = await asyncio.to_thread(_compute_stamp, *source_stamp_inputs())
                            library_warning = False
                        except (ValueError, OSError):
                            # Retain the last good library even during partial editor writes.
                            library_warning = True
                        paths = await asyncio.to_thread(engine.discover)
                        next_scan = now + 4
                    for start in range(0, len(paths), 32):
                        chunk = paths[start:start + 32]
                        snapshot = {path: (engine._files.get(path), path in engine._sessions) for path in chunk}
                        stale_cutoff = time.time() - max(3600, engine.config.stale_timeout)
                        batch = await asyncio.to_thread(engine._read_batch_io, snapshot, stale_cutoff)
                        engine.apply_batch(batch, refresh_titles=False)
                        await asyncio.sleep(0)
                    engine.refresh_title_matches()
                engine.reap()
                watcher_error = False
            except (OSError, ValueError, UnicodeError):
                watcher_error = True
            await asyncio.sleep(1 if demo else 0.75)

    @asynccontextmanager
    async def lifespan(app):
        nonlocal engine, stamp
        if not demo:
            migrate_library()
            stamp = source_stamp()
        bindings = Bindings(":memory:" if demo else directory / "bindings.sqlite")
        engine = Engine(config, bindings, [p["id"] for p in people], publish)
        configure()
        if demo:
            events = list(replay(FIXTURE))
            if events:
                engine.ingest(demo_event(events[0]))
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

    async def body(request, limit=65536):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > limit:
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
        active_adapters = ["codex"]
        for name, attr in (("claude", "claude_paths"), ("gemini", "gemini_paths"), ("cursor", "cursor_paths")):
            if getattr(config, attr, []):
                active_adapters.append(name)
        return dict(stale_timeout=config.stale_timeout, history_cap=config.history_cap,
                    replay=demo, demo=demo, adapters=active_adapters)

    @app.get("/api/settings")
    async def get_settings():
        active_adapters = ["codex"]
        for name, attr in (("claude", "claude_paths"), ("gemini", "gemini_paths"), ("cursor", "cursor_paths")):
            if getattr(config, attr, []):
                active_adapters.append(name)
        return {
            "stale_timeout": config.stale_timeout,
            "history_cap": config.history_cap,
            "redact_paths": config.redact_paths,
            "redact_env": config.redact_env,
            "host": config.host,
            "port": config.port,
            "adapters": active_adapters,
            "demo": demo,
        }

    @app.put("/api/settings")
    async def update_settings(request: Request):
        nonlocal config
        data = await body(request)
        if demo:
            allowed = {"stale_timeout", "history_cap", "redact_paths", "redact_env"}
            if set(data) - allowed:
                raise HTTPException(422, "Unsupported runtime setting.")
            new_stale = data.get("stale_timeout", config.stale_timeout)
            new_history = data.get("history_cap", config.history_cap)
            new_rp = data.get("redact_paths", config.redact_paths)
            new_re = data.get("redact_env", config.redact_env)
            if (
                type(new_stale) is not int or new_stale < 1
                or type(new_history) is not int or new_history < 1
                or not isinstance(new_rp, bool) or not isinstance(new_re, bool)
            ):
                raise HTTPException(422, "Invalid runtime setting values.")
            config = replace(config, stale_timeout=new_stale, history_cap=new_history,
                             redact_paths=new_rp, redact_env=new_re)
        else:
            try:
                config = save_runtime_settings(config, data)
            except (ValueError, OSError) as exc:
                raise HTTPException(422, str(exc)) from None
        if engine is not None:
            engine.config = config
        return await get_settings()

    @app.get("/api/diagnostics")
    async def diagnostics():
        warnings = [] if demo else doctor.check(replace(choices[active], workspaces=config.workspaces), check_guides=False)
        if not demo:
            for root in config.workspaces:
                mapped = project_guide(root)
                if mapped and mapped.error:
                    warnings.append(f"{workspace_label(root)}: {mapped.error}")
        if library_warning:
            warnings.append("Character files could not be refreshed. Check the library and portrait files.")
        if watcher_error:
            warnings.append("Telemetry watcher encountered an unreadable source.")
        return {"warnings": warnings}

    @app.get("/api/portraits/{identifier}")
    async def portrait(identifier: str):
        try:
            payload, mime, version = library.portrait(identifier)
        except (KeyError, OSError, ValueError):
            raise HTTPException(404) from None
        return Response(payload, media_type=mime, headers={"ETag": f'"{version}"',
                        "Content-Security-Policy": "default-src 'none'; sandbox"})

    @app.get("/api/library")
    def catalog():
        return {"characters": public_members(library.characters(profiles)),
                "teams": library.teams(profiles)}

    @app.get("/api/library/export")
    def export_library(characters: str = "", teams: str = ""):
        char_ids = {c.strip() for c in characters.split(",") if c.strip()} or None
        team_ids = {t.strip() for t in teams.split(",") if t.strip()} or None
        pack = library.export_pack(profiles, character_ids=char_ids, team_ids=team_ids)
        return Response(
            json.dumps(pack, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="communicore-library-pack.json"'},
        )

    @app.post("/api/library/import")
    async def import_library(request: Request):
        nonlocal stamp
        data = await body(request, limit=10 * 1024 * 1024)
        pack = data.get("pack")
        dry_run = bool(data.get("dry_run", False))
        conflict = data.get("conflict", "skip")
        if not isinstance(conflict, str):
            raise HTTPException(422, "conflict must be skip, duplicate, or overwrite.")
        try:
            summary = library.import_pack(pack, profiles, dry_run=dry_run, conflict=conflict)
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
            raise HTTPException(422, str(exc) or "Invalid library pack.") from None
        if not dry_run:
            if not demo:
                stamp = source_stamp()
            install_profiles(profiles)
        return {"summary": summary, "overview": overview()}

    @app.post("/api/library")
    async def edit_library(request: Request):
        nonlocal stamp
        data = await body(request, limit=3 * 1024 * 1024)
        if data.get("action") not in ("character", "team", "delete-team", "assign"):
            raise HTTPException(422, "Unknown library action.")
        if data.get("action") == "assign":
            find_root(data.get("project"))
        try:
            library.mutate(data, profiles)
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            raise HTTPException(422, "Check the character, portrait or team fields. Built-in teams cannot be modified.") from None
        if not demo:
            stamp = source_stamp()
        install_profiles(profiles)
        return overview()

    @app.get("/api/roster")
    async def personas():
        return people

    @app.get("/api/roster/active")
    async def selection():
        return {"active": active, "choices": list(choices)}

    @app.put("/api/roster/active")
    async def switch(request: Request):
        key = (await body(request)).get("roster")
        if not isinstance(key, str) or key not in choices:
            raise HTTPException(422, "Unknown roster.")
        return activate(key)

    @app.put("/api/roster/reload")
    async def reload_people():
        return activate(active)

    def migrate_library():
        """Snapshot both legacy sources before opening or migrating the bindings DB."""
        database = directory / "bindings.sqlite"
        if not library.path.exists():
            if database.is_file():
                backup = database.with_name(database.name + ".pre-library")
                if not backup.exists():
                    with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(backup)) as dest:
                        source.backup(dest)
            if config.source.is_file():
                backup = config.source.with_name(config.source.name + ".pre-library")
                if not backup.exists():
                    shutil.copy2(config.source, backup)
        initial = {}
        for root in config.workspaces:
            if library.assigned(project_id(root)) is None:
                key = overrides.get(root, active)
                if root in overrides or key != "classic" or database.exists():
                    initial[project_id(root)] = [key]
                else:
                    mapped = project_guide(root, preferred_teams=[])
                    initial[project_id(root)] = list(mapped.recommended_teams) if mapped else []
        if initial or not library.path.exists():
            library.mutate({"action": "initialize", "projects": initial}, profiles)

    def assigned_teams(root):
        ids = library.assigned(project_id(root))
        if ids is not None:
            return ids
        return [overrides.get(root, active)] if root in overrides or active != "classic" else []

    def project_guide(root, preferred_teams=None):
        if demo:
            return None
        teams = library.teams(profiles)
        guide = load_project_guide(
            root,
            teams=teams,
            redact_env=config.redact_env,
            redact_paths=config.redact_paths,
        )
        if guide is None:
            return None
        selected = assigned_teams(root) if preferred_teams is None else preferred_teams
        return map_guide_to_characters(
            guide,
            library.characters(profiles),
            teams,
            preferred_teams=selected,
        )

    def project_bundle(root):
        key = overrides.get(root, active)
        aliases = {}
        selected = assigned_teams(root)
        for team in library.teams(profiles):
            if team["id"] in selected:
                for member in team["members"]:
                    aliases.setdefault(member["id"], []).extend(member["aliases"])
        mapped = project_guide(root, preferred_teams=selected)
        old_ids = {character_id(key, person["id"]): person["id"] for person in profiles[key][0]}
        members = library.characters(profiles)
        for person in members:
            identifier = person["id"]
            if identifier in old_ids:
                person["legacy_id"] = old_ids[identifier]
                person["_inherited_roster"] = root not in overrides
            merged_aliases = []
            if identifier in aliases:
                merged_aliases.extend(aliases[identifier])
            override = mapped.overrides.get(identifier) if mapped else None
            if override:
                merged_aliases.extend(override.get("aliases", []))
                person["guide_source"] = override["source"]
                if override.get("role"):
                    person["guide_role"] = override["role"]
                if override.get("personality"):
                    person["personality"] = override["personality"]
                if override.get("background"):
                    person["background"] = override["background"]
                if override.get("role_tags"):
                    person["role_tags"] = override["role_tags"]
            if merged_aliases:
                person["team_aliases"] = list(dict.fromkeys([person["name"], *merged_aliases]))
        return members, mapped

    def project_people(root):
        return project_bundle(root)[0]

    def configure():
        teams = {root: project_people(root) for root in config.workspaces}
        engine.configure_projects({root: [p["id"] for p in team] for root, team in teams.items()}, teams)
        live_slots.clear()

    def project_id(root):
        return hashlib.sha256(str(root).encode()).hexdigest()[:24]

    def overview():
        states = engine.snapshot()
        projects = []
        for root in config.workspaces:
            label = workspace_label(root)
            key = overrides.get(root, active)
            count = sum(s["workspace"] == label and s["status"] in ("thinking", "tool") for s in states)
            personas, mapped = project_bundle(root)
            entry = dict(id=project_id(root), label=label, teams=assigned_teams(root), roster=key, inherits=root not in overrides,
                         active=count, available=True if demo else root.is_dir(),
                         personas=public_members(personas))
            if mapped is not None:
                entry["guide"] = mapped.summary
            projects.append(entry)
        return dict(projects=projects, library=catalog(),
                    choices=list(choices), default_roster=active,
                    replay=demo, demo=demo)

    def install_profiles(updated):
        nonlocal profiles, people
        profiles = updated
        people = public_members(profiles[active][0])
        configure()
        broadcast(people, "roster")
        broadcast(overview(), "workspaces")
        broadcast(engine.snapshot(), "snapshot")

    def apply_settings(key, roots, assigned, *, persist):
        nonlocal config, active, people, overrides, profiles
        try:
            updated = load_profiles(key, assigned, profiles)
        except (ValueError, OSError):
            raise HTTPException(422, "Check roster and portrait files.") from None
        if persist and not demo:
            try:
                save_settings(config, roots, assigned, expected_overrides=overrides)
            except (ValueError, OSError):
                raise HTTPException(409, "Cannot save projects. Check config.toml and restart.") from None
        config = replace(config, workspaces=roots)
        active, overrides = key, assigned
        install_profiles(updated)

    def activate(key):
        apply_settings(key, config.workspaces, overrides, persist=False)
        return people

    @app.get("/api/workspaces")
    async def workspaces():
        return overview()

    def find_root(identifier):
        for root in config.workspaces:
            if project_id(root) == identifier:
                return root
        raise HTTPException(404, "Unknown project.")

    def update_project(roots, root, key):
        if not isinstance(key, str) or (key and key not in choices):
            raise HTTPException(422, "Unknown roster.")
        assigned = overrides.copy()
        if key:
            assigned[root] = key
        else:
            assigned.pop(root, None)
        apply_settings(active, roots, assigned, persist=True)
        return overview()

    picker_lock = Lock()

    @app.post("/api/workspaces/browse")
    def browse_project():
        # FastAPI runs sync endpoints outside the telemetry event loop.
        if demo:
            raise HTTPException(403, "Folder selection is unavailable in Demo Mode.")
        if not picker_lock.acquire(blocking=False):
            raise HTTPException(409, "A folder picker is already open.")
        try:
            return {"path": folder_picker.choose_folder()}
        except folder_picker.FolderPickerError as exc:
            raise HTTPException(503, str(exc)) from None
        except RuntimeError:
            raise HTTPException(503, "Folder picker unavailable. Enter a path manually.") from None
        finally:
            picker_lock.release()

    @app.post("/api/workspaces")
    async def add_project(request: Request):
        data = await body(request)
        value = data.get("path")
        if demo:
            # Accept a display name only. Never resolve or inspect a user's path.
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80:
                raise HTTPException(422, "Enter a demo project name.")
            label = value.strip().replace("/", " ").replace(chr(92), " ").strip()
            root = Path(ROOT.anchor) / "CommuniCore Demo" / label
        else:
            try:
                if (not isinstance(value, str) or value.startswith(("//", chr(92) * 2))
                        or not Path(value).is_absolute()):
                    raise ValueError
                root = Path(value).resolve(strict=True)
                if not root.is_dir():
                    raise ValueError
            except (ValueError, OSError, RuntimeError):
                raise HTTPException(422, "Enter an existing absolute local project directory.") from None
        if root in config.workspaces:
            raise HTTPException(409, "Project already monitored.")
        requested_roster = data.get("roster", "")
        if "teams" in data:
            team_ids = data["teams"]
            available = {t["id"] for t in library.teams(profiles)}
            if not isinstance(team_ids, list) or any(not isinstance(t, str) or t not in available
                                                     for t in team_ids) or len(team_ids) != len(set(team_ids)):
                raise HTTPException(422, "Choose valid teams.")
            if not demo and not team_ids and not requested_roster:
                mapped = project_guide(root, preferred_teams=[])
                if mapped and mapped.recommended_teams:
                    team_ids = list(mapped.recommended_teams)
            try:
                library.mutate(dict(action="assign", project=project_id(root), teams=team_ids), profiles)
            except (OSError, ValueError):
                raise HTTPException(409, "Cannot save team preferences.") from None
        elif not demo and not requested_roster:
            mapped = project_guide(root, preferred_teams=[])
            if mapped and mapped.recommended_teams:
                try:
                    library.mutate(dict(action="assign", project=project_id(root),
                                        teams=list(mapped.recommended_teams)), profiles)
                except (OSError, ValueError):
                    raise HTTPException(409, "Cannot save team preferences.") from None
        return update_project([*config.workspaces, root], root, requested_roster)

    @app.put("/api/workspaces/{identifier}")
    async def assign_project(identifier: str, request: Request):
        data = await body(request)
        return update_project(config.workspaces, find_root(identifier), data.get("roster"))

    @app.delete("/api/workspaces/{identifier}")
    async def remove_project(identifier: str):
        root = find_root(identifier)
        return update_project([p for p in config.workspaces if p != root], root, "")

    @app.get("/api/agents")
    async def snapshot():
        return engine.snapshot()

    @app.post("/api/ingest")
    async def ingest(request: Request):
        if demo:
            raise HTTPException(401)
        raw = await body(request)
        if not all(isinstance(raw.get(k), str) and raw[k].strip()
                   for k in ("workspace", "runtime_id", "status")):
            raise HTTPException(422)
        if raw["status"] not in ("idle", "thinking", "tool", "error", "done", "stale"):
            raise HTTPException(422)
        if not Path(raw["workspace"]).is_absolute() or "\0" in raw["workspace"]:
            raise HTTPException(422)
        event = {k: raw[k] for k in ("workspace", "runtime_id", "status", "current_task",
                                    "turn_count", "ts", "tool_name", "agent_nickname", "agent_role", "thread_title",
                                    "parent_thread_id", "sandbox_mode", "approval_policy", "model", "session_source") if k in raw}
        if any(not isinstance(v, str) for k, v in event.items() if k != "turn_count"):
            raise HTTPException(422)
        for field in ("read_only", "ide_open", "is_subagent", "network_access"):
            if field in raw:
                if not isinstance(raw[field], bool):
                    raise HTTPException(422)
                event[field] = raw[field]
        turns = event.get("turn_count", 0)
        if type(turns) is not int or not 0 <= turns <= 2**53 - 1:
            raise HTTPException(422)
        try:
            result = engine.ingest(event)
        except (ValueError, OSError):
            raise HTTPException(422) from None
        if not result:
            raise HTTPException(422, "Event ignored. Check the project folder and event fields.")
        return result

    @app.post("/api/bindings/{runtime_id}")
    async def bind(runtime_id: str, request: Request):
        data = await body(request)
        target = data.get("agent_id")
        workspace = data.get("workspace")
        team = next((project_people(root) for root in config.workspaces
                     if workspace_label(root) == workspace), [])
        if not team or not isinstance(workspace, str):
            raise HTTPException(422)
        if data.get("automatic") is True:
            try:
                result = engine.reset_binding(workspace, runtime_id)
                broadcast(engine.snapshot(), "snapshot")
                return result
            except (ValueError, KeyError):
                raise HTTPException(409, "Agent is no longer available.") from None
        if target not in [p["id"] for p in team]:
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
                yield frame(sequence, "workspaces", overview())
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

    @app.get("/art/pavilion.svg")
    async def pavilion_sprite(profile: str = ""):
        sprite = profiles.get(profile or active, ([], None))[1]
        if sprite is None:
            raise HTTPException(404)
        return Response(sprite, media_type="image/svg+xml", headers={
            "Cache-Control": "private, max-age=3600",
            "Content-Security-Policy": "default-src 'none'; img-src data:; sandbox",
        })

    @app.get("/media/{agent_id}")
    async def media(agent_id: str, request: Request, profile: str = ""):
        key = profile or active
        try:
            person = next((p for p in profiles.get(key, ([], None))[0] if p["id"] == agent_id), None)
            if person:
                payload, mime, version = avatars.read(choices[key], person)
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
                   "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"}
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        return Response(payload, media_type=mime, headers=headers)

    @app.get("/sample_events.jsonl")
    async def fixture():
        return FileResponse(FIXTURE, media_type="application/x-ndjson")

    if (WEB / "index.html").is_file():
        app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
