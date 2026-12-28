"""TOML configuration loading and first-run setup."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib
import json
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Config:
    host: str
    port: int
    roster: Path
    avatars: Path
    codex_paths: list[Path]
    idea_paths: list[Path]
    workspaces: list[Path]
    stale_timeout: int
    history_cap: int
    redact_paths: bool
    redact_env: bool
    source: Path


def load(path: Path) -> Config:
    path = Path(path).expanduser().resolve()
    with path.open("rb") as stream:
        raw = tomllib.load(stream)
    server, paths, privacy = (raw.get(k, {}) for k in ("server", "paths", "privacy"))
    if not all(isinstance(x, dict) for x in (server, paths, privacy)):
        raise ValueError("server, paths, and privacy must be TOML tables")
    for key in ("redact_paths", "redact_env"):
        if key in privacy and not isinstance(privacy[key], bool):
            raise ValueError(f"privacy.{key} must be a boolean")

    for key in ("port", "history_cap", "stale_timeout"):
        if key in server and type(server[key]) is not int:
            raise ValueError(f"server.{key} must be an integer")

    def resolved(key: str, default: str) -> Path:
        p = Path(paths.get(key, default)).expanduser()
        return (path.parent / p).resolve() if not p.is_absolute() else p.resolve()

    def path_list(key: str) -> list[Path]:
        values = paths.get(key, [])
        if not isinstance(values, list) or any(not isinstance(p, str) or not p.strip() for p in values):
            raise ValueError(f"paths.{key} must be an array of path strings")
        result = []
        for value in values:
            p = Path(value).expanduser()
            result.append((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
        return result

    config = Config(
        host=str(server.get("host", "127.0.0.1")),
        port=int(server.get("port", 4747)),
        roster=resolved("roster", "agents.roster.json"),
        avatars=resolved("avatars", "assets/avatars"),
        codex_paths=path_list("codex"),
        idea_paths=path_list("intellij"),
        workspaces=path_list("workspaces"),
        stale_timeout=int(server.get("stale_timeout", 120)),
        history_cap=int(server.get("history_cap", 100)),
        redact_paths=bool(privacy.get("redact_paths", True)),
        redact_env=bool(privacy.get("redact_env", True)),
        source=path,
    )
    validate(config)
    return config


def validate(config: Config) -> None:
    import ipaddress
    try:
        address = ipaddress.ip_address(config.host)
    except ValueError as exc:
        raise ValueError("server.host must be a loopback IP address") from exc
    if not address.is_loopback:
        raise ValueError("server.host must be a loopback IP address")
    if not 1 <= config.port <= 65535:
        raise ValueError("server.port must be between 1 and 65535")
    if config.stale_timeout < 1 or config.history_cap < 1:
        raise ValueError("stale_timeout and history_cap must be positive")
    if not config.workspaces:
        raise ValueError("at least one workspace root must be configured")
    for key, items in (("codex", config.codex_paths), ("intellij", config.idea_paths), ("workspaces", config.workspaces)):
        if any(not isinstance(p, Path) for p in items):
            raise ValueError(f"{key} paths must be filesystem paths")


def init(path: Path) -> Config:
    """Prompt with sensible defaults and write a validated local config."""
    path = Path(path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)

    def ask(label: str, default: str) -> str:
        try:
            value = input(f"{label} [{default}]: ").strip()
        except EOFError:
            value = ""
        return value or default

    home = Path.home()
    codex = home / ".codex" / "sessions"
    roster = Path("agents.roster.json")
    avatars = Path("assets/avatars")
    codex_value = ask("Codex log/event folders (comma-separated)", str(codex) if codex.exists() else "")
    idea_value = ask("Optional IntelliJ JSONL folders (comma-separated)", "")
    workspace_value = ask("Workspace roots (comma-separated)", str(Path.cwd()))
    quoted = lambda value: json.dumps(value, ensure_ascii=False)
    content = (
        "[server]\n" + f'host = {quoted(ask("Loopback bind address", "127.0.0.1"))}\n'
        + f'port = {ask("Port", "4747")}\n'
        + f'stale_timeout = {ask("Stale timeout seconds", "120")}\n'
        + f'history_cap = {ask("Redacted history cap", "100")}\n\n[paths]\n'
        + f'roster = {quoted(ask("Roster JSON path", str(roster)))}\n'
        + f'avatars = {quoted(ask("Avatars directory", str(avatars)))}\n'
        + f'codex = [{", ".join(quoted(x.strip()) for x in codex_value.split(",") if x.strip())}]\n'
        + f'intellij = [{", ".join(quoted(x.strip()) for x in idea_value.split(",") if x.strip())}]\n\n'
        + f'workspaces = [{", ".join(quoted(x.strip()) for x in workspace_value.split(",") if x.strip())}]\n\n'
        + '[privacy]\n'
        + f'redact_paths = {ask("Redact local paths? (true/false)", "true").lower()}\n'
        + f'redact_env = {ask("Redact environment values? (true/false)", "true").lower()}\n'
    )
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        candidate = Path(stream.name)
        stream.write(content)
    try:
        load(candidate)
        candidate.replace(path)
    finally:
        candidate.unlink(missing_ok=True)
    return load(path)
