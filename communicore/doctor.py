"""Non-invasive local setup diagnostics."""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

from .agents_md import load_project_guide
from .config import Config
from .library import Library
from .roster import animation_config
from .telemetry.session_titles import session_index_for


def _check_library_file(directory: Path) -> str | None:
    library_path = directory / "character-library.json"
    if not library_path.exists():
        return None
    try:
        loaded = json.loads(library_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("characters"), list):
            for character in loaded["characters"]:
                if isinstance(character, dict) and "animation" in character:
                    character["animation"] = animation_config(character["animation"], importing=True)
        Library._validate_state(loaded)
    except (OSError, ValueError, TypeError):
        return "character-library.json is invalid or unreadable"
    return None


def _check_bindings_db(directory: Path) -> str | None:
    db_path = directory / "bindings.sqlite"
    if not db_path.exists():
        return None
    uri = f"file:{quote(db_path.resolve().as_posix())}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn:
            row = conn.execute("PRAGMA quick_check").fetchone()
            if not row or str(row[0]).casefold() != "ok":
                return "bindings.sqlite failed integrity check"
    except (OSError, sqlite3.Error):
        return "bindings.sqlite could not be verified"
    return None


def _check_ingest_token(directory: Path) -> str | None:
    token_path = directory / ".ingest-token"
    if not token_path.exists():
        return None
    try:
        value = token_path.read_text(encoding="ascii").strip()
        if len(value) < 32:
            return ".ingest-token is invalid or too short"
        if os.name != "nt":
            mode = stat.S_IMODE(token_path.stat().st_mode)
            if mode & 0o077:
                return ".ingest-token permissions are too open (recommend 0600)"
    except (OSError, UnicodeDecodeError):
        return ".ingest-token is unreadable"
    return None


def _check_port(host: str, port: int) -> str | None:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.bind((host, port))
    except OSError:
        return f"Configured port {host}:{port} is already in use"
    return None


def check(config: Config, *, check_port: bool = False, check_guides: bool = True) -> list[str]:
    warnings: list[str] = []
    if any(not path.is_dir() for path in config.workspaces):
        warnings.append("A selected project folder is unavailable")
    if not config.roster.is_file():
        warnings.append("Roster file is missing or unreadable")
    if not config.avatars.is_dir():
        warnings.append("Avatar directory is missing or unreadable")
    for label, paths in (
        ("Codex", config.codex_paths),
        ("IntelliJ", config.idea_paths),
        ("Claude", getattr(config, "claude_paths", [])),
        ("Gemini", getattr(config, "gemini_paths", [])),
        ("Cursor", getattr(config, "cursor_paths", [])),
    ):
        for path in paths:
            if not path.exists():
                warnings.append(f"A configured {label} watch path is unavailable")
    if config.codex_paths:
        existing_codex = [path for path in config.codex_paths if path.exists()]
        if existing_codex and not any(
            (idx := session_index_for(path)) is not None and idx.is_file()
            for path in existing_codex
        ):
            warnings.append("No Codex session_index.jsonl found near configured watch paths (titles may be absent)")
    directory = config.source.parent
    for message in (
        _check_library_file(directory),
        _check_bindings_db(directory),
        _check_ingest_token(directory),
    ):
        if message:
            warnings.append(message)
    if check_guides:
        for root in config.workspaces:
            if not root.is_dir():
                continue
            guide = load_project_guide(
                root,
                redact_env=config.redact_env,
                redact_paths=config.redact_paths,
            )
            if guide is not None and guide.error:
                warnings.append(f"{root.name}: {guide.error}")
    if check_port:
        port_warning = _check_port(config.host, config.port)
        if port_warning:
            warnings.append(port_warning)
    return warnings
