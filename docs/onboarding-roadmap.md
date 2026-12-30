# CommuniCore Commons roadmap

## 0.5-alpha-SNAPSHOT (unreleased)

All future work proceeds under `0.5-alpha-SNAPSHOT`.

## 0.5-alpha-SNAPSHOT (in progress on branch)

- **CI & release alignment** — GitHub Actions CI workflow (`.github/workflows/ci.yml`) and dynamic archive versioning in `tools/release.py`.
- **Reliability, redaction & diagnostics** — off-event-loop polling (`read_batch` / `apply_batch`) and `source_stamp()`, precompiled & expanded credential redaction, expanded `communicore doctor` checks, and structured `FolderPickerError` reasons.
- **Modular architecture** — `communicore/telemetry/` adapter protocol + Codex extraction, `communicore/agents_guide/` package, extracted `project-settings` and `pavilion-notes-drawer` Angular components, and Node 26 `localStorage` test shim.
- **Hierarchy, metrics & new adapters** — nested parent→subagent worker trees, derived session metrics (`started_ts`, `tool_counts`, `error_count`), Pavilion Notes history filters & copy summary, and optional Claude Code, Gemini/Antigravity, and Cursor adapters.
- **Library portability & `AGENTS.md` resolver** — sanitized export/import JSON packs (`skip` / `duplicate` / `overwrite`, dry-run preview) and clickable unmatched `AGENTS.md` entry chips.
- **Ergonomics & runtime settings** — dynamic tab title / SVG favicon badges, opt-in notifications & sound chimes, compact side-dock density, and `GET`/`PUT /api/settings` for atomic `tomlkit` updates.

## 0.4-alpha (released 2026-12-29)

- **Animation presets and per-state overrides** — selectable presets (`Classic`, `Energetic`, `Calm`, `Robotic`, `Botanical`, `Cosmic`, `Static`), independent per-state overrides, and isolated lifecycle/error previews.
- **Live agent profiles and folder picker** — first-prompt labels, recent tools, reported file access, and native **Browse** folder selection.
- **Project `AGENTS.md` guide mapping** — automatic role, specialty, personality, background, and team mapping from `AGENTS.md` / `agents.md` and safe referenced in-repo files, plus latest `turn_context` capability recovery.
- **Expandable project cards** — per-project preview cards showing team/roster, active count, up to four agent portraits with text statuses, overflow and hidden worker counts, idle projects kept visible, independent in-place expansion, Pavilion Notes access, keyboard controls (`aria-expanded` / `aria-controls`), preserved expansion on telemetry updates, and reduced-motion support.

### Release status

- `0.4-alpha` includes expandable project cards, `AGENTS.md` project guide mapping, `turn_context` capability recovery, local folder browsing, first-prompt labels, animation presets, and per-state overrides.
- Manual QA checklist: [alpha-testing.md](alpha-testing.md).

## 0.3-alpha (released 2026-12-28)

All eight phases shipped in commit `8630af0` (`Release CommuniCore Commons 0.3-alpha`).

The snapshot combines the existing Classic, Pavilion Crew and BASIL sets into one themed library. Recurring agents can be grouped into reusable teams. A project may use no team, one team, or several teams. Users can still assign an individual character manually.

### Phase 1 — Unified character library

- Combine built-in and custom characters in one searchable themed library.
- Give built-in characters stable namespaced IDs so the reused legacy slots 01–08 stay distinct.
- Preserve portraits, profiles and existing title aliases.
- Support custom characters and local PNG or JPEG portraits.
- Refresh safe local file edits automatically and retain the last valid library when a file is being edited.

### Phase 2 — Reusable teams

- Keep Classic, Pavilion Crew and BASIL as built-in teams.
- Create, rename and delete custom teams.
- Build teams from characters in any theme and configure exact matching aliases for each member.
- Protect built-in teams from accidental changes.

### Phase 3 — Project and team management

- Allow multiple teams per project. Start new projects without a team unless the user chooses one.
- Show detected, matched and active counts.
- Do not create cards for undetected team members.
- Keep project settings collapsible and preserve existing visibility controls.
- Save project-to-team assignments between launches.

### Phase 4 — Matching and assignment recovery

1. Keep a saved manual character assignment.
2. Restore a valid existing assignment.
3. Check exact aliases from the project’s selected teams.
4. Check an exact character name across the unified library.
5. Give unmatched or ambiguous conversations a generic identity until the user resolves them.

- Keep active conversations from being displaced by a competing match.
- Allow **Reset to automatic** to clear a manual choice and retry the current matching rules.
- Keep role tags for display only.
- Migrate old roster IDs using the project’s old roster context so shared numeric IDs map correctly.

### Phase 5 — Visual Character Library

- Add **Characters** and **Teams** views with search, theme filters, portraits and profile details.
- Provide create and edit forms for custom characters and teams.
- Allow visual team member selection across themes, plus aliases for recurring conversations.
- Show projects using each team and show current assignment availability.
- Keep keyboard focus inside the dialog, support Escape, and return focus to the opener.

### Phase 6 — Simplified dashboard

- Remove the global roster picker, reload button and per-project roster dropdown.
- Add **Character Library** to the main dashboard controls.
- Replace roster selection on project creation with optional team selection.
- Replace the assignment dropdown’s role as the main customization flow with the visual library. Keep the detail-panel assignment action for quick corrections.
- Keep **Using Tool**, actual reported role and confirmed permission labels accurate.

### Phase 7 — Persistence and migration

- Save custom characters, portraits and teams in `character-library.json` next to the local binding database.
- Save existing project-to-roster selections as equivalent built-in teams.
- Migrate manual saved assignments from their old project-specific roster IDs.
- Keep Demo Mode changes in memory only.
- Back up configuration and binding data before migration. Keep the previous working files when validation fails.

### Phase 8 — Release checks and documentation

- Cover partial and full BASIL teams, no-team projects, multiple teams, ambiguous aliases, active conflicts, custom portraits, restarts and Demo Mode.
- Run backend, frontend and browser accessibility tests.
- Update README setup, API, architecture, privacy notes, acceptance checklist, screenshots and this roadmap.

### Acceptance criteria

- All 24 built-in characters are visible in one themed library.
- Existing Classic, Pavilion Crew and BASIL project preferences migrate into teams.
- A recurring BASIL project can match up to eight agents to its eight characters using exact team aliases.
- Partial team availability shows only detected conversations.
- Manual choices and project team sets persist after restart.
- Character IDs stay unique across themes and projects can reuse the same character independently.
- Invalid library data cannot replace the last valid catalog.
- Demo Mode edits never write live user settings.
- The 0.3-alpha release shipped on 2026-12-28 (commit `8630af0`). The 0.4-alpha release shipped on 2026-12-29.
