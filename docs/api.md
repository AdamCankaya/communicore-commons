# Local API

The default origin is http://127.0.0.1:4747. Use the configured host and port exactly. All responses are JSON unless noted. Browser mutations require the header `X-CommuniCore: 1`. Hook ingestion uses bearer authentication instead. Request bodies are limited to 64 KiB.

| Method and path | Contract |
| --- | --- |
| GET /api/health | Returns ok and service |
| GET /api/config | Returns stale_timeout, history_cap and replay |
| GET /api/diagnostics | Returns warnings as a string array |
| GET /api/roster | Persona array with avatar_version |
| PUT /api/roster/reload | Returns the new persona array or 422 with the previous roster retained |
| GET /api/agents | Array of latest states with history arrays |
| GET /api/events | Server-sent events, UTF-8 |
| POST /api/ingest | Authenticated normalized event, returns a sanitized state |
| POST /api/bindings/{runtime_id} | JSON body with workspace and agent_id, returns updated state. Use the exact public workspace label from the stream |
| GET /media/{agent_id} | Image bytes with ETag. If-None-Match can return 304 |
| GET /sample_events.jsonl | Synthetic fixture for browser playback |

## Hook adapter

Send an absolute project directory, stable runtime identifier and one of `idle`, `thinking`, `tool`, `done`, `error`, `stale`. Optional fields are current_task, tool_name, turn_count and ISO 8601 ts. Supply the current cumulative count and brief summary on each update. Send a heartbeat before the configured deadline during long operations. Use the subagent ID for a worker and thread ID for a parent. Do not send raw messages, command arguments, patches or tool output.

```json
{"workspace":"C:/Projects/Atlas","runtime_id":"thread-17","status":"tool","current_task":"Checking the import graph","tool_name":"project_search","turn_count":4,"ts":"2026-12-28T15:20:00Z"}
```

Example from PowerShell in the checkout after starting the daemon and selecting that project

```powershell
$token = (Get-Content -LiteralPath .ingest-token -Raw).Trim()
$body = @{ workspace='C:/Projects/Atlas'; runtime_id='thread-17'; status='thinking'; current_task='Checking imports'; turn_count=4 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:4747/api/ingest -Headers @{ Authorization="Bearer $token" } -ContentType application/json -Body $body
```

An invalid credential returns 401. Invalid origins or missing browser mutation headers return 403. Malformed JSON returns 400, oversize requests 413, invalid fields or unselected workspaces 422 and occupied reassignments 409.

## Event stream

Open a same-origin EventSource. Listen for named `roster` and `snapshot` events containing arrays. Normal updates use the default message event with a single object.

```text
id: 19
event: message
data: {"agent_id":"01","runtime_id":"thread-17","workspace":"Atlas · 097c98c4d372ac19","status":"tool","current_task":"Checking imports","detail":"project_search","turn_count":4,"ts":"2026-12-28T15:20:00+00:00"}

```

The optional detail field carries a sanitized tool name. Comments keep idle connections open every 15 seconds. IDs are process-local. Reconnects always receive a fresh snapshot, even if Last-Event-ID is supplied. Replace the old snapshot before applying deltas.
