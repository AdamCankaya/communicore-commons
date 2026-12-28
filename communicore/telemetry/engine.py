from __future__ import annotations

import hashlib
import os
import json
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from communicore.redaction import redact


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _workspace(raw: dict) -> tuple[str, str]:
    value = str(raw.get("workspace") or raw.get("cwd") or "unknown")
    digest = hashlib.sha256(os.path.normcase(value).encode("utf-8", "replace")).hexdigest()[:16]
    label = Path(value.rstrip("/\\")).name or "workspace"
    return f"{label} · {digest}", digest


def replay(path: str | Path) -> Iterator[dict]:
    """Read normalized JSONL fixture records, skipping malformed/incomplete rows."""
    with Path(path).open("r", encoding="utf-8") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(record, dict):
                yield record


class Engine:
    def __init__(self, config, bindings, ids: list[str], publish: Callable[[dict], None] | None = None):
        self.config, self.bindings = config, bindings
        self.ids = list(ids)
        self.publish = publish or (lambda event: None)
        self._states: dict[tuple[str, str], dict] = {}
        self._files: dict[Path, tuple[object, int]] = {}
        self._sessions: dict[Path, dict] = {}
        self._skip_partial: set[Path] = set()

    def _normalize(self, raw: dict, *, source_workspace: str | None = None) -> dict | None:
        if not isinstance(raw, dict):
            return None
        runtime = str(raw.get("runtime_id") or raw.get("thread_id") or raw.get("codex_thread_id") or raw.get("subagent_id") or "").strip()
        if (not runtime or len(runtime) > 160 or runtime in {".", ".."}
                or not all(c.isalnum() or c in "-_." for c in runtime) or redact(runtime) != runtime):
            return None
        raw_workspace = str(source_workspace or raw.get("workspace") or raw.get("cwd") or "")
        allowed = [Path(p).expanduser().resolve() for p in getattr(self.config, "workspaces", [])]
        if allowed:
            candidate = Path(raw_workspace).expanduser()
            try:
                resolved = candidate.resolve()
            except (OSError, RuntimeError):
                return None
            matches = [root for root in allowed if resolved == root or root in resolved.parents]
            if not candidate.is_absolute() or not matches:
                return None
            raw_workspace = str(max(matches, key=lambda p: len(p.parts)))
        canonical = raw_workspace
        label, scope = _workspace({**raw, "workspace": canonical})
        status = str(raw.get("status") or "thinking").lower()
        if status not in {"idle", "thinking", "tool", "done", "error", "stale"}:
            status = "thinking"
        task = raw.get("current_task") or raw.get("task") or raw.get("name") or ""
        task = redact(task, redact_env=getattr(self.config, "redact_env", True), redact_paths=getattr(self.config, "redact_paths", True), max_chars=240)
        try:
            turns = max(0, int(raw.get("turn_count", 0)))
        except (ValueError, TypeError):
            turns = 0
        active = {key[1] for key, state in self._states.items()
                  if state["_scope"] == scope and state["status"] != "stale"}
        agent = self.bindings.assign(scope, runtime, self.ids, active_runtime_ids=active)
        for key, state in list(self._states.items()):
            if (key[0] == label and key[1] != runtime and state["status"] == "stale"
                    and state["agent_id"] == agent):
                del self._states[key]
        try:
            stamp = datetime.fromisoformat(raw["ts"]) if "ts" in raw else None
        except (TypeError, ValueError):
            stamp = None
        event = {"agent_id": agent, "runtime_id": runtime, "workspace": label, "status": status,
                 "current_task": task, "turn_count": turns, "ts": stamp.isoformat() if stamp else _now()}
        detail = raw.get("detail") or raw.get("tool_name") or raw.get("event") or ""
        detail = redact(detail, redact_env=getattr(self.config, "redact_env", True), redact_paths=getattr(self.config, "redact_paths", True), max_chars=400)
        if detail:
            event["detail"] = detail
        return event

    def ingest(self, raw: dict) -> dict | None:
        event = self._normalize(raw)
        if event is None:
            return None
        key = (event["workspace"], event["runtime_id"])
        old = self._states.get(key)
        if old and all(event.get(k) == old.get(k) for k in (*event, "detail")):
            old["_heartbeat"] = time.monotonic()
            return event
        cap = max(1, int(getattr(self.config, "history_cap", 100)))
        history = old["history"] if old else deque(maxlen=cap)
        history.append(dict(event))
        state = dict(event)
        state["history"] = history
        state["_heartbeat"] = time.monotonic()
        state["_scope"] = event["workspace"].rsplit(" · ", 1)[1]
        self._states[key] = state
        self.publish(dict(event))
        return dict(event)

    def snapshot(self) -> list[dict]:
        return [{k: v for k, v in state.items() if not k.startswith("_")} | {"history": list(state["history"])}
                for state in self._states.values()]

    def update_ids(self, ids: list[str]) -> None:
        """Adopt a reloaded roster for future worker bindings and live state."""
        self.ids = list(ids)
        valid = set(self.ids)
        for (workspace, runtime_id), state in self._states.items():
            if state.get("agent_id") in valid:
                continue
            state["agent_id"] = self.bindings.assign(state.get("_scope", ""), runtime_id, self.ids)

    def rebind(self, workspace: str, runtime_id: str, agent_id: str) -> dict:
        state = self._states.get((workspace, runtime_id))
        if state is None:
            raise ValueError("runtime is not active")
        self.bindings.rebind(state["_scope"], runtime_id, agent_id)
        state["agent_id"] = agent_id
        event = {k: v for k, v in state.items() if not k.startswith("_") and k != "history"}
        self.publish(dict(event))
        return event

    def reap(self) -> None:
        timeout = max(1, float(getattr(self.config, "stale_timeout", 120)))
        for state in self._states.values():
            if state["status"] != "stale" and time.monotonic() - state["_heartbeat"] > timeout:
                state["status"] = "stale"
                state["ts"] = _now()
                event = {k: v for k, v in state.items() if not k.startswith("_") and k != "history"}
                state["history"].append(dict(event))
                self.publish(dict(event))

    def discover(self):
        """Collect filenames without accessing live state, safe for a background thread."""
        roots = list(getattr(self.config, "codex_paths", [])) + list(getattr(self.config, "idea_paths", []))
        paths: set[Path] = set()
        for root in roots:
            root = Path(root)
            if root.is_file() and root.suffix.lower() == ".jsonl":
                paths.add(root)
            elif root.is_dir():
                try:
                    paths.update(p for p in root.rglob("*.jsonl") if p.is_file())
                except OSError:
                    pass
        return sorted(paths)

    def poll(self, paths=None) -> int:
        """Read appended JSONL data from configured folders, handling replacement/truncation."""
        count = 0
        for path in self.discover() if paths is None else paths:
            try:
                stat = path.stat()
                previous = self._files.get(path)
                initial = previous is None or previous[0] != (stat.st_dev, stat.st_ino) or stat.st_size < previous[1]
                if initial:
                    self._sessions.pop(path, None)
                    self._skip_partial.discard(path)
                    if stat.st_mtime < time.time() - max(3600, self.config.stale_timeout):
                        # Older sessions resume from EOF, retaining only attribution metadata.
                        offset = stat.st_size
                    else:
                        offset = max(0, stat.st_size - 256 * 1024)
                    # Bound startup work and skip old historical transcript content.
                    if offset:
                        with path.open("rb") as stream:
                            if offset != stat.st_size:
                                self._parse_line(path, stream.readline(2**20 + 1), metadata_only=True)
                            stream.seek(offset - 1)
                            if stream.read(1) != b"\n":
                                self._skip_partial.add(path)
                else:
                    offset = previous[1]
                if offset == stat.st_size:
                    self._files[path] = ((stat.st_dev, stat.st_ino), offset)
                    continue
                with path.open("rb") as stream:
                    if offset and path not in self._sessions:
                        self._parse_line(path, stream.readline(2**20 + 1), metadata_only=True)
                    stream.seek(offset)
                    while stream.tell() - offset < 2**20:
                        start = stream.tell()
                        line = stream.readline(2**20 + 1)
                        if not line.endswith(b"\n"):
                            if len(line) > 2**20:
                                self._skip_partial.add(path)
                            else:
                                stream.seek(start)
                            break
                        if path in self._skip_partial:
                            self._skip_partial.remove(path)
                            continue
                        count += self._parse_line(path, line)
                    self._files[path] = ((stat.st_dev, stat.st_ino), stream.tell())
            except OSError:
                continue
        return count

    def _parse_line(self, path, line, metadata_only=False):
        if not line.endswith(b"\n") or len(line) > 2**20:
            return 0
        try:
            raw = json.loads(line)
            if not isinstance(raw, dict):
                return 0
            if raw.get("type") == "session_meta":
                self._sessions.pop(path, None)
                self._decode_rollout(path, raw)
                return 0
            if metadata_only or len(line) > 65536:
                return 0
            if "runtime_id" in raw and "workspace" in raw and "status" in raw:
                event = {k: raw[k] for k in ("runtime_id", "workspace", "status", "current_task",
                                             "turn_count", "ts", "tool_name") if k in raw}
            else:
                event = self._decode_rollout(path, raw)
            return int(bool(event and self.ingest(event)))
        except (ValueError, TypeError, RecursionError, OSError, OverflowError, AttributeError):
            return 0

    def _decode_rollout(self, path: Path, record: dict) -> dict | None:
        """Translate Codex rollout records into display-safe runtime events."""
        meta = self._sessions.setdefault(path, {})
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
            meta["turns"] = int(meta.get("turns", 0))
            return None
        if not meta.get("thread") or not meta.get("cwd"):
            return None
        # Resolve selected root before interpreting any event payload text.
        location = Path(meta["cwd"]).expanduser()
        if not location.is_absolute():
            return None
        cwd = location.resolve()
        roots = [Path(item).expanduser().resolve() for item in getattr(self.config, "workspaces", [])]
        matches = [root for root in roots if cwd == root or root in cwd.parents]
        if not matches:
            return None
        root = max(matches, key=lambda item: len(item.parts))
        event_kind = payload.get("type") if kind in {"event_msg", "response_item"} else kind
        event_kind = str(event_kind or "")
        status, task, detail = None, "", ""
        if event_kind == "task_started":
            turn = payload.get("turn_id")
            if turn and turn == meta.get("turn_id"):
                return None
            meta["turn_id"] = turn
            meta["turns"] += 1
            status = "thinking"
            # task_started has no prompt content. Keep a fixed label.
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
            detail = str(payload.get("name") or payload.get("tool") or "Tool call")
            task = "Using " + detail
        elif event_kind.endswith("_output") or event_kind in {"item_completed", "raw_response_completed"}:
            # Output bodies, model text, and reasoning are intentionally discarded.
            status = "thinking"
            task = "Processing tool result"
        else:
            return None
        return {"runtime_id": meta["thread"], "parent_thread_id": meta.get("parent"),
                "_canonical_workspace": str(root), "workspace": str(root), "status": status,
                "current_task": task, "turn_count": meta["turns"], "detail": detail,
                "ts": record.get("timestamp") or _now()}
