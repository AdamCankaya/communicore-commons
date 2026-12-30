import json

from fastapi.testclient import TestClient

from communicore import config
from communicore.api import ROOT, create_app

URL = "/api/workspaces"
HEADERS = {"X-CommuniCore": "1"}


def setup_projects(tmp_path):
    source = tmp_path / "config.toml"
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    source.write_text("[paths]\nroster = " + json.dumps(str(ROOT / "agents.roster.json"))
                      + "\navatars = " + json.dumps(str(ROOT / "assets/avatars"))
                      + '\nworkspaces = ["first"]\n', encoding="utf-8")
    return source, first, second


def dashboard(source, demo=False):
    return TestClient(create_app(config.load(source), source.parent, demo), base_url="http://127.0.0.1:4747")


def test_folder_picker_requires_local_live_request_and_never_adds_projects(tmp_path, monkeypatch):
    from unittest.mock import Mock

    source, _, second = setup_projects(tmp_path)
    pick = Mock(side_effect=[str(second), None, RuntimeError("private error"), None])
    monkeypatch.setattr("communicore.folder_picker.choose_folder", pick)
    url = URL + "/browse"
    with dashboard(source, demo=True) as client:
        assert client.post(url, headers=HEADERS).status_code == 403
    with dashboard(source) as client:
        assert client.post(url).status_code == 403
        assert client.post(url, headers={**HEADERS, "Origin": "https://example.org"}).status_code == 403
        pick.assert_not_called()
        before = client.get(URL).json()["projects"]
        assert client.post(url, headers=HEADERS).json() == {"path": str(second)}
        assert client.post(url, headers=HEADERS).json() == {"path": None}
        failure = client.post(url, headers=HEADERS)
        assert failure.status_code == 503 and "private error" not in failure.text
        assert client.post(url, headers=HEADERS).is_success
        assert client.get(URL).json()["projects"] == before


def test_picker_does_not_block_the_dashboard_or_open_twice(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    source, _, _ = setup_projects(tmp_path)
    opened, close = Event(), Event()

    def pick():
        opened.set()
        assert close.wait(5)

    monkeypatch.setattr("communicore.folder_picker.choose_folder", pick)
    with dashboard(source) as client, ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, URL + "/browse", headers=HEADERS)
        try:
            assert opened.wait(5)
            assert client.get("/api/health").is_success
            assert client.post(URL + "/browse", headers=HEADERS).status_code == 409
        finally:
            close.set()
        assert pending.result().json() == {"path": None}


def test_projects_live(tmp_path):
    source, first, second = setup_projects(tmp_path)
    with dashboard(source) as client:
        add = dict(path=str(second), roster="pavilion")
        assert client.post(URL, json=add).status_code == 403
        for bad in ("relative", str(source), str(tmp_path / "absent")):
            assert client.post(URL, json=dict(path=bad), headers=HEADERS).status_code == 422
        a, b = client.post(URL, json=add, headers=HEADERS).json()["projects"]
        assert client.post(URL, json=add, headers=HEADERS).status_code == 409
        assert a["inherits"] and not b["inherits"]
        assert a["active"] == b["active"] == 0
        assert a["personas"][0]["name"] == "Mira Sol"
        assert len(b["personas"]) == 24
        b["personas"] = [p for p in b["personas"] if p["theme"] == "Pavilion Crew"]
        assert b["personas"][0]["name"] == "Skipper"
        assert client.get(b["personas"][0]["avatar_sprite"]).status_code == 200
        assert len({client.get(p["personas"][0]["avatar_url"]).headers["etag"] for p in [a, b]}) == 2
        token = (tmp_path / ".ingest-token").read_text()
        auth = {"Authorization": "Bearer " + token}
        for path in (first, second):
            event = dict(workspace=str(path), runtime_id="same", status="thinking", agent_role="track_worker")
            state = client.post("/api/ingest", json=event, headers=auth).json()
            assert state["agent_id"].startswith("overflow-")  # role alone cannot identify an agent
        assert [p["active"] for p in client.get(URL).json()["projects"]] == [1, 1]
        assert client.delete(URL + "/" + a["id"], headers=HEADERS).is_success
        assert [s["workspace"] for s in client.get("/api/agents").json()] == [b["label"]]
        assert client.post("/api/ingest", json=dict(event, workspace=str(first)), headers=auth).status_code == 422
    with dashboard(source) as client:
        project, = client.get(URL).json()["projects"]
        assert project["roster"] == "pavilion" and project["id"] == b["id"]
        route = URL + "/" + project["id"]
        assert client.put(route, json={"roster": "missing"}, headers=HEADERS).status_code == 422
        assert client.put(route, json={"roster": ""}, headers=HEADERS).json()["projects"][0]["inherits"]
        assert client.delete(route, headers=HEADERS).json()["projects"] == []
        assert client.post("/api/ingest", json=event, headers=auth).status_code == 422
    assert config.load(source).workspaces == []
    assert first.is_dir() and second.is_dir()


