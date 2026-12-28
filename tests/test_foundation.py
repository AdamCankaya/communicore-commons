from pathlib import Path
import json
import pytest

from communicore import avatars, bindings, config, doctor, roster


ROOT = Path(__file__).resolve().parents[1]


def test_load_config_resolves_paths_and_rejects_non_loopback(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[server]\nhost="127.0.0.1"\nport=4747\n[paths]\nworkspaces=["."]\n', encoding="utf-8")
    cfg = config.load(path)
    assert cfg.roster == (tmp_path / "agents.roster.json").resolve()
    path.write_text('[server]\nhost="0.0.0.0"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="loopback"):
        config.load(path)


def test_workspace_roots_required(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[server]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="workspace"):
        config.load(path)


def test_roster_and_avatar_hash(tmp_path):
    cfg = config.Config("127.0.0.1", 4747, ROOT / "agents.roster.json", ROOT / "assets/avatars", [], [], [tmp_path], 120, 100, True, True, ROOT / "config.example.toml")
    agents = roster.load(cfg)
    assert len(agents) == 8
    assert [agent["name"] for agent in agents] == [
        "Mira Sol", "Tavi North", "Jun Vale", "Sera Lin",
        "Oren Pike", "Niko Reed", "Asha Bell", "Eli Rowan",
    ]
    assert [agent["avatar"] for agent in agents] == [f"{i:02d}.svg" for i in range(1, 9)]
    body, mime, version = avatars.read(cfg, agents[0])
    assert body and mime == "image/svg+xml" and agents[0]["avatar_version"] == version


def test_pavilion_roster_and_avatar_hash():
    cfg = config.Config("127.0.0.1", 4747, ROOT / "agents.pavilion.roster.json", ROOT / "assets/avatars", [], [], [ROOT], 120, 100, True, True, ROOT / "config.example.toml")
    agents = roster.load(cfg)
    assert [agent["name"] for agent in agents] == [
        "Skipper", "Nova", "Sprout", "Beacon",
        "Dash", "Prism", "Reef", "Rivet",
    ]
    assert [agent["avatar"] for agent in agents] == [
        f"pavilion-{i:02d}.svg" for i in range(1, 9)
    ]
    assert [agent["id"] for agent in agents] == [f"{i:02d}" for i in range(1, 9)]
    assert next(agent for agent in agents if agent["id"] == "03")["read_only"] is True
    body, mime, version = avatars.read(cfg, agents[0])
    assert body and mime == "image/svg+xml" and agents[0]["avatar_version"] == version


def test_roster_rejects_unsafe_avatar(tmp_path):
    roster_path = tmp_path / "roster.json"
    roster_path.write_text(json.dumps([{"id":"abc","name":"x","avatar":"../secret.svg","personality":"x","background":"x","role_tags":[]}]), encoding="utf-8")
    cfg = config.Config("127.0.0.1", 4747, roster_path, tmp_path, [], [], [tmp_path], 120, 100, True, True, tmp_path / "config.toml")
    with pytest.raises((ValueError, FileNotFoundError)):
        roster.load(cfg)


def test_bindings_sticky_workspace_scoped_and_reassignment(tmp_path):
    db = bindings.Bindings(tmp_path / "bindings.sqlite")
    first = db.assign("one", "thread-a", ["01", "02"])
    assert db.assign("one", "thread-a", ["01", "02"]) == first
    other = db.assign("two", "thread-a", ["01", "02"])
    assert other in {"01", "02"}
    db.rebind("one", "thread-a", "02" if first == "01" else "01")
    with pytest.raises(ValueError, match="already assigned"):
        db.rebind("one", "thread-b", "02" if first == "01" else "01")
    db.close()


def test_doctor_reports_missing_watch_paths(tmp_path):
    cfg = config.Config("127.0.0.1", 4747, tmp_path / "missing.json", tmp_path / "noavatars", [], [], [tmp_path], 120, 10, True, True, tmp_path / "x.toml")
    warnings = doctor.check(cfg)
    assert any("roster" in x.lower() for x in warnings)
    assert any("avatar" in x.lower() for x in warnings)


def test_inactive_binding_can_be_reclaimed(tmp_path):
    db = bindings.Bindings(tmp_path / "bindings.sqlite")
    db.assign("workspace", "old-runtime", ["01"])
    assert db.assign("workspace", "new-runtime", ["01"], active_runtime_ids=set()) == "01"
    assert db.assign("workspace", "new-runtime", ["01"]) == "01"
    db.close()
