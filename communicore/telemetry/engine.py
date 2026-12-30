from __future__ import annotations

import hashlib
import io
import os
import json
import re
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from communicore.redaction import redact
from .prompt_profile import infer_profile
from .session_titles import SessionTitles, session_index_for


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _workspace(raw: dict) -> tuple[str, str]:
    value = str(raw.get("workspace") or raw.get("cwd") or "unknown")
    digest = hashlib.sha256(os.path.normcase(value).encode("utf-8", "replace")).hexdigest()[:16]
    label = Path(value.rstrip("/\\")).name or "workspace"
    return f"{label} · {digest}", digest


def workspace_label(path: str | Path) -> str:
    """Return the same public workspace label used in telemetry events."""
    return _workspace({"workspace": str(path)})[0]


def _match_key(value) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _as_values(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if isinstance(item, (str, int, float))]
    return []


def _safe_metadata(value, redact_env: bool, redact_paths: bool) -> str:
    if not isinstance(value, str):
        return ""
    return redact(value.strip(), redact_env=redact_env, redact_paths=redact_paths, max_chars=80)


_ALLOWED_SANDBOX_MODES = frozenset({
    "read-only", "workspace-write", "danger-full-access", "external-sandbox", "restricted",
})
_ALLOWED_APPROVAL_POLICIES = frozenset({
    "on-request", "on-failure", "untrusted", "never",
})
_SOURCE_LABELS = {
    "cli": "CLI",
    "vscode": "VS Code",
    "vs code": "VS Code",
    "intellij": "IntelliJ",
    "exec": "Headless",
    "headless": "Headless",
    "subagent": "Subagent",
    "thread_spawn": "Subagent",
}
_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,64}$")


def _turn_sandbox_mode(payload: dict) -> str | None:
    policy = payload.get("sandbox_policy")
    mode = policy.get("type") if isinstance(policy, dict) else None
    if isinstance(mode, str):
        cleaned = mode.strip().casefold()
        if cleaned in _ALLOWED_SANDBOX_MODES:
            return cleaned
    return None


def _turn_approval_policy(payload: dict) -> str | None:
    value = payload.get("approval_policy")
    if isinstance(value, str):
        cleaned = value.strip().casefold()
        if cleaned in _ALLOWED_APPROVAL_POLICIES:
            return cleaned
    return None


def _turn_network_access(payload: dict) -> bool | None:
    policy = payload.get("sandbox_policy")
    value = policy.get("network_access") if isinstance(policy, dict) else None
    return value if isinstance(value, bool) else None


def _safe_model(value) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if _MODEL_ID_RE.fullmatch(cleaned) and redact(cleaned) == cleaned:
        return cleaned
    return None


def _safe_source(value) -> str | None:
    if isinstance(value, str):
        return _SOURCE_LABELS.get(value.strip().casefold())
    if isinstance(value, dict):
        for key in ("subagent", "thread_spawn", "intellij", "vscode", "cli", "exec"):
            if key in value:
                return _SOURCE_LABELS.get(key)
    return None


def _turn_read_only(payload: dict) -> bool | None:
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


