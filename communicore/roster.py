"""Roster validation and avatar version enrichment."""
from __future__ import annotations
import json
from pathlib import Path
from . import avatars
from .config import Config


ANIMATION_PRESETS = frozenset({"classic", "energetic", "calm", "robotic", "botanical", "cosmic", "static"})


def animation_config(value: object, *, importing: bool = False) -> dict[str, str]:
    """Only stored content may refer to a preset from a different version."""
    if isinstance(value, dict) and set(value) == {"preset"} and isinstance(value["preset"], str):
        if value["preset"] in ANIMATION_PRESETS:
            return {"preset": value["preset"]}
        if importing:
            return {"preset": "classic"}
    raise ValueError("invalid character animation configuration")


def load(config: Config) -> list[dict]:
    try:
        data = json.loads(config.roster.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read roster: {exc}") from exc
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "agents.roster.schema.json"
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("jsonschema is required to validate the roster") from exc
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # Older custom rosters may contain a persona-level permission claim.
    # Permissions belong to live agent telemetry, so discard the obsolete field.
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                item.pop("read_only", None)
                if "animation" in item:
                    item["animation"] = animation_config(item["animation"], importing=True)
    try:
        jsonschema.Draft202012Validator(schema).validate(data)
    except jsonschema.ValidationError as exc:
        raise ValueError(f"invalid roster: {exc.message}") from exc
    if not data:
        raise ValueError("roster must contain at least one persona")
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("each roster entry must be an object")
        agent_id = item.get("id")
        if not isinstance(agent_id, str) or not agent_id or len(agent_id) > 64 or not all(c.isalnum() or c in "_-" for c in agent_id):
            raise ValueError("agent id must be a safe stable identifier (letters, digits, underscore, hyphen)")
        if agent_id in seen:
            raise ValueError(f"duplicate agent id {agent_id}")
        seen.add(agent_id)
        for field in ("name", "avatar", "personality", "background", "role_tags"):
            if field not in item:
                raise ValueError(f"roster entry {agent_id} is missing {field}")
        if not isinstance(item["role_tags"], list):
            raise ValueError(f"role_tags for {agent_id} must be an array")
        for field in ("match_roles", "match_nicknames", "match_thread_titles"):
            if field in item and (not isinstance(item[field], list) or any(not isinstance(value, str) or not value.strip() for value in item[field])):
                raise ValueError(f"{field} for {agent_id} must be an array of non-empty strings")
        _, _, version = avatars.read(config, item)
        item["avatar_version"] = version
    return data
