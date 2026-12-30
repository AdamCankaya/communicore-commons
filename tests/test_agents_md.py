import json
from pathlib import Path

import pytest

from communicore.agents_md import (
    MAX_AGENTS_MD_BYTES,
    find_agents_md,
    load_project_guide,
    map_guide_to_characters,
    parse_agents_md,
)
from communicore.library import Library

ROOT = Path(__file__).resolve().parents[1]


def _library_data():
    profiles = {}
    for key, filename in (
        ("classic", "agents.roster.json"),
        ("pavilion", "agents.pavilion.roster.json"),
        ("basil", "agents.basil.roster.json"),
    ):
        profiles[key] = (json.loads((ROOT / filename).read_text(encoding="utf-8")), b"")
    lib = Library(ROOT, demo=True)
    return lib.characters(profiles), lib.teams(profiles)


BASIL_TABLE_MD = """# PhDNeural — Agent Guide

Overview of the BASIL multi-agent research team.

## Agents

| ID | Name | Role | Personality | Background | Code | Aliases |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | **Atlas** | Data Acquisition & Clinical Endpoints | Evidence-first and thorough. | Curates clinical cohort definitions. | A | Agent 01; A |
| 02 | **Ada** | Data Engineering & Preprocessing | Methodical and pragmatic. | Builds reproducible ETL pipelines. | B | Agent 02; B |
| 03 | **Max** | Machine Learning & Model Evaluation | Analytical and hypothesis-driven. | Trains and benchmarks neural models. | C | Agent 03; C |
| 04 | **Sentinel** | Integration, Automation & Research Integrity | Vigilant about dependencies. | Maintains CI and provenance checks. | INTEGRATION | Agent 04 |
| 05 | **Sage** | Scientific & Statistical Review | Skeptical and independent. | Reviews power, bias, and leakage. | SCIENTIFIC_REVIEW | Agent 05 |
| 06 | **Athena** | Literature Review & Dissertation Development | Reflective and exact with citations. | Synthesizes prior work into chapters. | SCHOLARSHIP | Agent 06 |
| 07 | **Clara** | Research Governance & Scientific Approvals | Structured and transparent. | Tracks IRB and milestone approvals. | RESEARCH_GOVERNANCE | Agent 07 |
| 08 | **Iris** | Biological Validation & Decision Support (Read-Only) | Observant and advisory. | Interprets biological plausibility. | BIOLOGICAL_ADVISOR | Agent 08; Bio Advisor |
"""

BASIL_HEADINGS_MD = """# Project Instructions

## Workflow
Use feature branches and run pytest before committing.

## Security
Never commit credentials or patient data.

## Agent Roster

### 01 — Atlas | Data Acquisition & Clinical Endpoints
- **Personality:** Curiously methodical with cohorts.
- **Background:** Verifies inclusion and exclusion criteria.
- **Aliases:** Cohort Lead, 01 — PhDNeural Atlas

### 08 — Iris | Biological Validation (Read-Only)
**Personality:** Calm, observant biological reviewer.
Provides pathway checks without editing training code.
"""

BULLETS_MD = """# Studio Notes

## Team
- **01 — Atlas** (`01`): Role: Clinical data steward. Personality: Careful with sources.
- **Ada**
  - Role: Feature pipeline engineer
  - Personality: Direct and systematic.
  - Background: Keeps preprocessing deterministic.
- **Sprout**: UX guide. Warm and concise.
"""


def test_parses_basil_table_and_maps_all_eight_characters():
    characters, teams = _library_data()
    guide = parse_agents_md(BASIL_TABLE_MD, filename="agents.md", teams=teams)
    assert len(guide.entries) == 8
    assert "basil" in guide.mentioned_teams

    mapped = map_guide_to_characters(guide, characters, teams)
    assert mapped.recommended_teams == ("basil",)
    assert mapped.summary == {
        "filename": "agents.md",
        "entries_found": 8,
        "matched_count": 8,
        "unmatched_names": [],
        "matched_teams": ["basil"],
    }
    assert set(mapped.overrides) == {f"basil-0{i}" for i in range(1, 9)}
    assert mapped.overrides["basil-01"]["personality"] == "Evidence-first and thorough."
    assert mapped.overrides["basil-01"]["background"] == "Curates clinical cohort definitions."
    assert mapped.overrides["basil-01"]["role"] == "Data Acquisition & Clinical Endpoints"
    assert mapped.overrides["basil-01"]["role_tags"] == ["A"]
    assert mapped.overrides["basil-08"]["role"] == "Biological Validation & Decision Support (Read-Only)"
    assert "read_only" not in mapped.overrides["basil-08"]
    assert "Bio Advisor" in mapped.overrides["basil-08"]["aliases"]


