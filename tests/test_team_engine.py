from types import SimpleNamespace

from communicore.bindings import Bindings
from communicore.telemetry.engine import Engine


def make_library_engine(tmp_path, personas):
    root = tmp_path / "project"
    root.mkdir()
    config = SimpleNamespace(
        workspaces=[root], codex_paths=[], stale_timeout=30, history_cap=20,
        redact_paths=True, redact_env=True,
    )
    bindings = Bindings(tmp_path / "library.sqlite")
    engine = Engine(config, bindings, [item["id"] for item in personas])
    engine.configure_projects(
        {root: [item["id"] for item in personas]},
        {root: personas},
    )
    return root, engine, bindings


def test_team_alias_precedes_global_name_and_role_is_not_a_match(tmp_path):
    root, engine, bindings = make_library_engine(tmp_path, [
        {"id": "pavilion-sprout", "name": "Sprout", "theme": "Pavilion",
         "team_aliases": ["garden guide"]},
        {"id": "basil-atlas", "name": "Atlas", "theme": "BASIL",
         "team_aliases": ["BASIL data acquisition"]},
        {"id": "basil-ada", "name": "Ada", "theme": "BASIL", "role_tags": ["analysis"]},
    ])

    team_match = engine.ingest({
        "runtime_id": "team", "workspace": str(root), "status": "thinking",
        "thread_title": "BASIL data acquisition",
    })
    role_only = engine.ingest({
        "runtime_id": "role", "workspace": str(root), "status": "thinking",
        "agent_role": "analysis",
    })

    assert team_match["agent_id"] == "basil-atlas"
    assert "ambiguous" not in team_match
    assert role_only["agent_id"] not in {"basil-ada"}
    assert "ambiguous" not in role_only
    bindings.close()


def test_named_character_match_and_manual_binding_reset(tmp_path):
    root, engine, bindings = make_library_engine(tmp_path, [
        {"id": "basil-atlas", "name": "Atlas", "theme": "BASIL"},
        {"id": "basil-ada", "name": "Ada", "theme": "BASIL"},
    ])
    event = engine.ingest({
        "runtime_id": "agent-a", "workspace": str(root), "status": "thinking",
        "agent_nickname": "Ada",
    })
    assert event["agent_id"] == "basil-ada"
    changed = engine.rebind(event["workspace"], event["runtime_id"], "basil-atlas")
    assert changed["agent_id"] == "basil-atlas"
    assert bindings.is_manual(event["workspace"].rsplit(" · ", 1)[1], event["runtime_id"])

    reset = engine.reset_binding(event["workspace"], event["runtime_id"])
    assert reset["agent_id"] == "basil-ada"
    assert not bindings.is_manual(event["workspace"].rsplit(" · ", 1)[1], event["runtime_id"])
    bindings.close()


def test_legacy_manual_binding_migrates_to_namespaced_character(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    config = SimpleNamespace(
        workspaces=[root], codex_paths=[], stale_timeout=30, history_cap=20,
        redact_paths=True, redact_env=True,
    )
    bindings = Bindings(tmp_path / "legacy.sqlite")
    from communicore.telemetry.engine import workspace_label
    scope = workspace_label(root).rsplit(" · ", 1)[1]
    bindings.assign(scope, "old-runtime", ["01", "02"])
    bindings.rebind(scope, "old-runtime", "01")

    engine = Engine(config, bindings, ["basil-01"])
    engine.configure_projects(
        {root: ["basil-01"]},
        {root: [{"id": "basil-01", "legacy_id": "01", "name": "Atlas",
                 "theme": "BASIL"}]},
    )
    event = engine.ingest({
        "runtime_id": "old-runtime", "workspace": str(root), "status": "thinking",
    })
    assert event["agent_id"] == "basil-01"
    assert bindings.is_manual(scope, "old-runtime")
    bindings.close()


def test_ambiguous_global_name_is_flagged(tmp_path):
    root, engine, bindings = make_library_engine(tmp_path, [
        {"id": "classic-mira", "name": "Mira", "theme": "Classic"},
        {"id": "custom-mira", "name": "Mira", "theme": "Custom"},
    ])
    event = engine.ingest({
        "runtime_id": "ambiguous", "workspace": str(root), "status": "thinking",
        "agent_nickname": "Mira",
    })
    assert event["ambiguous"] is True
    assert event["agent_id"].startswith("overflow-")
    bindings.close()


def test_unmatched_agent_gets_generic_id_then_team_update_matches_it(tmp_path):
    root, engine, bindings = make_library_engine(tmp_path, [
        {"id": "basil-atlas", "name": "Atlas", "theme": "BASIL"},
        {"id": "basil-ada", "name": "Ada", "theme": "BASIL"},
    ])
    event = engine.ingest({
        "runtime_id": "recurring", "workspace": str(root), "status": "thinking",
        "thread_title": "BASIL endpoint work",
    })
    assert event["agent_id"].startswith("overflow-")

    engine.configure_projects(
        {root: ["basil-atlas", "basil-ada"]},
        {root: [
            {"id": "basil-atlas", "name": "Atlas", "theme": "BASIL",
             "team_aliases": ["BASIL endpoint work"]},
            {"id": "basil-ada", "name": "Ada", "theme": "BASIL"},
        ]},
    )
    assert engine.snapshot()[0]["agent_id"] == "basil-atlas"
    bindings.close()


def test_active_character_match_is_not_stolen(tmp_path):
    root, engine, bindings = make_library_engine(tmp_path, [
        {"id": "basil-atlas", "name": "Atlas", "theme": "BASIL"},
        {"id": "basil-ada", "name": "Ada", "theme": "BASIL"},
    ])
    atlas = engine.ingest({
        "runtime_id": "atlas", "workspace": str(root), "status": "thinking",
        "agent_nickname": "Atlas",
    })
    contender = engine.ingest({
        "runtime_id": "contender", "workspace": str(root), "status": "thinking",
        "agent_nickname": "Atlas",
    })
    assert atlas["agent_id"] == "basil-atlas"
    assert contender["agent_id"].startswith("overflow-")
    assert engine.snapshot()[0]["agent_id"] == "basil-atlas"
    assert contender["ambiguous"] is True
    bindings.close()


def test_reset_retires_stale_holder_immediately(tmp_path):
    root, engine, db = make_library_engine(tmp_path, [
        {"id": "classic-01", "name": "Mira", "theme": "Classic"},
    ])
    data = dict(workspace=str(root), agent_nickname="Mira", status="thinking")
    one = engine.ingest(dict(data, runtime_id="one"))
    two = engine.ingest(dict(data, runtime_id="two"))
    assert two["ambiguous"]
    engine.ingest(dict(data, runtime_id="one", status="stale"))
    assert engine.reset_binding(one["workspace"], "two")["agent_id"] == "classic-01"
    assert [s["runtime_id"] for s in engine.snapshot()] == ["two"]
    db.close()


def test_manual_slot_without_saved_roster_requires_confirmation(tmp_path):
    db = Bindings(tmp_path / "previous.sqlite")
    db.assign("scope", "a", ["03"])
    db.rebind("scope", "a", "03", active_runtime_ids=set())
    db.migrate("scope", {"03": "classic-03"}, {"classic-03"}, inherited=True)
    assert db.needs_review("scope", "a")
    db.rebind("scope", "a", "classic-03", active_runtime_ids=set())
    assert not db.needs_review("scope", "a")
    db.close()
