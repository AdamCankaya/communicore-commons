"""Persistent workspace to roster choices.

Workspace paths are stored only in the local config file. Callers should expose
the hashed workspace label to clients, never the path itself.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import os
import tomllib
from tempfile import NamedTemporaryFile

import tomlkit

from .config import Config



def _resolve(config: Config, value: str) -> Path:
    path = Path(value).expanduser()
    return (config.source.parent / path).resolve() if not path.is_absolute() else path.resolve()


def load_settings(config: Config) -> tuple[dict[Path, str], dict[str, Config]]:
    """Return explicit workspace overrides and all selectable roster profiles."""
    try:
        raw = tomllib.loads(config.source.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"cannot read project settings: {exc}") from exc

    overrides_raw = raw.get("workspace_rosters", {})
    if not isinstance(overrides_raw, dict) or any(
        not isinstance(path, str) or not isinstance(key, str) or not key
        for path, key in overrides_raw.items()
    ):
        raise ValueError("workspace_rosters must map path strings to roster names")
    overrides = {_resolve(config, path): key for path, key in overrides_raw.items()}

    configured_roots = set(config.workspaces)
    overrides = {path: key for path, key in overrides.items() if path in configured_roots}
    profiles: dict[str, Config] = {}
    named = raw.get("rosters", {})
    if not isinstance(named, dict):
        raise ValueError("rosters must be a TOML table")
    for name, definition in named.items():
        if (
            not isinstance(name, str)
            or not name
            or not all(char.isalnum() or char in "_-" for char in name)
            or name in {"classic", "pavilion", "basil", "custom"}
        ):
            raise ValueError(f"invalid or reserved roster profile name: {name}")
        if not isinstance(definition, dict) or not isinstance(definition.get("roster"), str):
            raise ValueError(f"rosters.{name}.roster must be a path string")
        profile = replace(config, roster=_resolve(config, definition["roster"]))
        avatar_path = definition.get("avatars")
        if avatar_path is not None:
            if not isinstance(avatar_path, str):
                raise ValueError(f"rosters.{name}.avatars must be a path string")
            profile = replace(profile, avatars=_resolve(config, avatar_path))
        profiles[name] = profile
    unknown = sorted(set(overrides.values()) - (set(profiles) | {"classic", "pavilion", "basil", "custom"}))
    if unknown:
        raise ValueError(f"workspace roster override references unknown profile: {unknown[0]}")
    return overrides, profiles


def save_settings(
    config: Config,
    workspaces: list[Path],
    overrides: dict[Path, str],
    expected_overrides: dict[Path, str] | None = None,
) -> None:
    """Atomically persist workspace roots and explicit roster choices.

    The caller must pass a Config matching the current on-disk workspace list.
    This makes concurrent dashboard edits fail visibly instead of overwriting
    a newer setup.
    """
    on_disk = _read_workspaces(config.source)
    if on_disk != list(config.workspaces):
        raise ValueError("config changed since it was loaded; reload project settings and retry")
    if expected_overrides is not None:
        disk_overrides, _ = load_settings(config)
        expected = {Path(path).expanduser().resolve(): key for path, key in expected_overrides.items()}
        if disk_overrides != expected:
            raise ValueError("workspace roster assignments changed since they were loaded; reload and retry")
    normalized = [Path(path).expanduser().resolve() for path in workspaces]
    if len(set(normalized)) != len(normalized):
        raise ValueError("workspace roots must be unique")
    allowed = set(normalized)
    if any(Path(path).expanduser().resolve() not in allowed for path in overrides):
        raise ValueError("roster overrides can only target configured workspaces")
    _, profiles = load_settings(config)
    if any(key not in (set(profiles) | {"classic", "pavilion", "basil", "custom"}) for key in overrides.values()):
        raise ValueError("workspace roster override references an unknown profile")

    document = tomlkit.parse(config.source.read_text(encoding="utf-8"))
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("config.toml must contain a [paths] table")
    paths["workspaces"] = [str(path) for path in normalized]
    table = tomlkit.table()
    for path, key in sorted(overrides.items(), key=lambda item: str(item[0]).casefold()):
        canonical = Path(path).expanduser().resolve()
        if canonical in allowed:
            table[str(canonical)] = key
    if table:
        document["workspace_rosters"] = table
    elif "workspace_rosters" in document:
        del document["workspace_rosters"]

    config.source.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=config.source.parent, delete=False) as stream:
            temp_path = Path(stream.name)
            stream.write(tomlkit.dumps(document))
            stream.flush()
            os.fsync(stream.fileno())
        temp_path.replace(config.source)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _read_workspaces(source: Path) -> list[Path]:
    try:
        raw = tomllib.loads(source.read_text(encoding="utf-8"))
        values = raw["paths"]["workspaces"]
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError("config.toml must contain paths.workspaces") from exc
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise ValueError("paths.workspaces must be an array of path strings")
    return [
        (source.parent / Path(value).expanduser()).resolve()
        if not Path(value).expanduser().is_absolute()
        else Path(value).expanduser().resolve()
        for value in values
    ]