def _is_subagent(raw: dict) -> bool:
    if isinstance(raw.get("is_subagent"), bool):
        return raw["is_subagent"]
    if raw.get("parent_thread_id"):
        return True
    source = raw.get("source")
    return isinstance(source, dict) and ("subagent" in source or "thread_spawn" in source)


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
        self._projects: dict[Path, list[str]] = {}
        self._personas: dict[Path, list[dict]] = {}
        self._projects_configured = False
        self._session_titles = SessionTitles()
        self._runtime_index_paths: dict[str, str] = {}

    def configure_projects(
        self,
        projects: dict[Path, list[str]],
        personas: dict[Path, list[dict]] | None = None,
    ) -> None:
        """Set workspace-scoped roster IDs and persona matching metadata."""
        normalized = {Path(root).expanduser().resolve(): list(ids) for root, ids in projects.items()}
        self._projects = normalized
        self._personas = {
            Path(root).expanduser().resolve(): [item for item in items if isinstance(item, dict)]
            for root, items in (personas or {}).items()
        }
        self._projects_configured = True
        for project, items in self._personas.items():
            if not any("theme" in item for item in items):
                continue
            legacy: dict[str, str] = {}
            collisions: set[str] = set()
            for item in items:
                old_id, new_id = item.get("legacy_id"), item.get("id")
                if isinstance(old_id, str) and isinstance(new_id, str):
                    if old_id in legacy and legacy[old_id] != new_id:
                        collisions.add(old_id)
                    legacy[old_id] = new_id
            for old_id in collisions:
                legacy.pop(old_id, None)
            self.bindings.migrate(workspace_label(project).rsplit(" · ", 1)[-1], legacy, set(normalized[project]),
                                  inherited=any(item.get("_inherited_roster") for item in items))
        # Drop states for projects removed from monitoring and update allowed roots.
        allowed = set(normalized)
        self._states = {
            key: state for key, state in self._states.items()
            if any(state.get("_canonical_workspace") == str(root) for root in allowed)
        }
        active_by_scope: dict[str, set[str]] = {}
        for (_, runtime), state in self._states.items():
            if state.get("status") != "stale" or not state.get("is_subagent"):
                active_by_scope.setdefault(state.get("_scope", ""), set()).add(runtime)
        for state in list(self._states.values()):
            if (state["workspace"], state["runtime_id"]) not in self._states:
                continue
            project = Path(state.get("_canonical_workspace", ""))
            ids = normalized.get(project, [])
            if not ids:
                continue
            library_mode = any("theme" in item for item in self._personas.get(project, []))
            manual = self.bindings.is_manual(state.get("_scope", ""), state["runtime_id"])
            saved = self.bindings.current(state.get("_scope", ""), state["runtime_id"])
            if saved:
                state["agent_id"] = saved
            if library_mode and manual and state.get("agent_id") in ids:
                continue
            if library_mode:
                if saved in ids:
                    continue
                self.reset_binding(state["workspace"], state["runtime_id"])
                continue
            elif state.get("agent_id") not in ids:
                preferred = self._preferred_agent(
                    state.get("agent_nickname", ""), state.get("agent_role", ""), project, ids,
                    state.get("runtime_id", ""), state.get("_session_index_path"), state.get("thread_title"),
                )
                state["agent_id"] = self.bindings.assign(
                    state.get("_scope", ""), state["runtime_id"], ids,
                    active_runtime_ids=active_by_scope.get(state.get("_scope", ""), set()),
                    preferred_agent_id=preferred,
                )
            else:
                continue
            state["ts"] = _now()
            updated = {key: value for key, value in state.items()
                       if not key.startswith("_") and key != "history"}
            state["history"].append(dict(updated))
            self.publish(dict(updated))
        self.refresh_title_matches()

    def _project_for(self, path: Path) -> Path | None:
        roots = self._projects if self._projects_configured else {
            Path(root).expanduser().resolve(): self.ids
            for root in getattr(self.config, "workspaces", [])
        }
        matches = [root for root in roots if path == root or root in path.parents]
        return max(matches, key=lambda item: len(item.parts)) if matches else None

    def _preferred_agent(
        self, nickname: str, role: str, project: Path, ids: list[str],
        runtime_id: str = "", index_path: str | None = None, thread_title: str | None = None,
    ) -> str | None:
        personas = {str(item.get("id")): item for item in self._personas.get(project, []) if item.get("id")}
        if any("theme" in item for item in personas.values()):
            return self._library_target(nickname, project, ids, runtime_id, index_path, thread_title)[0]
        indexed_title = None
        if not nickname and runtime_id:
            titles = {
                title for agent_id in ids
                for title in [personas.get(agent_id, {}).get("name"),
                              *_as_values(personas.get(agent_id, {}).get("match_thread_titles"))]
                if title
            }
            candidate_indexes = [Path(index_path)] if index_path else []
            if not candidate_indexes:
                candidate_indexes = [
                    index for configured in getattr(self.config, "codex_paths", [])
                    if (index := session_index_for(configured)) is not None
                ]
            for index in candidate_indexes:
                indexed_title = self._session_titles.matching_title(index, runtime_id, titles)
                if indexed_title:
                    nickname = indexed_title
                    break
        if nickname:
            key = _match_key(nickname)
            matches = []
            for agent_id in ids:
                persona = personas.get(agent_id, {})
                names = [persona.get("name"), *_as_values(persona.get("match_nicknames"))]
                if indexed_title:
                    names.extend(_as_values(persona.get("match_thread_titles")))
                if key and key in {_match_key(value) for value in names if value}:
                    matches.append(agent_id)
            if len(matches) == 1:
                return matches[0]
        if role:
            key = _match_key(role)
            matches = []
            for agent_id in ids:
                persona = personas.get(agent_id, {})
                roles = [
                    *_as_values(persona.get("role_tags")),
                    *_as_values(persona.get("match_roles")),
                ]
                if key and key in {_match_key(value) for value in roles}:
                    matches.append(agent_id)
            if len(matches) == 1:
                return matches[0]
        return None

    def _library_target(
        self, nickname: str, project: Path, ids: list[str], runtime_id: str = "",
        index_path: str | None = None, thread_title: str | None = None,
    ) -> tuple[str | None, bool]:
        personas = {str(item["id"]): item for item in self._personas.get(project, [])
                    if item.get("id") in ids}
        labels = [nickname, thread_title]
        candidate_titles = {
            value
            for persona in personas.values()
            for value in [persona.get("name"), *_as_values(persona.get("team_aliases"))]
            if isinstance(value, str) and value
        }
        if runtime_id:
            candidate_indexes = [Path(index_path)] if index_path else []
            if not candidate_indexes:
                candidate_indexes = [
                    index for configured in getattr(self.config, "codex_paths", [])
                    if (index := session_index_for(configured)) is not None
                ]
            for index in candidate_indexes:
                title = self._session_titles.matching_title(index, runtime_id, candidate_titles)
                if title:
                    labels.append(title)
                    break
        keys = {_match_key(value) for value in labels if _match_key(value)}
        if not keys:
            return None, False
        team_matches = {
            agent_id for agent_id, persona in personas.items()
            if keys & {_match_key(value) for value in _as_values(persona.get("team_aliases"))}
        }
        if len(team_matches) == 1:
            return next(iter(team_matches)), False
        if len(team_matches) > 1:
            return None, True
        named_matches = {
            agent_id for agent_id, persona in personas.items()
            if _match_key(persona.get("name")) in keys
        }
        if len(named_matches) == 1:
            return next(iter(named_matches)), False
        return None, len(named_matches) > 1

    def _normalize(self, raw: dict, *, source_workspace: str | None = None) -> dict | None:
        if not isinstance(raw, dict):
            return None
        runtime = str(raw.get("runtime_id") or raw.get("thread_id") or raw.get("codex_thread_id") or raw.get("subagent_id") or "").strip()
        if (not runtime or len(runtime) > 160 or runtime in {".", ".."}
                or not all(c.isalnum() or c in "-_." for c in runtime) or redact(runtime) != runtime):
            return None
        raw_workspace = str(source_workspace or raw.get("workspace") or raw.get("cwd") or "")
        candidate = Path(raw_workspace).expanduser()
        try:
            resolved = candidate.resolve()
        except (OSError, RuntimeError):
            return None
        roots = self._projects if self._projects_configured else {
            Path(p).expanduser().resolve(): self.ids for p in getattr(self.config, "workspaces", [])
        }
        if self._projects_configured and not roots:
            return None
        if roots:
            project = self._project_for(resolved)
            if not candidate.is_absolute() or project is None:
                return None
            raw_workspace = str(project)
            ids = roots[project]
            if not ids:
                return None
        else:
            project = None
            ids = self.ids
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
        # Top-level leases remain reserved through idle/stale states. Active
        # workers also keep their leases until they become stale.
        active = {key[1] for key, state in self._states.items()
                  if state["_scope"] == scope
                  and (state.get("status") != "stale" or
                       (_is_subagent(raw) and not state.get("is_subagent")))}
        nickname = _safe_metadata(raw.get("agent_nickname") or raw.get("agentNickname"),
                                  getattr(self.config, "redact_env", True),
                                  getattr(self.config, "redact_paths", True))
        role = _safe_metadata(raw.get("agent_role") or raw.get("agentRole"),
                              getattr(self.config, "redact_env", True),
                              getattr(self.config, "redact_paths", True))
        raw_title = raw.get("thread_title")
        thread_title = (
            redact(" ".join(raw_title.split()), max_chars=100)
            if isinstance(raw_title, str) else None
        )
        index_path = self._runtime_index_paths.get(runtime)
        library_mode = project is not None and any(
            "theme" in persona for persona in self._personas.get(project, [])
        )
        ambiguous = False
        if library_mode:
            preferred, ambiguous = self._library_target(
                nickname, project, ids, runtime, index_path, thread_title,
            )
            holder = self.bindings.holder(scope, preferred) if preferred else None
            if holder and holder != runtime and (holder in active or self.bindings.is_manual(scope, holder)):
                ambiguous = True
        else:
            preferred = self._preferred_agent(nickname, role, project, ids, runtime, index_path) if project else None
        try:
            agent = self.bindings.assign(
                scope, runtime, ids, active_runtime_ids=active, preferred_agent_id=preferred,
                force_generic=library_mode and (ambiguous or not preferred)
            )
        except TypeError:
            # Keep lightweight third-party binding adapters compatible.
            agent = self.bindings.assign(scope, runtime, ids, active_runtime_ids=active)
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
        if nickname:
            event["agent_nickname"] = nickname
        if role:
            event["agent_role"] = role
        # Keep the tool's name separate from its arguments and output. This is
        # useful as evidence of recent work, but does not imply a capability.
        tool_name = raw.get("tool_name") or raw.get("tool")
        if status == "tool" and isinstance(tool_name, str) and len(tool_name) <= 80:
            tool_name = redact(tool_name.strip(), redact_env=getattr(self.config, "redact_env", True),
                               redact_paths=getattr(self.config, "redact_paths", True), max_chars=80)
            if tool_name and all(c.isalnum() or c in "-_." for c in tool_name):
                event["tool"] = tool_name
                if task == "Using a tool":
                    event["current_task"] = "Using " + tool_name
        event["is_subagent"] = _is_subagent(raw)
        if isinstance(raw.get("ide_open"), bool):
            event["ide_open"] = raw["ide_open"]
        if isinstance(raw.get("thread_title"), str):
            event["thread_title"] = thread_title
        if library_mode and self.bindings.needs_review(scope, runtime):
            event["review_assignment"] = True
        if ambiguous and agent not in ids:
            event["ambiguous"] = True
        permission = raw.get("read_only")
        event["read_only"] = permission if status != "stale" and isinstance(permission, bool) else None
        if status != "stale":
            sandbox_mode = raw.get("sandbox_mode")
            if isinstance(sandbox_mode, str) and sandbox_mode.strip().casefold() in _ALLOWED_SANDBOX_MODES:
                event["sandbox_mode"] = sandbox_mode.strip().casefold()
            approval = raw.get("approval_policy")
            if isinstance(approval, str) and approval.strip().casefold() in _ALLOWED_APPROVAL_POLICIES:
                event["approval_policy"] = approval.strip().casefold()
            if isinstance(raw.get("network_access"), bool):
                event["network_access"] = raw["network_access"]
        model = _safe_model(raw.get("model"))
        if model:
            event["model"] = model
        source = _safe_source(raw.get("session_source"))
        if source:
            event["session_source"] = source
        detail = raw.get("detail") or raw.get("event") or ""
        detail = redact(detail, redact_env=getattr(self.config, "redact_env", True), redact_paths=getattr(self.config, "redact_paths", True), max_chars=400)
        if detail:
            event["detail"] = detail
        return event

    def ingest(self, raw: dict, *, prompt_profile=None) -> dict | None:
        event = self._normalize(raw)
        if event is None:
            return None
        key = (event["workspace"], event["runtime_id"])
        old = self._states.get(key)
        if prompt_profile:
            event["prompt_profile"] = prompt_profile
        if old:
            for field in ("thread_title", "ide_open", "prompt_profile"):
                if field in old and field not in event:
                    event[field] = old[field]
            for field in ("agent_nickname", "agent_role", "model", "session_source"):
                if not event.get(field) and old.get(field):
                    event[field] = old[field]
            if "is_subagent" not in raw:
                event["is_subagent"] = old.get("is_subagent", False)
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
        state["_canonical_workspace"] = str(Path(event.get("workspace_path") or
                                                   self._canonical_for_label(event["workspace"])))
        runtime_index = self._runtime_index_paths.pop(event["runtime_id"], None)
        if runtime_index:
            state["_rollout_index"] = runtime_index
            state["_session_index_path"] = runtime_index
        elif old and old.get("_rollout_index"):
            state["_rollout_index"] = state["_session_index_path"] = old["_rollout_index"]
        else:
            indexes = [
                index for configured in getattr(self.config, "codex_paths", [])
                if (index := session_index_for(configured)) is not None
            ]
            if indexes:
                state["_session_index_path"] = str(indexes[0])
        self._states[key] = state
        self.publish(dict(event))
        return dict(event)

    def _canonical_for_label(self, label: str) -> Path:
        for root in self._projects:
            if workspace_label(root) == label:
                return root
        for root in getattr(self.config, "workspaces", []):
            resolved = Path(root).expanduser().resolve()
            if workspace_label(resolved) == label:
                return resolved
        return Path()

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

    def _title_target(self, state: dict) -> str | None:
        index = state.get("_session_index_path")
        if state.get("is_subagent") or not index:
            return None
        project = Path(state["_canonical_workspace"])
        return self._preferred_agent(
            state.get("agent_nickname", ""), state.get("agent_role", ""), project,
            self._projects.get(project, []), state["runtime_id"], index,
            state.get("thread_title"),
        )

    def refresh_title_matches(self) -> None:
        """Pick up renamed conversations even when their rollouts are idle."""
        by_index: dict[str, set[str]] = {}
        for state in self._states.values():
            if state.get("_rollout_index") and not state.get("is_subagent"):
                by_index.setdefault(state["_rollout_index"], set()).add(state["runtime_id"])
        labels = {index: self._session_titles.display_titles(Path(index), ids)
                  for index, ids in by_index.items()}
        for (workspace, runtime), state in list(self._states.items()):
            index = state.get("_rollout_index")
            if index and not state.get("is_subagent"):
                title = labels[index].get(runtime) or None
                if title != state.get("thread_title"):
                    state["thread_title"] = title
                    self.publish({k: v for k, v in state.items() if not k.startswith("_") and k != "history"})
            target = self._title_target(state)
            if target and target != state["agent_id"]:
                try:
                    self.rebind(workspace, runtime, target, automatic=True)
                except ValueError:
                    # A manual binding or another top-level thread owns this portrait.
                    continue

    def rebind(self, workspace: str, runtime_id: str, agent_id: str, *, automatic=False) -> dict:
        state = self._states.get((workspace, runtime_id))
        if state is None:
            raise ValueError("runtime is not active")
        active_runtime_ids = {
            key[1] for key, candidate in self._states.items()
            if candidate["_scope"] == state["_scope"]
            and not candidate.get("is_subagent", False)
            and (state.get("is_subagent") or candidate.get("status") != "stale" or automatic)
            and (not automatic or self._title_target(candidate) == agent_id)
        }
        displaced = self.bindings.rebind(
            state["_scope"], runtime_id, agent_id,
            active_runtime_ids=active_runtime_ids,
            fallback_agent_id=state.get("agent_id"), automatic=automatic,
        )
        state["agent_id"] = agent_id
        state.pop("ambiguous", None)
        state.pop("review_assignment", None)
        event = {k: v for k, v in state.items() if not k.startswith("_") and k != "history"}
        displaced_event = None
        if displaced:
            displaced_runtime, displaced_agent = displaced
            displaced_state = self._states.get((workspace, displaced_runtime))
            if displaced_state is not None and displaced_agent:
                displaced_state["agent_id"] = displaced_agent
                displaced_event = {
                    k: v for k, v in displaced_state.items() if not k.startswith("_") and k != "history"
                }
            elif displaced_state is not None:
                # No prior lease to preserve. Keep old display cards from blocking available choices.
                self._states.pop((workspace, displaced_runtime), None)
        self.publish(dict(event))
        if displaced_event:
            self.publish(displaced_event)
        return event

    def reset_binding(self, workspace: str, runtime_id: str) -> dict:
        """Remove a manual assignment and run the current library matching rules again."""
        state = self._states.get((workspace, runtime_id))
        if state is None:
            raise ValueError("runtime is not active")
        previous = (state["agent_id"], state.get("ambiguous"))
        self.bindings.clear_binding(state["_scope"], runtime_id)
        project = Path(state["_canonical_workspace"])
        ids = self._projects.get(project, self.ids)
        target, ambiguous = self._library_target(
            state.get("agent_nickname", ""), project, ids, runtime_id,
            state.get("_session_index_path"), state.get("thread_title"),
        ) if any("theme" in item for item in self._personas.get(project, [])) else (
            self._preferred_agent(
                state.get("agent_nickname", ""), state.get("agent_role", ""), project,
                ids, runtime_id, state.get("_session_index_path"), state.get("thread_title"),
            ),
            False,
        )
        active = {
            key[1] for key, candidate in self._states.items()
            if candidate["_scope"] == state["_scope"]
            and (candidate.get("status") != "stale" or candidate.get("is_subagent"))
        }
        holder = self.bindings.holder(state["_scope"], target) if target else None
        if holder and holder != runtime_id and (holder in active or self.bindings.is_manual(state["_scope"], holder)):
            ambiguous = True
        agent_id = self.bindings.assign(
            state["_scope"], runtime_id, ids,
            active_runtime_ids=active, preferred_agent_id=target,
            force_generic=ambiguous or not target,
        )
        if holder and holder != runtime_id and agent_id == target:
            # Reclaiming an inactive lease also retires its stale dashboard card.
            self._states.pop((workspace, holder), None)
        state["agent_id"] = agent_id
        if ambiguous:
            state["ambiguous"] = True
        else:
            state.pop("ambiguous", None)
        state.pop("review_assignment", None)
        event = {k: v for k, v in state.items() if not k.startswith("_") and k != "history"}
        if previous != (state["agent_id"], state.get("ambiguous")):
            state["history"].append(dict(event))
            self.publish(dict(event))
        return event

    def reap(self) -> None:
        timeout = max(1, float(getattr(self.config, "stale_timeout", 120)))
        for state in self._states.values():
            if state["status"] != "stale" and time.monotonic() - state["_heartbeat"] > timeout:
                state["status"] = "stale"
                state["read_only"] = None
                for field in ("sandbox_mode", "approval_policy", "network_access"):
                    state.pop(field, None)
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

    def poll(self, paths=None, *, refresh_titles=True) -> int:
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
                                self._read_session_header(path, stream)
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
                        self._read_session_header(path, stream)
                    stream.seek(offset)
                    while stream.tell() - offset < 2**20:
                        start = stream.tell()
                        line = stream.readline(2**20 + 1)
                        if len(line) > 2**20:
                            # A skipped record may be the original prompt. Do not
                            # infer an assignment from a later message.
                            self._sessions.get(path, {}).setdefault("prompt_profile", {})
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
        if refresh_titles:
            self.refresh_title_matches()
        return count

    def read_batch(self, paths) -> list[dict]:
        """Read newly appended JSONL bytes off the event loop without mutating Engine state."""
        stale_cutoff = time.time() - max(3600, self.config.stale_timeout)
        snapshot = {
            path: (self._files.get(path), path in self._sessions)
            for path in paths
        }
        return self._read_batch_io(snapshot, stale_cutoff)

    @staticmethod
    def _read_batch_io(snapshot: dict[Path, tuple[tuple[object, int] | None, bool]], stale_cutoff: float) -> list[dict]:
        """Pure filesystem reader safe to execute inside asyncio.to_thread."""
        results: list[dict] = []
        for path, (previous, has_session) in snapshot.items():
            try:
                stat = path.stat()
                dev_ino = (stat.st_dev, stat.st_ino)
                initial = previous is None or previous[0] != dev_ino or stat.st_size < previous[1]
                if initial:
                    if stat.st_mtime < stale_cutoff:
                        offset = stat.st_size
                    else:
                        offset = max(0, stat.st_size - 256 * 1024)
                else:
                    offset = previous[1]
                if offset == stat.st_size and not (initial and offset):
                    results.append({
                        "path": path, "dev_ino": dev_ino, "initial": initial,
                        "offset": offset, "end_offset": offset, "header": None,
                        "tail": None, "skip_prev": False, "lines": [],
                    })
                    continue
                header: bytes | None = None
                tail: bytes | None = None
                tail_truncated = False
                skip_prev = False
                lines: list[bytes] = []
                end_offset = offset
                with path.open("rb") as stream:
                    need_header = (initial and offset and offset != stat.st_size) or (offset and not has_session and offset != stat.st_size)
                    if need_header:
                        first_line = stream.readline(2**20 + 1)
                        header_rest = stream.read(256 * 1024)
                        header = first_line + header_rest
                        header_end = len(first_line)
                        tail_limit = offset if offset else stat.st_size
                        scan_start = max(header_end, tail_limit - 512 * 1024)
                        if scan_start < tail_limit:
                            tail_truncated = scan_start > header_end
                            stream.seek(scan_start)
                            tail = stream.read(tail_limit - scan_start)
                    if initial and offset:
                        stream.seek(offset - 1)
                        skip_prev = stream.read(1) != b"\n"
                    if offset != stat.st_size:
                        stream.seek(offset)
                        while stream.tell() - offset < 2**20:
                            start = stream.tell()
                            line = stream.readline(2**20 + 1)
                            lines.append(line)
                            if not line.endswith(b"\n"):
                                if len(line) <= 2**20:
                                    stream.seek(start)
                                break
                        end_offset = stream.tell()
                results.append({
                    "path": path, "dev_ino": dev_ino, "initial": initial,
                    "offset": offset, "end_offset": end_offset, "header": header,
                    "tail": tail, "skip_prev": skip_prev, "lines": lines,
                    "tail_truncated": tail_truncated,
                })
            except OSError:
                continue
        return results

    def apply_batch(self, batch: list[dict], *, refresh_titles: bool = False) -> int:
        """Apply a read_batch result on the event loop."""
        count = 0
        for item in batch:
            path: Path = item["path"]
            if item["initial"]:
                self._sessions.pop(path, None)
                self._skip_partial.discard(path)
                if item["skip_prev"]:
                    self._skip_partial.add(path)
            header: bytes | None = item.get("header")
            if header is not None and path not in self._sessions:
                header_stream = io.BytesIO(header)
                self._parse_line(path, header_stream.readline(2**20 + 1), metadata_only=True)
                meta = self._sessions.get(path)
                if meta and meta.get("cwd"):
                    cwd = Path(meta["cwd"])
                    if cwd.is_absolute() and self._project_for(cwd.resolve()) is not None:
                        header_end = header_stream.tell()
                        limit = header_end + 256 * 1024
                        while header_stream.tell() < limit:
                            line = header_stream.readline(limit - header_stream.tell())
                            if not line or not line.endswith(b"\n"):
                                break
                            try:
                                record = json.loads(line)
                            except (ValueError, RecursionError):
                                break
                            if not isinstance(record, dict) or record.get("type") == "session_meta":
                                break
                            if self._oversized_prompt(record, line):
                                break
                            self._capture_prompt(meta, record)
                            if "prompt_profile" in meta:
                                break
                        meta.setdefault("prompt_profile", {})
                        tail: bytes | None = item.get("tail")
                        if tail:
                            tail_stream = io.BytesIO(tail)
                            start_offset = 1 if item.get("tail_truncated") else 0
                            self._recover_latest_turn_context(tail_stream, start_offset, meta)
            for line in item["lines"]:
                if len(line) > 2**20:
                    self._sessions.get(path, {}).setdefault("prompt_profile", {})
                if not line.endswith(b"\n"):
                    if len(line) > 2**20:
                        self._skip_partial.add(path)
                    break
                if path in self._skip_partial:
                    self._skip_partial.remove(path)
                    continue
                count += self._parse_line(path, line)
            self._files[path] = (item["dev_ino"], item["end_offset"])
        if refresh_titles:
            self.refresh_title_matches()
        return count

    def _read_session_header(self, path, stream):
        """Recover first-prompt labels and latest turn_context capabilities before tailing."""
        self._parse_line(path, stream.readline(2**20 + 1), metadata_only=True)
        meta = self._sessions.get(path)
        if not meta or not meta.get("cwd"):
            return
        cwd = Path(meta["cwd"])
        if not cwd.is_absolute() or self._project_for(cwd.resolve()) is None:
            return
        header_end = stream.tell()
        limit = header_end + 256 * 1024
        while stream.tell() < limit:
            line = stream.readline(limit - stream.tell())
            if not line.endswith(b"\n"):
                break
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                break
            if not isinstance(record, dict) or record.get("type") == "session_meta":
                break
            if self._oversized_prompt(record, line):
                break
            self._capture_prompt(meta, record)
            if "prompt_profile" in meta:
                break
        # A later message in the tail cannot establish the original assignment.
        meta.setdefault("prompt_profile", {})
        self._recover_latest_turn_context(stream, header_end, meta)

    @staticmethod
    def _recover_latest_turn_context(stream, start_offset: int, meta: dict) -> None:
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
            meta["read_only"] = _turn_read_only(last_context)
            sandbox = _turn_sandbox_mode(last_context)
            if sandbox is not None:
                meta["sandbox_mode"] = sandbox
            approval = _turn_approval_policy(last_context)
            if approval is not None:
                meta["approval_policy"] = approval
            network = _turn_network_access(last_context)
            if network is not None:
                meta["network_access"] = network
            model = _safe_model(last_context.get("model"))
            if model is not None:
                meta["model"] = model
            if last_turn_id:
                meta["turn_id"] = last_turn_id

    @staticmethod
    def _oversized_prompt(record, line):
        payload = record.get("payload")
        return (len(line) > 65536 and record.get("type") == "event_msg"
                and isinstance(payload, dict) and payload.get("type") == "user_message")

    @staticmethod
    def _capture_prompt(meta, record):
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
            if metadata_only:
                return 0
            if len(line) > 65536 and raw.get("type") != "turn_context":
                if self._oversized_prompt(raw, line):
                    self._sessions.get(path, {}).setdefault("prompt_profile", {})
                return 0
            profile = None
            if "runtime_id" in raw and "workspace" in raw and "status" in raw:
                event = {k: raw[k] for k in ("runtime_id", "workspace", "status", "current_task",
                                             "turn_count", "ts", "tool_name", "tool", "read_only", "ide_open",
                                             "is_subagent", "thread_title") if k in raw}
            else:
                event = self._decode_rollout(path, raw)
                profile = self._sessions.get(path, {}).get("prompt_profile")
            return int(bool(event and self.ingest(event, prompt_profile=profile)))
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
            # Codex session_meta includes these for AgentControl-spawned
            # subagents. Some rollout versions place them under source.thread_spawn.
            source = payload.get("source")
            subagent_source = source.get("subagent") if isinstance(source, dict) else None
            spawn = subagent_source.get("thread_spawn") if isinstance(subagent_source, dict) else None
            if not isinstance(spawn, dict) and isinstance(source, dict):
                spawn = source.get("thread_spawn")
            spawn = spawn if isinstance(spawn, dict) else {}
            meta["is_subagent"] = bool(payload.get("parent_thread_id") or
                                       (isinstance(source, dict) and
                                        ("subagent" in source or "thread_spawn" in source)))
            nickname = payload.get("agent_nickname") or payload.get("agentNickname")
            role = payload.get("agent_role") or payload.get("agentRole")
            meta["agent_nickname"] = str(nickname or spawn.get("agent_nickname") or spawn.get("agentNickname") or "")
            meta["agent_role"] = str(role or spawn.get("agent_role") or spawn.get("agentRole") or "")
            session_source = _safe_source(source)
            if session_source:
                meta["session_source"] = session_source
            model = _safe_model(payload.get("model"))
            if model:
                meta["model"] = model
            meta["turns"] = int(meta.get("turns", 0))
            return None
        if not meta.get("thread") or not meta.get("cwd"):
            return None
        # Resolve selected root before interpreting any event payload text.
        location = Path(meta["cwd"]).expanduser()
        if not location.is_absolute():
            return None
        cwd = location.resolve()
        project = self._project_for(cwd)
        if project is None:
            return None
        root = project
        self._capture_prompt(meta, record)
        if kind == "turn_context":
            # Permission changes do not count as activity or extend the heartbeat.
            turn = payload.get("turn_id")
            if turn and meta.get("turn_id") and turn != meta["turn_id"]:
                return None
            permission = _turn_read_only(payload)
            sandbox_mode = _turn_sandbox_mode(payload)
            approval = _turn_approval_policy(payload)
            network = _turn_network_access(payload)
            model = _safe_model(payload.get("model"))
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
            state = self._states.get((workspace_label(root), meta["thread"]))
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
                    self.publish({k: v for k, v in state.items() if not k.startswith("_") and k != "history"})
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
            candidate = payload.get("name") or payload.get("tool")
            if isinstance(candidate, str):
                tool_name = candidate
            task = "Using a tool"
        elif event_kind.endswith("_output") or event_kind in {"item_completed", "raw_response_completed"}:
            # Output bodies, model text, and reasoning are intentionally discarded.
            status = "thinking"
            task = "Processing tool result"
        else:
            return None
        index_path = session_index_for(path)
        if index_path:
            self._runtime_index_paths[meta["thread"]] = str(index_path)
        event_out = {"runtime_id": meta["thread"], "parent_thread_id": meta.get("parent"),
                "is_subagent": bool(meta.get("is_subagent", False)),
                "read_only": meta.get("read_only"),
                "_canonical_workspace": str(root), "workspace": str(root), "status": status,
                "current_task": task, "turn_count": meta["turns"], "detail": detail,
                "tool_name": tool_name,
                "agent_nickname": meta.get("agent_nickname", ""),
                "agent_role": meta.get("agent_role", ""),
                "ts": record.get("timestamp") or _now()}
        for field in ("sandbox_mode", "approval_policy", "network_access", "model", "session_source"):
            if field in meta and meta[field] is not None:
                event_out[field] = meta[field]
        return event_out