def test_replay_does_not_write(tmp_path):
    source, _, second = setup_projects(tmp_path)
    before = source.read_bytes()
    with dashboard(source, True) as client:
        payload = client.post(URL, json={"path": "Second demo project", "teams": ["basil"]}, headers=HEADERS).json()
        assert payload["replay"] and len(payload["projects"]) == 2
        assert payload["projects"][-1]["teams"] == ["basil"]
    assert source.read_bytes() == before


def test_bundled_named_threads_and_private_rules(tmp_path):
    source, first, _ = setup_projects(tmp_path)
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    with source.open("a", encoding="utf-8") as out:
        out.write('codex = ["sessions"]\n[workspace_rosters]\n"first" = "basil"\n')
    people = json.loads((ROOT / "agents.basil.roster.json").read_text(encoding="utf-8"))
    index = tmp_path / "session_index.jsonl"
    index.write_text("".join(json.dumps(dict(id="thread-" + p["id"], thread_name=p["match_thread_titles"][0]))
                             + "\n" for p in people), encoding="utf-8")
    with dashboard(source) as client:
        project, = client.get(URL).json()["projects"]
        assert [p["name"] for p in project["personas"] if p["theme"] == "BASIL"] == [
            "Atlas", "Ada", "Max", "Sentinel", "Sage", "Athena", "Clara", "Iris"
        ]
        assert all("read_only" not in persona for persona in project["personas"])
        assert "match_thread_titles" not in str(project)
        token = (tmp_path / ".ingest-token").read_text()
        assert client.get("/api/agents").json() == []
        basil = [member for member in project["personas"] if member["theme"] == "BASIL"]
        for count, p in enumerate(reversed(basil), 1):
            assert client.get(p["avatar_url"]).headers["content-type"] == "image/png"
            event = dict(workspace=str(first), runtime_id="thread-" + p["id"].split("-")[-1], status="thinking")
            result = client.post("/api/ingest", json=event, headers={"Authorization": "Bearer " + token})
            assert result.json()["agent_id"] == p["id"]
            if count in (3, 8):
                agents = client.get("/api/agents").json()
                assert len(agents) == len({a["agent_id"] for a in agents}) == count


def test_library_characters_and_local_edits(tmp_path):
    source, _, _ = setup_projects(tmp_path)
    with dashboard(source) as client:
        url = "/api/library"
        people = client.get(url).json()["characters"]
        assert len({p["id"] for p in people}) == len(people) == 24
        assert {p["theme"] for p in people} == {"Classic", "Pavilion Crew", "BASIL"}
        assert all(client.get(p["avatar_url"]).is_success for p in people)
        data = dict(action="character", name="Luna", theme="Night", role_tags=["design"])
        for invalid in ({"preset": "future"}, {"preset": "calm", "html": "<script>"}, {"preset": []}, {"preset": "calm", "overrides": {"error": "flower-bloom"}}):
            assert client.post(url, json=dict(data, animation=invalid), headers=HEADERS).status_code == 422
        data["animation"] = {"preset": "cosmic", "overrides": {"done": "star-burst"}}
        assert client.post(url, json=data).status_code == 403
        assert client.post(url, json=data, headers=HEADERS).is_success
        person = client.get(url).json()["characters"][-1]
        assert person["name"] == "Luna" and "portrait" not in person
        assert person["animation"] == data["animation"]
        assert client.get(person["avatar_url"]).is_success
        team = dict(action="team", name="Night crew", members=[person["id"]])
        catalog = client.post(url, json=team, headers=HEADERS).json()
        team_id = catalog["library"]["teams"][-1]["id"]
        project_id = catalog["projects"][0]["id"]
        assignment = dict(action="assign", project=project_id, teams=[team_id])
        assigned = client.post(url, json=assignment, headers=HEADERS).json()["projects"][0]
        assert assigned["teams"] == [team_id]
        member = next(p for p in assigned["personas"] if p["id"] == person["id"])
        assert member["animation"] == data["animation"]
        expected_animation = data["animation"]
        del data["animation"]
        assert client.post(url, json=dict(data, id=person["id"]), headers=HEADERS).is_success
    with dashboard(source) as client:
        restored = client.get(url).json()["characters"][-1]
        assert restored["id"] == person["id"]
        assert restored["animation"] == expected_animation
    with dashboard(source, demo=True) as client:
        assert len(client.get(url).json()["characters"]) == 24


