"""TOML configuration loading and first-run setup."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import tomllib
import json
from tempfile import NamedTemporaryFile

import tomlkit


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
    claude_paths: list[Path] = field(default_factory=list)
    gemini_paths: list[Path] = field(default_factory=list)
    cursor_paths: list[Path] = field(default_factory=list)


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
        claude_paths=path_list("claude"),
        gemini_paths=path_list("gemini"),
        cursor_paths=path_list("cursor"),
    )
    validate(config)
    if "workspaces" not in paths:
        raise ValueError("paths.workspaces must be configured (an empty array disables all projects)")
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
    for key, items in (
        ("codex", config.codex_paths),
        ("intellij", config.idea_paths),
        ("claude", config.claude_paths),
        ("gemini", config.gemini_paths),
        ("cursor", config.cursor_paths),
        ("workspaces", config.workspaces),
    ):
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
    builtin_root = Path(__file__).resolve().parents[1]
    codex_value = ask("Codex log/event folders (comma-separated)", str(codex) if codex.exists() else "")
    idea_value = ask("Optional IntelliJ JSONL folders (comma-separated)", "")
    workspace_value = ask("Project folders to monitor (comma-separated)", str(Path.cwd()))
    host_value = ask("Loopback bind address", "127.0.0.1")
    port_value = ask("Port", "4747")
    timeout_value = ask("Stale timeout seconds", "120")
    history_value = ask("Redacted history cap", "100")
    roster_path = builtin_roster("classic", builtin_root)
    avatars_path = builtin_root / "assets" / "avatars"
    roster_value = str(roster_path)
    avatars_value = str(avatars_path)
    if path.is_file():
        try:
            previous = tomlkit.parse(path.read_text(encoding="utf-8"))
            previous_paths = previous.get("paths", {})
            if hasattr(previous_paths, "get"):
                # Keep existing user imports when setup is rerun.
                if isinstance(previous_paths.get("roster"), str):
                    roster_value = previous_paths["roster"]
                if isinstance(previous_paths.get("avatars"), str):
                    avatars_value = previous_paths["avatars"]
        except (OSError, tomlkit.exceptions.ParseError):
            pass
    redact_paths_value = ask("Redact local paths? (true/false)", "true").lower()
    redact_env_value = ask("Redact environment values? (true/false)", "true").lower()
    quoted = lambda value: json.dumps(value, ensure_ascii=False)
    content = (
        "[server]\n" + f'host = {quoted(host_value)}\n'
        + f'port = {port_value}\n'
        + f'stale_timeout = {timeout_value}\n'
        + f'history_cap = {history_value}\n\n[paths]\n'
        + f'roster = {quoted(roster_value)}\n'
        + f'avatars = {quoted(avatars_value)}\n'
        + f'codex = [{", ".join(quoted(x.strip()) for x in codex_value.split(",") if x.strip())}]\n'
        + f'intellij = [{", ".join(quoted(x.strip()) for x in idea_value.split(",") if x.strip())}]\n\n'
        + f'workspaces = [{", ".join(quoted(x.strip()) for x in workspace_value.split(",") if x.strip())}]\n\n'
        + '[privacy]\n'
        + f'redact_paths = {redact_paths_value}\n'
        + f'redact_env = {redact_env_value}\n'
    )
    if path.is_file():
        try:
            previous = tomlkit.parse(path.read_text(encoding="utf-8"))
            generated = tomlkit.parse(content)
            for key in ("rosters", "workspace_rosters"):
                if key in previous:
                    generated[key] = previous[key]
            content = tomlkit.dumps(generated)
        except (OSError, tomlkit.exceptions.ParseError):
            # A broken old config is replaced by the newly validated wizard output.
            pass
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        candidate = Path(stream.name)
        stream.write(content)
    try:
        load(candidate)
        candidate.replace(path)
    finally:
        candidate.unlink(missing_ok=True)
    return load(path)


def builtin_roster(name: str, root: Path | None = None) -> Path:
    """Return a shipped roster path for a named default choice."""
    if name not in {"classic", "pavilion", "basil"}:
        raise ValueError("roster choice must be classic, pavilion, or basil")
    base = (root or Path(__file__).resolve().parents[1]).resolve()
    filename = {
        "classic": "agents.roster.json",
        "pavilion": "agents.pavilion.roster.json",
        "basil": "agents.basil.roster.json",
    }[name]
    candidate = (base / filename).resolve()
    if candidate.parent != base or not candidate.is_file():
        raise FileNotFoundError(f"The built-in {name} roster is unavailable.")
    return candidate


def save_runtime_settings(config: Config, updates: dict) -> Config:
    """Atomically update safe runtime knobs in config.toml, preserving comments and tables."""
    import os
    from dataclasses import replace

    allowed = {"stale_timeout", "history_cap", "redact_paths", "redact_env"}
    unknown = set(updates) - allowed
    if unknown:
        raise ValueError(f"Unsupported runtime setting: {sorted(unknown)[0]}")
    new_stale = updates.get("stale_timeout", config.stale_timeout)
    new_history = updates.get("history_cap", config.history_cap)
    new_redact_paths = updates.get("redact_paths", config.redact_paths)
    new_redact_env = updates.get("redact_env", config.redact_env)
    if type(new_stale) is not int or new_stale < 1:
        raise ValueError("stale_timeout must be a positive integer")
    if type(new_history) is not int or new_history < 1:
        raise ValueError("history_cap must be a positive integer")
    if not isinstance(new_redact_paths, bool) or not isinstance(new_redact_env, bool):
        raise ValueError("redact_paths and redact_env must be booleans")

    updated = replace(
        config,
        stale_timeout=new_stale,
        history_cap=new_history,
        redact_paths=new_redact_paths,
        redact_env=new_redact_env,
    )
    validate(updated)

    doc = tomlkit.parse(config.source.read_text(encoding="utf-8"))
    if "server" not in doc or not isinstance(doc["server"], dict):
        doc["server"] = tomlkit.table()
    doc["server"]["stale_timeout"] = new_stale
    doc["server"]["history_cap"] = new_history
    if "privacy" not in doc or not isinstance(doc["privacy"], dict):
        doc["privacy"] = tomlkit.table()
    doc["privacy"]["redact_paths"] = new_redact_paths
    doc["privacy"]["redact_env"] = new_redact_env

    temp_path: Path | None = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=config.source.parent, delete=False) as stream:
            temp_path = Path(stream.name)
            stream.write(tomlkit.dumps(doc))
            stream.flush()
            os.fsync(stream.fileno())
        temp_path.replace(config.source)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return updated
