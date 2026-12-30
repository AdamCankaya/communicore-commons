import json
from dataclasses import replace

import pytest

from communicore import config
from communicore.api import ROOT
from communicore.bindings import Bindings
from communicore.telemetry import Engine


@pytest.fixture
def reader(tmp_path):
    settings = replace(config.load(ROOT / "config.example.toml"),
                       codex_paths=[tmp_path], workspaces=[tmp_path / "project"])
    bindings = Bindings(":memory:")
    engine = Engine(settings, bindings, ["writer", "editor"])
    yield engine
    bindings.close()


def row(**kwargs):
    return json.dumps(kwargs) + "\n"


def test_dynamic_roster_and_overflow(reader, tmp_path):
    for n in range(3):
        reader.ingest(dict(workspace=str(tmp_path / "project"), runtime_id=str(n), status="thinking"))
    assert {s["agent_id"] for s in reader.snapshot()} == {"writer", "editor", "overflow-1"}
    reader.update_ids(["new"])
    assert len({s["agent_id"] for s in reader.snapshot()}) == 3


def test_stale_reclamation_only_when_full(reader, tmp_path):
    reader.update_ids(["solo"])
    for runtime, status in [("old", "stale"), ("new", "thinking")]:
        reader.ingest(dict(workspace=str(tmp_path / "project"), runtime_id=runtime, status=status))
    state, = reader.snapshot()
    assert (state["runtime_id"], state["agent_id"]) == ("new", "solo")


def test_partial_truncate_rotate_and_stale(tmp_path, reader):
    log = tmp_path / "hooks.jsonl"
    event = dict(workspace=str(tmp_path / "project"), runtime_id="t1", status="tool")
    log.write_text(row(**event, current_task="one" * 20).rstrip())
    assert reader.poll() == 0
    with log.open("a") as stream:
        stream.write("\n")
    assert reader.poll() == 1
    assert reader.poll() == 0
    log.write_text(row(**event, current_task="two"))
    assert reader.poll() == 1
    log.rename(tmp_path / "archived")
    log.write_text(row(**event, current_task="three"))
    assert reader.poll() == 1
    assert reader.snapshot()[0]["current_task"] == "three"
    state = next(iter(reader._states.values()))
    state["_heartbeat"] -= 150
    reader.reap()
    assert reader.snapshot()[0]["status"] == "stale"
    assert reader.snapshot()[0]["history"][-1]["status"] == "stale"


def test_large_rollout_metadata_and_cross_project_rotation(tmp_path, reader):
    path = tmp_path / "rollout-test.jsonl"
    meta = row(type="session_meta", payload=dict(id="thread", cwd=str(tmp_path / "project" / "src"),
                                                 base_instructions="x" * 70000))
    prompt = row(type="event_msg", payload=dict(type="user_message", message="Fix token=sensitive"))
    path.write_text(meta + row(type="response_item", payload={"output": "x" * 300000}) + prompt)
    assert reader.poll() == 1
    state, = reader.snapshot()
    assert state["current_task"].startswith("Fix ")
    assert "sensitive" not in str(state)
    path.write_text(prompt)
    assert reader.poll() == 0
    path.write_text(row(type="session_meta", payload=dict(id="other", cwd=str(tmp_path))) + prompt)
    assert reader.poll() == 0


