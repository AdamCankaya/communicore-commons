import base64
import json

import pytest

from communicore.library import Library, character_id


def profiles():
    return {
        "classic": ([{
            "id": "01", "name": "Mira", "avatar": "mira.svg", "avatar_url": "/mira",
            "avatar_sprite": "/sheet#one", "personality": "steady", "background": "guide",
            "role_tags": ["guide"], "match_nicknames": ["M"],
            "match_thread_titles": ["Mira Sol"],
        }], b"sheet"),
        "basil": ([{
            "id": "01", "name": "Atlas", "avatar": "atlas.png", "avatar_url": "/atlas",
            "personality": "curious", "background": "science", "role_tags": ["data"],
            "match_nicknames": ["A"],
        }], b"sheet"),
    }


def test_builtin_characters_are_flat_namespaced_and_keep_profile_fields(tmp_path):
    library = Library(tmp_path)
    people = library.characters(profiles())

    assert [item["id"] for item in people] == ["classic-01", "basil-01"]
    assert [item["theme"] for item in people] == ["Classic", "BASIL"]
    assert people[0]["avatar_url"] == "/mira"
    assert people[0]["avatar_sprite"] == "/sheet#one"
    assert people[0]["match_thread_titles"] == ["Mira Sol"]
    assert character_id("A theme with spaces", "1") == character_id("A theme with spaces", "1")
    assert character_id("A theme", "1") != character_id("A-theme", "1")
    assert len(character_id("x" * 80, "1")) <= 64


def test_builtin_teams_preserve_legacy_matching_aliases(tmp_path):
    teams = Library(tmp_path).teams(profiles())
    assert [team["id"] for team in teams] == ["classic", "basil"]
    assert teams[0]["members"] == [{
        "id": "classic-01", "aliases": ["Mira", "M", "Mira Sol"],
    }]


def test_assignments_initialize_once_and_persist_with_backup(tmp_path):
    library = Library(tmp_path)
    library.mutate({"action": "initialize", "projects": {"project": ["basil"]}}, profiles())
    library.mutate({"action": "initialize", "projects": {"project": ["classic"]}}, profiles())
    assert library.assigned("project") == ["basil"]
    assert library.assigned("unknown") is None

    library.mutate({"action": "assign", "project": "project", "teams": ["classic", "basil"]}, profiles())
    assert library.assigned("project") == ["classic", "basil"]
    assert (tmp_path / "character-library.json.bak").is_file()
    assert Library(tmp_path).assigned("project") == ["classic", "basil"]


def test_custom_character_and_team_round_trip(tmp_path):
    library = Library(tmp_path)
    image = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nsmall fake png").decode()
    library.mutate({
        "action": "character", "name": "Nova", "theme": "Custom", "personality": "bright",
        "background": "helper", "role_tags": ["design"], "portrait": image,
    }, profiles())
    custom = next(person for person in library.characters(profiles()) if person["name"] == "Nova")
    assert custom["theme"] == "Custom"
    assert custom["custom"] is True
    assert custom["avatar"] == custom["id"]
    assert custom["avatar_url"].startswith("/api/portraits/custom-")
    assert "portrait" not in custom
    payload, mime, _ = library.portrait(custom["id"])
    assert payload == b"\x89PNG\r\n\x1a\nsmall fake png"
    assert mime == "image/png"
    library.mutate({
        "action": "character", "id": custom["id"], "name": "Nova II", "theme": "Custom",
        "personality": "bright", "background": "helper", "role_tags": ["design"],
    }, profiles())
    assert library.portrait(custom["id"])[0] == payload

    library.mutate({
        "action": "team", "name": "Mixed", "members": [
            {"id": "basil-01", "aliases": ["The Atlas agent"]}, custom["id"],
        ],
    }, profiles())
    team = library.teams(profiles())[-1]
    assert team["name"] == "Mixed"
    assert team["members"][0]["aliases"] == ["The Atlas agent"]
    library.mutate({"action": "assign", "project": "project", "teams": [team["id"]]}, profiles())
    library.mutate({"action": "delete-team", "id": team["id"]}, profiles())
    assert library.assigned("project") == []
    assert not any(entry["id"] == team["id"] for entry in library.teams(profiles()))


