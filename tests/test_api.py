import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from communicore import config
from communicore.api import ROOT, create_app, frame
from communicore.redaction import redact


def test_quoted_secrets_and_environment():
    message = """{"token": "private text here"} DB_URL='private db' $env:foo=private"""
    assert "private" not in redact(message)


def test_wizard_success(tmp_path, monkeypatch):
    answers = iter([str(tmp_path / "logs"), "", str(tmp_path), "", "", "", "",
                    str(ROOT / "agents.roster.json"), str(ROOT / "assets/avatars"), "", "false"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    settings = config.init(tmp_path / "config.toml")
    assert settings.workspaces == [tmp_path]
    assert settings.codex_paths == [tmp_path / "logs"]
    assert settings.redact_paths and not settings.redact_env
    assert settings.idea_paths == []


def test_bad_setup_preserves_previous_config(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text("previous")
    monkeypatch.setattr("builtins.input", lambda prompt: "0" if prompt.startswith("Port") else "")
    with pytest.raises(ValueError):
        config.init(path)
    assert path.read_text() == "previous"


@pytest.fixture
def dashboard(tmp_path):
    settings = config.load(ROOT / "config.example.toml")
    copy = tmp_path / "roster.json"
    copy.write_bytes(settings.roster.read_bytes())
    settings = replace(settings, roster=copy, workspaces=[tmp_path])
    app = create_app(settings, tmp_path)
    with TestClient(app, base_url="http://127.0.0.1:4747") as client:
        yield client


def test_overview_and_cache(dashboard):
    assert dashboard.get("/api/health").json()["ok"]
    assert dashboard.get("/api/config").json()["replay"] is False
    assert dashboard.get("/api/agents").json() == []
    assert len(dashboard.get("/api/roster").json()) == 8
    portrait = dashboard.get("/media/01")
    assert portrait.status_code == 200
    assert dashboard.get("/media/01", headers={"If-None-Match": portrait.headers["etag"]}).status_code == 304
    assert dashboard.get("/media/unknown").status_code == 404
    assert dashboard.get("/media/overflow-1").headers["content-type"] == "image/svg+xml"
    assert dashboard.get("/api/agents", headers={"Host": "example.org"}).status_code == 403
    assert dashboard.get("/api/events", headers={"Origin": "http://example.org"}).status_code == 403


def test_roster_switch_is_session_scoped_and_preserves_leases(dashboard, tmp_path):
    url = "/api/roster/active"
    headers = {"X-CommuniCore": "1"}
    assert dashboard.get(url).json() == {"active": "custom", "choices": ["classic", "pavilion", "basil", "custom"]}
    assert dashboard.put(url, json={"roster": "pavilion"}).status_code == 403
    assert dashboard.put(url, headers=headers, json={"roster": "../secret"}).status_code == 422
    token = (tmp_path / ".ingest-token").read_text()
    event = dict(workspace=str(tmp_path), runtime_id="crew-1", status="thinking", turn_count=5)
    assert dashboard.post("/api/ingest", json=event, headers={"Authorization": "Bearer " + token}).is_success
    before = dashboard.get("/api/agents").json()
    original = dashboard.get("/media/01").headers["etag"]
    response = dashboard.put(url, headers=headers, json={"roster": "pavilion"})
    assert response.json()[0]["name"] == "Skipper"
    sources = [p["avatar_sprite"] for p in response.json()]
    assert len(set(sources)) == 8
    assert len({url.split("#")[0] for url in sources}) == 1
    sheet = dashboard.get(sources[0])
    assert sheet.content.count(b"<view ") == 8
    assert sheet.content.count(b"data:image/png;base64,") == 1
    assert dashboard.get("/api/agents").json() == before
    portrait = dashboard.get("/media/01", headers={"If-None-Match": original})
    assert portrait.status_code == 200 and b"data:image/png;base64," in portrait.content
    assert dashboard.put("/api/roster/reload", headers=headers).json()[0]["name"] == "Skipper"
    saved = tmp_path / "roster.json"
    assert json.loads(saved.read_text())[0]["name"] == "Mira Sol"
    saved.write_text("[]")
    assert dashboard.put(url, headers=headers, json={"roster": "custom"}).status_code == 422
    assert dashboard.get(url).json()["active"] == "pavilion"
    assert dashboard.put(url, headers=headers, json={"roster": "classic"}).json()[0]["name"] == "Mira Sol"
    assert dashboard.get("/media/01").headers["etag"] == original
    assert dashboard.get("/api/agents").json() == before


def test_reload_preserves_valid_roster(dashboard, tmp_path):
    url = "/api/roster/reload"
    assert dashboard.put(url).status_code == 403
    headers = {"X-CommuniCore": "1"}
    path = tmp_path / "roster.json"
    first = json.loads(path.read_text(encoding="utf-8"))[0]
    path.write_text("[]")
    assert dashboard.put(url, headers=headers).status_code == 422
    assert len(dashboard.get("/api/roster").json()) == 8
    first["id"] = "lead"
    path.write_text(json.dumps([first]))
    assert dashboard.put(url, headers=headers).json()[0]["id"] == "lead"


def test_ingest_and_rebind(dashboard, tmp_path):
    token = (tmp_path / ".ingest-token").read_text()
    headers = {"Authorization": "Bearer " + token}
    event = dict(workspace=str(tmp_path), runtime_id="thread-1", status="thinking",
                 current_task="password=secretvalue", turn_count=1)
    assert dashboard.post("/api/ingest", json=event).status_code == 401
    outside = dict(event, workspace=str(tmp_path.parent))
    assert dashboard.post("/api/ingest", json=outside, headers=headers).status_code == 422
    assert dashboard.get("/api/agents").json() == []
    response = dashboard.post("/api/ingest", json=event, headers=headers)
    assert response.status_code == 200
    assert "secretvalue" not in response.text
    state = dashboard.get("/api/agents").json()[0]
    assert "secretvalue" not in str(state)
    assert state["history"]
    target = "02" if state["agent_id"] == "01" else "01"
    change = dict(workspace=state["workspace"], agent_id=target)
    result = dashboard.post("/api/bindings/thread-1", json=change, headers={"X-CommuniCore": "1"})
    assert result.json()["agent_id"] == target
    assert frame(42, "message", result.json()).startswith("id: 42\nevent: message\ndata: ")


def test_demo_isolated(tmp_path):
    settings = config.load(ROOT / "config.example.toml")
    with TestClient(create_app(settings, tmp_path, True), base_url="http://127.0.0.1:4747") as client:
        assert client.get("/api/config").json()["replay"]
        assert client.get("/api/agents").json()
        assert client.post("/api/ingest", json={}).status_code == 401
    assert not (tmp_path / "bindings.sqlite").exists()


def test_hook_read_only_requires_explicit_boolean_on_each_event(dashboard, tmp_path):
    headers = {"Authorization": "Bearer " + (tmp_path / ".ingest-token").read_text()}
    event = dict(workspace=str(tmp_path), runtime_id="sprout", status="tool")

    def post(**fields):
        return dashboard.post("/api/ingest", json=event | fields, headers=headers)

    assert post(read_only="true").status_code == 422
    assert post(read_only=1).status_code == 422
    assert post(read_only=True).json()["read_only"] is True
    assert post().json()["read_only"] is None
    assert post(read_only=False).json()["read_only"] is False


def test_adapter_reports_open_state_and_sanitized_titles(dashboard, tmp_path):
    headers = {"Authorization": "Bearer " + (tmp_path / ".ingest-token").read_text()}
    event = dict(workspace=str(tmp_path), runtime_id="thread-ui", status="idle")

    def send(**fields):
        return dashboard.post("/api/ingest", json=event | fields, headers=headers)

    assert send(ide_open="false").status_code == 422
    assert send(is_subagent=1).status_code == 422
    assert send(thread_title=["title"]).status_code == 422
    item = send(ide_open=True, thread_title="Check token=secret-value").json()
    assert item["ide_open"] is True and "secret-value" not in str(item)
    assert send().json()["ide_open"] is True
    assert send(ide_open=False).json()["ide_open"] is False
    assert dashboard.get("/api/agents").json()[0]["ide_open"] is False
