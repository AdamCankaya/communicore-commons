from __future__ import annotations
from typing import Any
from .models import MAX_ALIASES, AgentGuideEntry, MappedGuide, ProjectGuide
from .parsers import _norm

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
