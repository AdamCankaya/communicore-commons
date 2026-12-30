"""Codex JSONL rollout adapter extracted from Engine."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .adapters import (
    safe_model,
    safe_source,
    turn_approval_policy,
    turn_network_access,
    turn_read_only,
    turn_sandbox_mode,
)
from .prompt_profile import infer_profile
from .session_titles import session_index_for


def oversized_prompt(record: dict, line: bytes) -> bool:
    payload = record.get("payload")
    return (
        len(line) > 65536
        and record.get("type") == "event_msg"
        and isinstance(payload, dict)
        and payload.get("type") == "user_message"
    )


def capture_prompt(meta: dict, record: dict) -> None:
    if "prompt_profile" in meta:
        return
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return
    kind = record.get("type")
    if kind == "turn_context" and ("original_prompt" in payload or "user_prompt" in payload):
        message = payload.get("original_prompt", payload.get("user_prompt"))
    elif kind == "event_msg" and payload.get("type") == "user_message":
        message = payload.get("message")
    elif kind == "event_msg" and payload.get("type") in {"task_complete", "task_failed", "turn_aborted"}:
        message = None
    else:
        return
    meta["prompt_profile"] = infer_profile(message[:8192]) if isinstance(message, str) else {}


def recover_latest_turn_context(stream, start_offset: int, meta: dict) -> None:
    """Scan a bounded tail (up to 512 KiB) for the latest sandbox/model context."""
    stream.seek(0, 2)
    file_size = stream.tell()
    scan_start = max(start_offset, file_size - 512 * 1024)
    if scan_start >= file_size:
        return
    stream.seek(scan_start)
    if scan_start > start_offset:
        stream.readline(65536)
    last_turn_id = None
    last_context: dict | None = None
    while stream.tell() < file_size:
        line = stream.readline(2**20 + 1)
        if not line or not line.endswith(b"\n") or len(line) > 2**20:
            continue
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict):
            continue
        kind, payload = record.get("type"), record.get("payload")
        if not isinstance(payload, dict):
            continue
        if kind == "event_msg" and payload.get("type") == "task_started":
            turn_id = payload.get("turn_id")
            if turn_id and turn_id != last_turn_id:
                last_turn_id = turn_id
                last_context = None
        elif kind == "turn_context":
            turn_id = payload.get("turn_id")
            if turn_id:
                last_turn_id = turn_id
            last_context = payload
    if last_context is not None:
        meta["read_only"] = turn_read_only(last_context)
        sandbox = turn_sandbox_mode(last_context)
        if sandbox is not None:
            meta["sandbox_mode"] = sandbox
        approval = turn_approval_policy(last_context)
        if approval is not None:
            meta["approval_policy"] = approval
        network = turn_network_access(last_context)
        if network is not None:
            meta["network_access"] = network
        model = safe_model(last_context.get("model"))
        if model is not None:
            meta["model"] = model
        if last_turn_id:
            meta["turn_id"] = last_turn_id


def decode_rollout(
    path: Path,
    record: dict,
    meta: dict,
    project_for: Callable[[Path], Path | None],
    workspace_label: Callable[[str | Path], str],
    states: dict,
    runtime_index_paths: dict[str, str],
    publish: Callable[[dict], None],
    now: Callable[[], str],
) -> dict | None:
    """Translate Codex rollout records into display-safe runtime events."""
    kind, payload = record.get("type"), record.get("payload")
    if not isinstance(payload, dict):
        return None
    if kind == "session_meta":
        thread = payload.get("id") or payload.get("session_id")
        if thread:
            meta["thread"] = str(thread)
        if payload.get("parent_thread_id"):
            meta["parent"] = str(payload["parent_thread_id"])
        cwd = payload.get("cwd")
        roots = payload.get("runtime_workspace_roots")
        if not cwd and isinstance(roots, list) and roots:
            cwd = roots[0]
        if cwd:
            meta["cwd"] = str(cwd)
        source = payload.get("source")
        subagent_source = source.get("subagent") if isinstance(source, dict) else None
        spawn = subagent_source.get("thread_spawn") if isinstance(subagent_source, dict) else None
        if not isinstance(spawn, dict) and isinstance(source, dict):
            spawn = source.get("thread_spawn")
        spawn = spawn if isinstance(spawn, dict) else {}
        meta["is_subagent"] = bool(
            payload.get("parent_thread_id")
            or (isinstance(source, dict) and ("subagent" in source or "thread_spawn" in source))
        )
        nickname = payload.get("agent_nickname") or payload.get("agentNickname")
        role = payload.get("agent_role") or payload.get("agentRole")
        meta["agent_nickname"] = str(nickname or spawn.get("agent_nickname") or spawn.get("agentNickname") or "")
        meta["agent_role"] = str(role or spawn.get("agent_role") or spawn.get("agentRole") or "")
        session_source = safe_source(source)
        if session_source:
            meta["session_source"] = session_source
        model = safe_model(payload.get("model"))
        if model:
            meta["model"] = model
        meta["turns"] = int(meta.get("turns", 0))
        return None
    if not meta.get("thread") or not meta.get("cwd"):
        return None
    location = Path(meta["cwd"]).expanduser()
    if not location.is_absolute():
        return None
    cwd = location.resolve()
    project = project_for(cwd)
    if project is None:
        return None
    root = project
    capture_prompt(meta, record)
    if kind == "turn_context":
        turn = payload.get("turn_id")
        if turn and meta.get("turn_id") and turn != meta["turn_id"]:
            return None
        permission = turn_read_only(payload)
        sandbox_mode = turn_sandbox_mode(payload)
        approval = turn_approval_policy(payload)
        network = turn_network_access(payload)
        model = safe_model(payload.get("model"))
        meta["read_only"] = permission
        if sandbox_mode is not None:
            meta["sandbox_mode"] = sandbox_mode
        else:
            meta.pop("sandbox_mode", None)
        if approval is not None:
            meta["approval_policy"] = approval
        else:
            meta.pop("approval_policy", None)
        if network is not None:
            meta["network_access"] = network
        else:
            meta.pop("network_access", None)
        if model is not None:
            meta["model"] = model
        state = states.get((workspace_label(root), meta["thread"]))
        if state and state["status"] != "stale":
            changed = False
            for field, value in (
                ("read_only", permission),
                ("sandbox_mode", sandbox_mode),
                ("approval_policy", approval),
                ("network_access", network),
                ("model", model or state.get("model")),
            ):
                if state.get(field) != value:
                    if value is None and field != "read_only":
                        state.pop(field, None)
                    else:
                        state[field] = value
                    changed = True
            if changed:
                publish({k: v for k, v in state.items() if not k.startswith("_") and k != "history"})
        return None
    event_kind = payload.get("type") if kind in {"event_msg", "response_item"} else kind
    event_kind = str(event_kind or "")
    status, task, detail, tool_name = None, "", "", ""
    if event_kind == "task_started":
        turn = payload.get("turn_id")
        if turn and turn == meta.get("turn_id"):
            return None
        meta.pop("read_only", None)
        meta.pop("sandbox_mode", None)
        meta.pop("approval_policy", None)
        meta.pop("network_access", None)
        meta["turn_id"] = turn
        meta["turns"] += 1
        status = "thinking"
        task = "Working on current turn"
    elif event_kind in {"error", "task_failed", "turn_aborted"}:
        status, task = "error", "Turn failed or interrupted"
    elif event_kind == "task_complete":
        status, task = "done", "Turn completed"
    elif event_kind == "user_message":
        message = payload.get("message")
        task = message if isinstance(message, str) else "User message received"
        status = "thinking"
    elif event_kind in {"custom_tool_call", "function_call"}:
        status = "tool"
        candidate = payload.get("name") or payload.get("tool")
        if isinstance(candidate, str):
            tool_name = candidate
        task = "Using a tool"
    elif event_kind.endswith("_output") or event_kind in {"item_completed", "raw_response_completed"}:
        status = "thinking"
        task = "Processing tool result"
    else:
        return None
    index_path = session_index_for(path)
    if index_path:
        runtime_index_paths[meta["thread"]] = str(index_path)
    event_out = {
        "runtime_id": meta["thread"],
        "parent_thread_id": meta.get("parent"),
        "is_subagent": bool(meta.get("is_subagent", False)),
        "read_only": meta.get("read_only"),
        "_canonical_workspace": str(root),
        "workspace": str(root),
        "status": status,
        "current_task": task,
        "turn_count": meta["turns"],
        "detail": detail,
        "tool_name": tool_name,
        "agent_nickname": meta.get("agent_nickname", ""),
        "agent_role": meta.get("agent_role", ""),
        "ts": record.get("timestamp") or now(),
    }
    for field in ("sandbox_mode", "approval_policy", "network_access", "model", "session_source"):
        if field in meta and meta[field] is not None:
            event_out[field] = meta[field]
    return event_out