def test_teams_use_members_from_any_theme(tmp_path):
    source, _, _ = setup_projects(tmp_path)
    with dashboard(source) as client:
        url = "/api/library"
        teams = client.get(url).json()["teams"]
        assert {team["id"] for team in teams} == {"classic", "basil", "pavilion"}
        members = [t["members"][0] for t in teams]
        data = dict(action="team", name="Three themes", members=members)
        result = client.post(url, json=data, headers=HEADERS).json()
        custom = result["library"]["teams"][-1]
        assert custom["members"] == members
        data.update(id=custom["id"], name="Renamed")
        assert client.post(url, json=data, headers=HEADERS).is_success
        assert client.get(url).json()["teams"][-1]["name"] == "Renamed"
        for identifier, status in [("basil", 422), (custom["id"], 200)]:
            assert client.post(url, json={"action": "delete-team", "id": identifier},
                               headers=HEADERS).status_code == status


def test_project_teams_persist_independently(tmp_path):
    source, _, second = setup_projects(tmp_path)
    with dashboard(source) as client:
        data = dict(path=str(second), teams=["basil"])
        result = client.post(URL, headers=HEADERS, json=data).json()["projects"]
        first, added = result
        assert added["teams"] == ["basil"]
        for ids in [["classic", "pavilion"], [], ["basil", "classic"]]:
            assignment = dict(action="assign", project=added["id"], teams=ids)
            response = client.post("/api/library", headers=HEADERS, json=assignment)
            assert response.json()["projects"][1]["teams"] == ids
        assert client.post("/api/library", headers=HEADERS,
                           json=dict(assignment, teams=["unknown"])).status_code == 422
    with dashboard(source) as client:
        projects = client.get(URL).json()["projects"]
        assert projects[0]["teams"] == first["teams"]
        assert projects[1]["teams"] == ["basil", "classic"]


def test_upgrade_preserves_manual_character_and_files(tmp_path):
    from communicore.bindings import Bindings
    from communicore.telemetry.engine import workspace_label
    source, first, _ = setup_projects(tmp_path)
    with source.open("a", encoding="utf-8") as stream:
        stream.write('\n[workspace_rosters]\n"first" = "pavilion"\n')
    before = source.read_bytes()
    db = Bindings(tmp_path / "bindings.sqlite")
    scope = workspace_label(first).split(" ")[-1]
    db.assign(scope, "manual", ["03"])
    db.rebind(scope, "manual", "03", active_runtime_ids=set())
    db.close()
    for _ in range(2):
        with dashboard(source) as client:
            project, = client.get(URL).json()["projects"]
            assert project["teams"] == ["pavilion"]
            auth = {"Authorization": "Bearer " + (tmp_path / ".ingest-token").read_text()}
            data = dict(runtime_id="manual", workspace=str(first), status="tool", agent_nickname="Atlas")
            assert client.post("/api/ingest", json=data, headers=auth).json()["agent_id"] == "pavilion-03"
    assert (tmp_path / "config.toml.pre-library").read_bytes() == before == source.read_bytes()
    original = Bindings(tmp_path / "bindings.sqlite.pre-library")
    assert original.current(scope, "manual") == "03"
    original.close()


def test_character_source_refreshes_without_restart(tmp_path):
    import time
    source, _, _ = setup_projects(tmp_path)
    local = tmp_path / "characters.json"
    data = json.loads((ROOT / "agents.roster.json").read_text(encoding="utf8"))
    local.write_text(json.dumps(data), encoding="utf8")
    source.write_text(source.read_text().replace(json.dumps(str(ROOT / "agents.roster.json")),
                                                json.dumps(str(local))), encoding="utf8")
    with dashboard(source) as client:
        data[0]["name"] = "Updated local character"
        local.write_text(json.dumps(data), encoding="utf8")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if client.get("/api/library").json()["characters"][0]["name"] == data[0]["name"]:
                break
            time.sleep(0.2)
        assert client.get(URL).json()["projects"][0]["personas"][0]["name"] == data[0]["name"]


