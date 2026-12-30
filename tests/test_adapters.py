import json
from dataclasses import replace
from pathlib import Path

import pytest

from communicore import config
from communicore.api import ROOT
from communicore.bindings import Bindings
from communicore.telemetry import Engine


def _make_engine(tmp_path: Path, **extra_paths):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    settings = replace(
        config.load(ROOT / "config.example.toml"),
        codex_paths=[],
        idea_paths=[],
        workspaces=[project],
        **extra_paths,
    )
    bindings = Bindings(":memory:")
    return Engine(settings, bindings, ["a1", "a2", "a3"]), project, bindings


def _jsonl(*items):
    return "".join(json.dumps(item) + "\n" for item in items)


def test_parent_thread_id_and_session_metrics(tmp_path):
    engine, project, bindings = _make_engine(tmp_path)
    try:
        parent = engine.ingest({
            "workspace": str(project),
            "runtime_id": "parent-1",
            "status": "thinking",
            "current_task": "Start",
            "ts": "2026-12-29T10:00:00Z",
        })
        assert parent["started_ts"] == "2026-12-29T10:00:00+00:00"
        engine.ingest({
            "workspace": str(project),
            "runtime_id": "parent-1",
            "status": "tool",
            "tool_name": "grep",
            "ts": "2026-12-29T10:00:10Z",
        })
        engine.ingest({
            "workspace": str(project),
            "runtime_id": "parent-1",
            "status": "tool",
            "tool_name": "grep",
            "ts": "2026-12-29T10:00:15Z",
        })
        engine.ingest({
            "workspace": str(project),
            "runtime_id": "parent-1",
            "status": "error",
            "ts": "2026-12-29T10:00:20Z",
        })
        child = engine.ingest({
            "workspace": str(project),
            "runtime_id": "worker-1",
            "parent_thread_id": "parent-1",
            "is_subagent": True,
            "status": "thinking",
            "current_task": "Subtask",
        })
        assert child["parent_thread_id"] == "parent-1"
        states = {s["runtime_id"]: s for s in engine.snapshot()}
        assert states["parent-1"]["tool_counts"] == {"grep": 2}
        assert states["parent-1"]["error_count"] == 1
        assert states["parent-1"]["started_ts"] == "2026-12-29T10:00:00+00:00"
        # Self-parenting or unsafe parent IDs must be dropped.
        bad = engine.ingest({
            "workspace": str(project),
            "runtime_id": "bad-1",
            "parent_thread_id": "bad-1",
            "status": "thinking",
        })
        assert "parent_thread_id" not in bad
    finally:
        bindings.close()


def test_claude_code_adapter(tmp_path):
    claude_dir = tmp_path / "claude"
    claude_dir.mkdir()
    engine, project, bindings = _make_engine(tmp_path, claude_paths=[claude_dir])
    try:
        log = claude_dir / "session.jsonl"
        log.write_text(_jsonl(
            {
                "type": "user",
                "sessionId": "claude-s1",
                "cwd": str(project),
                "message": {"content": "You are a careful Python developer specializing in testing."},
            },
            {
                "type": "assistant",
                "sessionId": "claude-s1",
                "cwd": str(project),
                "message": {
                    "model": "claude-sonnet-4-5",
                    "content": [{"type": "tool_use", "name": "Read", "input": {"secret": "hidden"}}],
                },
            },
            {
                "type": "assistant",
                "sessionId": "claude-s1",
                "cwd": str(project),
                "message": {"model": "claude-sonnet-4-5", "stop_reason": "end_turn", "content": [{"type": "text", "text": "Done"}]},
            },
        ), encoding="utf-8")
        assert engine.poll() == 3
        state, = engine.snapshot()
        assert state["session_source"] == "Claude Code"
        assert state["model"] == "claude-sonnet-4-5"
        assert state["turn_count"] == 1
        assert state["tool_counts"] == {"Read": 1}
        assert state["status"] == "done"
        assert "hidden" not in str(state)
        assert "Developer" in state["prompt_profile"]["roles"]
    finally:
        bindings.close()


def test_gemini_antigravity_adapter(tmp_path):
    gem_dir = tmp_path / "antigravity"
    gem_dir.mkdir()
    engine, project, bindings = _make_engine(tmp_path, gemini_paths=[gem_dir])
    try:
        log = gem_dir / "transcript.jsonl"
        log.write_text(_jsonl(
            {
                "source": "antigravity",
                "conversation_id": "agy-c1",
                "cwd": str(project),
                "step_type": "user_request",
                "content": "You are an analytical researcher.",
                "model": "gemini-2.5-pro",
            },
            {
                "source": "antigravity",
                "conversation_id": "agy-c1",
                "cwd": str(project),
                "step_type": "tool_call",
                "tool_name": "read_file",
            },
            {
                "source": "antigravity",
                "conversation_id": "agy-c1",
                "cwd": str(project),
                "step_type": "model_response",
            },
        ), encoding="utf-8")
        assert engine.poll() == 3
        state, = engine.snapshot()
        assert state["session_source"] == "Antigravity"
        assert state["model"] == "gemini-2.5-pro"
        assert state["tool_counts"] == {"read_file": 1}
        assert state["status"] == "done"
        assert "Researcher" in state["prompt_profile"]["roles"]
    finally:
        bindings.close()


def test_cursor_adapter(tmp_path):
    cur_dir = tmp_path / "cursor"
    cur_dir.mkdir()
    engine, project, bindings = _make_engine(tmp_path, cursor_paths=[cur_dir])
    try:
        log = cur_dir / "agent.jsonl"
        log.write_text(_jsonl(
            {
                "source": "cursor",
                "composerId": "cur-1",
                "workspace": str(project),
                "event": "prompt",
                "prompt": "Fix bug password=secret",
                "model": "cursor-fast",
            },
            {
                "source": "cursor",
                "composerId": "cur-1",
                "workspace": str(project),
                "event": "tool_call",
                "toolCall": {"name": "edit_file"},
            },
            {
                "source": "cursor",
                "composerId": "cur-1",
                "workspace": str(project),
                "event": "error",
            },
        ), encoding="utf-8")
        assert engine.poll() == 3
        state, = engine.snapshot()
        assert state["session_source"] == "Cursor"
        assert state["model"] == "cursor-fast"
        assert state["tool_counts"] == {"edit_file": 1}
        assert state["error_count"] == 1
        assert state["status"] == "error"
        assert "secret" not in str(state)
    finally:
        bindings.close()
