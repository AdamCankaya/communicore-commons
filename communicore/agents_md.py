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

from .redaction import redact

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


def _norm(value: object) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _clean_md(text: str) -> str:
    if not text:
        return ""
    value = _BR_RE.sub(", ", text)
    value = _MD_LINK_RE.sub(r"\1", value)
    value = _CODE_RE.sub(r"\1", value)
    value = _BOLD_RE.sub(lambda m: m.group(1) or m.group(2) or "", value)
    value = _STRIKE_RE.sub(r"\1", value)
    value = _ITALIC_RE.sub(r"\1", value)
    value = _TAG_RE.sub("", value)
    return _WS_RE.sub(" ", value).strip()


def _safe_text(
    value: object, *, redact_env: bool = True, redact_paths: bool = True, max_chars: int = MAX_TEXT_LEN
) -> str:
    cleaned = _clean_md(str(value or ""))
    if not cleaned:
        return ""
    return redact(cleaned, redact_env=redact_env, redact_paths=redact_paths, max_chars=max_chars).strip()


def _normalize_slot(raw: str) -> str:
    digits = re.sub(r"\D+", "", raw or "")
    if not digits:
        return ""
    number = int(digits)
    if number < 0 or number > 99:
        return ""
    return f"{number:02d}"


def _split_list(raw: str, *, redact_env: bool, redact_paths: bool, max_items: int, max_item_chars: int) -> tuple[str, ...]:
    cleaned = _clean_md(raw)
    if not cleaned:
        return ()
    # Prefer semicolon/pipe when present to avoid breaking titles containing commas.
    if ";" in cleaned:
        parts = cleaned.split(";")
    elif "," in cleaned:
        parts = cleaned.split(",")
    else:
        parts = [cleaned]
    items: list[str] = []
    seen: set[str] = set()
    for part in parts:
        text = redact(part.strip().strip("\"'"), redact_env=redact_env, redact_paths=redact_paths, max_chars=max_item_chars).strip()
        key = _norm(text)
        if text and key and key not in seen:
            seen.add(key)
            items.append(text)
        if len(items) >= max_items:
            break
    return tuple(items)


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    current: list[str] = []
    in_code = False
    i = 0
    while i < len(stripped):
        ch = stripped[i]
        if ch == "`":
            in_code = not in_code
            current.append(ch)
        elif ch == "\\" and i + 1 < len(stripped) and stripped[i + 1] == "|":
            current.append("|")
            i += 1
        elif ch == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    cells.append("".join(current).strip())
    return cells


def _split_agent_header(raw_header: str) -> tuple[str, str, str]:
    """Extract (slot, name, role) from a heading or table agent cell."""
    cleaned = _clean_md(raw_header)
    if not cleaned:
        return "", "", ""
    slot = ""
    rest = cleaned
    prefix_match = _SLOT_PREFIX_RE.match(cleaned)
    if prefix_match:
        slot = _normalize_slot(prefix_match.group(1))
        rest = prefix_match.group(2).strip()
    else:
        paren_match = _SLOT_PAREN_RE.match(cleaned)
        if paren_match and paren_match.group(1).strip():
            slot = _normalize_slot(paren_match.group(2))
            rest = paren_match.group(1).strip()
    # Split off a role after "|", "—", "–", ":", or " - ".
    parts = [part.strip() for part in _SPLIT_NAME_ROLE_RE.split(rest, maxsplit=1) if part.strip()]
    if len(parts) == 2:
        name, role = parts[0], parts[1]
    else:
        name, role = rest, ""
    # Strip trailing "(Agent 01)" or "(01)" whether or not a leading slot was present.
    paren_match = _SLOT_PAREN_RE.match(name)
    if paren_match and paren_match.group(1).strip():
        if not slot:
            slot = _normalize_slot(paren_match.group(2))
        name = paren_match.group(1).strip()
    # Strip trailing parenthetical code like "Atlas (A)" only when short and safe.
    name = re.sub(r"^agent\s+(\d{1,2})\s*$", r"Agent \1", name, flags=re.I).strip()
    if name.isdigit() and not slot:
        slot = _normalize_slot(name)
        name = ""
    return slot, name.strip(), role.strip()


def _is_heading_roster_container(title: str) -> bool:
    norm = _norm(title).rstrip(":")
    if norm in _ROSTER_HEADINGS:
        return True
    return any(norm.endswith(f" {word}") for word in ("roster", "agents", "characters", "team"))


def _is_non_agent_heading(title: str) -> bool:
    norm = _norm(title).rstrip(":")
    return norm in _NON_AGENT_HEADINGS or _is_heading_roster_container(title)


def _strip_fences(lines: list[str]) -> list[str]:
    result: list[str] = []
    fence: str | None = None
    for line in lines:
        match = _FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker[0] * len(marker)
            elif line.lstrip().startswith(fence):
                fence = None
            result.append("")
            continue
        result.append("" if fence is not None else line)
    return result


def _is_generic_agent_name(name: str) -> bool:
    return bool(re.fullmatch(r"agent\s+\d{1,2}", _norm(name)))


