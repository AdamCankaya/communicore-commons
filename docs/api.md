# Local API

The default origin is `http://127.0.0.1:4747`. Use the configured host and port exactly. Browser mutations require `X-CommuniCore: 1`. Hook ingestion uses bearer authentication. Most request bodies are limited to 64 KiB. Character edits may include a PNG or JPEG portrait and accept up to 2 MiB of decoded image bytes.

| Method and path | Contract |
| --- | --- |
| GET /api/health | Service health |
| GET /api/config | `stale_timeout`, `history_cap`, `demo`, compatibility alias `replay`, and active `adapters` |
| GET /api/settings | Safe runtime config (`stale_timeout`, `history_cap`, `redact_paths`, `redact_env`), read-only `host`, `port`, `adapters`, and `demo` |
| PUT /api/settings | Update `stale_timeout`, `history_cap`, `redact_paths`, and/or `redact_env` atomically in `config.toml` (in-memory only in Demo Mode). Requires `X-CommuniCore: 1` |
| GET /api/diagnostics | Warnings as strings |
| GET /api/workspaces | Project catalog, current team IDs, optional `guide` summary, unified library, and Demo Mode state |
| POST /api/workspaces | Add a folder with `path` and optional `teams` array. New projects default to no team unless a root `AGENTS.md`/`agents.md` matches teams automatically |
| POST /api/workspaces/browse | Live Mode only. Open a local folder picker and return `{"path":"..."}` or `{"path":null}` on cancel. No project is added. Returns 409 for a second dialog and 503 if unavailable or timed out. |
| DELETE /api/workspaces/{id} | Stop monitoring a root without deleting project files |
| GET /api/library | Themed characters and built-in and custom teams. Team members include configured aliases. Portraits use local image URLs |
| POST /api/library | Create or edit a custom character, create or edit a custom team, delete a custom team, or assign team IDs to a project. Browser mutation header required |
| GET /api/library/export | Export custom characters (with portraits/animations) and custom teams as a sanitized `communicore-library-pack` JSON file. Optional comma-separated `characters` / `teams` filters. Excludes projects and tokens |
| POST /api/library/import | Validate and merge a `communicore-library-pack` JSON object (10 MiB cap). Supports `dry_run` preview and `conflict` (`skip`, `duplicate`, `overwrite`). Requires `X-CommuniCore: 1` |
| GET /api/portraits/{character_id} | Character image bytes with ETag |
| GET /api/agents | Latest states with bounded history, `is_subagent`, optional `parent_thread_id`, `started_ts`, `tool_counts`, `error_count`, `prompt_profile`, allowlisted `sandbox_mode`/`approval_policy`/`network_access`/`model`/`session_source`, and tool event names in `tool` |
| GET /api/events | Same-origin server-sent event stream |
| POST /api/ingest | Bearer-authenticated normalized event, returns sanitized state |
| POST /api/bindings/{runtime_id} | Send `workspace` and `agent_id` for manual assignment. Send `automatic: true` to clear the manual choice and rerun matching |
| GET /sample_events.jsonl | Synthetic browser playback fixture |

The previous roster API remains available for clients and configurations that use it. It can report or switch a legacy session profile. The new dashboard uses the unified library and teams.

Project objects contain an opaque project `id`, display `label`, `teams`, active count, availability and project-specific personas. When a monitored Live Mode folder contains a direct-child `AGENTS.md` (case-insensitive), the project also includes a `guide` summary (`filename`, `entries_found`, `matched_count`, `unmatched_names`, `matched_teams`, optional `sources`, or `error` if unreadable/oversized). Matched personas carry project-scoped `guide_source` and optional `guide_role`, `personality`, `background` and `role_tags` overrides. Guide matching aliases stay server-side and are stripped from API responses. Character IDs are namespaced and stable across launches. The legacy `workspace` field on events remains for compatibility and continues to contain the public project label.

## Demo Mode

For a custom character, include an optional `animation` object in the `POST /api/library` body alongside `action`, `name` and other character fields. For example, `{"action":"character","name":"Fern","animation":{"preset":"botanical"}}` creates a character. Supply the existing character ID when editing. The required `preset` field inside `animation` accepts one of `classic`, `energetic`, `calm`, `robotic`, `botanical`, `cosmic` or `static`. Invalid configurations are rejected on write. The optional object travels with the character in library and project responses. Missing or unrecognized presets display as Classic. Preview and replay are local UI actions and send no API requests.

An optional `animation.overrides` object maps display states to compatible effect IDs. For example, `{"preset":"botanical","overrides":{"done":"star-burst","tool":"none"}}` changes only Done and Using Tool. An omitted state inherits its preset. Sending the preset without overrides clears previous overrides. Omitting the entire animation object on an edit preserves existing settings. Invalid writes return HTTP 422. Imports discard unsupported state or effect IDs while retaining supported overrides. See the [effect table](animation-customization.md#effect-identifiers) and [roster schema](../schemas/agents.roster.schema.json).

Demo Mode returns the same library and built-in teams. Character and team edits, project assignments and simulated activity stay in memory. Hook ingestion is disabled. No library file or binding database is written.

## Hook adapter

An IDE adapter may send `thread_title`, `is_subagent`, and `ide_open`. Omit `ide_open` when the integration cannot report which tabs are open. A title does not indicate that a tab is open. Conversation titles are redacted and shortened before they reach the dashboard.

Send an absolute project directory, stable runtime identifier, status, and short task summary. Optional fields include `agent_nickname`, `agent_role`, `tool_name`, `turn_count`, `ts`, and explicit boolean `read_only`. Role labels are display hints. Character matching uses exact character names and aliases configured by the selected team. Roles do not grant permissions or select characters. If a long-running task is silent, send a heartbeat before its configured timeout. Use a worker ID for each subagent and the thread ID for its parent. Do not send messages, command arguments, patches or tool output.

```json
{"workspace":"C:/Projects/Atlas","runtime_id":"thread-17","thread_title":"Atlas","status":"tool","current_task":"Checking the import graph","agent_nickname":"Atlas","turn_count":4,"ts":"2026-12-28T15:20:00Z"}
```

A project must be explicitly monitored before events are accepted. Invalid credentials return 401. Invalid origins or missing browser mutation headers return 403. Malformed JSON returns 400, oversized bodies 413, invalid fields or unselected projects 422 and conflicting assignments 409.

## Event stream

Subscribe to `roster`, `workspaces`, `snapshot`, and default `message` events. A new subscriber receives the current catalog and snapshot before deltas. A project catalog includes its team IDs and the unified character catalog. Matching rules are not sent to clients. The `snapshot` replaces the prior live state after reconnect. Event IDs are process-local.
