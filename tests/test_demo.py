from dataclasses import replace

from fastapi.testclient import TestClient

from communicore import config
from communicore.api import ROOT, create_app


def test_demo_uses_fictional_workspace_and_memory_only(tmp_path):
    source = tmp_path / "config.toml"
    source.write_text(
        '[paths]\nroster = "missing-private-roster.json"\n'
        'workspaces = ["private-real-project"]\n'
        'codex = ["private-real-sessions"]\nintellij = ["private-idea-logs"]\n',
        encoding="utf-8",
    )
    settings = config.load(source)
    before = source.read_bytes()
    with TestClient(create_app(settings, tmp_path, demo=True),
                    base_url="http://127.0.0.1:4747") as client:
        summary = client.get("/api/config").json()
        overview = client.get("/api/workspaces").json()
        assert summary["demo"] and summary["replay"]
        assert overview["demo"] and overview["replay"]
        assert len(overview["projects"]) == 1
        assert overview["projects"][0]["label"].startswith("Studio")
        assert overview["projects"][0]["available"]
        assert client.get("/api/roster").json()[0]["name"] == "Mira Sol"
        add = client.post("/api/workspaces", headers={"X-CommuniCore": "1"},
                          json={"path": "A fictional project", "roster": "pavilion"})
        assert add.status_code == 200
        assert len(add.json()["projects"]) == 2
        assert add.json()["projects"][1]["roster"] == "pavilion"
        assert client.post("/api/ingest", json={}).status_code == 401
    assert source.read_bytes() == before
    assert not (tmp_path / "bindings.sqlite").exists()
    assert not (tmp_path / ".ingest-token").exists()


def test_demo_uses_requested_bundled_roster(tmp_path):
    settings = replace(config.load(ROOT / "config.example.toml"),
                       roster=ROOT / "agents.pavilion.roster.json")
    with TestClient(create_app(settings, tmp_path, demo=True),
                    base_url="http://127.0.0.1:4747") as client:
        assert client.get("/api/roster/active").json()["active"] == "pavilion"
        assert client.get("/api/roster").json()[0]["name"] == "Skipper"
