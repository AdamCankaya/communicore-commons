"""Cursor JSONL session/agent transcript adapter.

Extracts bounded turn status, tool names, and model hints from Cursor
JSONL logs without retaining code diffs or tool output bodies.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .adapters import safe_model
from .prompt_profile import infer_profile


def can_handle(path: Path, record: dict) -> bool:
    if not isinstance(record, dict):
        return False
    source = str(record.get("source") or "").strip().casefold()
    if source == "cursor":
        return True
    if any(isinstance(record.get(k), str) and record[k].strip() for k in ("composerId", "cursor_session_id")):
        return True
    return "cursor" in str(path).casefold() and isinstance(record.get("chatId"), str)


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
        record.get("composerId")
        or record.get("cursor_session_id")
        or record.get("chatId")
        or meta.get("thread")
        or ""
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

    meta["thread"] = runtime_id
    meta["cwd"] = cwd_raw
    meta["session_source"] = "Cursor"
    meta["turns"] = int(meta.get("turns", 0))
    model = safe_model(record.get("model"))
    if model:
        meta["model"] = model
    parent_raw = record.get("parentComposerId") or record.get("parent_thread_id")
    if isinstance(parent_raw, str) and parent_raw.strip():
        meta["parent"] = parent_raw.strip()
        meta["is_subagent"] = True

    kind = str(record.get("event") or record.get("type") or record.get("role") or "").strip().casefold()
    status, task, tool_name = None, "", ""
    if kind in {"user", "prompt", "user_message", "turn_start"}:
        text = str(record.get("prompt") or record.get("message") or record.get("content") or "")
        if "prompt_profile" not in meta:
            meta["prompt_profile"] = infer_profile(text[:8192]) if text else {}
        meta["turns"] += 1
        status = "thinking"
        task = text or "User message received"
    elif kind in {"tool", "tool_call", "tool_use", "toolcall"}:
        tool_call = record.get("toolCall") if isinstance(record.get("toolCall"), dict) else {}
        candidate = record.get("tool_name") or record.get("tool") or tool_call.get("name") or record.get("name")
        tool_name = candidate.strip() if isinstance(candidate, str) else ""
        status, task = "tool", "Using a tool"
    elif kind in {"tool_result", "thinking", "assistant"}:
        status, task = "thinking", "Processing tool result" if kind == "tool_result" else "Working on current turn"
    elif kind in {"done", "completed", "turn_complete", "stop"}:
        status, task = "done", "Turn completed"
    elif kind in {"error", "failed", "aborted", "cancelled"}:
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