def test_named_thread_recovers_sprout_from_worker_and_respects_manual_mapping(reader, tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    project = tmp_path / "project"
    index = tmp_path / "session_index.jsonl"
    index.write_text(row(id="sprout-thread", thread_name="Other title"))
    roster = [{"id": "01", "name": "Skipper"}, {"id": "02", "name": "Nova"},
              {"id": "03", "name": "Sprout"}]
    reader.configure_projects({project: ["01", "02", "03"]}, {project: roster})
    paths = []
    for n, runtime in enumerate(["second", "sprout-thread", "worker", "audit"]):
        source = ["vscode", "vscode", {"subagent": {"thread_spawn": {}}}, {"subagent": "review"}][n]
        path = sessions / f"rollout-{runtime}.jsonl"
        path.write_text(row(type="session_meta", payload=dict(id=runtime, cwd=str(project), source=source))
                        + row(type="event_msg", payload=dict(type="user_message", message="Review")))
        paths.append(path)
    assert reader.poll(paths) == 4
    def states():
        return {item["runtime_id"]: item for item in reader.snapshot()}
    previous = states()["sprout-thread"]["agent_id"]
    assert states()["worker"]["agent_id"] == "03"
    assert {key for key, item in states().items() if not item["is_subagent"]} == {"second", "sprout-thread"}
    with index.open("a") as stream:
        stream.write(row(id="sprout-thread", thread_name="Sprout"))
    reader.poll(paths)
    assert states()["sprout-thread"]["agent_id"] == "03"
    assert states()["worker"]["agent_id"] == previous
    assert len({s["agent_id"] for s in reader.snapshot()}) == 4
    assert states()["sprout-thread"]["thread_title"] == "Sprout"
    assert "thread_title" not in states()["worker"]
    reader.rebind(states()["sprout-thread"]["workspace"], "sprout-thread", previous)
    reader.poll(paths)
    assert states()["sprout-thread"]["agent_id"] == previous


def test_turn_permissions_change_without_fabricating_activity(reader, tmp_path):
    updates = []
    reader.publish = updates.append
    path = tmp_path / "rollout-turns.jsonl"

    def append(kind, **payload):
        with path.open("a") as out:
            out.write(row(type=kind, payload=payload))
        reader.poll()

    append("session_meta", id="agent", cwd=str(tmp_path / "project"), agent_nickname="Sprout")
    append("event_msg", type="task_started", turn_id="a")
    assert updates[-1]["read_only"] is None
    append("turn_context", turn_id="a", sandbox_policy={"type": "read-only"},
           permission_profile={"type": "managed", "file_system": {
               "type": "restricted", "entries": [{"access": "read", "path": "private-example"}]}})
    assert updates[-1]["read_only"] is True
    assert len(reader.snapshot()[0]["history"]) == 1
    assert "private-example" not in str(updates)
    append("event_msg", type="user_message", message="Review")
    assert updates[-1]["read_only"] is True
    append("event_msg", type="task_started", turn_id="b")
    assert updates[-1]["read_only"] is None
    append("turn_context", turn_id="b", sandbox_policy={"type": "workspace-write"})
    assert updates[-1]["read_only"] is False
    append("turn_context", turn_id="a", sandbox_policy={"type": "read-only"})
    assert updates[-1]["read_only"] is False
    append("turn_context", turn_id="b", sandbox_policy={"type": "read-only"},
           file_system_sandbox_policy={"entries": [{"access": "write"}]})
    assert updates[-1]["read_only"] is None
    append("turn_context", turn_id="b", sandbox_policy={"type": "read-only"})
    assert reader.snapshot()[0]["read_only"] is True
    next(iter(reader._states.values()))["_heartbeat"] -= 150
    reader.reap()
    assert updates[-1]["read_only"] is None
    assert reader.snapshot()[0]["read_only"] is None


def test_only_observed_rollouts_receive_redacted_titles(reader, tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    index = tmp_path / "session_index.jsonl"
    index.write_text(row(id="watched", thread_name="Review token=should-not-leak")
                     + row(id="unrelated", thread_name="Other conversation"))
    path = sessions / "rollout.jsonl"
    path.write_text(row(type="session_meta", payload=dict(id="watched", cwd=str(tmp_path / "project")))
                    + row(type="event_msg", payload=dict(type="user_message", message="Start")))
    reader.poll()
    item, = reader.snapshot()
    assert item["thread_title"].startswith("Review")
    assert "should-not-leak" not in str(item) and "Other conversation" not in str(item)
    assert "ide_open" not in item
    index.write_text(row(id="watched", thread_name="Updated name"))
    reader.poll()
    assert reader.snapshot()[0]["thread_title"] == "Updated name"
    index.unlink()
    reader.poll()
    assert reader.snapshot()[0]["thread_title"] is None


def test_read_batch_and_apply_batch_recover_prompt_and_turn_context(tmp_path, reader):
    path = tmp_path / "rollout-batch.jsonl"
    meta = row(type="session_meta", payload=dict(id="batch-thread", cwd=str(tmp_path / "project")))
    prompt = row(type="event_msg", payload=dict(type="user_message", message="You are a careful Python developer specializing in testing."))
    ctx = row(type="turn_context", payload=dict(
        turn_id="t0", sandbox_policy={"type": "read-only"}, approval_policy="on-request", model="gpt-5-codex"
    ))
    padding = row(type="response_item", payload={"output": "x" * 300000})
    follow = row(type="event_msg", payload=dict(type="user_message", message="Run checks"))
    path.write_text(meta + prompt + ctx + padding + follow, encoding="utf-8")

    batch = reader.read_batch([path])
    assert reader.snapshot() == []  # read_batch must not mutate Engine state
    applied = reader.apply_batch(batch)
    assert applied == 1
    state, = reader.snapshot()
    assert state["runtime_id"] == "batch-thread"
    assert state["sandbox_mode"] == "read-only"
    assert state["approval_policy"] == "on-request"
    assert state["model"] == "gpt-5-codex"
    assert "Developer" in state["prompt_profile"]["roles"]
    assert "Testing" in state["prompt_profile"]["specialties"]