def test_agents_md_auto_maps_team_details_and_refreshes_live(tmp_path):
    import time

    source, _, second = setup_projects(tmp_path)
    guide_path = second / "agents.md"
    guide_path.write_text(
        """# PhDNeural

## Agents

| ID | Name | Role | Personality | Background | Code | Aliases |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | Atlas | Clinical Endpoints Lead | Rigorous and calm. | Audits source cohorts. | A | Cohort Lead |
| 02 | Ada | Pipeline Engineer | Practical and exact. | Cleans clinical exports. | B | ETL Lead |
| 03 | Max | Model Evaluator | Analytical. | Benchmarks neural baselines. | C | Eval Lead |
| 08 | Iris | Bio Advisor (Read-Only) | Observant. | Advisory review only. | BIO | Bio Review |
""",
        encoding="utf-8",
    )
    with dashboard(source) as client:
        # No team selected -> auto-detects BASIL and maps all guide details.
        payload = client.post(URL, headers=HEADERS, json={"path": str(second), "teams": []}).json()
        added = payload["projects"][1]
        assert added["teams"] == ["basil"]
        assert added["guide"] == {
            "filename": "agents.md",
            "entries_found": 4,
            "matched_count": 4,
            "unmatched_names": [],
            "matched_teams": ["basil"],
        }
        assert "Cohort Lead" not in json.dumps(added["personas"])
        atlas = next(p for p in added["personas"] if p["id"] == "basil-01")
        iris = next(p for p in added["personas"] if p["id"] == "basil-08")
        assert atlas["guide_source"] == "agents.md"
        assert atlas["guide_role"] == "Clinical Endpoints Lead"
        assert atlas["personality"] == "Rigorous and calm."
        assert atlas["background"] == "Audits source cohorts."
        assert atlas["role_tags"] == ["A"]
        assert "read_only" not in iris

        # Matching uses guide aliases while keeping read_only strictly from telemetry.
        auth = {"Authorization": "Bearer " + (tmp_path / ".ingest-token").read_text()}
        mapped_event = client.post(
            "/api/ingest",
            headers=auth,
            json={"workspace": str(second), "runtime_id": "cohort-1", "status": "thinking",
                  "thread_title": "Cohort Lead"},
        ).json()
        assert mapped_event["agent_id"] == "basil-01"
        iris_event = client.post(
            "/api/ingest",
            headers=auth,
            json={"workspace": str(second), "runtime_id": "bio-1", "status": "thinking",
                  "thread_title": "Bio Review"},
        ).json()
        assert iris_event["agent_id"] == "basil-08"
        assert iris_event["read_only"] is None

        # Removing an auto-assigned team stays removed.
        removed = client.post(
            "/api/library", headers=HEADERS,
            json={"action": "assign", "project": added["id"], "teams": []},
        ).json()["projects"][1]
        assert removed["teams"] == []

        # Live edit refreshes persona fields without restart.
        guide_path.write_text(
            "| Name | Role | Personality |\n| --- | --- | --- |\n| Atlas | Updated Lead | Even calmer. |\n",
            encoding="utf-8",
        )
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            proj = client.get(URL).json()["projects"][1]
            atlas_now = next(p for p in proj["personas"] if p["id"] == "basil-01")
            if atlas_now.get("guide_role") == "Updated Lead":
                break
            time.sleep(0.2)
        assert atlas_now["guide_role"] == "Updated Lead"
        assert atlas_now["personality"] == "Even calmer."

        # Deleting agents.md clears guide metadata on refresh.
        guide_path.unlink()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            proj = client.get(URL).json()["projects"][1]
            if "guide" not in proj:
                break
            time.sleep(0.2)
        assert "guide" not in proj
        atlas_reset = next(p for p in proj["personas"] if p["id"] == "basil-01")
        assert "guide_role" not in atlas_reset

    # Demo Mode never reads local agents.md files.
    with dashboard(source, demo=True) as client:
        demo_projects = client.get(URL).json()["projects"]
        assert all("guide" not in p for p in demo_projects)


def test_agents_md_respects_explicit_team_selection(tmp_path):
    source, _, second = setup_projects(tmp_path)
    (second / "AGENTS.md").write_text(
        "| Name | Role | Personality |\n| --- | --- | --- |\n"
        "| Atlas | Endpoints | Careful |\n| Ada | Pipelines | Methodical |\n",
        encoding="utf-8",
    )
    with dashboard(source) as client:
        added = client.post(
            URL, headers=HEADERS, json={"path": str(second), "teams": ["classic"]},
        ).json()["projects"][1]
        assert added["teams"] == ["classic"]
        atlas = next(p for p in added["personas"] if p["id"] == "basil-01")
        assert atlas["guide_role"] == "Endpoints"


def test_oversized_agents_md_surfaces_diagnostic_warning(tmp_path):
    from communicore.agents_md import MAX_AGENTS_MD_BYTES

    source, first, _ = setup_projects(tmp_path)
    (first / "AGENTS.md").write_text("a" * (MAX_AGENTS_MD_BYTES + 1), encoding="utf-8")
    with dashboard(source) as client:
        project = client.get(URL).json()["projects"][0]
        assert "256 KiB" in project["guide"]["error"]
        warnings = client.get("/api/diagnostics").json()["warnings"]
        assert any("256 KiB" in warning for warning in warnings)