@pytest.mark.parametrize("portrait", [
    "https://example.com/a.png",
    "data:image/svg+xml;base64,PHN2Zz4=",
    "data:image/png;base64,AAAA",
])
def test_custom_portraits_reject_unsafe_or_malformed_values(tmp_path, portrait):
    with pytest.raises(ValueError):
        Library(tmp_path).mutate({
            "action": "character", "name": "Bad", "theme": "Custom", "personality": "x",
            "background": "x", "role_tags": [], "portrait": portrait,
        }, profiles())


def test_team_assignment_rejects_unknown_ids_and_builtin_mutation(tmp_path):
    library = Library(tmp_path)
    with pytest.raises(ValueError):
        library.mutate({"action": "assign", "project": "p", "teams": ["missing"]}, profiles())
    with pytest.raises(ValueError):
        library.mutate({"action": "team", "id": "basil", "name": "Changed", "members": []}, profiles())
    with pytest.raises(ValueError):
        library.mutate({"action": "delete-team", "id": "basil"}, profiles())


def test_demo_library_is_memory_only_and_external_edits_reload(tmp_path):
    demo = Library(tmp_path, demo=True)
    demo.mutate({"action": "assign", "project": "demo", "teams": ["basil"]}, profiles())
    assert demo.assigned("demo") == ["basil"]
    assert not demo.path.exists()

    regular = Library(tmp_path)
    regular.mutate({"action": "assign", "project": "project", "teams": ["basil"]}, profiles())
    raw = json.loads(regular.path.read_text(encoding="utf-8"))
    raw["projects"]["project"] = ["classic"]
    regular.path.write_text(json.dumps(raw), encoding="utf-8")
    regular.reload(profiles())
    assert regular.assigned("project") == ["classic"]


def test_animation_preset_persists_and_unknown_saved_preset_falls_back(tmp_path):
    library = Library(tmp_path)
    library.mutate({"action": "character", "name": "Nova", "theme": "Custom",
                    "personality": "bright", "background": "helper", "role_tags": [],
                    "animation": {"preset": "botanical", "overrides": {"done": "flower-bloom", "error": "leaf-fold"}}}, profiles())
    saved = json.loads(library.path.read_text(encoding="utf-8"))
    assert saved["characters"][0]["animation"] == {"preset": "botanical", "overrides": {"done": "flower-bloom", "error": "leaf-fold"}}
    saved["characters"][0]["animation"]["preset"] = "future-preset"
    library.path.write_text(json.dumps(saved), encoding="utf-8")
    restored = Library(tmp_path)
    assert restored.characters(profiles())[-1]["animation"] == {"preset": "classic", "overrides": {"done": "flower-bloom", "error": "leaf-fold"}}


@pytest.mark.parametrize("animation", [None, "classic", {}, {"preset": "oops"},
                                        {"preset": "classic", "css": "evil"}])
def test_animation_write_rejects_malformed_or_unknown_config(tmp_path, animation):
    with pytest.raises(ValueError):
        Library(tmp_path).mutate({"action": "character", "name": "Bad", "theme": "Custom",
                                  "personality": "x", "background": "x", "role_tags": [],
                                  "animation": animation}, profiles())


@pytest.mark.parametrize("overrides", [
    {"done": "gentle-shake"}, {"error": "flower-bloom"}, {"tool": "happy-bounce"},
    {"unknown": "none"}, {"idle": "remote-url"}, {"done": 3}, ["flower-bloom"],
])
def test_animation_write_rejects_invalid_or_incompatible_overrides(tmp_path, overrides):
    with pytest.raises(ValueError):
        Library(tmp_path).mutate({"action": "character", "name": "Bad", "theme": "Custom",
            "personality": "x", "background": "x", "role_tags": [],
            "animation": {"preset": "botanical", "overrides": overrides}}, profiles())


def test_animation_override_removal_restores_inheritance_and_keeps_ids(tmp_path):
    library = Library(tmp_path)
    library.mutate({"action": "character", "name": "Nova", "theme": "Custom",
        "personality": "x", "background": "x", "role_tags": [],
        "animation": {"preset": "botanical", "overrides": {"done": "flower-bloom"}}}, profiles())
    person = library.characters(profiles())[-1]
    library.mutate({"action": "character", "id": person["id"], "name": "Nova", "theme": "Custom",
        "personality": "x", "background": "x", "role_tags": [],
        "animation": {"preset": "cosmic", "overrides": {}}}, profiles())
    restored = library.characters(profiles())[-1]
    assert restored["id"] == person["id"]
    assert restored["animation"] == {"preset": "cosmic"}
