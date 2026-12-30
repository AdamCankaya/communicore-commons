# CommuniCore Commons changelog

## 0.5-alpha-SNAPSHOT (unreleased)

- **CI & release alignment:** Added GitHub Actions CI (`.github/workflows/ci.yml`) running Python tests, Angular tests/build, Playwright accessibility checks, and Demo Mode browser smoke tests. Updated `tools/release.py` to derive archive names dynamically from `pyproject.toml`.
- **Reliability, redaction & diagnostics:** Offloaded `source_stamp()` and file polling (`read_batch` / `apply_batch`) from the asyncio event loop. Precompiled redaction regexes and added AWS (`AKIA`/`ASIA`), Slack (`xox...`), Google (`AIza...`), Hugging Face (`hf_`), npm (`npm_`), and URL userinfo credential patterns. Expanded `communicore doctor` to validate `character-library.json`, `bindings.sqlite` (`PRAGMA quick_check`), `.ingest-token`, `session_index.jsonl`, `AGENTS.md` guide errors, and optional port availability. Added structured `FolderPickerError` failure reasons for Tk/display/timeout issues.
- **Modular refactor:** Split Codex rollout decoding into `communicore/telemetry/codex_adapter.py` with a shared `TelemetryAdapter` protocol in `adapters.py`; split `communicore/agents_md.py` into `communicore/agents_guide/{models,parsers,discovery,mapping}.py` (keeping `agents_md.py` as a compatibility shim); extracted `project-settings.component.ts` and `pavilion-notes-drawer.component.ts` from `app.component.ts`; added a Node 26 `localStorage` Vitest setup shim.
- **Subagent hierarchy, session metrics & new adapters:** Preserved validated `parent_thread_id` with expandable child worker trees under parent agent cards. Added derived session metrics (`started_ts`, `tool_counts`, `error_count`), **Pavilion Notes** history filter chips (`All`, `Tools`, `Errors`, `Turns`), and **Copy summary**. Added optional JSONL adapters for **Claude Code** (`paths.claude`), **Gemini / Antigravity** (`paths.gemini`), and **Cursor** (`paths.cursor`).
- **Library portability & `AGENTS.md` resolver:** Added sanitized custom character/team pack export and import (`GET /api/library/export`, `POST /api/library/import`) with conflict policies (`skip`, `duplicate`, `overwrite`) and dry-run support, excluding local project mappings and tokens. Surfaced unmatched `AGENTS.md` entries as clickable chips in Monitored Projects to pre-fill a new custom character.
- **Ergonomics & in-UI runtime settings:** Added dynamic tab title / SVG favicon badges for active and error counts, opt-in browser notifications and subtle sound chimes, **Compact (side-dock)** card density, and `GET`/`PUT /api/settings` for atomic `tomlkit` updates to `stale_timeout`, `history_cap`, `redact_paths`, and `redact_env`.

## 0.4-alpha (2026-12-29)

- Added expandable project cards in Live Mode's **All projects** view. Each card previews the project's team(s), active count, up to four agent portraits with text statuses, and overflow/hidden worker counts while keeping idle projects visible. Expand multiple projects independently in place, keep expansion across telemetry updates, open Pavilion Notes from any expanded card, and respect keyboard focus and reduced motion. Use the **Project** dropdown for a focused single-project view.
- Automatically read each monitored project's `AGENTS.md` (or `agents.md`) — and safe referenced in-repo files such as `agent_registry.json`, `INVESTIGATOR_GUIDE.md`, and `TEAM_DIRECTORY.md` — when adding or refreshing a folder. Map documented roles, specialties, personalities, backgrounds and aliases to that project's character cards, and auto-select matching teams when no team is chosen.
- Recover the latest `turn_context` sandbox mode, approval policy, network access and model across large session tails, and show clearly labeled fallbacks for **Codex role** and **File access** inside **Agent Capabilities** without fabricating `READ ONLY` permissions.
- Show `AGENTS.md` mapping counts under Monitored Projects, mapped roles on live cards, and a **Project Guide** section in Pavilion Notes. Edits and deletions refresh automatically without changing the global Character Library or reported permissions.
- Choose a local folder with **Browse** under Monitored Projects, then confirm with **Add project**.
- Live agent profiles now show reported file access, recent tools and recognized labels from the first prompt. Demo characters retain their biographies.
- Customize Idle, Thinking, Using Tool, Done and Error independently. Each state can follow its preset, use a compatible built-in effect or stay still.
- Play, pause and resume isolated success and error previews. Reset one state or all overrides before saving.
- Botanical now blooms on completion and folds its leaves on error. Existing characters, presets and team assignments remain compatible.
- Choose Classic, Energetic, Calm, Robotic, Botanical, Cosmic or Static for each custom character. Existing portraits default to Classic.
- Preview states and replay completion and error effects in the Character Library without changing agent activity. Dashboard motion preferences apply to previews too.
- Save a preset with a character in the local library or specify it in a roster. Existing teams and assignments continue to work.

## 0.3-alpha (2026-12-28)

- Added status-driven portrait animations to live and demo cards, including one-time completion and error effects. Existing characters and custom portraits work without new artwork.
- Added a locally saved Motion setting with System, Full, Subtle and Off options. System follows the operating system’s reduced-motion preference.
- Combined Classic, Pavilion Crew and BASIL characters into a themed library with unique permanent IDs.
- Added reusable built-in and custom teams, project team assignments and exact alias matching.
- Added persistent custom characters, safe local portrait uploads and automatic library refresh.
- Migrated legacy roster preferences and manual bindings into teams and namespaced character IDs.
- Added visual character and team management with automatic assignment reset.
- Hid duplicate agent names on cards and moved project identifiers to tooltips unless folder names match.
- Replaced status filters with a Project selector and Manage Agents. Choose IDE conversations, selected agents or all activity for each project.
- Displayed conversation names below characters, separated background workers and labeled inactive agents as idle.
- Added automatic character matching by title, manual reassignment and collapsible project settings.
- Made the Read Only badge depend on reported permissions.
- Moved character specialties into card details. Card badges now show only a reported agent role or confirmed read-only permissions.
- Renamed Replay to Demo Mode and isolated fictional activity from live projects.
- Added installation retries, a prebuilt dashboard archive and an illustrated setup guide.

## 0.2-alpha (2026-12-28)

- Added Pavilion Crew and BASIL alongside Classic, with roster switching from the dashboard.
- Added project management, workspace filtering and saved roster choices for each project.
- Expanded automatic character matching to use agent nicknames, roles and configured conversation titles.

## 0.1-alpha (2026-12-28)

- Introduced a local dashboard for monitoring Codex threads in selected workspaces and replaying simulated activity.
- Included eight original characters with portraits and biographies, plus support for custom rosters.
- Added Pavilion Notes to review tasks, turn counts, roles and recent redacted activity, and to reassign characters.
