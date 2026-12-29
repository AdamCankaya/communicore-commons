from types import SimpleNamespace

from communicore.bindings import Bindings
from communicore.telemetry.engine import Engine, workspace_label
from communicore.telemetry.session_titles import SessionTitles, session_index_for
import json


def make_engine(tmp_path, projects):
    config = SimpleNamespace(
        workspaces=list(projects), stale_timeout=30, history_cap=20,
        redact_paths=True, redact_env=True,
    )
    bindings = Bindings(tmp_path / "bindings.sqlite")
    engine = Engine(config, bindings, ["01", "02", "03"])
    engine.configure_projects(
        {root: ["01", "02", "03"] for root in projects},
        {
            root: [
                {"id": "01", "name": "Skipper", "role_tags": ["coordination"]},
                {"id": "02", "name": "Nova", "role_tags": ["architecture", "systems"]},
                {"id": "03", "name": "Sprout", "role_tags": ["analysis", "research"],
                 "match_nicknames": ["Fern"]},
            ]
            for root in projects
        },
    )
    return engine, bindings


def test_workspace_label_is_stable_and_project_matching_is_scoped(tmp_path):
    alpha, beta = tmp_path / "alpha", tmp_path / "beta"
    alpha.mkdir()
    beta.mkdir()
    engine, bindings = make_engine(tmp_path, [alpha, beta])

    first = engine.ingest({
        "runtime_id": "a1", "workspace": str(alpha), "status": "thinking",
        "agent_nickname": "Skipper",
    })
    second = engine.ingest({
        "runtime_id": "b1", "workspace": str(beta), "status": "thinking",
        "agent_role": "analysis",
    })

    assert first["agent_id"] == "01"
    assert second["agent_id"] == "03"
    assert first["workspace"] == workspace_label(alpha)
    assert bindings.assign(workspace_label(alpha).rsplit(" · ", 1)[1], "a1", ["01", "02"]) == "01"
    assert bindings.assign(workspace_label(beta).rsplit(" · ", 1)[1], "b1", ["01", "02", "03"]) == "03"
    bindings.close()


