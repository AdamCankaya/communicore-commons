"""Shared telemetry adapter protocol and capability validation helpers."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Protocol

from communicore.redaction import redact

ALLOWED_SANDBOX_MODES = frozenset({
    "read-only", "workspace-write", "danger-full-access", "external-sandbox", "restricted",
})
ALLOWED_APPROVAL_POLICIES = frozenset({
    "on-request", "on-failure", "untrusted", "never",
})
SOURCE_LABELS = {
    "cli": "CLI",
    "vscode": "VS Code",
    "vs code": "VS Code",
    "intellij": "IntelliJ",
    "exec": "Headless",
    "headless": "Headless",
    "subagent": "Subagent",
    "thread_spawn": "Subagent",
    "claude": "Claude Code",
    "claude_code": "Claude Code",
    "claude code": "Claude Code",
    "gemini": "Gemini",
    "antigravity": "Antigravity",
    "cursor": "Cursor",
}
_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,64}$")


def turn_sandbox_mode(payload: dict) -> str | None:
    policy = payload.get("sandbox_policy")
    mode = policy.get("type") if isinstance(policy, dict) else None
    if isinstance(mode, str):
        cleaned = mode.strip().casefold()
        if cleaned in ALLOWED_SANDBOX_MODES:
            return cleaned
    return None


def turn_approval_policy(payload: dict) -> str | None:
    value = payload.get("approval_policy")
    if isinstance(value, str):
        cleaned = value.strip().casefold()
        if cleaned in ALLOWED_APPROVAL_POLICIES:
            return cleaned
    return None


def turn_network_access(payload: dict) -> bool | None:
    policy = payload.get("sandbox_policy")
    value = policy.get("network_access") if isinstance(policy, dict) else None
    return value if isinstance(value, bool) else None


def safe_model(value) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if _MODEL_ID_RE.fullmatch(cleaned) and redact(cleaned) == cleaned:
        return cleaned
    return None


def safe_source(value) -> str | None:
    if isinstance(value, str):
        return SOURCE_LABELS.get(value.strip().casefold())
    if isinstance(value, dict):
        for key in ("subagent", "thread_spawn", "intellij", "vscode", "cli", "exec", "claude", "gemini", "antigravity", "cursor"):
            if key in value:
                return SOURCE_LABELS.get(key)
    return None


def turn_read_only(payload: dict) -> bool | None:
    """Only an explicit read-only sandbox can establish the badge."""
    policy = payload.get("sandbox_policy")
    mode = policy.get("type") if isinstance(policy, dict) else None
    if mode in ("workspace-write", "danger-full-access"):
        return False
    if mode != "read-only":
        return None
    profile = payload.get("permission_profile", {})
    if not isinstance(profile, dict):
        return None
    for fs in (profile.get("file_system"), payload.get("file_system_sandbox_policy")):
        if fs is None:
            continue
        if not isinstance(fs, dict) or fs.get("type") not in (None, "restricted"):
            return None
        entries = fs.get("entries", [])
        if not isinstance(entries, list) or any(
            not isinstance(entry, dict) or entry.get("access") not in ("read", "deny")
            for entry in entries
        ):
            return None
    return True


def is_subagent(raw: dict) -> bool:
    if isinstance(raw.get("is_subagent"), bool):
        return raw["is_subagent"]
    if raw.get("parent_thread_id"):
        return True
    source = raw.get("source")
    return isinstance(source, dict) and ("subagent" in source or "thread_spawn" in source)


class TelemetryAdapter(Protocol):
    """Contract implemented by local agent transcript adapters."""

    name: str

    def discover(self, config) -> list[Path]:
        """Return candidate transcript files (safe to execute off the event loop)."""
        ...

    def can_handle(self, path: Path, record: dict) -> bool:
        """Return True if this adapter recognizes the JSONL record."""
        ...

    def decode(
        self,
        path: Path,
        record: dict,
        meta: dict,
        project_for: Callable[[Path], Path | None],
        now: Callable[[], str],
    ) -> dict | None:
        """Translate a raw JSONL record into a display-safe normalized event."""
        ...
