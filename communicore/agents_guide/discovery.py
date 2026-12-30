from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
from .models import (
    MAX_AGENTS_MD_BYTES, MAX_REF_DEPTH, MAX_REFERENCED_FILES,
    AgentGuideEntry, ProjectGuide,
)
from .parsers import (
    _detect_mentioned_teams, _extract_local_refs, _merge_entries_list,
    _parse_registry_json, parse_agents_md,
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


