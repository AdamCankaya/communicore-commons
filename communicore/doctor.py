"""Non-invasive local setup diagnostics."""
from __future__ import annotations
from .config import Config


def check(config: Config) -> list[str]:
    warnings: list[str] = []
    if any(not path.is_dir() for path in config.workspaces):
        warnings.append("A selected project folder is unavailable")
    if not config.roster.is_file():
        warnings.append("Roster file is missing or unreadable")
    if not config.avatars.is_dir():
        warnings.append("Avatar directory is missing or unreadable")
    for label, paths in (("Codex", config.codex_paths), ("IntelliJ", config.idea_paths)):
        for path in paths:
            if not path.exists():
                warnings.append(f"A configured {label} watch path is unavailable")
    return warnings
