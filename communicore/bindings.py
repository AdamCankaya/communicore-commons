"""SQLite-backed deterministic character leases."""
from __future__ import annotations
import hashlib
import sqlite3
import threading


class Bindings:
    def __init__(self, path):
        self._db = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS bindings (
            workspace_hash TEXT NOT NULL, runtime_id TEXT NOT NULL, agent_id TEXT NOT NULL,
            PRIMARY KEY (workspace_hash, runtime_id), UNIQUE (workspace_hash, agent_id))""")
        # Older databases recorded no origin. Preserve the schema of their lease rows.
        self._db.execute("""CREATE TABLE IF NOT EXISTS manual_bindings (
            workspace_hash TEXT NOT NULL, runtime_id TEXT NOT NULL,
            PRIMARY KEY (workspace_hash, runtime_id))""")
        self._db.execute("""CREATE TRIGGER IF NOT EXISTS forget_manual_binding AFTER DELETE ON bindings
            BEGIN DELETE FROM manual_bindings WHERE workspace_hash=OLD.workspace_hash
                AND runtime_id=OLD.runtime_id; END""")
        self._lock = threading.RLock()

    @staticmethod
    def _workspace(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def assign(
        self, workspace: str, runtime_id: str, ids: list[str],
        active_runtime_ids: set[str] | None = None,
        preferred_agent_id: str | None = None,
    ) -> str:
        if not runtime_id or not ids:
            raise ValueError("runtime_id and at least one agent id are required")
        wh = self._workspace(workspace)
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            row = self._db.execute("SELECT agent_id FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, runtime_id)).fetchone()
            if row and row[0] in ids:
                return row[0]
            if row:
                self._db.execute("DELETE FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, runtime_id))
            occupied = {r[0] for r in self._db.execute("SELECT agent_id FROM bindings WHERE workspace_hash=?", (wh,))}
            available = [agent_id for agent_id in ids if agent_id not in occupied]
            if preferred_agent_id in available:
                selected = preferred_agent_id
                self._db.execute("INSERT INTO bindings VALUES (?, ?, ?)", (wh, runtime_id, selected))
                return selected
            if active_runtime_ids is not None:
                # A saved user selection may belong to a session we have not read yet.
                active_runtime_ids = active_runtime_ids.union(r[0] for r in self._db.execute(
                    "SELECT runtime_id FROM manual_bindings WHERE workspace_hash=?", (wh,)
                ))
            if preferred_agent_id in ids and active_runtime_ids is not None:
                # A nickname or role match may reclaim only an inactive lease.
                holder = self._db.execute(
                    "SELECT runtime_id FROM bindings WHERE workspace_hash=? AND agent_id=?",
                    (wh, preferred_agent_id),
                ).fetchone()
                if holder and holder[0] != runtime_id and holder[0] not in active_runtime_ids:
                    self._db.execute(
                        "DELETE FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, holder[0])
                    )
                    self._db.execute(
                        "INSERT INTO bindings VALUES (?, ?, ?)", (wh, runtime_id, preferred_agent_id)
                    )
                    return preferred_agent_id
            if not available and active_runtime_ids is not None:
                # Reclaim the first roster-ordered character held by an inactive runtime.
                rows = self._db.execute(
                    "SELECT runtime_id, agent_id FROM bindings WHERE workspace_hash=?", (wh,)
                ).fetchall()
                inactive = sorted(
                    ((agent, runtime) for runtime, agent in rows
                     if runtime != runtime_id and runtime not in active_runtime_ids and agent in ids),
                    key=lambda pair: (ids.index(pair[0]), pair[1]),
                )
                if inactive:
                    selected, old_runtime = inactive[0]
                    self._db.execute(
                        "DELETE FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, old_runtime)
                    )
                    self._db.execute(
                        "INSERT INTO bindings VALUES (?, ?, ?)", (wh, runtime_id, selected)
                    )
                    return selected
            if not available:
                # Deterministic overflow slot, stable per worker and workspace.
                slot = 1
                while f"overflow-{slot}" in occupied or f"overflow-{slot}" in ids:
                    slot += 1
                selected = f"overflow-{slot}"
            else:
                selected = available[int(hashlib.sha256(runtime_id.encode()).hexdigest(), 16) % len(available)]
            self._db.execute("INSERT INTO bindings VALUES (?, ?, ?)", (wh, runtime_id, selected))
            return selected

    def rebind(
        self, workspace: str, runtime_id: str, agent_id: str,
        *, active_runtime_ids: set[str] | None = None, fallback_agent_id: str | None = None,
        automatic: bool = False,
    ) -> tuple[str, str] | None:
        """Reassign a lease, swapping a stale holder onto the old character when possible."""
        wh = self._workspace(workspace)
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            current = self._db.execute(
                "SELECT agent_id FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, runtime_id)
            ).fetchone()
            occupied = self._db.execute(
                "SELECT runtime_id FROM bindings WHERE workspace_hash=? AND agent_id=?", (wh, agent_id)
            ).fetchone()
            displaced = occupied[0] if occupied and occupied[0] != runtime_id else None
            if automatic and self._db.execute(
                "SELECT 1 FROM manual_bindings WHERE workspace_hash=? AND runtime_id IN (?, ?)",
                (wh, runtime_id, displaced),
            ).fetchone():
                raise ValueError("manual character assignment takes priority")
            if displaced and active_runtime_ids is None:
                raise ValueError("agent is already assigned to another runtime in this workspace")
            if displaced and active_runtime_ids is not None and displaced in active_runtime_ids:
                raise ValueError("agent is already assigned to an active runtime in this workspace")
            old_agent_id = current[0] if current else fallback_agent_id
            if displaced:
                self._db.execute(
                    "DELETE FROM bindings WHERE workspace_hash=? AND runtime_id=?", (wh, displaced)
                )
            self._db.execute(
                "INSERT INTO bindings VALUES (?, ?, ?) ON CONFLICT(workspace_hash,runtime_id) "
                "DO UPDATE SET agent_id=excluded.agent_id", (wh, runtime_id, agent_id)
            )
            if not automatic:
                self._db.execute("INSERT OR IGNORE INTO manual_bindings VALUES (?, ?)", (wh, runtime_id))
            if displaced and old_agent_id and old_agent_id != agent_id:
                self._db.execute(
                    "INSERT INTO bindings VALUES (?, ?, ?) ON CONFLICT(workspace_hash,runtime_id) "
                    "DO UPDATE SET agent_id=excluded.agent_id", (wh, displaced, old_agent_id)
                )
                return displaced, old_agent_id
            return (displaced, "") if displaced else None

    def close(self) -> None:
        self._db.close()
