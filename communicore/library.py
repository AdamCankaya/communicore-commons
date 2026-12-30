"""Persistent character library, reusable teams, and per-project team choices."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

from .roster import animation_config

_THEMES = {
    "classic": "Classic",
    "pavilion": "Pavilion Crew",
    "basil": "BASIL",
}
_MAX_PORTRAIT = 2 * 1024 * 1024
_GENERIC = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">'
    b'<rect width="96" height="96" rx="48" fill="#203351"/>'
    b'<circle cx="48" cy="35" r="17" fill="#f7f4eb"/>'
    b'<path d="M16 88q7-30 32-30t32 30" fill="#f7f4eb"/></svg>'
)
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def character_id(theme: str, old_id: str) -> str:
    """Return a stable, globally unique library id for an existing character."""
    prefix = re.sub(r"[^a-z0-9_-]+", "-", theme.casefold()).strip("-") or "theme"
    suffix = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(old_id)).strip("-") or "character"
    # Preserve readable IDs for ordinary built-in keys and disambiguate custom
    # keys that would otherwise collapse to the same normalized prefix.
    if theme != prefix:
        prefix += "-" + hashlib.sha256(theme.encode("utf-8")).hexdigest()[:8]
    result = f"{prefix}-{suffix}"
    if len(result) > 64:
        digest = hashlib.sha256(result.encode()).hexdigest()[:10]
        result = f"{result[:53]}-{digest}"
    return result


class Library:
    """JSON-backed local library. Demo mutations remain in memory."""

    def __init__(self, directory: Path, demo: bool = False):
        self.path = Path(directory) / "character-library.json"
        self.demo = demo
        self._state: dict[str, Any] = {"characters": [], "teams": [], "projects": {}}
        self._disk_stamp: tuple[int, int] | None = None
        if not demo:
            self.reload({})

    @staticmethod
    def _validate_state(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError("character library must be an object")
        if set(value) - {"characters", "teams", "projects"}:
            raise ValueError("character library has unsupported fields")
        characters = value.get("characters", [])
        teams = value.get("teams", [])
        projects = value.get("projects", {})
        if not isinstance(characters, list) or not isinstance(teams, list) or not isinstance(projects, dict):
            raise ValueError("invalid character library structure")
        character_ids: set[str] = set()
        for item in characters:
            if not isinstance(item, dict) or not _SAFE_ID.fullmatch(str(item.get("id", ""))):
                raise ValueError("invalid character entry")
            if item["id"] in character_ids:
                raise ValueError("duplicate character id")
            character_ids.add(item["id"])
            for key in ("name", "theme", "personality", "background"):
                if not isinstance(item.get(key), str) or (key in ("name", "theme") and not item[key].strip()):
                    raise ValueError(f"character {item['id']} needs {key}")
            if not isinstance(item.get("role_tags", []), list):
                raise ValueError("character role_tags must be an array")
            if "animation" in item:
                animation_config(item["animation"])
            if "portrait" in item:
                Library._decode_portrait(item["portrait"])
        team_ids: set[str] = set()
        for team in teams:
            if (not isinstance(team, dict) or not _SAFE_ID.fullmatch(str(team.get("id", "")))
                    or team.get("builtin") is not False or not isinstance(team.get("members"), list)):
                raise ValueError("invalid custom team")
            if team["id"] in team_ids:
                raise ValueError("duplicate team id")
            team_ids.add(team["id"])
            if not isinstance(team.get("name"), str) or not team["name"].strip():
                raise ValueError("team needs a name")
            for member in team["members"]:
                if not isinstance(member, dict) or not _SAFE_ID.fullmatch(str(member.get("id", ""))):
                    raise ValueError("invalid team member")
                if not isinstance(member.get("aliases", []), list) or any(
                    not isinstance(alias, str) or not alias.strip() for alias in member.get("aliases", [])
                ):
                    raise ValueError("team aliases must be non-empty strings")
        for project, ids in projects.items():
            if not isinstance(project, str) or not project or not isinstance(ids, list) or any(
                not isinstance(team_id, str) or not _SAFE_ID.fullmatch(team_id) for team_id in ids
            ):
                raise ValueError("invalid project team assignment")
        return {"characters": characters, "teams": teams, "projects": projects}

    @staticmethod
    def _decode_portrait(value: Any) -> tuple[bytes, str]:
        if not isinstance(value, str) or len(value) > (_MAX_PORTRAIT * 2):
            raise ValueError("portrait data is too large")
        match = re.fullmatch(r"data:(image/png|image/jpeg);base64,([A-Za-z0-9+/]+={0,2})", value)
        if not match:
            raise ValueError("portrait must be a PNG or JPEG data URL")
        try:
            payload = base64.b64decode(match.group(2), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("portrait is not valid base64") from None
        if not payload or len(payload) > _MAX_PORTRAIT:
            raise ValueError("portrait must be at most 2 MiB")
        signature = b"\x89PNG\r\n\x1a\n" if match.group(1) == "image/png" else b"\xff\xd8\xff"
        if not payload.startswith(signature):
            raise ValueError("portrait bytes do not match their image type")
        return payload, match.group(1)

    def reload(self, profiles: dict[str, Any] | None = None) -> None:
        """Reload persisted state when it changes, rejecting malformed edits."""
        if self.demo or not self.path.exists():
            return
        stat = self.path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp == self._disk_stamp:
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read character library: {exc}") from exc
        # Older/imported libraries can name a preset introduced after they
        # were saved. Keep the character and use the documented Classic fallback.
        if isinstance(loaded, dict) and isinstance(loaded.get("characters"), list):
            for character in loaded["characters"]:
                if isinstance(character, dict) and "animation" in character:
                    character["animation"] = animation_config(character["animation"], importing=True)
        self._state = self._validate_state(loaded)
        self._disk_stamp = stamp

    def _save(self, state: dict[str, Any]) -> None:
        state = self._validate_state(state)
        if not self.demo:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                shutil.copy2(self.path, self.path.with_suffix(self.path.suffix + ".bak"))
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                                 delete=False, suffix=".tmp") as stream:
                    temp_name = stream.name
                    json.dump(state, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                Path(temp_name).replace(self.path)
            finally:
                if temp_name and Path(temp_name).exists():
                    Path(temp_name).unlink()
            stat = self.path.stat()
            self._disk_stamp = (stat.st_mtime_ns, stat.st_size)
        self._state = state

    @staticmethod
    def _theme(key: str) -> str:
        return _THEMES.get(key.casefold(), key.replace("_", " ").title())

    def characters(self, profiles: dict[str, Any]) -> list[dict[str, Any]]:
        """Merge presets into one list with stable namespaced IDs and themes."""
        result: list[dict[str, Any]] = []
        ids: set[str] = set()
        for key, profile in profiles.items():
            members = profile[0] if isinstance(profile, tuple) else profile
            for raw in members:
                old_id = str(raw["id"])
                item = dict(raw)
                item["theme"] = self._theme(key)
                item["id"] = character_id(key, old_id)
                if item["id"] in ids:
                    raise ValueError("built-in character ids are not unique")
                ids.add(item["id"])
                result.append(item)
        for item in self._state["characters"]:
            public = dict(item, avatar=item["id"], custom=True, avatar_url=self._custom_url(item))
            public.pop("portrait", None)
            result.append(public)
        return result

    @staticmethod
    def _custom_url(item: dict[str, Any]) -> str:
        version = hashlib.sha256(str(item.get("portrait", "")).encode()).hexdigest()[:16]
        return f"/api/portraits/{item['id']}?v={version}"

    def teams(self, profiles: dict[str, Any]) -> list[dict[str, Any]]:
        output = []
        for key, profile in profiles.items():
            members = profile[0] if isinstance(profile, tuple) else profile
            output.append({
                "id": key,
                "name": self._theme(key),
                "builtin": True,
                "members": [{
                    "id": character_id(key, member["id"]),
                    "aliases": list(dict.fromkeys(
                        [member["name"], *member.get("match_nicknames", []), *member.get("match_thread_titles", [])]
                    )),
                } for member in members],
            })
        output.extend(dict(team, members=[dict(member) for member in team["members"]])
                      for team in self._state["teams"])
        return output

    def assigned(self, project_id: str) -> list[str] | None:
        value = self._state["projects"].get(project_id)
        return list(value) if value is not None else None

    def mutate(self, data: dict[str, Any], profiles: dict[str, Any]) -> None:
        """Validate and persist a character, team, assignment, or migration."""
        self.reload(profiles)
        if not isinstance(data, dict):
            raise ValueError("request must be an object")
        state = json.loads(json.dumps(self._state))
        action = data.get("action")
        all_characters = {item["id"]: item for item in self.characters(profiles)}
        all_teams = {team["id"]: team for team in self.teams(profiles)}
        if action == "initialize":
            projects = data.get("projects", {})
            if not isinstance(projects, dict):
                raise ValueError("projects must be an object")
            for project, teams in projects.items():
                if not isinstance(project, str) or not project or not isinstance(teams, list):
                    raise ValueError("invalid project initialization")
                self._check_team_ids(teams, all_teams)
                state["projects"].setdefault(project, list(dict.fromkeys(teams)))
        elif action == "assign":
            project, teams = data.get("project"), data.get("teams")
            if not isinstance(project, str) or not project or not isinstance(teams, list):
                raise ValueError("project and teams are required")
            self._check_team_ids(teams, all_teams)
            state["projects"][project] = list(dict.fromkeys(teams))
        elif action == "character":
            item = self._character_input(data)
            existing = next((candidate for candidate in state["characters"] if candidate["id"] == item.get("id")), None)
            if item.get("id") and existing is None:
                raise ValueError("only custom characters can be edited")
            if existing is None:
                item["id"] = "custom-" + uuid.uuid4().hex[:20]
                state["characters"].append(item)
            else:
                item["id"] = existing["id"]
                for key in ("portrait", "animation"):
                    if key not in item and key in existing:
                        item[key] = existing[key]
                state["characters"] = [item if candidate["id"] == item["id"] else candidate
                                        for candidate in state["characters"]]
        elif action == "team":
            team = self._team_input(data, all_characters)
            existing = next((candidate for candidate in state["teams"] if candidate["id"] == team.get("id")), None)
            if team.get("id") and existing is None:
                raise ValueError("only custom teams can be edited")
            if existing is None:
                team["id"] = "team-" + uuid.uuid4().hex[:20]
                state["teams"].append(team)
            else:
                team["id"] = existing["id"]
                state["teams"] = [team if candidate["id"] == team["id"] else candidate
                                   for candidate in state["teams"]]
        elif action == "delete-team":
            team_id = data.get("id")
            if not any(team["id"] == team_id for team in state["teams"]):
                raise ValueError("only custom teams can be deleted")
            state["teams"] = [team for team in state["teams"] if team["id"] != team_id]
            state["projects"] = {project: [team for team in team_ids if team != team_id]
                                  for project, team_ids in state["projects"].items()}
        else:
            raise ValueError("unknown library action")
        self._save(state)

    @staticmethod
    def _check_team_ids(team_ids: list[Any], teams: dict[str, dict[str, Any]]) -> None:
        if any(not isinstance(team_id, str) or team_id not in teams for team_id in team_ids):
            raise ValueError("unknown team")

    @staticmethod
    def _character_input(data: dict[str, Any]) -> dict[str, Any]:
        result = {key: data.get(key) for key in ("id", "name", "theme", "personality", "background")}
        result["role_tags"] = data.get("role_tags", [])
        if "animation" in data:
            result["animation"] = animation_config(data["animation"])
        for key in ("personality", "background"):
            result[key] = data.get(key, "")
        if result["id"] is not None and not _SAFE_ID.fullmatch(str(result["id"])):
            raise ValueError("invalid character id")
        for key in ("name", "theme", "personality", "background"):
            if not isinstance(result[key], str) or (key in ("name", "theme") and not result[key].strip()):
                raise ValueError(f"character needs {key}")
            result[key] = result[key].strip()
        if (not isinstance(result["role_tags"], list) or
                any(not isinstance(tag, str) or not tag.strip() for tag in result["role_tags"])):
            raise ValueError("role_tags must be non-empty strings")
        if data.get("portrait") is not None:
            result["portrait"] = data["portrait"]
            Library._decode_portrait(result["portrait"])
        return result

    @staticmethod
    def _team_input(data: dict[str, Any], characters: dict[str, dict[str, Any]]) -> dict[str, Any]:
        team_id = data.get("id")
        if team_id is not None and not _SAFE_ID.fullmatch(str(team_id)):
            raise ValueError("invalid team id")
        name, members = data.get("name"), data.get("members")
        if not isinstance(name, str) or not name.strip() or not isinstance(members, list):
            raise ValueError("team needs a name and member list")
        output, seen = [], set()
        for member in members:
            if isinstance(member, str):
                member = {"id": member, "aliases": []}
            if not isinstance(member, dict) or member.get("id") not in characters:
                raise ValueError("team references an unknown character")
            member_id = member["id"]
            aliases = member.get("aliases", [])
            if member_id in seen or not isinstance(aliases, list) or any(
                not isinstance(alias, str) or not alias.strip() for alias in aliases
            ):
                raise ValueError("invalid or duplicate team member")
            seen.add(member_id)
            output.append({"id": member_id, "aliases": list(dict.fromkeys(alias.strip() for alias in aliases))})
        return {"id": team_id, "name": name.strip(), "builtin": False, "members": output}

    def portrait(self, character: str) -> tuple[bytes, str, str]:
        item = next((item for item in self._state["characters"] if item["id"] == character), None)
        if item is None:
            raise ValueError("unknown custom character")
        if not item.get("portrait"):
            payload, mime = _GENERIC, "image/svg+xml"
        else:
            payload, mime = self._decode_portrait(item["portrait"])
        return payload, mime, hashlib.sha256(payload).hexdigest()

    def export_pack(
        self,
        profiles: dict[str, Any],
        *,
        character_ids: set[str] | None = None,
        team_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Return a sanitized shareable pack containing only custom characters and teams."""
        self.reload(profiles)
        characters = [
            json.loads(json.dumps(item))
            for item in self._state["characters"]
            if character_ids is None or item["id"] in character_ids
        ]
        teams = [
            json.loads(json.dumps(item))
            for item in self._state["teams"]
            if team_ids is None or item["id"] in team_ids
        ]
        return {
            "format": "communicore-library-pack",
            "version": 1,
            "characters": characters,
            "teams": teams,
        }

    def import_pack(
        self,
        pack: Any,
        profiles: dict[str, Any],
        *,
        dry_run: bool = False,
        conflict: str = "skip",
    ) -> dict[str, Any]:
        """Validate and optionally merge a sanitized library pack."""
        self.reload(profiles)
        if conflict not in ("skip", "duplicate", "overwrite"):
            raise ValueError("conflict must be skip, duplicate, or overwrite")
        if not isinstance(pack, dict):
            raise ValueError("library pack must be an object")
        if pack.get("format") != "communicore-library-pack" or pack.get("version") != 1:
            raise ValueError("unsupported library pack format or version")
        raw_chars = pack.get("characters", [])
        raw_teams = pack.get("teams", [])
        if not isinstance(raw_chars, list) or not isinstance(raw_teams, list):
            raise ValueError("library pack characters and teams must be arrays")

        state = json.loads(json.dumps(self._state))
        builtin_ids = {
            character_id(key, m["id"])
            for key, profile in profiles.items()
            for m in (profile[0] if isinstance(profile, tuple) else profile)
        }
        existing_chars_by_id = {c["id"]: c for c in state["characters"]}
        existing_chars_by_name = {c["name"].casefold(): c for c in state["characters"]}
        existing_teams_by_id = {t["id"]: t for t in state["teams"]}
        existing_teams_by_name = {t["name"].casefold(): t for t in state["teams"]}

        summary: dict[str, Any] = {
            "dry_run": dry_run,
            "characters_added": 0,
            "characters_updated": 0,
            "characters_skipped": 0,
            "teams_added": 0,
            "teams_updated": 0,
            "teams_skipped": 0,
            "conflicts": [],
        }
        char_id_map: dict[str, str] = {}

        for raw in raw_chars:
            if not isinstance(raw, dict):
                raise ValueError("pack character must be an object")
            candidate_raw = dict(raw)
            if "animation" in candidate_raw:
                candidate_raw["animation"] = animation_config(candidate_raw["animation"], importing=True)
            item = self._character_input(candidate_raw)
            orig_id = item.get("id")
            match = (
                existing_chars_by_id.get(orig_id) if orig_id else None
            ) or existing_chars_by_name.get(item["name"].casefold())
            if orig_id in builtin_ids:
                summary["conflicts"].append({"kind": "character", "name": item["name"], "reason": "built-in id"})
                if conflict == "skip":
                    summary["characters_skipped"] += 1
                    continue
                new_id = "custom-" + uuid.uuid4().hex[:20]
                item["id"] = new_id
                item["name"] = f"{item['name']} (copy)"
                state["characters"].append(item)
                existing_chars_by_id[new_id] = item
                existing_chars_by_name[item["name"].casefold()] = item
                char_id_map[orig_id] = new_id
                summary["characters_added"] += 1
                continue
            if match is not None:
                summary["conflicts"].append({"kind": "character", "name": item["name"], "reason": "existing"})
                if conflict == "skip":
                    if orig_id:
                        char_id_map[orig_id] = match["id"]
                    summary["characters_skipped"] += 1
                elif conflict == "overwrite":
                    item["id"] = match["id"]
                    for key in ("portrait", "animation"):
                        if key not in item and key in match:
                            item[key] = match[key]
                    state["characters"] = [item if c["id"] == match["id"] else c for c in state["characters"]]
                    existing_chars_by_id[match["id"]] = item
                    if orig_id:
                        char_id_map[orig_id] = match["id"]
                    summary["characters_updated"] += 1
                else:
                    new_id = "custom-" + uuid.uuid4().hex[:20]
                    item["id"] = new_id
                    if item["name"].casefold() in existing_chars_by_name:
                        item["name"] = f"{item['name']} (copy)"
                    state["characters"].append(item)
                    existing_chars_by_id[new_id] = item
                    existing_chars_by_name[item["name"].casefold()] = item
                    if orig_id:
                        char_id_map[orig_id] = new_id
                    summary["characters_added"] += 1
            else:
                new_id = orig_id if (orig_id and orig_id not in builtin_ids) else ("custom-" + uuid.uuid4().hex[:20])
                item["id"] = new_id
                state["characters"].append(item)
                existing_chars_by_id[new_id] = item
                existing_chars_by_name[item["name"].casefold()] = item
                if orig_id:
                    char_id_map[orig_id] = new_id
                summary["characters_added"] += 1

        available_characters = {
            **{cid: {"id": cid} for cid in builtin_ids},
            **existing_chars_by_id,
        }
        builtin_team_ids = set(profiles.keys())

        for raw in raw_teams:
            if not isinstance(raw, dict):
                raise ValueError("pack team must be an object")
            remapped_members = []
            for member in raw.get("members", []):
                if isinstance(member, str):
                    m_id, aliases = char_id_map.get(member, member), []
                elif isinstance(member, dict):
                    raw_mid = member.get("id")
                    m_id = char_id_map.get(raw_mid, raw_mid)
                    aliases = member.get("aliases", [])
                else:
                    raise ValueError("invalid team member")
                remapped_members.append({"id": m_id, "aliases": aliases})
            team = self._team_input({**raw, "members": remapped_members}, available_characters)
            orig_tid = team.get("id")
            match = (
                existing_teams_by_id.get(orig_tid) if orig_tid else None
            ) or existing_teams_by_name.get(team["name"].casefold())
            if orig_tid in builtin_team_ids:
                summary["conflicts"].append({"kind": "team", "name": team["name"], "reason": "built-in id"})
                if conflict == "skip":
                    summary["teams_skipped"] += 1
                    continue
                new_tid = "team-" + uuid.uuid4().hex[:20]
                team["id"] = new_tid
                team["name"] = f"{team['name']} (copy)"
                state["teams"].append(team)
                existing_teams_by_id[new_tid] = team
                existing_teams_by_name[team["name"].casefold()] = team
                summary["teams_added"] += 1
                continue
            if match is not None:
                summary["conflicts"].append({"kind": "team", "name": team["name"], "reason": "existing"})
                if conflict == "skip":
                    summary["teams_skipped"] += 1
                elif conflict == "overwrite":
                    team["id"] = match["id"]
                    state["teams"] = [team if t["id"] == match["id"] else t for t in state["teams"]]
                    existing_teams_by_id[match["id"]] = team
                    summary["teams_updated"] += 1
                else:
                    new_tid = "team-" + uuid.uuid4().hex[:20]
                    team["id"] = new_tid
                    if team["name"].casefold() in existing_teams_by_name:
                        team["name"] = f"{team['name']} (copy)"
                    state["teams"].append(team)
                    existing_teams_by_id[new_tid] = team
                    existing_teams_by_name[team["name"].casefold()] = team
                    summary["teams_added"] += 1
            else:
                new_tid = orig_tid if (orig_tid and orig_tid not in builtin_team_ids) else ("team-" + uuid.uuid4().hex[:20])
                team["id"] = new_tid
                state["teams"].append(team)
                existing_teams_by_id[new_tid] = team
                existing_teams_by_name[team["name"].casefold()] = team
                summary["teams_added"] += 1

        if not dry_run:
            self._save(state)
        return summary
