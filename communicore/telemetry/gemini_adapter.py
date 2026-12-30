"""Gemini CLI / Antigravity JSONL transcript adapter.

Extracts bounded status, turn counts, and tool names from Gemini/Antigravity
JSONL records without retaining reasoning or raw tool output bodies.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .adapters import safe_model
from .prompt_profile import infer_profile

_GEMINI_SOURCES = frozenset({"gemini", "antigravity"})
_GEMINI_ROLES = frozenset({"user", "model", "gemini", "tool", "system", "error"})


def can_handle(path: Path, record: dict) -> bool:
    if not isinstance(record, dict):
        return False
    source = str(record.get("source") or "").strip().casefold()
    if source in _GEMINI_SOURCES:
        return True
    if isinstance(record.get("conversation_id"), str) and (
        record.get("role") in _GEMINI_ROLES or record.get("event") or record.get("step_type")
    ):
        return True
    lowered_path = str(path).casefold()
    return (
        ("antigravity" in lowered_path or ".gemini" in lowered_path)
        and isinstance(record.get("session_id") or record.get("conversation_id"), str)
    )


def decode(
    path: Path,
    record: dict,
    meta: dict,
    project_for: Callable[[Path], Path | None],
    now: Callable[[], str],
) -> dict | None:
    if not can_handle(path, record):
        return None
    runtime_id = str(
        record.get("conversation_id") or record.get("session_id") or meta.get("thread") or ""
    ).strip()
    cwd_raw = record.get("workspace") or record.get("cwd") or meta.get("cwd")
    if not runtime_id or not isinstance(cwd_raw, str) or not cwd_raw.strip():
        return None
    location = Path(cwd_raw).expanduser()
    if not location.is_absolute():
        return None
    project = project_for(location.resolve())
    if project is None:
        return None

    lowered_path = str(path).casefold()
    source_raw = str(record.get("source") or "").strip().casefold()
    is_agy = source_raw == "antigravity" or "antigravity" in lowered_path
    meta["thread"] = runtime_id
    meta["cwd"] = cwd_raw
    meta["session_source"] = "Antigravity" if is_agy else "Gemini"
    meta["turns"] = int(meta.get("turns", 0))
    model = safe_model(record.get("model"))
    if model:
        meta["model"] = model
    parent_raw = record.get("parent_conversation_id") or record.get("parent_thread_id")
    if isinstance(parent_raw, str) and parent_raw.strip():
        meta["parent"] = parent_raw.strip()
        meta["is_subagent"] = True

    kind = str(record.get("step_type") or record.get("event") or record.get("role") or record.get("type") or "").strip().casefold()
    status, task, tool_name = None, "", ""
    if kind in {"user", "user_request", "prompt"}:
        text = str(record.get("message") or record.get("content") or record.get("text") or "")
        if "prompt_profile" not in meta:
            meta["prompt_profile"] = infer_profile(text[:8192]) if text else {}
        meta["turns"] += 1
        status = "thinking"
        task = text or "User message received"
    elif kind in {"tool_call", "function_call", "tool"}:
        candidate = record.get("tool_name") or record.get("tool") or record.get("name")
        tool_name = candidate.strip() if isinstance(candidate, str) else ""
        status, task = "tool", "Using a tool"
    elif kind in {"tool_result", "tool_response"}:
        status, task = "thinking", "Processing tool result"
    elif kind in {"done", "model_response", "turn_complete", "completed", "model", "gemini"}:
        status, task = "done", "Turn completed"
    elif kind in {"error", "failed", "aborted"}:
        status, task = "error", "Turn failed or interrupted"
    else:
        return None

    event: dict = {
        "runtime_id": runtime_id,
        "is_subagent": bool(meta.get("is_subagent", False)),
        "_canonical_workspace": str(project),
        "workspace": str(project),
        "status": status,
        "current_task": task,
        "turn_count": meta["turns"],
        "tool_name": tool_name,
        "session_source": meta["session_source"],
        "ts": record.get("timestamp") or record.get("ts") or now(),
    }
    if meta.get("parent") and meta.get("is_subagent"):
        event["parent_thread_id"] = meta["parent"]
    if meta.get("model"):
        event["model"] = meta["model"]
    return event
