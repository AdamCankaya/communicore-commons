# Architecture

The browser loads the Angular production bundle over loopback. The daemon owns local file access, character and team storage, normalization, assignment leases, matching and the event stream. A single Uvicorn worker owns live state.

## From a turn to a card

1. The watcher discovers JSONL sources across configured watch lists (`codex`, `intellij`, optional `claude`, `gemini`, `cursor`) and reads appended bytes off the event loop (`read_batch` / `apply_batch`). Normalized hooks use the same ingestion path.
2. Adapters implement the `TelemetryAdapter` protocol (`communicore/telemetry/adapters.py`): Codex (`codex_adapter.py`), Claude Code (`claude_adapter.py`), Gemini/Antigravity (`gemini_adapter.py`), and Cursor (`cursor_adapter.py`). Each resolves sessions to an explicitly selected project root; deeper selected roots take precedence.
3. The daemon redacts task and conversation metadata, preserves validated `parent_thread_id` links and derived metrics (`started_ts`, `tool_counts`, `error_count`), finds a project character or creates a generic identity, then updates a bounded event history per runtime.
4. The engine handles manual, saved and name or team alias matching. Unknown or ambiguous agents do not occupy an unrelated character. Active agents are not displaced by another conversation.
5. SSE clients receive the current character library, project catalog and live snapshot before incremental updates. Browser views combine project state, character profiles and local visibility preferences.

## Portrait motion

The dashboard passes the resolved portrait URL, project and runtime identity, character ID and telemetry status to the standalone Angular `app-animated-avatar` component. The card keeps its existing text and fixed status indicator. The demo feeds the same component from the local event fixture. No new agent state or daemon setting is involved.

`frontend/src/app/avatar-animation.ts` resolves missing and stale statuses as idle. The motion setting and Static preset take priority over character overrides. The [effect registry](animation-customization.md#registering-an-effect) supplies compatible options and preset defaults. The Character Library holds the selected preset, simulated status and replay counter in the editor. Only saving submits the preset and any explicit override IDs. The same avatar component renders previews and project cards. A stable identity hash supplies a negative CSS delay for continuous keyframes. A new identity or character starts with a fresh baseline. Only subsequent status changes trigger one-time effects, so repeated snapshots and task text changes do not replay them.

`MotionPreference` shares the browser's media query and document visibility listeners across cards. System follows reduced motion, explicit settings override it, and Off disables motion. The preference is local to the browser origin and falls back to System when storage is unavailable. Hidden documents pause looping keyframes. Portrait motion uses component CSS and requires no per-agent timer or additional image assets.

## Characters and teams

Built-in Classic, Pavilion Crew and BASIL definitions are combined into one themed character library. A stable namespaced ID such as `basil-01` distinguishes Atlas from a character with the same legacy slot in another theme. The project keeps its selected team IDs, and teams contain references to characters plus exact matching aliases.

Custom character and team settings live in `character-library.json` beside the local binding database. Writes validate input and replace the file atomically. A `.bak` copy is kept before each persistent save. Demo Mode uses memory only. Character and avatar source files are monitored for edits. An invalid partial file update leaves the last valid in-memory catalog active until the file is corrected.

Project teams are independent. A project can use no team, one team, or several. Team members are eligible matching targets. A manual choice is recorded separately from automatic assignments. Clearing a manual choice retries automatic matching. Exact matching tries team aliases first, then exact character names. If several agents match the same character, active activity keeps its assignment and the competing runtime receives a generic identity until it can be resolved. IDs and assignments are scoped to projects, so the same character can appear in different projects.

The project adapter migrates old roster selections to equivalent built-in teams. Old numeric character IDs are translated using that project's previous roster, avoiding collisions among the old shared `01` through `08` IDs. Existing manual leases remain manual.

## Project `AGENTS.md` guides

In Live Mode, `communicore/agents_md.py` inspects only the direct children of each monitored project root for `AGENTS.md` (case-insensitive) and follows safe, relative in-root references (up to 2 hops, 16 files, 256 KiB each) for agent registries, team directories, and personality guides (such as `agent_registry.json`, `INVESTIGATOR_GUIDE.md`, and `TEAM_DIRECTORY.md`). Parsed entries from Markdown tables, agent heading sections, bullet lists, and registry JSON are cached by resolved path, modification time, size and redaction settings.

When a project is added without an explicit team selection, matched library teams are assigned automatically. Explicit team selections and subsequent manual removals remain respected. Guide overrides (role, personality, background, role tags and matching aliases) are applied per project inside `project_bundle()` so built-in definitions and `character-library.json` stay untouched. `source_stamp()` tracks each project's `AGENTS.md` so edits and deletions refresh cards and SSE clients automatically.

## Persistence and packaging

SQLite uses WAL mode and enforces one character lease per project. The daemon saves project-to-team choices in its existing project settings and custom profiles in the library file. Browser visibility choices remain separate from monitoring authorization. Restarting restores saved settings and rebuilds live activity from observed sources.

The launcher owns prerequisite checks, starts the loopback daemon and opens the dashboard after health succeeds. Package the compiled frontend, schemas, sample assets and fixture with the Python source. Keep configuration, credentials and writable library data in the user profile directory.
