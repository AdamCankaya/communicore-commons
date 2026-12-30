import tomllib
from dataclasses import replace

from fastapi.testclient import TestClient

from communicore import config
from communicore.api import ROOT, create_app


def test_save_runtime_settings_preserves_comments_and_tables(tmp_path):
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        "# Keep this comment\n"
        "[server]\n"
        'host = "127.0.0.1"\n'
        "port = 4747\n"
        "stale_timeout = 120\n"
        "history_cap = 100\n\n"
        "[paths]\n"
        f'roster = "{(ROOT / "agents.roster.json").as_posix()}"\n'
        f'avatars = "{(ROOT / "assets/avatars").as_posix()}"\n'
        "workspaces = []\n\n"
        "[privacy]\n"
        "redact_paths = true\n"
        "redact_env = true\n",
        encoding="utf-8",
    )
    loaded = config.load(cfg_path)
    updated = config.save_runtime_settings(loaded, {
        "stale_timeout": 90,
        "history_cap": 50,
        "redact_paths": False,
        "redact_env": True,
    })
    assert updated.stale_timeout == 90
    assert updated.history_cap == 50
    assert updated.redact_paths is False
    text = cfg_path.read_text(encoding="utf-8")
    assert "# Keep this comment" in text
    parsed = tomllib.loads(text)
    assert parsed["server"]["stale_timeout"] == 90
    assert parsed["server"]["history_cap"] == 50
    assert parsed["privacy"]["redact_paths"] is False


def test_settings_api_demo_and_live(tmp_path):
    demo_cfg = config.load(ROOT / "config.example.toml")
    with TestClient(create_app(demo_cfg, tmp_path, demo=True), base_url="http://127.0.0.1:4747") as client:
        data = client.get("/api/settings").json()
        assert data["demo"] is True
        assert "codex" in data["adapters"]
        res = client.put(
            "/api/settings",
            headers={"X-CommuniCore": "1"},
            json={"stale_timeout": 45, "history_cap": 25, "redact_paths": True, "redact_env": False},
        )
        assert res.status_code == 200
        assert res.json()["stale_timeout"] == 45
        assert res.json()["history_cap"] == 25
        assert res.json()["redact_env"] is False
        # Without X-CommuniCore header must be rejected.
        assert client.put("/api/settings", json={"stale_timeout": 10}).status_code == 403
