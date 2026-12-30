import json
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


def test_ingest_exposes_only_named_tool_without_arguments(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    emitted = []
    engine = Engine(config(workspaces=[root]), FakeBindings(), ["01"], publish=emitted.append)
    event = engine.ingest({
        "runtime_id": "worker-1", "workspace": str(root), "status": "tool",
        "current_task": "Using a tool", "tool_name": "shell", "arguments": "secret text",
    })
    assert event["tool"] == "shell"
    assert "secret text" not in str(event)
    assert emitted[-1]["tool"] == "shell"
    assert engine.snapshot()[0]["history"][-1]["tool"] == "shell"
    assert all("secret" not in str(item) for item in emitted)


def test_prompt_attribution_respects_original_turn():
    for first, expected in [
        ({"type": "turn_context", "payload": {"original_prompt": "Act as a researcher."}},
         {"roles": ["Researcher"]}),
        ({"type": "event_msg", "payload": {"type": "task_complete"}}, {}),
    ]:
        meta = {}
        Engine._capture_prompt(meta, first)
        Engine._capture_prompt(meta, {"type": "event_msg", "payload": {
            "type": "user_message", "message": "Act as an engineer."}})
        assert meta["prompt_profile"] == expected


def test_first_prompt_profile_survives_tail_and_followups(tmp_path):
    def record(kind, **payload):
        return json.dumps({"type": kind, "payload": payload}) + "\n"

    for name, initial, padding in (("new", "You are a careful engineer.", 0),
                                   ("large", "You are a careful engineer.", 270000),
                                   ("oversized", "You are an engineer. " + "x" * 70000, 270000),
                                   ("unknown", "Help with this.", 0)):
        engine = Engine(config(workspaces=[tmp_path]), FakeBindings(), ["01"])
        path = tmp_path / f"{name}.jsonl"
        path.write_text(record("session_meta", id=name, cwd=str(tmp_path))
                        + record("event_msg", type="user_message", message=initial)
                        + record("response_item", type="function_call_output", output="x" * padding)
                        + record("event_msg", type="user_message", message="Act as a researcher.")
                        + record("event_msg", type="task_complete"), encoding="utf-8")
        engine.poll([path])
        state = engine.snapshot()[0]
        if name in {"unknown", "oversized"}:
            assert "prompt_profile" not in state
        else:
            assert state["prompt_profile"] == {"roles": ["Engineer"], "characteristics": ["Careful"]}
        assert state["read_only"] is None
        assert "agent_role" not in state


def test_skipped_first_prompt_does_not_attribute_a_followup(tmp_path):
    path = tmp_path / "oversized.jsonl"
    engine = Engine(config(workspaces=[tmp_path]), FakeBindings(), ["01"])
    path.write_text(json.dumps({"type": "session_meta", "payload": {
        "id": "oversized", "cwd": str(tmp_path)}}) + "\n", encoding="utf-8")
    engine.poll([path])
    with path.open("a", encoding="utf-8") as stream:
        for message in ("x" * (2**20 + 10), "Act as a researcher."):
            stream.write(json.dumps({"type": "event_msg", "payload": {
                "type": "user_message", "message": message}}) + "\n")
    engine.poll([path])
    engine.poll([path])
    state = engine.snapshot()[0]
    assert state["current_task"] == "Act as a researcher."
    assert "prompt_profile" not in state


def test_recovers_latest_turn_context_and_allowlisted_capabilities_across_tail(tmp_path):
    def record(kind, **payload):
        return json.dumps({"type": kind, "payload": payload}) + "\n"

    engine = Engine(config(workspaces=[tmp_path]), FakeBindings(), ["01"])
    path = tmp_path / "tailed.jsonl"
    path.write_text(
        record("session_meta", id="tailed", cwd=str(tmp_path), source="vscode", model="gpt-5-codex")
        + record("event_msg", type="user_message", message="Help check data.")
        + record(
            "turn_context",
            turn_id="turn-9",
            sandbox_policy={"type": "workspace-write", "network_access": False},
            approval_policy="on-request",
            model="gpt-5.4-codex",
        )
        + record("response_item", type="function_call_output", output="x" * 270000)
        + record("event_msg", type="task_started", turn_id="turn-9")
        + record("event_msg", type="task_complete"),
        encoding="utf-8",
    )
    engine.poll([path])
    state = engine.snapshot()[0]
    assert state["read_only"] is False
    assert state["sandbox_mode"] == "workspace-write"
    assert state["approval_policy"] == "on-request"
    assert state["network_access"] is False
    assert state["model"] == "gpt-5.4-codex"
    assert state["session_source"] == "VS Code"
    assert "agent_role" not in state


def test_rejects_unlisted_capability_values_and_clears_on_stale(tmp_path):
    engine = Engine(config(workspaces=[tmp_path], stale_timeout=1), FakeBindings(), ["01"])
    event = engine.ingest({
        "runtime_id": "cap-1",
        "workspace": str(tmp_path),
        "status": "thinking",
        "read_only": False,
        "sandbox_mode": "arbitrary-mode",
        "approval_policy": "always-trust",
        "model": "bad model with spaces",
        "session_source": "custom-ide",
    })
    assert "sandbox_mode" not in event
    assert "approval_policy" not in event
    assert "model" not in event
    assert "session_source" not in event

    valid = engine.ingest({
        "runtime_id": "cap-2",
        "workspace": str(tmp_path),
        "status": "thinking",
        "sandbox_mode": "restricted",
        "approval_policy": "never",
        "network_access": True,
    })
    assert valid["sandbox_mode"] == "restricted"
    assert valid["approval_policy"] == "never"
    assert valid["network_access"] is True
    engine._states[(valid["workspace"], "cap-2")]["_heartbeat"] -= 10
    engine.reap()
    stale = next(s for s in engine.snapshot() if s["runtime_id"] == "cap-2")
    assert stale["status"] == "stale"
    assert stale["read_only"] is None
    assert "sandbox_mode" not in stale
    assert "approval_policy" not in stale
    assert "network_access" not in stale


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
    assert call["status"] == "tool" and call["tool_name"] == "shell"
    assert "secret text" not in str(call)
    output = engine._decode_rollout(path, {"type": "response_item", "payload": {
        "type": "custom_tool_call_output", "output": "API_KEY=private"}})
    assert output["status"] == "thinking" and "private" not in str(output)
    assert engine._decode_rollout(other / "x.jsonl", {"type": "event_msg", "payload": {
        "type": "task_started"}}) is None
