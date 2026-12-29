from pathlib import Path
import json
import tomllib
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


def test_imported_roster_animation(tmp_path):
    from dataclasses import replace
    cfg = replace(config.load(ROOT / "config.example.toml"), roster=tmp_path / "roster.json")
    people = json.loads((ROOT / "agents.roster.json").read_text(encoding="utf-8"))
    people[0]["animation"] = {"preset": "robotic", "overrides": {"done": "flower-bloom", "error": "invalid"}}
    people[1]["animation"] = {"preset": "future"}
    cfg.roster.write_text(json.dumps(people), encoding="utf-8")
    loaded = roster.load(cfg)
    assert loaded[0]["animation"] == {"preset": "robotic", "overrides": {"done": "flower-bloom"}}
    assert loaded[1]["animation"] == {"preset": "classic"}
    assert "animation" not in loaded[2]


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
    assert all("read_only" not in agent for agent in agents)
    body, mime, version = avatars.read(cfg, agents[0])
    assert body and mime == "image/svg+xml" and agents[0]["avatar_version"] == version


def test_roster_rejects_unsafe_avatar(tmp_path):
    roster_path = tmp_path / "roster.json"
    roster_path.write_text(json.dumps([{"id":"abc","name":"x","avatar":"../secret.svg","personality":"x","background":"x","role_tags":[]}]), encoding="utf-8")
    cfg = config.Config("127.0.0.1", 4747, roster_path, tmp_path, [], [], [tmp_path], 120, 100, True, True, tmp_path / "config.toml")
    with pytest.raises((ValueError, FileNotFoundError)):
        roster.load(cfg)


def test_custom_roster_ignores_legacy_read_only_claim(tmp_path):
    roster_path = tmp_path / "roster.json"
    roster_path.write_text(json.dumps([{
        "id": "worker", "name": "Worker", "avatar": "worker.svg",
        "personality": "Helpful", "background": "A worker.", "role_tags": ["helper"],
        "read_only": True,
    }]), encoding="utf-8")
    (tmp_path / "worker.svg").write_text("<svg/>", encoding="utf-8")
    cfg = config.Config("127.0.0.1", 4747, roster_path, tmp_path, [], [], [tmp_path],
                        120, 100, True, True, tmp_path / "config.toml")
    [agent] = roster.load(cfg)
    assert "read_only" not in agent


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


def test_manual_rebind_swaps_stale_slot_and_protects_active_holder(tmp_path):
    db = bindings.Bindings(tmp_path / "bindings.sqlite")
    current = db.assign("workspace", "top-level", ["01", "02"])
    worker_character = db.assign("workspace", "old-worker", ["01", "02"])
    # Neither top-level lease is displaced by explicit cleanup. A worker lease is movable.
    assert db.rebind(
        "workspace", "top-level", worker_character, active_runtime_ids={"top-level"},
        fallback_agent_id=current,
    ) == ("old-worker", current)
    assert db.assign("workspace", "old-worker", ["01", "02"]) == current
    active_character = db.assign("workspace", "other-top", ["01", "02"])
    # The third assignment may overflow, so reserve a valid roster character explicitly.
    active_character = "01" if current != "01" and worker_character != "01" else "02"
    db.rebind("workspace", "other-top", active_character, active_runtime_ids={"other-top"},
              fallback_agent_id="overflow-1")
    with pytest.raises(ValueError, match="active runtime"):
        db.rebind("workspace", "old-worker", active_character, active_runtime_ids={"other-top", "old-worker"})
    db.close()


def test_manual_rebind_can_take_over_absent_or_stale_lease_without_cross_project_effect(tmp_path):
    path = tmp_path / "bindings.sqlite"
    db = bindings.Bindings(path)
    db.assign("one", "selected", ["01", "02"])
    db.assign("one", "absent", ["01", "02"])
    db.assign("two", "unrelated", ["01", "02"])
    db.rebind("one", "selected", "02", active_runtime_ids={"selected"}, fallback_agent_id="01")
    db.close()
    reopened = bindings.Bindings(path)
    assert reopened.assign("one", "selected", ["01", "02"]) == "02"
    assert reopened.assign("one", "absent", ["01", "02"]) == "01"
    assert reopened.assign("two", "unrelated", ["01", "02"]) in {"01", "02"}
    reopened.close()


def test_manual_character_is_protected_during_startup_and_title_refresh(tmp_path):
    path = tmp_path / "leases.sqlite"
    db = bindings.Bindings(path)
    db.rebind("one", "worker", "03")
    db.close()
    db = bindings.Bindings(path)
    assert db.assign("one", "thread", ["01", "03"], set(), "03") == "01"
    with pytest.raises(ValueError, match="manual"):
        db.rebind("one", "thread", "03", active_runtime_ids=set(), automatic=True)
    assert db.assign("one", "worker", ["01", "03"]) == "03"
    db.close()


def test_first_run_uses_library_defaults_without_roster_prompts(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    values = iter(["", "", str(tmp_path), "", "", "", "", "", ""])
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return next(values)

    monkeypatch.setattr("builtins.input", answer)
    cfg = config.init(path)
    assert cfg.roster == (ROOT / "agents.roster.json").resolve()
    assert cfg.avatars == (ROOT / "assets" / "avatars").resolve()
    assert len(prompts) == 9
    assert not any("roster json" in prompt.lower() or "avatar" in prompt.lower() for prompt in prompts)


def test_first_run_preserves_existing_custom_library_paths_and_team_settings(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(
        '[paths]\nroster = "imports/characters.json"\navatars = "imports/portraits"\n'
        'workspaces = []\n[workspace_rosters]\n"project" = "basil"\n',
        encoding="utf-8",
    )
    values = iter(["", "", "", "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(values))
    cfg = config.init(path)
    assert cfg.roster == (tmp_path / "imports" / "characters.json").resolve()
    assert cfg.avatars == (tmp_path / "imports" / "portraits").resolve()
    saved = tomllib.loads(path.read_text(encoding="utf-8"))
    assert saved["workspace_rosters"] == {"project": "basil"}


def test_animation_schema_and_validator_agree():
    schema = json.loads((ROOT / "schemas/agents.roster.schema.json").read_text(encoding="utf-8"))
    config_fields = schema["items"]["properties"]["animation"]["properties"]
    assert set(config_fields["preset"]["enum"]) == roster.ANIMATION_PRESETS
    choices = config_fields["overrides"]["properties"]
    assert {key: set(field["enum"]) for key, field in choices.items()} == roster.ANIMATION_EFFECTS
    for state, effects in roster.ANIMATION_EFFECTS.items():
        for effect in effects:
            value = {"preset": "classic", "overrides": {state: effect}}
            assert roster.animation_config(value) == value
