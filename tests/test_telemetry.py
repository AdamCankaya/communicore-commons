from pathlib import Path
from types import SimpleNamespace

from communicore.redaction import redact
from communicore.telemetry import Engine, replay


class FakeBindings:
    def __init__(self):
        self.rows = {}

    def assign(self, workspace, runtime_id, ids, active_runtime_ids=None):
        key = (workspace, runtime_id)
        if key not in self.rows:
            self.rows[key] = ids[len(self.rows) % len(ids)]
        return self.rows[key]

    def rebind(self, workspace, runtime_id, agent_id):
        self.rows[(workspace, runtime_id)] = agent_id


def config(**kwargs):
    defaults = dict(codex_paths=[], idea_paths=[], workspaces=[], stale_timeout=30,
                    history_cap=2, redact_paths=True, redact_env=True)
    return SimpleNamespace(**(defaults | kwargs))


def test_redaction_covers_credentials_env_and_bounded_diff():
    text = redact("Authorization: Bearer abcdefghijklmnop OPENAI_API_KEY=supersecret\ndiff --git a/x b/x\n" + "x" * 500)
    assert "abcdefghijklmnop" not in text
    assert "supersecret" not in text
    assert "DIFF OMITTED" in text


def test_ingest_redacts_before_history_publish_and_caps_history():
    emitted = []
    engine = Engine(config(), FakeBindings(), ["01", "02"], emitted.append)
    for turn in range(3):
        event = engine.ingest({"runtime_id": "t1", "workspace": "demo", "status": "thinking",
                               "task": f"OPENAI_API_KEY=secret task {turn}", "turn_count": turn})
    assert "secret" not in event["current_task"]
    assert len(engine.snapshot()[0]["history"]) == 2
    assert all("secret" not in str(item) for item in emitted)


def test_workspace_allowlist_and_status_normalization(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    engine = Engine(config(workspaces=[root]), FakeBindings(), ["01"])
    assert engine.ingest({"runtime_id": "outside", "workspace": str(tmp_path / "other")}) is None
    event = engine.ingest({"runtime_id": "inside", "cwd": str(root), "status": "surprise"})
    assert event["status"] == "thinking"
    assert event["workspace"].startswith("project ·")


def test_replay_fixture_has_twenty_four_records():
    records = list(replay(Path(__file__).parents[1] / "fixtures" / "sample_events.jsonl"))
    assert len(records) >= 24
    assert {row["status"] for row in records} == {"idle", "thinking", "tool", "done", "error", "stale"}


def test_rollout_decoder_uses_selected_root_and_discards_outputs(tmp_path):
    root = tmp_path / "selected"
    child = root / "subproject"
    child.mkdir(parents=True)
    other = tmp_path / "other"
    other.mkdir()
    engine = Engine(config(workspaces=[root]), FakeBindings(), ["01", "02"])
    path = root / "rollout.jsonl"
    assert engine._decode_rollout(path, {"type": "session_meta", "payload": {
        "id": "thread-7", "parent_thread_id": "parent", "cwd": str(child)}}) is None
    started = engine._decode_rollout(path, {"type": "event_msg", "timestamp": "2026-01-01T00:00:00Z",
                                             "payload": {"type": "task_started"}})
    assert started["runtime_id"] == "thread-7"
    assert started["workspace"] == str(root)
    call = engine._decode_rollout(path, {"type": "response_item", "payload": {
        "type": "custom_tool_call", "name": "shell", "arguments": "secret text"}})
    assert call["status"] == "tool" and "secret text" not in str(call)
    output = engine._decode_rollout(path, {"type": "response_item", "payload": {
        "type": "custom_tool_call_output", "output": "API_KEY=private"}})
    assert output["status"] == "thinking" and "private" not in str(output)
    assert engine._decode_rollout(other / "x.jsonl", {"type": "event_msg", "payload": {
        "type": "task_started"}}) is None