def test_parses_heading_sections_and_skips_non_agent_sections():
    characters, teams = _library_data()
    guide = parse_agents_md(BASIL_HEADINGS_MD, filename="AGENTS.md", teams=teams)
    names = [entry.name for entry in guide.entries]
    assert names == ["Atlas", "Iris"]

    mapped = map_guide_to_characters(guide, characters, teams)
    assert mapped.recommended_teams == ("basil",)
    assert mapped.overrides["basil-01"]["role"] == "Data Acquisition & Clinical Endpoints"
    assert mapped.overrides["basil-01"]["personality"] == "Curiously methodical with cohorts."
    assert mapped.overrides["basil-01"]["background"] == "Verifies inclusion and exclusion criteria."
    assert "Cohort Lead" in mapped.overrides["basil-01"]["aliases"]
    assert mapped.overrides["basil-08"]["personality"] == "Calm, observant biological reviewer."
    assert "pathway checks" in mapped.overrides["basil-08"]["background"]


def test_parses_bullet_list_rosters():
    characters, teams = _library_data()
    guide = parse_agents_md(BULLETS_MD, filename="agents.md", teams=teams)
    by_name = {entry.name: entry for entry in guide.entries}
    assert set(by_name) == {"Atlas", "Ada", "Sprout"}
    assert by_name["Atlas"].role == "Clinical data steward"
    assert by_name["Atlas"].personality == "Careful with sources."
    assert by_name["Ada"].role == "Feature pipeline engineer"
    assert by_name["Ada"].background == "Keeps preprocessing deterministic."
    assert by_name["Sprout"].role == "UX guide"
    assert by_name["Sprout"].personality == "Warm and concise."

    mapped = map_guide_to_characters(guide, characters, teams)
    assert "basil-01" in mapped.overrides
    assert "basil-02" in mapped.overrides
    assert "pavilion-03" in mapped.overrides
    assert mapped.recommended_teams == ("basil",)


def test_skips_fenced_code_blocks_and_classic_prose_false_positive():
    characters, teams = _library_data()
    doc = """# Notes
We use a classic pipeline design.

```markdown
| ID | Name | Role | Personality |
| --- | --- | --- | --- |
| 01 | Atlas | Fake Role | Fake Personality |
```

## Agents
| Name | Role | Personality |
| --- | --- | --- |
| UnmappedBot | Helper | Friendly |
"""
    guide = parse_agents_md(doc, teams=teams)
    assert "classic" not in guide.mentioned_teams
    assert [entry.name for entry in guide.entries] == ["UnmappedBot"]

    mapped = map_guide_to_characters(guide, characters, teams)
    assert mapped.overrides == {}
    assert mapped.recommended_teams == ()
    assert mapped.summary["unmatched_names"] == ["UnmappedBot"]


def test_redacts_secrets_env_and_home_paths():
    doc = """## Agents
| Name | Role | Personality | Background |
| --- | --- | --- | --- |
| Atlas | Uses OPENAI_API_KEY=sk-1234567890abcdef | Reads /Users/alice/private | Token: secretvalue |
"""
    guide = parse_agents_md(doc, redact_env=True, redact_paths=True)
    entry = guide.entries[0]
    assert "sk-1234567890abcdef" not in entry.role
    assert "/Users/alice" not in entry.personality
    assert "secretvalue" not in entry.background


