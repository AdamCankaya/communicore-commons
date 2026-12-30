"""Safe, bounded AGENTS.md reader and project-scoped character mapper.

Reads only a direct child ``AGENTS.md`` (case-insensitive) inside a monitored
project root, enforces a strict size limit and symlink boundary, redacts
extracted text, and maps documented agents onto unified library characters.
Permissions such as ``read_only`` are never derived from Markdown text.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import re
from threading import RLock
from typing import Any

from ..redaction import redact

MAX_AGENTS_MD_BYTES = 256 * 1024
MAX_REFERENCED_FILES = 16
MAX_REF_DEPTH = 2
MAX_ENTRIES = 64
MAX_ALIASES = 24
MAX_TAGS = 16
MAX_NAME_LEN = 80
MAX_ROLE_LEN = 120
MAX_TEXT_LEN = 400
MAX_ALIAS_LEN = 140

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*|__([^_]+)__")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")
_STRIKE_RE = re.compile(r"~~([^~]+)~~")
_CODE_RE = re.compile(r"`([^`]+)`")
_WS_RE = re.compile(r"\s+")

_FIELD_SYNONYMS: dict[str, tuple[str, ...]] = {
    "slot": ("id", "slot", "number", "num", "no", "no.", "index", "#"),
    "name": ("name", "character", "persona", "agent name", "codename", "character name"),
    "agent": ("agent", "agent / name", "agent/name", "member"),
    "role": (
        "role", "title", "domain", "responsibility", "responsibilities",
        "focus", "specialty", "specialties", "scope", "track", "function",
        "purpose", "assignment", "job", "primary role",
    ),
    "personality": (
        "personality", "traits", "trait", "style", "tone", "disposition",
        "demeanor", "character traits", "working style", "voice", "temperament",
    ),
    "background": (
        "background", "backstory", "bio", "biography", "description",
        "summary", "mission", "notes", "overview", "context", "details",
    ),
    "aliases": (
        "aliases", "alias", "match", "matches", "nicknames", "nickname",
        "thread title", "thread titles", "conversation title",
        "conversation titles", "identifiers", "match titles", "match aliases",
    ),
    "tags": ("code", "tag", "tags", "role tag", "role tags", "label", "labels", "letter", "division", "archetype"),
}
_HEADER_MAP: dict[str, str] = {
    synonym: field
    for field, synonyms in _FIELD_SYNONYMS.items()
    for synonym in synonyms
}


def _classify_table_header(header: str) -> str | None:
    """Map exact or combined Markdown table headers (e.g. 'ID · persona')."""
    if header in _HEADER_MAP:
        return _HEADER_MAP[header]
    parts = [part.strip() for part in re.split(r"[\u00b7/|]", header) if part.strip()]
    if len(parts) >= 2 and ("persona" in parts or "name" in parts or "agent" in parts) and ("id" in parts or "#" in parts or "slot" in parts):
        return "id_persona"
    if "archetype" in header and any(word in header for word in ("style", "personality", "trait", "tone", "voice")):
        return "archetype_style"
    if "role" in header and any(word in header for word in ("contribution", "description", "summary", "responsibility", "scope")):
        return "role_contribution"
    return None

_KV_LINE_RE = re.compile(
    r"^(?:[-*+]\s+)?(?:\*\*|__)?([A-Za-z][A-Za-z0-9 /&_-]{0,30}?)\s*:\s*(?:\*\*|__)\s*(.+)$"
    r"|^(?:[-*+]\s+)?(?:\*\*|__)?([A-Za-z][A-Za-z0-9 /&_-]{0,30}?)(?:\*\*|__)?\s*:\s*(.+)$"
)
_BULLET_RE = re.compile(r"^(\s*)[-*+]\s+(.+)$")
_ROSTER_HEADINGS = frozenset({
    "agents", "agent", "agent roster", "agent directory", "agent profiles",
    "agent mapping", "agent team", "team", "team roster", "roster",
    "characters", "character roster", "character mapping", "personas",
    "cast", "subagents", "workers", "basil agents", "basil roster",
})
_NON_AGENT_HEADINGS = frozenset({
    "overview", "project overview", "workflow", "workflows", "rules",
    "ground rules", "conventions", "coding conventions", "code style",
    "style", "testing", "tests", "security", "privacy", "guidelines",
    "architecture", "setup", "installation", "commands", "build",
    "communication", "permissions", "safety", "governance", "approval",
    "approvals", "git workflow", "git", "branching", "notes", "references",
    "getting started", "table of contents", "directory structure",
    "structure", "constraints", "boundaries", "handoffs", "reporting",
    "documentation", "docs", "verification", "quality", "principles",
    "instructions", "operating rules", "scope", "goals", "mission",
    "background", "context", "summary", "how to work", "collaboration",
})
_SLOT_PREFIX_RE = re.compile(
    r"^(?:agent\s+|#)?(\d{1,2})\s*[.\u2014\u2013:\-|]+\s*(.+)$", re.I
)
_SLOT_PAREN_RE = re.compile(
    r"^(.*?)\s*\(\s*(?:agent\s+|#)?(\d{1,2})\s*\)\s*$", re.I
)
_SPLIT_NAME_ROLE_RE = re.compile(r"\s*(?:\||[\u2014\u2013]|:\s+|\s+-\s+)\s*")
_GENERIC_TEAM_NAMES = frozenset({"classic", "custom", "default", "team", "agents"})
_IMAGE_LINE_RE = re.compile(r"^\[?!\[")
_LINK_ONLY_LINE_RE = re.compile(r"^\[[^\]]+\]\([^)]+\)(?:\s*[\u2014\u2013\-:]\s*.*)?$")
_TAGLINE_RE = re.compile(r"^\*\*([^*]{2,48})\*\*\s*(?:\u00b7|\|)")
_BACKTICK_CODE_RE = re.compile(r"`([A-Z][A-Z0-9_]{0,31})`")
_REF_PATH_RE = re.compile(
    r"\[[^\]]*\]\(([^)#?\s]+\.(?:md|json))\)|`([A-Za-z0-9_./-]+\.(?:md|json))`|(?<![A-Za-z0-9_./-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:md|json))"
)
_FOLLOW_NAME_HINTS = (
    "registry", "directory", "team", "roster", "personality", "persona",
    "investigator", "character", "cast", "agent_profiles", "agent-profiles",
    "agents_list", "agents-list",
)
_SKIP_FILENAMES = frozenset({
    "readme.md", "roadmap.md", "handoff.md", "decisions.md", "changelog.md",
    "goal_state.md", "role.md", "master_plan.md", "community_guidelines.md",
    "interaction_protocol.md", "agent_coordination_protocol.md",
    "agent_handoff_protocol.md", "recovery_runbook.md",
    "governance_change_protocol.md", "governance_adoption_register.md",
    "governance_changelog.md", "dispatch_adoption.md",
    "dispatch_and_recovery.md", "communication_matrix.md",
    "responsibility_matrix.md", "organizational_structure.md",
    "workstreams.md", "package.json", "tsconfig.json",
})


@dataclass(frozen=True)
class AgentGuideEntry:
    name: str
    slot: str = ""
    role: str = ""
    personality: str = ""
    background: str = ""
    role_tags: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    raw_heading: str = ""


@dataclass(frozen=True)
class ProjectGuide:
    path: Path
    filename: str
    entries: tuple[AgentGuideEntry, ...] = ()
    mentioned_teams: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    source_files: tuple[Path, ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class MappedGuide:
    filename: str
    overrides: dict[str, dict[str, Any]]
    recommended_teams: tuple[str, ...]
    matched_teams: tuple[str, ...]
    summary: dict[str, Any]
    error: str | None = None