def test_sticky_binding_wins_over_later_nickname_match(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    first = engine.ingest({
        "runtime_id": "same-runtime", "workspace": str(root), "status": "thinking",
        "agent_role": "analysis",
    })
    later = engine.ingest({
        "runtime_id": "same-runtime", "workspace": str(root), "status": "tool",
        "agent_nickname": "Skipper",
    })
    assert first["agent_id"] == later["agent_id"] == "03"
    bindings.close()


def test_agentcontrol_rollout_metadata_exposes_safe_nickname_and_role(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    path = root / "rollout.jsonl"
    assert engine._decode_rollout(path, {
        "type": "session_meta",
        "payload": {
            "id": "subagent-1", "cwd": str(root),
            "source": {"subagent": {"thread_spawn": {
                "agent_nickname": "Fern", "agent_role": "analysis",
            }}},
        },
    }) is None
    event = engine._decode_rollout(path, {
        "type": "event_msg", "payload": {"type": "task_started"},
    })
    assert event["agent_nickname"] == "Fern"
    assert event["agent_role"] == "analysis"
    live = engine.ingest(event)
    assert live["agent_id"] == "03"
    assert live["agent_nickname"] == "Fern"
    assert live["agent_role"] == "analysis"
    bindings.close()


def test_empty_project_configuration_fails_closed_and_removes_old_states(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    engine.ingest({"runtime_id": "a", "workspace": str(root), "status": "thinking"})
    engine.configure_projects({})
    assert engine.snapshot() == []
    assert engine.ingest({"runtime_id": "b", "workspace": str(root), "status": "thinking"}) is None
    bindings.close()


def test_roster_change_reassigns_removed_character_without_publishing_local_path(tmp_path):
    root = tmp_path / "private-project-name"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    old = engine.ingest({
        "runtime_id": "worker", "workspace": str(root), "status": "thinking",
        "agent_role": "analysis",
    })
    assert old["agent_id"] == "03"
    emitted = []
    engine.publish = emitted.append
    engine.configure_projects(
        {root: ["01", "02"]},
        {
            root: [
                {"id": "01", "name": "Skipper", "role_tags": ["coordination"]},
                {"id": "02", "name": "Nova", "role_tags": ["analysis"]},
            ]
        },
    )
    current = engine.snapshot()[0]
    assert current["agent_id"] == "02"
    assert all(str(root) not in str(item) for item in emitted)
    assert all(str(root) not in str(item) for item in current["history"])
    bindings.close()


def test_subagents_yield_character_slots_and_top_level_sessions_keep_them(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    top = engine.ingest({
        "runtime_id": "parent", "workspace": str(root), "status": "thinking",
    })
    worker = engine.ingest({
        "runtime_id": "worker", "workspace": str(root), "status": "thinking",
        "source": {"subagent": "worker metadata"},
    })
    assert top["is_subagent"] is False
    assert worker["is_subagent"] is True
    assert top["agent_id"] != worker["agent_id"]

    # A new top-level agent can take a worker's slot but cannot evict a top-level lease.
    new_top = engine.ingest({
        "runtime_id": "second-parent", "workspace": str(root), "status": "thinking",
        "preferred_agent_id": worker["agent_id"],
    })
    assert new_top["is_subagent"] is False
    assert new_top["agent_id"] != top["agent_id"]
    assert next(row for row in engine.snapshot() if row["runtime_id"] == "parent")["agent_id"] == top["agent_id"]
    bindings.close()


def test_manual_rebind_swaps_worker_and_updates_both_snapshot_rows(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    parent = engine.ingest({"runtime_id": "parent", "workspace": str(root), "status": "thinking"})
    worker = engine.ingest({
        "runtime_id": "worker", "workspace": str(root), "status": "tool",
        "parent_thread_id": "parent",
    })
    emitted = []
    engine.publish = emitted.append
    changed = engine.rebind(parent["workspace"], "parent", worker["agent_id"])
    states = {row["runtime_id"]: row for row in engine.snapshot()}
    assert changed["agent_id"] == worker["agent_id"]
    assert states["worker"]["agent_id"] == parent["agent_id"]
    assert [event["runtime_id"] for event in emitted] == ["parent", "worker"]
    bindings.close()


def test_manual_rebind_rejects_nonstale_top_level_holder(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine, bindings = make_engine(tmp_path, [root])
    first = engine.ingest({"runtime_id": "parent-a", "workspace": str(root), "status": "thinking"})
    second = engine.ingest({"runtime_id": "parent-b", "workspace": str(root), "status": "thinking"})
    try:
        engine.rebind(first["workspace"], "parent-a", second["agent_id"])
    except ValueError as error:
        assert "active runtime" in str(error)
    else:
        raise AssertionError("manual assignment displaced an active top-level runtime")
    bindings.close()


def test_thread_title_matches_only_latest_opted_in_title_and_stays_private(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    codex_home = tmp_path / "codex"
    sessions = codex_home / "sessions"
    rollout = sessions / "2026" / "12" / "28" / "rollout-long.jsonl"
    rollout.parent.mkdir(parents=True)
    index = codex_home / "session_index.jsonl"
    wanted = "A long named thread " + "for roster matching " * 6
    rows = [
        {"id": "thread-1", "thread_name": wanted, "updated_at": "one"},
        {"id": "thread-1", "thread_name": "A later nonmatching title", "updated_at": "two"},
    ]
    index.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    assert session_index_for(rollout) == index

    titles = SessionTitles()
    assert titles.matching_title(index, "thread-1", {wanted}) is None
    with index.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"id": "thread-1", "thread_name": wanted, "updated_at": "three"}) + "\n")
    assert titles.matching_title(index, "thread-1", {wanted}) == wanted

    config = SimpleNamespace(
        workspaces=[root], codex_paths=[sessions], stale_timeout=30,
        history_cap=20, redact_paths=True, redact_env=True,
    )
    bindings = Bindings(tmp_path / "titles.sqlite")
    engine = Engine(config, bindings, ["01", "02"])
    engine.configure_projects(
        {root: ["01", "02"]},
        {root: [
            {"id": "01", "name": "Skipper", "role_tags": ["coordination"],
             "match_thread_titles": [wanted]},
            {"id": "02", "name": "Nova", "role_tags": ["architecture"]},
        ]},
    )
    event = engine.ingest({
        "runtime_id": "thread-1", "workspace": str(root), "status": "thinking",
    })
    assert event["agent_id"] == "01"
    assert wanted not in str(event)
    assert wanted not in str(engine.snapshot())
    bindings.close()
