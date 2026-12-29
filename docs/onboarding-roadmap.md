# CommuniCore Commons onboarding roadmap

Proposed releases following 0.2-alpha. These milestones describe planned behavior. The first milestone is 0.3.

Someone trying CommuniCore should be able to see a working demo in one click after launch. Someone connecting real agents should be able to select projects, accept suggested characters and enter the dashboard without finding log folders or editing configuration files.

## 0.3-alpha-SNAPSHOT — Project terminology and agent visibility

- Use **Project** in user-facing labels, prompts and documentation. Preserve `paths.workspaces`, `[workspace_rosters]`, API fields and existing database identity internally so existing configs keep working.
- Remove Threads, Workers, Active, Read only and Stale filter buttons from the everyday dashboard. Show one card per included conversation, including idle status. Keep background workers and historical events available in **All activity**.
- Add a **Project** selector with **All projects**, and a **Manage Agents** control with **IDE conversations**, **Selected agents** and **All activity**.
- Use an IDE open-conversation list when a supported adapter can provide it. Otherwise fall back to detected top-level conversations from the selected Codex session source. Never assume the user runs IntelliJ.
- Store Selected agents choices locally per project and restore them on restart. Do not treat historical logs as proof that a conversation is currently open.

**Acceptance** — A Codex-only user can monitor conversations without IntelliJ. IDE conversations follows a verified open list or clearly reports the session-log fallback. Selected agents survives restart independently per project. All activity includes workers. Internal workspace config keys remain readable.

## 0.3 — Demo Mode and reliable startup

- Use **Demo Mode** and **Live Mode** throughout the dashboard, help, terminal output, tooltips and documentation. Prefer `communicore demo --open`. Keep `replay` as a CLI alias and preserve compatibility with clients reading the replay flag.
- Show a persistent **Demo Mode · Simulated activity** banner with **Connect My Agents**. Label browser connection status **Connected** or **Disconnected** independently of the data source.
- Use fictional projects and fixture events in Demo Mode. Keep demo events, assignments and project edits in memory. Only explicit preference changes such as remembering Demo Mode may persist. Never open real session logs to populate the demo.
- On a mode change, stop the previous event source, clear displayed activity and reconnect to the requested source. Coordinate connected tabs so simulated events never appear under a Live Mode label. Never fall back to Demo Mode when a live source fails.
- Check prerequisites before installation. Show progress, retry interrupted downloads with bounded retries, detect incomplete installations and repair missing dependencies on relaunch. On failure, explain the failed step and offer **Retry**. Include a prebuilt dashboard in release archives.

**Acceptance** — Interrupt a dependency download and recover on retry. Launch both demo commands without a user configuration. Switch to live setup and verify no simulated events, names or assignments remain in live views or storage.

## 0.4 — Visual first launch and remembered choices

Start the local backend in setup mode when no configuration exists. Serve the Angular welcome screen before starting any live watchers. Keep terminal setup available for advanced users. Reuse the existing theme and Classic portraits.

| Welcome action | Destination | Behavior on return when remembered |
|---|---|---|
| **Explore Demo** | Open simulated activity immediately, without setup | Open Demo Mode with its banner |
| **Connect My Agents** | Select projects, review the roster and enter Live Mode | Open the live dashboard after setup succeeds |
| **Customize Roster** | Preview Classic, Pavilion Crew or BASIL and choose a default | Resume setup until the user chooses a mode |

Show detection status below the three cards and provide **Advanced Settings** for manual paths and server settings. Emphasize **Connect My Agents** when a compatible source is available and **Explore Demo** otherwise. Keep all choices available. Until automatic discovery ships, support manual source selection and report only verified status. Add the full roster editor in 0.7.

### Startup behavior

- Check **Remember my choice for next time** by default. When unchecked, show Welcome on the next ordinary launch while retaining saved projects, roster choices and bindings.
- Provide a permanent **Home** button that opens Welcome without resetting preferences. Under **Settings → Startup**, offer Welcome, Live Mode or Demo Mode and toggles for automatic discovery, restoring the previous project and restoring assignments.
- Preserve valid pre-upgrade installations and their live startup behavior. Explicit CLI mode choices apply to that launch only. Keep incomplete setup resumable. Offer repair for invalid configuration without overwriting it.
- On returning live launches, load preferences, check connections, restore the selected project and assignments, then show the dashboard. If a source is unavailable, show the live dashboard with a recovery action. Distinguish no connected projects, no recent events and a disconnected source.

Proposed local `config.toml` defaults for a new installation. Record a remembered destination only after the user chooses it. An unchecked remember option takes precedence over the saved destination.

```toml
[startup]
onboarding_complete = false
startup_mode = "welcome"
remember_choice = true
auto_discover = true
restore_project = true
restore_assignments = true

[discovery]
codex = true
intellij = true
```

Keep project roots and roster pins in the existing configuration and live bindings in `bindings.sqlite`. Disabling restoration must preserve saved bindings. Enable automatic character assignment by default. Leave automatic monitoring of newly discovered projects off.

**Acceptance** — Exercise every welcome choice with remembering on and off. Restart during setup, reopen Home, change Startup settings and upgrade an existing installation without losing its settings. Verify keyboard navigation and visible focus.

## 0.5 — Discovery, guided connection and troubleshooting

### Step 1 — Discover local sources

