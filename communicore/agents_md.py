"""Compatibility shim re-exporting communicore.agents_guide."""
from .agents_guide import (
    MAX_AGENTS_MD_BYTES, MAX_ALIAS_LEN, MAX_ALIASES, MAX_ENTRIES,
    MAX_NAME_LEN, MAX_REF_DEPTH, MAX_REFERENCED_FILES, MAX_ROLE_LEN,
    MAX_TAGS, MAX_TEXT_LEN, AgentGuideEntry, MappedGuide, ProjectGuide,
    find_agents_md, load_project_guide, map_guide_to_characters, parse_agents_md,
)

__all__ = [
    "MAX_AGENTS_MD_BYTES", "MAX_ALIAS_LEN", "MAX_ALIASES", "MAX_ENTRIES",
    "MAX_NAME_LEN", "MAX_REF_DEPTH", "MAX_REFERENCED_FILES", "MAX_ROLE_LEN",
    "MAX_TAGS", "MAX_TEXT_LEN", "AgentGuideEntry", "MappedGuide", "ProjectGuide",
    "find_agents_md", "load_project_guide", "map_guide_to_characters", "parse_agents_md",
]
