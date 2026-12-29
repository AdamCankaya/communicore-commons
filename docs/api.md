# Local API

The default origin is http://127.0.0.1:4747. Use the configured host and port exactly. All responses are JSON unless noted. Browser mutations require the header `X-CommuniCore: 1`. Hook ingestion uses bearer authentication instead. Request bodies are limited to 64 KiB.

| Method and path | Contract |
| --- | --- |
| GET /api/health | Returns ok and service |
| GET /api/config | Returns stale_timeout, history_cap, demo and its compatibility alias replay |
| GET /api/diagnostics | Returns warnings as a string array |
| GET /api/workspaces | All configured projects, including idle or missing roots |
| POST /api/workspaces | Send {"path":"C:/Projects/Atlas","roster":"pavilion"}. Omit roster to inherit the default |
| PUT /api/workspaces/{id} | Send {"roster":"classic"} to pin a roster or {"roster":""} to inherit |
| DELETE /api/workspaces/{id} | Stop monitoring the root without deleting project files |
| GET /api/roster | Persona array with avatar_version |
| GET /api/roster/active | Current roster key in `active` and allowed keys in `choices`. Includes `custom` when started with custom files |
| PUT /api/roster/active | Send `{"roster":"pavilion"}`, `{"roster":"classic"}` , `{"roster":"basil"}` or an available custom key. Returns the validated roster, then clients receive roster, workspaces and snapshot events. Changes affect inherited defaults in all tabs until restart. Unknown keys return 422 and leave the active roster unchanged |
| PUT /api/roster/reload | Returns the new persona array or 422 with the previous roster retained |
| GET /api/agents | Array of latest states with history arrays and is_subagent indicating background workers |
| GET /api/events | Server-sent events, UTF-8 |
| POST /api/ingest | Authenticated normalized event, returns a sanitized state |
| POST /api/bindings/{runtime_id} | JSON body with workspace and agent_id, returns updated state. Use the exact public project label from the stream |
| GET /media/{agent_id} | Image bytes with ETag. If-None-Match can return 304 |
| GET /sample_events.jsonl | Synthetic fixture for browser playback |

In Demo Mode, project additions accept fictional display names only, live ingestion is disabled and edits stay in memory. The dashboard hides real project controls during the demo.

## Hook adapter

Projects retain the wire field `workspace` for compatibility. An IDE adapter can add `thread_title` (a short display name), `is_subagent` (boolean) and `ide_open` (boolean). Report true on open and false on close. Omit `ide_open` when the integration has no tab information. The last explicit report applies to the conversation for the session. A title alone does not indicate an open tab. Titles are redacted and truncated before display. Avoid including private text in conversation names.

Send an absolute project directory, stable runtime identifier and one of `idle`, `thinking`, `tool`, `done`, `error`, `stale`. Optional fields are current_task, tool_name, turn_count and ISO 8601 ts. Include the boolean `read_only` on each event only when the agent's sandbox mode is known. Omitting it clears the previous report. Responses use null for unknown permissions. Supply the current cumulative count and brief summary on each update. Send a heartbeat before the configured deadline during long operations. Use the subagent ID for a worker and thread ID for a parent. Do not send raw messages, command arguments, patches or tool output.

```json
{"workspace":"C:/Projects/Atlas","runtime_id":"thread-17","status":"tool","current_task":"Checking the import graph","tool_name":"project_search","turn_count":4,"ts":"2026-12-28T15:20:00Z"}
```

Example from PowerShell in the checkout after starting the daemon and selecting that project

```powershell
$token = (Get-Content -LiteralPath .ingest-token -Raw).Trim()
$body = @{ workspace='C:/Projects/Atlas'; runtime_id='thread-17'; status='thinking'; current_task='Checking imports'; turn_count=4 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:4747/api/ingest -Headers @{ Authorization="Bearer $token" } -ContentType application/json -Body $body
```

An invalid credential returns 401. Invalid origins or missing browser mutation headers return 403. Malformed JSON returns 400, oversize requests 413, invalid fields or unselected workspaces 422 and conflicting reassignments 409.

## Event stream

Open a same-origin EventSource. Listen for named `roster` and `snapshot` events containing arrays. Between these events the named **workspaces** event carries the same object returned by GET and successful writes to /api/workspaces. Its fields are projects, choices, default_roster, demo and replay. Each project supplies an opaque id for updates, public label matching live.workspace, roster key, inherits, active count (thinking or tool), available flag and personas. Render each project separately and prefer avatar_sprite over avatar_url. Recompute counts from live states between snapshots. Invalid paths and unknown rosters return 422, duplicates and failed config writes return 409. Replay writes last only for this process.

Normal updates use the default message event with a single object.

```text
id: 19
event: message
data: {"agent_id":"01","runtime_id":"thread-17","workspace":"Atlas · 097c98c4d372ac19","status":"tool","current_task":"Checking imports","detail":"project_search","turn_count":4,"ts":"2026-12-28T15:20:00+00:00"}

```

The optional agent_nickname and agent_role strings supply matching hints on ingest and live states. The optional detail field carries a sanitized tool name. Comments keep idle connections open every 15 seconds. IDs are process-local. Reconnects always receive a fresh snapshot, even if Last-Event-ID is supplied. Replace the old snapshot before applying deltas.