def test_discovers_case_insensitive_file_and_rejects_symlink_escape(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("# Secret\n", encoding="utf-8")

    # Symlink pointing outside project root must be ignored.
    link = project / "AGENTS.md"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks unavailable in this environment")
    assert find_agents_md(project) is None

    link.unlink()
    guide_file = project / "agents.md"
    guide_file.write_text(BASIL_TABLE_MD, encoding="utf-8")
    assert find_agents_md(project) == guide_file.resolve()


def test_rejects_oversized_agents_md(tmp_path):
    project = tmp_path / "big"
    project.mkdir()
    (project / "AGENTS.md").write_text("x" * (MAX_AGENTS_MD_BYTES + 1), encoding="utf-8")
    guide = load_project_guide(project)
    assert guide is not None
    assert guide.error and "256 KiB" in guide.error


def test_follows_referenced_registry_and_team_directory_and_blocks_escapes(tmp_path):
    characters, teams = _library_data()
    outside = tmp_path / "outside_registry.json"
    outside.write_text(json.dumps({"roles": [{"id": "01", "name": "Evil"}]}), encoding="utf-8")

    project = tmp_path / "phd"
    agents_dir = project / "BASIL" / "docs" / "agents"
    commons_dir = project / "BASIL" / "docs" / "commons"
    agent01_dir = agents_dir / "agent_01"
    for folder in (agents_dir, commons_dir, agent01_dir):
        folder.mkdir(parents=True)

    (project / "AGENTS.md").write_text(
        """## Workflow
Run pytest before committing.

## Seven permanent BASIL roles
Use BASIL/docs/agents/INVESTIGATOR_GUIDE.md for exact titles.
Match BASIL/docs/agents/agent_registry.json to charters.
Ignore ../outside_registry.json.
""",
        encoding="utf-8",
    )
    (agents_dir / "INVESTIGATOR_GUIDE.md").write_text(
        "Consult `BASIL/docs/commons/TEAM_DIRECTORY.md` for team profiles.\n",
        encoding="utf-8",
    )
    (agents_dir / "agent_registry.json").write_text(
        json.dumps(
            {
                "roles": [
                    {
                        "id": "01",
                        "title": "01 — BASIL | Data Acquisition & Clinical Endpoints",
                        "identifier": "A",
                        "summary": "Verify provenance and endpoint contracts.",
                        "charter": "BASIL/docs/agents/agent_01/ROLE.md",
                    },
                    {
                        "id": "02",
                        "title": "02 — BASIL | Data Engineering & Preprocessing",
                        "identifier": "B",
                        "summary": "Build reproducible pipelines.",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (commons_dir / "TEAM_DIRECTORY.md").write_text(
        """# Meet the BASIL team

## 01 — Atlas | Data Acquisition & Clinical Endpoints

![Atlas portrait](../../assets/atlas.png)

**The Investigator** · `A` · [Charter](../agents/agent_01/ROLE.md)

Meticulous, methodical and curious. Atlas follows evidence patiently.

Data provenance, clinical endpoint definitions and dataset quality.

[First invitation](https://example.org/discussions/1) — Say hello.

## 02 — Ada | Data Engineering & Preprocessing

**The Architect** · `B`

Systematic, pragmatic and quietly creative.
""",
        encoding="utf-8",
    )
    (agent01_dir / "PERSONALITY.md").write_text(
        "# 01 — Atlas | Data Acquisition & Clinical Endpoints\n\nFallback note.\n",
        encoding="utf-8",
    )

    guide = load_project_guide(project, teams=teams)
    assert guide is not None
    assert guide.sources == ("AGENTS.md", "TEAM_DIRECTORY.md", "agent_registry.json")
    assert all(path.resolve().is_relative_to(project.resolve()) for path in guide.source_files)
    assert all(entry.name != "Evil" for entry in guide.entries)

    mapped = map_guide_to_characters(guide, characters, teams)
    assert mapped.recommended_teams == ("basil",)
    assert mapped.summary["matched_count"] == 2
    assert mapped.summary["sources"] == ["AGENTS.md", "TEAM_DIRECTORY.md", "agent_registry.json"]

    atlas = mapped.overrides["basil-01"]
    assert atlas["role"] == "Data Acquisition & Clinical Endpoints"
    assert atlas["personality"] == "Meticulous, methodical and curious. Atlas follows evidence patiently."
    assert atlas["background"] == "Data provenance, clinical endpoint definitions and dataset quality."
    assert atlas["role_tags"] == ["The Investigator", "A"]
    assert "01 — Atlas | Data Acquisition & Clinical Endpoints" in atlas["aliases"]
    assert "01 — BASIL | Data Acquisition & Clinical Endpoints" in atlas["aliases"]

    ada = mapped.overrides["basil-02"]
    assert ada["role_tags"] == ["The Architect", "B"]
    assert ada["background"] == "Build reproducible pipelines."

    # Editing a referenced TEAM_DIRECTORY.md invalidates the cache immediately.
    (commons_dir / "TEAM_DIRECTORY.md").write_text(
        "## 01 — Atlas | Data Acquisition & Clinical Endpoints\n\n"
        "**The Investigator** · `A`\n\nUpdated curiosity note.\n",
        encoding="utf-8",
    )
    reloaded = load_project_guide(project, teams=teams)
    assert reloaded is not None
    remapped = map_guide_to_characters(reloaded, characters, teams)
    assert remapped.overrides["basil-01"]["personality"] == "Updated curiosity note."


def test_parses_combined_persona_archetype_and_role_table_for_iris():
    characters, teams = _library_data()
    doc = """## BASIL Team — Eight Permanent Agents

| ID · persona | Archetype and style | Official role and contribution | Records |
| --- | --- | --- | --- |
| 01 · [Atlas](assets/atlas.png) · Male, he/him | The Investigator · Meticulous and curious | **Data Acquisition & Clinical Endpoints** · Provenance and quality | [Role](r.md) |
| 08 · [Iris](https://example.org/iris.png) · Female, she/her | The Biological Interpreter · Warm and scientifically skeptical | **Biological Expert Advisor** · Independent biological interpretation | [Role](r.md) |
"""
    guide = parse_agents_md(doc, filename="AGENTS.md", teams=teams)
    mapped = map_guide_to_characters(guide, characters, teams)
    assert mapped.summary["matched_count"] == 2
    assert mapped.recommended_teams == ("basil",)
    iris = mapped.overrides["basil-08"]
    assert iris["role"] == "Biological Expert Advisor"
    assert iris["role_tags"] == ["The Biological Interpreter"]
    assert iris["personality"] == "Warm and scientifically skeptical"
    assert iris["background"] == "Independent biological interpretation"
    assert "read_only" not in iris
