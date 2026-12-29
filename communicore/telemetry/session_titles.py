"""Bounded Codex title matching and redacted labels for monitored conversations."""
from __future__ import annotations

import json
from pathlib import Path
from threading import RLock

from ..redaction import redact

MAX_INDEX_BYTES = 4 * 1024 * 1024
MAX_LINE_BYTES = 16 * 1024
MAX_TRACKED_IDS = 50_000


def session_index_for(path: str | Path) -> Path | None:
    """Find session_index.jsonl above a configured sessions directory or rollout."""
    candidate = Path(path).expanduser()
    for item in (candidate, *candidate.parents):
        if item.name.casefold() == "sessions":
            return item.parent / "session_index.jsonl"
    return None


class SessionTitles:
    """Cache only latest titles that exactly match roster-declared titles."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._labels: dict[Path, tuple[tuple, dict[str, str]]] = {}
        self._cache: dict[tuple[str, tuple[str, ...]], tuple[tuple[int, int, int], dict[str, str]]] = {}

    def matching_title(
        self, index_path: str | Path | None, runtime_id: str, allowed_titles: set[str]
    ) -> str | None:
        if not index_path or not runtime_id or not allowed_titles:
            return None
        titles = tuple(sorted(
            title for title in allowed_titles
            if isinstance(title, str) and title and len(title) <= 200
            and "\n" not in title and "\r" not in title
        ))
        if not titles:
            return None
        path = Path(index_path)
        try:
            stat = path.stat()
            signature = (stat.st_mtime_ns, stat.st_size, getattr(stat, "st_ino", 0))
        except OSError:
            return None
        key = (str(path.resolve()), titles)
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] == signature:
                return cached[1].get(runtime_id)
            matches = self._read_matches(path, set(titles))
            if len(self._cache) >= 32:
                self._cache.clear()
            self._cache[key] = (signature, matches)
            return matches.get(runtime_id)

    def display_titles(self, path: Path, runtimes: set[str]) -> dict[str, str]:
        """Only read labels for IDs observed in this index's monitored rollouts."""
        try:
            stat = path.stat()
        except OSError:
            return {}
        signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino, frozenset(runtimes))
        with self._lock:
            cached = self._labels.get(path)
            if cached and cached[0] == signature:
                return cached[1]
            labels = self._read_matches(path, set(), runtimes)
            if len(self._labels) >= 32:
                self._labels.clear()
            self._labels[path] = (signature, labels)
            return labels

    @staticmethod
    def _read_matches(path: Path, allowed: set[str], runtimes: set[str] | None = None) -> dict[str, str]:
        try:
            with path.open("rb") as stream:
                stream.seek(0, 2)
                size = stream.tell()
                start = max(0, size - MAX_INDEX_BYTES)
                stream.seek(start)
                raw = stream.read(MAX_INDEX_BYTES + 1)
        except OSError:
            return {}
        if start:
            first_newline = raw.find(b"\n")
            if first_newline < 0:
                return {}
            raw = raw[first_newline + 1:]
        seen: set[str] = set()
        matches: dict[str, str] = {}
        for line in reversed(raw.splitlines()):
            if not line or len(line) > MAX_LINE_BYTES:
                continue
            try:
                item = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
                continue
            if not isinstance(item, dict):
                continue
            runtime_id, title = item.get("id"), item.get("thread_name")
            if not isinstance(runtime_id, str) or not runtime_id or runtime_id in seen:
                continue
            seen.add(runtime_id)
            if isinstance(title, str):
                if runtimes is not None and runtime_id in runtimes:
                    matches[runtime_id] = redact(" ".join(title.split()), max_chars=100)
                elif title in allowed:
                    matches[runtime_id] = title
            if len(seen) >= MAX_TRACKED_IDS:
                break
        return matches