Use Python to check explicit settings, previously configured sources and platform defaults. Expand paths for the current user, deduplicate equivalent locations and handle multiple IDE versions. Offer **Rescan**, **Manage Sources** and manual entry. Respect disabled discovery before scanning.

| Source | Candidate location |
|---|---|
| Codex with a custom home | `$CODEX_HOME/sessions` |
| Codex on Windows | `%USERPROFILE%\.codex\sessions` |
| Codex on macOS and Linux | `~/.codex/sessions` |
| IntelliJ IDEA on Windows | `%LOCALAPPDATA%\JetBrains\IntelliJIdea*\log` |
| IntelliJ IDEA on macOS | `~/Library/Logs/JetBrains/IntelliJIdea*/` |
| IntelliJ IDEA on Linux | `~/.cache/JetBrains/IntelliJIdea*/log/` |

Check the adjacent Codex `session_index.jsonl` for conversation names when available. Investigate JetBrains AI Assistant and Air storage with real installations before enabling additional paths. Validate compatible JSONL records or incoming hooks. Ordinary `idea.log` files and an installed IDE alone cannot establish an activity connection.

Keep scans local and bounded to supported or user-selected locations. Read only discovery metadata, avoid task content and never upload session data. Explain what is scanned. Do not install hooks automatically.

### Step 2 — Select projects

Show project names, distinguish duplicate folder names, and display last activity and distinct agent counts when reliable. Label conversations separately from agents. Leave new projects unchecked. Offer **Add another project** and **Back**. Start monitoring only explicitly confirmed roots. Preserve previously authorized projects.

### Step 3 — Choose characters

Offer a roster preview per project, defaulting to Classic. Show automatic matches when available and let the user enter the Commons without assigning each agent. Explain how to start a Codex task when there is no activity yet. Expand this step in 0.6.

### Connections panel

Show local server health, source status, directory access, connected projects, observed agents and last event time. Include **Rescan**, **Test Connection** and **Manage Sources**.

| Status | Meaning |
|---|---|
| Connected | Compatible activity confirmed |
| Detected | Installation or source found, activity unconfirmed |
| Not found | No supported location found |
| Attention required | A permission, configuration or format issue needs action |

Provide recovery guidance for missing Codex, incorrect paths, unsupported IntelliJ logs, missing identity metadata, stale agents, idle projects and denied access. Report port conflicts in the launcher even if the browser cannot open.

**Acceptance** — Test default and custom homes, multiple IDE versions, absent or unreadable sources, disabled scanning and a machine without Codex. Verify that unselected projects never feed the live dashboard. Field-test an IntelliJ session from discovery through a real event.

## 0.6 — Visual character assignment

- Show a project selector, roster previews and portrait cards with agent dropdowns, names, roles and assignment status. Label automatic, manual, available and overflow slots. Explain each suggested match.
- Preserve saved bindings first. Use unique name or nickname matches, supported thread-title metadata, unique role matches and available slots according to existing matching rules. Reuse identities across sessions only when reliable. Avoid merging unrelated agents with similar names.
- Support **Auto-Assign**, **Reset Assignments**, swaps, unassignment, conflict resolution and **Save & Continue**. Keep **Automatically assign newly discovered agents** enabled by default. Allow later edits through Pavilion Notes.
- Persist live bindings per project. Keep compatible assignments across roster switches. Show workers beyond roster capacity in numbered overflow slots.

**Acceptance** — Verify manual overrides survive restart, ambiguous identities remain distinct, swaps cannot double-book a character, and two projects can use the same portrait independently. Test more than eight concurrent agents.

## 0.7 — Roster editor

Create or duplicate a roster, rename characters, edit biographies, upload local portraits and configure nickname, role and thread-title matches. Support preview, validation, JSON import and export, and restoring built-in defaults. Store personal edits separately from bundled presets. Explain that character profiles affect presentation and matching only. CommuniCore does not create agents or change their instructions or permissions.

**Acceptance** — Round-trip a custom roster, reject invalid entries and unsafe portrait paths, and restore a preset without losing unrelated project settings.

## 1.0 — Standalone Windows distribution

Ship a Windows installer with the Python runtime, dependencies, portraits and compiled Angular dashboard. Users should be able to launch without installing Python, Node.js or npm. Keep source launchers and CLI workflows for developers.

**Release gate** — Test an offline clean Windows installation, first launch without Codex, real agent discovery, restart and upgrade. Repeat the mode isolation, privacy, assignment and recovery checks above. Run automated backend and frontend tests at each milestone and record manual clean-machine results.

## Proposed implementation interfaces

Angular owns the welcome screen, wizard and settings. The Python backend owns discovery, validation, watcher lifecycle and persistence. The launcher handles prerequisites and opens the local browser after the health check. Reuse existing project, roster and binding APIs where available.

| Proposed local endpoint | Responsibility |
|---|---|
| `GET /api/onboarding` | Return setup progress, startup preferences and current mode |
| `GET /api/discovery` | Report supported local sources and detection status |
| `GET /api/discovery/projects` | Return bounded project metadata for selection |
| `POST /api/onboarding/complete` | Validate confirmed choices, save preferences and enter the requested mode |
| `PUT /api/preferences/startup` | Update future launch behavior |
| `GET /api/connections/health` | Return connection diagnostics and recovery actions |

Apply existing local access protections to these endpoints. Validate paths and configuration before committing changes. Keep the last working configuration if saving or connecting fails.
