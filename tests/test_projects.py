import json
from dataclasses import replace
from pathlib import Path

import pytest

from communicore import config, projects, roster

ROOT = Path(__file__).resolve().parents[1]


def _config(path: Path, workspace: Path, extra: str = ""):
    workspace_text = str(workspace).replace("\\", "\\\\")
    path.write_text(
        '[server]\nhost="127.0.0.1"\n[paths]\nworkspaces=["' + workspace_text + '"]\n'
        'roster="agents.roster.json"\navatars="assets/avatars"\n' + extra,
        encoding="utf-8",
    )
    return config.load(path)


def test_load_settings_returns_only_named_profiles_and_filters_removed_paths(tmp_path):
    cfg = _config(
        tmp_path / "config.toml", tmp_path / "active",
        '[rosters.land]\nroster="land.json"\navatars="land-art"\n'
        '[workspace_rosters]\n' + json.dumps(str(tmp_path / "removed")) + '="land"\n',
    )
    overrides, profiles = projects.load_settings(cfg)
    assert overrides == {}
    assert set(profiles) == {"land"}
    assert profiles["land"].roster == tmp_path / "land.json"
    assert profiles["land"].avatars == tmp_path / "land-art"


def test_save_settings_persists_roots_and_roster_overrides_preserving_other_toml(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    cfg_path = tmp_path / "config.toml"
    cfg = _config(cfg_path, first, 'unrelated = "keep me"\n[rosters.land]\nroster="land.json"\n')
    projects.save_settings(cfg, [first, second], {second: "land"})
    loaded = config.load(cfg_path)
    overrides, profiles = projects.load_settings(loaded)
    assert loaded.workspaces == [first.resolve(), second.resolve()]
    assert overrides == {second.resolve(): "land"}
    assert profiles["land"].roster == tmp_path / "land.json"
    text = cfg_path.read_text(encoding="utf-8")
    assert 'unrelated = "keep me"' in text
    assert 'roster="land.json"' in text


def test_save_settings_rejects_stale_roster_assignments_and_allows_zero_projects(tmp_path):
    workspace = tmp_path / "first"
    cfg_path = tmp_path / "config.toml"
    cfg = _config(cfg_path, workspace, '[rosters.land]\nroster="land.json"\n')
    projects.save_settings(cfg, [workspace], {workspace: "land"})
    with pytest.raises(ValueError, match="assignments changed"):
        projects.save_settings(cfg, [], {}, expected_overrides={})
    latest = config.load(cfg_path)
    projects.save_settings(latest, [], {}, expected_overrides={workspace.resolve(): "land"})
    assert config.load(cfg_path).workspaces == []


def test_save_settings_rejects_removed_and_unknown_profile_overrides(tmp_path):
    cfg = _config(tmp_path / "config.toml", tmp_path)
    with pytest.raises(ValueError, match="only target configured"):
        projects.save_settings(cfg, [], {tmp_path: "classic"})
    with pytest.raises(ValueError, match="unknown profile"):
        projects.save_settings(cfg, [tmp_path], {tmp_path: "missing"})


def test_roster_matching_fields_are_validated(tmp_path):
    roster_path = tmp_path / "roster.json"
    source = json.loads((ROOT / "agents.roster.json").read_text(encoding="utf-8"))
    source[0]["match_roles"] = ["reviewer"]
    source[0]["match_nicknames"] = ["sage"]
    roster_path.write_text(json.dumps(source), encoding="utf-8")
    cfg = config.Config("127.0.0.1", 4747, roster_path, ROOT / "assets/avatars", [], [], [tmp_path], 120, 10, True, True, tmp_path / "config.toml")
    loaded = roster.load(cfg)
    assert loaded[0]["match_roles"] == ["reviewer"]
    assert loaded[0]["match_nicknames"] == ["sage"]
    source[0]["match_roles"] = [" "]
    roster_path.write_text(json.dumps(source), encoding="utf-8")
    with pytest.raises(ValueError, match="match_roles"):
        roster.load(cfg)
