# Architecture

The browser loads the Angular production bundle over loopback. The daemon owns file access, normalization, leases and the event stream. A single Uvicorn worker owns live state. Running multiple workers would split the event history.

## From a turn to a card

1. Each polling pass discovers JSONL sources and tracks file identity and byte offsets. The first line supplies session metadata even when only the final 256 KiB of a recent rollout is read. Files older than the larger of an hour or the configured timeout start at EOF. A partial line waits for a newline. Ordinary rows over 64 KiB and session headers over 1 MiB are skipped.
2. The adapter maps session identity and working directory to a selected root. A deeper matching selection wins. Folder names alone cannot authorize unrelated records. Normalized hooks and watched events share the same ingestion path.
3. The engine strips sensitive text, resolves a character and updates a bounded deque per runtime. A monotonic timer measures silence independently of source timestamps. Reaping adds a stale event. A subsequent heartbeat restores the reported status.
4. Each SSE subscriber receives a default roster, workspace catalog and snapshot before incremental events. A slow subscriber with a full queue reconnects to refresh its snapshot. Reload validates all personas and avatars before replacing the roster.
5. The Signal store indexes activity by workspace and runtime. Computed views combine this with roster metadata. Reassignment updates the lease and publishes the new mapping.

## Identity and persistence

SQLite runs in WAL mode. A unique workspace/runtime key and workspace/character constraint keep leases exclusive. Existing assignments win over deterministic allocation. When all characters are occupied, a new runtime can reclaim a stale or absent runtime's lease. This retires the displaced stale card. Simultaneous workers beyond capacity receive numbered identities. Redacted history and file offsets live only in daemon memory. Restarting may replay the recent tail and turn counts reflect observed events.

## Desktop packaging

Electron or Tauri can own the foreground daemon process, launch it on loopback, wait for health, and load that same origin. Keep filesystem and hook credentials on the Python side. Package the compiled frontend, schema, sample assets and fixture with the Python source tree. Give each user a writable configuration directory, adjust paths accordingly, and terminate only the daemon the shell started.

## Project settings

The daemon resolves the selected roots to local directories and supplies the engine with an independent set of persona IDs and matching rules for each root. The public workspace label scopes runtime identity. Character IDs are local to a workspace, so two projects can use slot 01 simultaneously with different art. Project changes validate roster assets before saving TOML and refreshing connected tabs. Demo Mode uses the same API with in-memory edits.
