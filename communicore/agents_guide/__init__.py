"""Modular AGENTS.md discovery, parsing, and mapping package."""
from .models import (
    MAX_AGENTS_MD_BYTES, MAX_ALIAS_LEN, MAX_ALIASES, MAX_ENTRIES,
    MAX_NAME_LEN, MAX_REF_DEPTH, MAX_REFERENCED_FILES, MAX_ROLE_LEN,
    MAX_TAGS, MAX_TEXT_LEN, AgentGuideEntry, MappedGuide, ProjectGuide,
)
from .parsers import parse_agents_md
from .discovery import find_agents_md, load_project_guide
from .mapping import map_guide_to_characters

__all__ = [
    "MAX_AGENTS_MD_BYTES", "MAX_ALIAS_LEN", "MAX_ALIASES", "MAX_ENTRIES",
    "MAX_NAME_LEN", "MAX_REF_DEPTH", "MAX_REFERENCED_FILES", "MAX_ROLE_LEN",
    "MAX_TAGS", "MAX_TEXT_LEN", "AgentGuideEntry", "MappedGuide", "ProjectGuide",
    "find_agents_md", "load_project_guide", "map_guide_to_characters", "parse_agents_md",
]
