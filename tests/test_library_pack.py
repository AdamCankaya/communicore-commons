import base64
import json
from pathlib import Path

import pytest

from communicore.library import Library

ROOT = Path(__file__).resolve().parents[1]
PNG_DATA_URL = (
    "data:image/png;base64,"
    + base64.b64encode(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    ).decode("ascii")
)


def _profiles():
    return {
        "classic": (json.loads((ROOT / "agents.roster.json").read_text(encoding="utf-8")), b""),
    }


def test_export_import_round_trip_excludes_projects(tmp_path):
    profiles = _profiles()
    source = Library(tmp_path / "src")
    source.mutate({
        "action": "character",
        "name": "Fern",
        "theme": "Botanical",
        "personality": "Calm",
        "background": "Grows tests.",
        "role_tags": ["Testing"],
        "portrait": PNG_DATA_URL,
        "animation": {"preset": "botanical", "overrides": {"done": "flower-bloom"}},
    }, profiles)
    fern_id = next(c["id"] for c in source.characters(profiles) if c["name"] == "Fern")
    source.mutate({
        "action": "team",
        "name": "Garden Squad",
        "members": [{"id": fern_id, "aliases": ["Fern Thread"]}],
    }, profiles)
    source.mutate({"action": "assign", "project": "secret-project-hash", "teams": ["classic"]}, profiles)

    pack = source.export_pack(profiles)
    assert pack["format"] == "communicore-library-pack"
    assert pack["version"] == 1
    assert "projects" not in pack
    assert "secret-project-hash" not in json.dumps(pack)
    assert len(pack["characters"]) == 1
    assert len(pack["teams"]) == 1

    target = Library(tmp_path / "dst")
    dry = target.import_pack(pack, profiles, dry_run=True)
    assert dry["characters_added"] == 1
    assert dry["teams_added"] == 1
    assert [c["name"] for c in target.characters(profiles) if c.get("custom")] == []

    applied = target.import_pack(pack, profiles, dry_run=False)
    assert applied["characters_added"] == 1
    assert applied["teams_added"] == 1
    imported_fern = next(c for c in target.characters(profiles) if c["name"] == "Fern")
    assert imported_fern["animation"] == {"preset": "botanical", "overrides": {"done": "flower-bloom"}}
    payload, mime, _ = target.portrait(imported_fern["id"])
    assert mime == "image/png" and payload.startswith(b"\x89PNG\r\n\x1a\n")


def test_import_conflict_policies_and_builtin_protection(tmp_path):
    profiles = _profiles()
    lib = Library(tmp_path)
    lib.mutate({
        "action": "character",
        "name": "Wren",
        "theme": "Custom",
        "personality": "Original",
        "background": "",
        "role_tags": [],
    }, profiles)
    wren_id = next(c["id"] for c in lib.characters(profiles) if c["name"] == "Wren")
    pack = {
        "format": "communicore-library-pack",
        "version": 1,
        "characters": [
            {"id": wren_id, "name": "Wren", "theme": "Custom", "personality": "Updated", "background": "", "role_tags": []},
            {"id": "classic-01", "name": "Mira Sol", "theme": "Classic", "personality": "Fake", "background": "", "role_tags": []},
        ],
        "teams": [],
    }
    skipped = lib.import_pack(pack, profiles, conflict="skip")
    assert skipped["characters_skipped"] == 2
    assert len(skipped["conflicts"]) == 2
    assert next(c for c in lib.characters(profiles) if c["id"] == wren_id)["personality"] == "Original"

    duped = lib.import_pack(pack, profiles, conflict="duplicate")
    assert duped["characters_added"] == 2
    assert any(c["name"] == "Wren (copy)" for c in lib.characters(profiles))
    assert any(c["name"] == "Mira Sol (copy)" for c in lib.characters(profiles))

    overwritten = lib.import_pack(pack, profiles, conflict="overwrite")
    assert overwritten["characters_updated"] == 1
    assert next(c for c in lib.characters(profiles) if c["id"] == wren_id)["personality"] == "Updated"
    assert next(c for c in lib.characters(profiles) if c["id"] == "classic-01")["personality"] != "Fake"


def test_import_rejects_invalid_pack(tmp_path):
    lib = Library(tmp_path)
    with pytest.raises(ValueError, match="unsupported library pack"):
        lib.import_pack({"format": "wrong", "version": 1}, _profiles())
    with pytest.raises(ValueError, match="conflict"):
        lib.import_pack({"format": "communicore-library-pack", "version": 1}, _profiles(), conflict="nope")
