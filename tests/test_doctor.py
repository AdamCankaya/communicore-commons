import json
import socket
import sqlite3
from pathlib import Path

from communicore import config, doctor


def _cfg(tmp_path: Path, *, codex=None, workspaces=None, port=4747):
    roster = tmp_path / "roster.json"
    roster.write_text("[]", encoding="utf-8")
    avatars = tmp_path / "avatars"
    avatars.mkdir(exist_ok=True)
    return config.Config(
        host="127.0.0.1",
        port=port,
        roster=roster,
        avatars=avatars,
        codex_paths=codex or [],
        idea_paths=[],
        workspaces=workspaces or [tmp_path],
        stale_timeout=120,
        history_cap=100,
        redact_paths=True,
        redact_env=True,
        source=tmp_path / "config.toml",
    )


def test_doctor_validates_library_db_token_and_index(tmp_path):
    (tmp_path / "character-library.json").write_text("{bad json", encoding="utf-8")
    (tmp_path / "bindings.sqlite").write_bytes(b"not a sqlite database")
    (tmp_path / ".ingest-token").write_text("short", encoding="ascii")
    sessions = tmp_path / "codex" / "sessions"
    sessions.mkdir(parents=True)
    cfg = _cfg(tmp_path, codex=[sessions])
    warnings = doctor.check(cfg)
    joined = "\n".join(warnings).lower()
    assert "character-library.json" in joined
    assert "bindings.sqlite" in joined
    assert ".ingest-token" in joined
    assert "session_index.jsonl" in joined


def test_doctor_passes_clean_files_and_detects_busy_port(tmp_path):
    (tmp_path / "character-library.json").write_text(
        json.dumps({"characters": [], "teams": [], "projects": {}}), encoding="utf-8"
    )
    conn = sqlite3.connect(tmp_path / "bindings.sqlite")
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    conn.close()
    (tmp_path / ".ingest-token").write_text("a" * 40, encoding="ascii")
    (tmp_path / "codex" / "sessions").mkdir(parents=True)
    (tmp_path / "codex" / "session_index.jsonl").write_text("", encoding="utf-8")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        busy_port = sock.getsockname()[1]
        cfg = _cfg(tmp_path, codex=[tmp_path / "codex" / "sessions"], port=busy_port)
        assert doctor.check(cfg, check_port=False) == []
        warnings = doctor.check(cfg, check_port=True)
        assert any("already in use" in w for w in warnings)


def test_doctor_reports_oversized_agents_md(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "AGENTS.md").write_text("x" * (260 * 1024), encoding="utf-8")
    cfg = _cfg(tmp_path, workspaces=[project])
    warnings = doctor.check(cfg, check_guides=True)
    assert any("proj:" in w for w in warnings)
    assert doctor.check(cfg, check_guides=False) == []