def _merge_entry(existing: AgentGuideEntry, incoming: AgentGuideEntry) -> AgentGuideEntry:
    aliases = tuple(dict.fromkeys((*existing.aliases, *incoming.aliases)))[:MAX_ALIASES]
    tags = tuple(dict.fromkeys((*existing.role_tags, *incoming.role_tags)))[:MAX_TAGS]
    name = existing.name
    if (not name or _is_generic_agent_name(name)) and incoming.name and not _is_generic_agent_name(incoming.name):
        name = incoming.name
    return AgentGuideEntry(
        name=name or incoming.name,
        slot=existing.slot or incoming.slot,
        role=existing.role or incoming.role,
        personality=existing.personality or incoming.personality,
        background=existing.background or incoming.background,
        role_tags=tags,
        aliases=aliases,
        raw_heading=existing.raw_heading or incoming.raw_heading,
    )


def _make_entry(
    fields: dict[str, Any],
    *,
    raw_heading: str = "",
    redact_env: bool = True,
    redact_paths: bool = True,
) -> AgentGuideEntry | None:
    name = _safe_text(fields.get("name", ""), redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_NAME_LEN)
    slot = _normalize_slot(str(fields.get("slot", "")))
    role = _safe_text(fields.get("role", ""), redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_ROLE_LEN)
    personality = _safe_text(
        fields.get("personality", ""), redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_TEXT_LEN
    )
    background = _safe_text(
        fields.get("background", ""), redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_TEXT_LEN
    )
    tags_raw = fields.get("tags", ())
    if isinstance(tags_raw, str):
        tags = _split_list(tags_raw, redact_env=redact_env, redact_paths=redact_paths, max_items=MAX_TAGS, max_item_chars=48)
    else:
        tags = tuple(
            cleaned
            for item in tags_raw
            if (cleaned := _safe_text(item, redact_env=redact_env, redact_paths=redact_paths, max_chars=48))
        )[:MAX_TAGS]
    aliases_raw = fields.get("aliases", ())
    if isinstance(aliases_raw, str):
        aliases_list = list(
            _split_list(
                aliases_raw,
                redact_env=redact_env,
                redact_paths=redact_paths,
                max_items=MAX_ALIASES,
                max_item_chars=MAX_ALIAS_LEN,
            )
        )
    else:
        aliases_list = [
            cleaned
            for item in aliases_raw
            if (cleaned := _safe_text(item, redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_ALIAS_LEN))
        ]
    clean_heading = _safe_text(raw_heading, redact_env=redact_env, redact_paths=redact_paths, max_chars=MAX_ALIAS_LEN)
    if clean_heading and _norm(clean_heading) != _norm(name):
        aliases_list.insert(0, clean_heading)
    aliases = tuple(dict.fromkeys(a for a in aliases_list if a))[:MAX_ALIASES]
    if not name and not slot:
        return None
    if not name:
        name = f"Agent {slot}"
    return AgentGuideEntry(
        name=name,
        slot=slot,
        role=role,
        personality=personality,
        background=background,
        role_tags=tags,
        aliases=aliases,
        raw_heading=clean_heading,
    )


def _parse_tables(lines: list[str], *, redact_env: bool, redact_paths: bool) -> list[AgentGuideEntry]:
    entries: list[AgentGuideEntry] = []
    i = 0
    while i < len(lines) - 1:
        header_line = lines[i].strip()
        sep_line = lines[i + 1].strip()
        if "|" not in header_line or not _TABLE_SEP_RE.match(sep_line):
            i += 1
            continue
        headers = [_norm(_clean_md(cell)) for cell in _split_table_row(header_line)]
        col_map: dict[int, str] = {}
        for idx, header in enumerate(headers):
            mapped = _classify_table_header(header)
            if mapped:
                col_map[idx] = mapped
        mapped_fields = set(col_map.values())
        has_identity = bool(mapped_fields & {"name", "agent", "id_persona"})
        has_detail = bool(mapped_fields & {"role", "personality", "background", "aliases", "tags", "archetype_style", "role_contribution"})
        if not (has_identity and has_detail):
            i += 2
            continue
        i += 2
        while i < len(lines) and "|" in lines[i] and lines[i].strip():
            cells = _split_table_row(lines[i])
            fields: dict[str, Any] = {}
            raw_heading = ""
            for idx, field in col_map.items():
                if idx >= len(cells):
                    continue
                cell = cells[idx].strip()
                if not cell or cell in {"—", "-", "N/A", "n/a"}:
                    continue
                if field == "id_persona":
                    parts = [p.strip() for p in _clean_md(cell).split("·") if p.strip()]
                    if parts and re.fullmatch(r"\d{1,2}", parts[0]):
                        fields["slot"] = _normalize_slot(parts[0])
                        if len(parts) >= 2:
                            fields["name"] = parts[1]
                    elif parts:
                        slot, name, role = _split_agent_header(parts[0])
                        if slot:
                            fields["slot"] = slot
                        fields["name"] = name or parts[0]
                        if role:
                            fields.setdefault("role", role)
                elif field == "archetype_style":
                    parts = [p.strip() for p in _clean_md(cell).split("·") if p.strip()]
                    if len(parts) >= 2:
                        existing_tags = list(fields.get("tags", [])) if isinstance(fields.get("tags"), list) else []
                        fields["tags"] = list(dict.fromkeys([*existing_tags, parts[0]]))
                        fields["personality"] = " · ".join(parts[1:])
                    elif parts:
                        fields["personality"] = parts[0]
                elif field == "role_contribution":
                    parts = [p.strip() for p in _clean_md(cell).split("·") if p.strip()]
                    if parts:
                        fields["role"] = parts[0]
                    if len(parts) >= 2:
                        fields["background"] = " · ".join(parts[1:])
                elif field == "agent":
                    raw_heading = _clean_md(cell)
                    slot, name, role = _split_agent_header(cell)
                    if slot and "slot" not in fields:
                        fields["slot"] = slot
                    if name and "name" not in fields:
                        fields["name"] = name
                    if role and "role" not in fields:
                        fields["role"] = role
                elif field == "name":
                    cleaned = _clean_md(cell)
                    if cleaned.isdigit():
                        fields.setdefault("slot", cleaned)
                    else:
                        slot, name, role = _split_agent_header(cleaned)
                        if slot and "slot" not in fields:
                            fields["slot"] = slot
                        fields["name"] = name or cleaned
                        if role and "role" not in fields:
                            fields["role"] = role
                        if raw_heading == "" and (slot or role):
                            raw_heading = cleaned
                else:
                    fields[field] = cell
            entry = _make_entry(
                fields, raw_heading=raw_heading, redact_env=redact_env, redact_paths=redact_paths
            )
            if entry is not None:
                entries.append(entry)
                if len(entries) >= MAX_ENTRIES:
                    return entries
            i += 1
    return entries


