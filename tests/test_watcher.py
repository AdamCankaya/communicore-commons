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
