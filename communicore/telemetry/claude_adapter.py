"""Claude Code JSONL transcript adapter.

Reads sanitized turn/tool telemetry from Claude Code session JSONL files
without retaining reasoning blocks, tool arguments, or tool outputs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .adapters import safe_model
from .prompt_profile import infer_profile

_CLAUDE_TYPES = frozenset({"user", "assistant", "system", "progress", "queue-operation"})


def can_handle(record: dict) -> bool:
    return (
        isinstance(record, dict)
        and isinstance(record.get("sessionId"), str)
        and record.get("type") in _CLAUDE_TYPES
    )


def _extract_user_text(message) -> str:
    if isinstance(message, str):
        return message
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                    return block["text"]
    return ""


def _has_tool_result(message) -> bool:
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    return isinstance(content, list) and any(
        isinstance(block, dict) and block.get("type") == "tool_result" for block in content
    )


def _extract_tool_name(message) -> str:
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = block.get("name")
                if isinstance(name, str) and name.strip():
                    return name.strip()
    return ""


def decode(
    path: Path,
    record: dict,
    meta: dict,
    project_for: Callable[[Path], Path | None],
    now: Callable[[], str],
) -> dict | None:
    if not can_handle(record):
        return None
    session_id = str(record["sessionId"]).strip()
    cwd_raw = record.get("cwd") or meta.get("cwd")
    if not session_id or not isinstance(cwd_raw, str) or not cwd_raw.strip():
        return None
    location = Path(cwd_raw).expanduser()
    if not location.is_absolute():
        return None
    project = project_for(location.resolve())
    if project is None:
        return None

    meta["thread"] = session_id
    meta["cwd"] = cwd_raw
    meta["session_source"] = "Claude Code"
    meta["turns"] = int(meta.get("turns", 0))
    if isinstance(record.get("isSidechain"), bool) and record["isSidechain"]:
        meta["is_subagent"] = True
    agent_id = record.get("agentId")
    if isinstance(agent_id, str) and agent_id.strip():
        meta["agent_nickname"] = agent_id.strip()
        meta["parent"] = session_id
        runtime_id = f"{session_id}-{agent_id.strip()}"[:160]
        is_subagent = True
    else:
        runtime_id = session_id
        is_subagent = bool(meta.get("is_subagent", False))

    message = record.get("message")
    if isinstance(message, dict):
        model = safe_model(message.get("model"))
        if model:
            meta["model"] = model

    kind = record.get("type")
    status, task, tool_name = None, "", ""
    if record.get("isApiErrorMessage") is True or record.get("subtype") == "error":
        status, task = "error", "Turn failed or interrupted"
    elif kind == "user":
        if _has_tool_result(message):
            status, task = "thinking", "Processing tool result"
        else:
            user_text = _extract_user_text(message)
            if "prompt_profile" not in meta:
                meta["prompt_profile"] = infer_profile(user_text[:8192]) if user_text else {}
            meta["turns"] += 1
            status = "thinking"
            task = user_text or "User message received"
    elif kind == "assistant":
        tool_name = _extract_tool_name(message)
        stop_reason = message.get("stop_reason") if isinstance(message, dict) else None
        if tool_name:
            status, task = "tool", "Using a tool"
        elif stop_reason == "end_turn":
            status, task = "done", "Turn completed"
        else:
            status, task = "thinking", "Working on current turn"
    elif kind == "system" and record.get("subtype") in {"turn_duration", "compact_boundary"}:
        status, task = "done", "Turn completed"
    else:
        return None

    event: dict = {
        "runtime_id": runtime_id,
        "is_subagent": is_subagent,
        "_canonical_workspace": str(project),
        "workspace": str(project),
        "status": status,
        "current_task": task,
        "turn_count": meta["turns"],
        "tool_name": tool_name,
        "session_source": meta["session_source"],
        "agent_nickname": meta.get("agent_nickname", ""),
        "ts": record.get("timestamp") or now(),
    }
    if meta.get("parent") and is_subagent:
        event["parent_thread_id"] = meta["parent"]
    if meta.get("model"):
        event["model"] = meta["model"]
    return event