def _parse_kv_field(line: str) -> tuple[str, str] | None:
    match = _KV_LINE_RE.match(line.strip())
    if not match:
        return None
    raw_key = _norm(_clean_md(match.group(1) or match.group(3)))
    field = _HEADER_MAP.get(raw_key)
    if not field or field == "agent":
        return None
    value = (match.group(2) if match.group(1) is not None else match.group(4)).strip()
    return field, value


def _parse_headings(
    lines: list[str],
    *,
    redact_env: bool,
    redact_paths: bool,
    is_directory_doc: bool = False,
) -> list[AgentGuideEntry]:
    entries: list[AgentGuideEntry] = []
    headings: list[tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if match:
            headings.append((idx, len(match.group(1)), _clean_md(match.group(2))))

    roster_levels: list[int] = []
    for pos, (start, level, title) in enumerate(headings):
        while roster_levels and roster_levels[-1] >= level:
            roster_levels.pop()
        if _is_heading_roster_container(title):
            roster_levels.append(level)
            continue
        in_roster = bool(roster_levels)
        end = headings[pos + 1][0] if pos + 1 < len(headings) else len(lines)
        slot, name, role = _split_agent_header(title)
        has_slot_prefix = bool(slot)
        if not in_roster and not has_slot_prefix and _is_non_agent_heading(title):
            continue

        fields: dict[str, Any] = {}
        if slot:
            fields["slot"] = slot
        if name:
            fields["name"] = name
        if role:
            fields["role"] = role
        explicit_meta = False
        extracted_tags: list[str] = []
        paragraphs: list[str] = []
        current_para: list[str] = []

        def flush_para() -> None:
            if current_para:
                paragraphs.append(" ".join(current_para))
                current_para.clear()

        for raw in lines[start + 1:end]:
            stripped = raw.strip()
            if not stripped:
                flush_para()
                continue
            if stripped.startswith("|") or stripped.startswith(">"):
                flush_para()
                continue
            if _IMAGE_LINE_RE.match(stripped) or _LINK_ONLY_LINE_RE.match(stripped):
                flush_para()
                continue
            kv = _parse_kv_field(stripped)
            if kv:
                flush_para()
                key, value = kv
                if key == "name" and fields.get("name") and _norm(value) != _norm(fields["name"]):
                    fields["name"] = value
                elif key not in fields or not fields[key]:
                    fields[key] = value
                explicit_meta = True
                continue
            tagline = _TAGLINE_RE.match(stripped)
            if tagline and not _BULLET_RE.match(stripped):
                flush_para()
                archetype = _clean_md(tagline.group(1))
                if archetype:
                    extracted_tags.append(archetype)
                for code in _BACKTICK_CODE_RE.findall(stripped):
                    extracted_tags.append(code)
                explicit_meta = True
                continue
            if not _BULLET_RE.match(stripped):
                current_para.append(stripped)
            else:
                flush_para()
        flush_para()

        if extracted_tags and not fields.get("tags"):
            fields["tags"] = list(dict.fromkeys(extracted_tags))
        if not (explicit_meta or (has_slot_prefix and (role or paragraphs)) or (in_roster and not _is_non_agent_heading(title))):
            continue
        if (is_directory_doc or (has_slot_prefix and len(paragraphs) >= 2)) and "personality" not in fields and paragraphs:
            fields["personality"] = paragraphs[0]
            if "background" not in fields and len(paragraphs) >= 2:
                fields["background"] = paragraphs[1]
        elif "background" not in fields and paragraphs and (explicit_meta or has_slot_prefix):
            fields["background"] = " ".join(paragraphs[:2])
        if not (fields.get("role") or fields.get("personality") or fields.get("background") or fields.get("aliases") or fields.get("tags") or slot):
            continue
        raw_heading = title if (slot or role or _norm(title) != _norm(fields.get("name", ""))) else ""
        entry = _make_entry(
            fields, raw_heading=raw_heading, redact_env=redact_env, redact_paths=redact_paths
        )
        if entry is not None:
            entries.append(entry)
            if len(entries) >= MAX_ENTRIES:
                return entries
    return entries


def _parse_bullets(lines: list[str], *, redact_env: bool, redact_paths: bool) -> list[AgentGuideEntry]:
    entries: list[AgentGuideEntry] = []
    in_roster = False
    roster_level = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            title = _clean_md(heading.group(2))
            if _is_heading_roster_container(title):
                in_roster, roster_level = True, level
            elif in_roster and level <= roster_level:
                in_roster = False
            i += 1
            continue
        bullet = _BULLET_RE.match(line)
        if not bullet:
            i += 1
            continue
        indent = len(bullet.group(1))
        content = bullet.group(2).strip()
        if _parse_kv_field(content) is not None:
            i += 1
            continue
        # Only parse top-level bullets inside a roster section, or clearly formatted agent bullets.
        nested_kv: dict[str, str] = {}
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            if not nxt.strip():
                j += 1
                continue
            nxt_bullet = _BULLET_RE.match(nxt)
            if nxt_bullet and len(nxt_bullet.group(1)) > indent:
                kv = _parse_kv_field(nxt_bullet.group(2))
                if kv:
                    nested_kv[kv[0]] = kv[1]
                j += 1
                continue
            break
        # Must start with bold text or numbered slot or have nested agent fields.
        looks_like_agent = bool(
            nested_kv
            or (in_roster and (content.startswith(("**", "__")) or _SLOT_PREFIX_RE.match(_clean_md(content))))
        )
        if not looks_like_agent:
            i += 1
            continue
        # Split "**Name** — rest", "**Name** (`01`): rest", or "**01 — Atlas**: rest".
        bold_lead = re.match(
            r"^(?:\*\*|__)(.+?)(?:\*\*|__)(?:\s*\(([^)]{1,20})\))?\s*(?:[:\u2014\u2013\-|]+\s*(.*))?$",
            content,
        )
        if bold_lead:
            lead = bold_lead.group(1).strip()
            paren_hint = (bold_lead.group(2) or "").strip()
            if paren_hint:
                lead = f"{lead} ({paren_hint})"
            tail = (bold_lead.group(3) or "").strip()
        else:
            slot_check, name_check, role_check = _split_agent_header(content)
            if not slot_check:
                i += 1
                continue
            lead = f"{slot_check} — {name_check}" if name_check else slot_check
            tail = role_check
        slot, name, role = _split_agent_header(lead)
        fields: dict[str, Any] = dict(nested_kv)
        if slot and "slot" not in fields:
            fields["slot"] = slot
        if name and "name" not in fields:
            fields["name"] = name
        if role and "role" not in fields:
            fields["role"] = role
        if tail and not nested_kv:
            # Check for inline key/value pairs like "Role: X. Personality: Y."
            inline_matches = list(re.finditer(
                r"\b(role|title|personality|traits?|background|backstory|bio|aliases?|tags?)\s*:\s*",
                _clean_md(tail),
                re.I,
            ))
            if inline_matches:
                cleaned_tail = _clean_md(tail)
                for idx, match in enumerate(inline_matches):
                    mapped = _HEADER_MAP.get(_norm(match.group(1)))
                    val_end = inline_matches[idx + 1].start() if idx + 1 < len(inline_matches) else len(cleaned_tail)
                    raw_val = cleaned_tail[match.end():val_end].strip(" ;,|—–-")
                    val = raw_val if (idx == len(inline_matches) - 1 and mapped in {"personality", "background"}) else raw_val.rstrip(".")
                    if mapped and val and mapped not in fields:
                        fields[mapped] = val
            elif "role" not in fields:
                tail_parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\s+[\u2014\u2013|]\s+", _clean_md(tail), maxsplit=1) if p.strip()]
                if tail_parts:
                    fields["role"] = tail_parts[0].rstrip(".")
                if len(tail_parts) > 1 and "personality" not in fields:
                    fields["personality"] = tail_parts[1]
            elif "background" not in fields:
                fields["background"] = tail
        if not (fields.get("role") or fields.get("personality") or fields.get("background") or fields.get("aliases") or fields.get("tags")):
            i = j
            continue
        raw_heading = _clean_md(lead) if (slot or role) else ""
        entry = _make_entry(fields, raw_heading=raw_heading, redact_env=redact_env, redact_paths=redact_paths)
        if entry is not None:
            entries.append(entry)
            if len(entries) >= MAX_ENTRIES:
                return entries
        i = j
    return entries


def _detect_mentioned_teams(text: str, teams: list[dict[str, Any]] | None) -> tuple[str, ...]:
    if not teams:
        return ()
    found: list[str] = []
    for team in teams:
        team_id = str(team.get("id", "")).strip()
        name = str(team.get("name", "")).strip()
        if not team_id or not name:
            continue
        candidates = [name]
        if team_id.casefold() != name.casefold():
            candidates.append(team_id)
        matched = False
        for candidate in candidates:
            low = candidate.casefold()
            escaped = re.escape(candidate)
            if low in _GENERIC_TEAM_NAMES:
                pattern = rf"\b{escaped}\s+(?:team|roster|theme|crew|cast)\b|\b(?:team|roster|theme)\s*:\s*{escaped}\b"
            else:
                pattern = rf"\b{escaped}\b"
            if re.search(pattern, text, re.I):
                matched = True
                break
        if matched and team_id not in found:
            found.append(team_id)
    return tuple(found)


def _merge_entries_list(existing: list[AgentGuideEntry], incoming: list[AgentGuideEntry]) -> list[AgentGuideEntry]:
    combined = list(existing)
    by_key: dict[str, int] = {}
    for idx, entry in enumerate(combined):
        key = _norm(entry.name)
        if entry.slot and _is_generic_agent_name(entry.name):
            key = f"slot:{entry.slot}"
        by_key[key] = idx
        if entry.slot:
            by_key.setdefault(f"slot:{entry.slot}", idx)

    for entry in incoming:
        key = _norm(entry.name)
        if entry.slot and _is_generic_agent_name(entry.name):
            key = f"slot:{entry.slot}"
        existing_idx = by_key.get(key)
        if existing_idx is None and entry.slot:
            existing_idx = by_key.get(f"slot:{entry.slot}")
        if existing_idx is not None:
            merged = _merge_entry(combined[existing_idx], entry)
            combined[existing_idx] = merged
            by_key[_norm(merged.name)] = existing_idx
            if merged.slot:
                by_key[f"slot:{merged.slot}"] = existing_idx
        elif len(combined) < MAX_ENTRIES:
            idx = len(combined)
            combined.append(entry)
            by_key[key] = idx
            if entry.slot:
                by_key.setdefault(f"slot:{entry.slot}", idx)
    return combined


def _should_follow_ref(candidate: Path) -> bool:
    name = candidate.name.casefold()
    if name in _SKIP_FILENAMES or not name.endswith((".md", ".json")):
        return False
    return any(hint in name for hint in _FOLLOW_NAME_HINTS)


def _extract_local_refs(text: str, base_dir: Path, root_resolved: Path) -> list[Path]:
    lines = _strip_fences(text.splitlines())
    found: list[Path] = []
    seen: set[Path] = set()
    for match in _REF_PATH_RE.finditer("\n".join(lines)):
        raw = (match.group(1) or match.group(2) or match.group(3) or "").strip()
        if not raw or raw.startswith(("http://", "https://", "mailto:", "/")) or "0N" in raw or "*" in raw:
            continue
        candidate_path = Path(raw)
        if candidate_path.is_absolute():
            continue
        for anchor in (base_dir, root_resolved):
            try:
                resolved = (anchor / candidate_path).resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file() or not resolved.is_relative_to(root_resolved):
                continue
            if _should_follow_ref(resolved) and resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
            break
        if len(found) >= MAX_REFERENCED_FILES:
            break
    return found


def _parse_registry_json(
    raw_text: str,
    *,
    teams: list[dict[str, Any]] | None,
    redact_env: bool,
    redact_paths: bool,
) -> tuple[list[AgentGuideEntry], list[str]]:
    """Parse structured agent registry JSON (e.g. agent_registry.json)."""
    try:
        payload = json.loads(raw_text)
    except (json.JSONDecodeError, RecursionError):
        return [], []
    if isinstance(payload, dict):
        items = None
        for key in ("roles", "agents", "roster", "members", "characters"):
            if isinstance(payload.get(key), list):
                items = payload[key]
                break
    elif isinstance(payload, list):
        items = payload
    else:
        return [], []
    if not items:
        return [], []

    team_names = {
        _norm(t.get(k))
        for t in (teams or [])
        for k in ("name", "id")
        if _norm(t.get(k))
    }
    entries: list[AgentGuideEntry] = []
    extra_refs: list[str] = []
    for item in items[:MAX_ENTRIES]:
        if not isinstance(item, dict):
            continue
        raw_id = str(item.get("id", "")).strip()
        slot = _normalize_slot(raw_id) if raw_id.isdigit() else ""
        title = str(item.get("title", "")).strip()
        raw_name = str(item.get("name", "")).strip()
        role = str(item.get("role", "")).strip()
        if title:
            t_slot, t_name, t_role = _split_agent_header(title)
            if not slot and t_slot:
                slot = t_slot
            if not role and t_role:
                role = t_role
            if not raw_name and t_name and _norm(t_name) not in team_names:
                raw_name = t_name
        tags: list[str] = []
        for tag_key in ("identifier", "code", "tag"):
            val = item.get(tag_key)
            if isinstance(val, str) and val.strip():
                tags.append(val.strip())
        if isinstance(item.get("role_tags"), list):
            tags.extend(str(v).strip() for v in item["role_tags"] if isinstance(v, str) and v.strip())
        aliases: list[str] = []
        if title:
            aliases.append(title)
        for alias_key in ("aliases", "match_nicknames", "match_thread_titles"):
            val = item.get(alias_key)
            if isinstance(val, list):
                aliases.extend(str(v).strip() for v in val if isinstance(v, str) and v.strip())
        fields: dict[str, Any] = {
            "slot": slot,
            "name": raw_name,
            "role": role,
            "personality": str(item.get("personality", "")).strip(),
            "background": str(item.get("summary") or item.get("background") or item.get("description") or "").strip(),
            "tags": list(dict.fromkeys(tags)),
            "aliases": list(dict.fromkeys(aliases)),
        }
        entry = _make_entry(
            fields, raw_heading=title, redact_env=redact_env, redact_paths=redact_paths
        )
        if entry is not None:
            entries.append(entry)
        charter = item.get("charter")
        if isinstance(charter, str) and charter.strip():
            extra_refs.append(str(Path(charter).with_name("PERSONALITY.md").as_posix()))
    return entries, extra_refs


def parse_agents_md(
    text: str,
    *,
    path: Path | None = None,
    filename: str = "AGENTS.md",
    teams: list[dict[str, Any]] | None = None,
    redact_env: bool = True,
    redact_paths: bool = True,
    is_directory_doc: bool = False,
) -> ProjectGuide:
    """Parse Markdown agent roster definitions into redacted guide entries."""
    lines = _strip_fences(text.splitlines())
    combined: list[AgentGuideEntry] = []
    for batch in (
        _parse_tables(lines, redact_env=redact_env, redact_paths=redact_paths),
        _parse_headings(
            lines,
            redact_env=redact_env,
            redact_paths=redact_paths,
            is_directory_doc=is_directory_doc,
        ),
        _parse_bullets(lines, redact_env=redact_env, redact_paths=redact_paths),
    ):
        combined = _merge_entries_list(combined, batch)

    mentioned = _detect_mentioned_teams("\n".join(lines), teams)
    target = path or Path(filename)
    return ProjectGuide(
        path=target,
        filename=filename,
        entries=tuple(combined),
        mentioned_teams=mentioned,
        sources=(filename,),
        source_files=(target,),
    )


def find_agents_md(root: Path) -> Path | None:
    """Find a direct-child AGENTS.md (case-insensitive) inside root safely."""
    try:
        resolved_root = Path(root).resolve()
        if not resolved_root.is_dir():
            return None
        matches = [
            entry for entry in resolved_root.iterdir()
            if entry.name.casefold() == "agents.md"
        ]
    except OSError:
        return None
    if not matches:
        return None

    def rank(path: Path) -> tuple[int, str]:
        if path.name == "AGENTS.md":
            return (0, path.name)
        if path.name == "agents.md":
            return (1, path.name)
        return (2, path.name)

    for candidate in sorted(matches, key=rank):
        try:
            resolved = candidate.resolve(strict=True)
            if resolved.parent == resolved_root and resolved.is_file():
                return resolved
        except OSError:
            continue
    return None


def _read_bounded_text(path: Path) -> tuple[str | None, str | None]:
    try:
        stat = path.stat()
    except OSError:
        return None, "File could not be read."
    if stat.st_size > MAX_AGENTS_MD_BYTES:
        return None, f"{path.name} exceeds the 256 KiB limit."
    try:
        raw = path.read_bytes()
    except OSError:
        return None, "File could not be read."
    if len(raw) > MAX_AGENTS_MD_BYTES:
        return None, f"{path.name} exceeds the 256 KiB limit."
    return raw.decode("utf-8", errors="replace"), None


def _discover_source_files(root_resolved: Path, entry_path: Path) -> tuple[list[Path], dict[Path, str]]:
    """Bounded BFS to discover referenced registry/team directory files inside root."""
    ordered: list[Path] = [entry_path]
    texts: dict[Path, str] = {}
    seen: set[Path] = {entry_path}
    queue: list[tuple[Path, int]] = [(entry_path, 0)]
    while queue and len(ordered) <= MAX_REFERENCED_FILES:
        current, depth = queue.pop(0)
        text, err = _read_bounded_text(current)
        if err or text is None:
            continue
        texts[current] = text
        if depth >= MAX_REF_DEPTH:
            continue
        if current.suffix.casefold() == ".md":
            refs = _extract_local_refs(text, current.parent, root_resolved)
            for ref in refs:
                if ref not in seen and len(ordered) <= MAX_REFERENCED_FILES:
                    seen.add(ref)
                    ordered.append(ref)
                    queue.append((ref, depth + 1))
    return ordered, texts


def _stamp_files(paths: list[Path]) -> tuple[tuple[str, int, int], ...]:
    result = []
    for path in paths:
        try:
            stat = path.stat()
            result.append((str(path), stat.st_mtime_ns, stat.st_size))
        except OSError:
            result.append((str(path), -1, -1))
    return tuple(result)


class _GuideCache:
    def __init__(self) -> None:
        self._lock = RLock()
        self._entries: dict[
            tuple[str, bool, bool, tuple[tuple[str, str], ...]],
            tuple[tuple[tuple[str, int, int], ...], ProjectGuide],
        ] = {}

    def get(
        self,
        root_resolved: Path,
        path: Path,
        *,
        teams: list[dict[str, Any]] | None,
        redact_env: bool,
        redact_paths: bool,
    ) -> ProjectGuide:
        team_sig = tuple(sorted((str(t.get("id", "")), str(t.get("name", ""))) for t in (teams or [])))
        key = (str(path), redact_env, redact_paths, team_sig)
        with self._lock:
            cached = self._entries.get(key)
            if cached and _stamp_files(list(cached[1].source_files)) == cached[0]:
                return cached[1]

        root_text, root_err = _read_bounded_text(path)
        if root_err or root_text is None:
            guide = ProjectGuide(
                path=path,
                filename=path.name,
                sources=(path.name,),
                source_files=(path,),
                error=root_err or "File could not be read.",
            )
            with self._lock:
                if len(self._entries) >= 64:
                    self._entries.clear()
                self._entries[key] = (_stamp_files([path]), guide)
            return guide

        ordered_files, texts = _discover_source_files(root_resolved, path)
        root_guide = parse_agents_md(
            root_text,
            path=path,
            filename=path.name,
            teams=teams,
            redact_env=redact_env,
            redact_paths=redact_paths,
        )
        entries = list(root_guide.entries)
        mentioned = list(root_guide.mentioned_teams)
        contributing_sources: list[str] = [path.name]
        seen_files: set[Path] = set(ordered_files)
        extra_personality_refs: list[Path] = []

        # Parse referenced markdown directory/guide files first, then JSON registries,
        # so rich TEAM_DIRECTORY descriptions pair cleanly with official registry summaries.
        referenced = ordered_files[1:]
        md_refs = sorted(
            (p for p in referenced if p.suffix.casefold() == ".md"),
            key=lambda p: (0 if "directory" in p.name.casefold() or "team" in p.name.casefold() else 1, p.name.casefold()),
        )
        json_refs = [p for p in referenced if p.suffix.casefold() == ".json"]

        for ref in md_refs:
            ref_text = texts.get(ref)
            if not ref_text:
                continue
            is_dir_doc = any(k in ref.name.casefold() for k in ("directory", "team", "persona", "personality"))
            parsed = parse_agents_md(
                ref_text,
                path=ref,
                filename=ref.name,
                teams=teams,
                redact_env=redact_env,
                redact_paths=redact_paths,
                is_directory_doc=is_dir_doc,
            )
            if parsed.entries:
                entries = _merge_entries_list(entries, list(parsed.entries))
                contributing_sources.append(ref.name)
            for tid in parsed.mentioned_teams:
                if tid not in mentioned:
                    mentioned.append(tid)

        for ref in json_refs:
            ref_text = texts.get(ref)
            if not ref_text:
                continue
            parsed_entries, extra_paths = _parse_registry_json(
                ref_text, teams=teams, redact_env=redact_env, redact_paths=redact_paths
            )
            if parsed_entries:
                entries = _merge_entries_list(entries, parsed_entries)
                contributing_sources.append(ref.name)
            for rel in extra_paths:
                try:
                    resolved = (root_resolved / rel).resolve(strict=True)
                except OSError:
                    continue
                if resolved.is_file() and resolved.is_relative_to(root_resolved) and resolved not in seen_files:
                    if len(ordered_files) + len(extra_personality_refs) < MAX_REFERENCED_FILES + 1:
                        seen_files.add(resolved)
                        extra_personality_refs.append(resolved)

        # Follow sibling PERSONALITY.md files referenced by a JSON registry only for missing fields.
        for p_file in extra_personality_refs:
            p_text, p_err = _read_bounded_text(p_file)
            if p_err or not p_text:
                continue
            ordered_files.append(p_file)
            parsed = parse_agents_md(
                p_text,
                path=p_file,
                filename=p_file.name,
                teams=teams,
                redact_env=redact_env,
                redact_paths=redact_paths,
                is_directory_doc=True,
            )
            if parsed.entries:
                entries = _merge_entries_list(entries, list(parsed.entries))

        guide = ProjectGuide(
            path=path,
            filename=path.name,
            entries=tuple(entries),
            mentioned_teams=tuple(mentioned),
            sources=tuple(dict.fromkeys(contributing_sources)),
            source_files=tuple(ordered_files),
        )
        with self._lock:
            if len(self._entries) >= 64:
                self._entries.clear()
            self._entries[key] = (_stamp_files(ordered_files), guide)
        return guide


_CACHE = _GuideCache()


def load_project_guide(
    root: Path,
    *,
    teams: list[dict[str, Any]] | None = None,
    redact_env: bool = True,
    redact_paths: bool = True,
) -> ProjectGuide | None:
    """Locate and parse a project's AGENTS.md (and safe referenced guides), returning None if absent."""
    guide_path = find_agents_md(root)
    if guide_path is None:
        return None
    return _CACHE.get(
        Path(root).resolve(),
        guide_path,
        teams=teams,
        redact_env=redact_env,
        redact_paths=redact_paths,
    )


def _match_entry(
    entry: AgentGuideEntry,
    characters: dict[str, dict[str, Any]],
    team_aliases: dict[str, dict[str, set[str]]],
    team_members: dict[str, set[str]],
    context_teams: list[str],
    *,
    allow_global: bool,
    allow_slot: bool,
) -> str | None:
    name_key = _norm(entry.name)
    alias_keys = {_norm(v) for v in (entry.name, entry.raw_heading, *entry.aliases) if _norm(v)}
    slot_keys = set()
    if entry.slot:
        slot_keys = {entry.slot, f"agent {entry.slot}", f"agent {int(entry.slot)}"}

    # 1. Match exact name or aliases inside prioritized team context.
    for team_id in context_teams:
        members = team_members.get(team_id, set())
        name_hits = [cid for cid in members if cid in characters and _norm(characters[cid].get("name")) == name_key]
        if len(name_hits) == 1:
            return name_hits[0]
        aliases = team_aliases.get(team_id, {})
        alias_hits = [cid for cid in members if cid in characters and (alias_keys & aliases.get(cid, set()))]
        if len(alias_hits) == 1:
            return alias_hits[0]

    # 2. Match exact character name or team alias globally when unique.
    if allow_global:
        global_name_hits = [cid for cid, char in characters.items() if _norm(char.get("name")) == name_key]
        if len(global_name_hits) == 1:
            return global_name_hits[0]
        global_alias_hits = {
            cid
            for team_id, aliases in team_aliases.items()
            for cid, keys in aliases.items()
            if cid in characters and (alias_keys & keys)
        }
        if len(global_alias_hits) == 1:
            return next(iter(global_alias_hits))

    # 3. Slot fallback only inside a single unambiguous team context.
    if allow_slot and entry.slot and len(context_teams) == 1:
        team_id = context_teams[0]
        members = team_members.get(team_id, set())
        aliases = team_aliases.get(team_id, {})
        slot_hits = [
            cid for cid in members
            if cid in characters and (
                cid.endswith(f"-{entry.slot}")
                or bool(slot_keys & aliases.get(cid, set()))
            )
        ]
        if len(slot_hits) == 1:
            return slot_hits[0]
    return None


def map_guide_to_characters(
    guide: ProjectGuide,
    characters: list[dict[str, Any]],
    teams: list[dict[str, Any]],
    *,
    preferred_teams: list[str] | None = None,
) -> MappedGuide:
    """Map parsed AGENTS.md entries to unified library characters and detect teams."""
    if guide.error:
        return MappedGuide(
            filename=guide.filename,
            overrides={},
            recommended_teams=(),
            matched_teams=(),
            summary={"filename": guide.filename, "error": guide.error},
            error=guide.error,
        )

    char_by_id = {str(item["id"]): item for item in characters if item.get("id")}
    team_by_id = {str(team["id"]): team for team in teams if team.get("id")}
    team_members: dict[str, set[str]] = {}
    team_aliases: dict[str, dict[str, set[str]]] = {}
    for team_id, team in team_by_id.items():
        members = team.get("members", [])
        team_members[team_id] = {str(m["id"]) for m in members if m.get("id") in char_by_id}
        team_aliases[team_id] = {
            str(m["id"]): {_norm(a) for a in m.get("aliases", []) if _norm(a)}
            for m in members
            if m.get("id") in char_by_id
        }

    # Build initial context ordering: explicit preferred teams first, then document-mentioned teams.
    preferred = [tid for tid in (preferred_teams or []) if tid in team_by_id]
    mentioned = [tid for tid in guide.mentioned_teams if tid in team_by_id and tid not in preferred]
    initial_context = list(dict.fromkeys([*preferred, *mentioned]))

    assignments: dict[int, str] = {}
    used_ids: set[str] = set()

    # Pass 1: match by name/alias (with preferred/mentioned context first, then global unique).
    for idx, entry in enumerate(guide.entries):
        cid = _match_entry(
            entry,
            char_by_id,
            team_aliases,
            team_members,
            initial_context,
            allow_global=True,
            allow_slot=bool(len(initial_context) == 1),
        )
        if cid and cid not in used_ids:
            assignments[idx] = cid
            used_ids.add(cid)

    # Compute which teams matched in pass 1 to disambiguate remaining entries.
    team_hits: dict[str, int] = {}
    for cid in assignments.values():
        for team_id, members in team_members.items():
            if cid in members:
                team_hits[team_id] = team_hits.get(team_id, 0) + 1

    # Pass 2: retry unmatched entries using the strongest matched team context (if unambiguous).
    if len(assignments) < len(guide.entries):
        dominant_teams = sorted(
            (tid for tid, count in team_hits.items() if count >= 2),
            key=lambda tid: (-team_hits[tid], not team_by_id[tid].get("builtin", False), tid),
        )
        retry_context = list(dict.fromkeys([*preferred, *mentioned, *dominant_teams]))
        if retry_context:
            for idx, entry in enumerate(guide.entries):
                if idx in assignments:
                    continue
                cid = _match_entry(
                    entry,
                    char_by_id,
                    team_aliases,
                    team_members,
                    retry_context[:1] if len(dominant_teams) == 1 else retry_context,
                    allow_global=False,
                    allow_slot=len(retry_context) == 1 or len(dominant_teams) == 1,
                )
                if cid and cid not in used_ids:
                    assignments[idx] = cid
                    used_ids.add(cid)

    # Build final per-character overrides and team coverage.
    overrides: dict[str, dict[str, Any]] = {}
    unmatched: list[str] = []
    final_team_hits: dict[str, int] = {}
    for idx, entry in enumerate(guide.entries):
        cid = assignments.get(idx)
        if not cid:
            unmatched.append(entry.name)
            continue
        for team_id, members in team_members.items():
            if cid in members:
                final_team_hits[team_id] = final_team_hits.get(team_id, 0) + 1
        aliases = list(
            dict.fromkeys(
                a for a in (entry.name, entry.raw_heading, *entry.aliases) if a
            )
        )[:MAX_ALIASES]
        override: dict[str, Any] = {
            "source": guide.filename,
            "aliases": aliases,
        }
        if entry.role:
            override["role"] = entry.role
        if entry.personality:
            override["personality"] = entry.personality
        if entry.background:
            override["background"] = entry.background
        if entry.role_tags:
            override["role_tags"] = list(entry.role_tags)
        overrides[cid] = override

    # Determine recommended teams for auto-assignment when adding a folder with no explicit team.
    ranked_teams = sorted(
        final_team_hits.items(),
        key=lambda item: (
            -item[1],
            item[0] not in guide.mentioned_teams,
            not team_by_id[item[0]].get("builtin", False),
            item[0],
        ),
    )
    recommended: list[str] = []
    matched_teams: list[str] = []
    covered: set[str] = set()
    for team_id, count in ranked_teams:
        members = team_members[team_id] & used_ids
        if team_id in guide.mentioned_teams and count >= 1:
            matched_teams.append(team_id)
            if members - covered:
                recommended.append(team_id)
                covered |= members
        elif count >= 2:
            matched_teams.append(team_id)
            if members - covered:
                recommended.append(team_id)
                covered |= members
        elif count == 1 and len(used_ids) == 1 and team_id in guide.mentioned_teams:
            matched_teams.append(team_id)
            recommended.append(team_id)
            covered |= members

    # If a single non-mentioned built-in team matches everything (e.g. BASIL names without the word "BASIL"),
    # prefer it uniquely over custom subsets.
    summary = {
        "filename": guide.filename,
        "entries_found": len(guide.entries),
        "matched_count": len(overrides),
        "unmatched_names": unmatched[:12],
        "matched_teams": matched_teams,
    }
    if len(guide.sources) > 1:
        summary["sources"] = list(guide.sources)
    return MappedGuide(
        filename=guide.filename,
        overrides=overrides,
        recommended_teams=tuple(recommended),
        matched_teams=tuple(matched_teams),
        summary=summary,
    )
