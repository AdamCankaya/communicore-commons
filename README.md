# CommuniCore Commons

**Version 0.2-alpha** · [MIT License](LICENSE) · [Alpha testing checklist](docs/alpha-testing.md)

**For everyday monitoring, double-click `Start-CommuniCore.bat` on Windows or run `sh start.sh` on macOS or Linux.** The launcher handles setup and starts live monitoring. [Replay](#manual-installation-and-replay) is an optional demo with simulated activity.

A local dashboard for the Codex threads working on your project. **The Commons** pairs each runtime with a familiar character. Open **Pavilion Notes** to inspect its last task, turn count, role and recent redacted activity or to change its character.

Choose from three [built-in rosters](#choose-a-roster) or supply your own. Only workspaces selected during setup or added through the dashboard are eligible for live monitoring. Live IntelliJ integration and clean-machine launches still need [field testing](docs/alpha-testing.md).

## Quick start

Use a source checkout with Python 3.13 or newer, Node 24.15+ within the 24.x line, and npm. The first build downloads Python and JavaScript dependencies. Later launches reuse the environment and compiled UI until inputs change.

**Windows** — Double-click `Start-CommuniCore.bat` or run `.\start.ps1` in PowerShell. The batch file launches the PowerShell script for this process only.

**macOS and Linux** — From the checkout, run `sh start.sh`. Ensure `python3` resolves to Python 3.13+ and supports venv. Optionally use `chmod +x start.sh` and launch with `./start.sh`.

The launcher prepares a private environment, runs setup when configuration is missing, validates the roster, checks watch paths, builds Angular when needed and starts the foreground daemon. The browser opens after the health check. The default URL is http://127.0.0.1:4747. Keep the terminal open. Press **Ctrl+C** there to stop monitoring. Closing a browser tab leaves the daemon running.

### Choose a roster

A roster gives each agent a display name, portrait and biography. It does not start Codex agents or change their instructions, permissions or tasks.

| Roster | Characters | Startup choice |
| --- | --- | --- |
| [Classic](agents.roster.json) | Mira Sol, Tavi North, Jun Vale, Sera Lin, Oren Pike, Niko Reed, Asha Bell and Eli Rowan | `classic` (default) |
| [Pavilion Crew](agents.pavilion.roster.json) | Skipper, Nova, Sprout, Beacon, Dash, Prism, Reef and Rivet | `pavilion` |
| [BASIL](agents.basil.roster.json) | Atlas, Ada, Max, Sentinel, Sage, Athena, Clara and Iris | `basil` |
| [Custom](#roster-and-portraits) | Your own nonempty set of characters | Path to your roster JSON during setup |

**Save a default.** At the setup wizard’s roster prompt, enter `classic`, `pavilion`, `basil` or a custom JSON path. The wizard saves the choice in `config.toml`. Launch without extra arguments to use it.

**Pick a roster for one launch.** From the project folder, use the command for your platform. These commands start live monitoring and leave your saved preference unchanged.

| Launcher | Classic | Pavilion Crew | BASIL |
| --- | --- | --- | --- |
| PowerShell | `.\start.ps1 -Roster classic` | `.\start.ps1 -Roster pavilion` | `.\start.ps1 -Roster basil` |
| Windows batch | `.\Start-CommuniCore.bat -Roster classic` | `.\Start-CommuniCore.bat -Roster pavilion` | `.\Start-CommuniCore.bat -Roster basil` |
| macOS or Linux | `sh start.sh --roster classic` | `sh start.sh --roster pavilion` | `sh start.sh --roster basil` |

**Switch while running.** Open the **Roster** dropdown beside **Reload roster** and choose **Classic**, **Pavilion Crew** or **BASIL**. If the daemon started with a custom roster, you can also switch back to **Custom**. This sets the session default for all connected tabs until the daemon exits. Projects with a saved roster keep their own selection. All three built-in sets share IDs 01–08, so switching between them preserves assignments, turn counts and recent events. Use **Reload roster** to reread the current files after editing them.

### Manage projects and rosters

1. Start the live dashboard. In **Workspace roster assignments**, enter an absolute project folder such as `C:\Projects\Atlas`, choose the starting roster and select **Add project**. The folder must already exist. The daemon still needs access to the corresponding Codex JSONL logs or hook events.
2. Choose a roster beside each project. For example, pin Atlas to **Pavilion Crew** and another project to **Classic**. Choose **Use session default** to follow the main roster picker again. Changes apply across connected tabs immediately and live project settings survive restarts. Replay edits stay in memory.
3. Use **Workspace** to show a single project or all of them. The list includes idle projects. Active counts include agents thinking or using a tool. Each project has its own character assignments even when the same ID appears in several rosters.
4. **Remove** stops monitoring the selected root after confirmation and keeps its files. A monitored parent still covers its subfolders. Removing the last root disables live ingestion until you add another.

The dashboard saves roots under `paths.workspaces` and pins under `[workspace_rosters]` in config.toml. To register additional choices, add a named profile and restart the daemon. Paths resolve relative to the config file.

```toml
[rosters.lab]
roster = "lab/agents.roster.json"
avatars = "lab/avatars"
```

### How characters are assigned

A saved manual or automatic binding takes priority. For a new runtime, CommuniCore looks for a unique character name or nickname match, then a unique role match. Role matching includes both `role_tags` and `match_roles`. When no usable match is available, normal slot allocation handles the assignment. A role never grants additional access. You can correct an assignment in **Pavilion Notes**.

For example, a new `track_worker` can become Rivet in Pavilion Crew or Eli Rowan in Classic. A new `explorer` can become Sprout or Jun Vale. To customize one character, add optional fields like these to its JSON object.

```json
{
  "match_nicknames": ["Surveyor", "Scout"],
  "match_roles": ["explorer", "researcher"]
}
```

### Match named IntelliJ threads

The BASIL preset uses the [BASIL agent directory](https://github.com/AdamCankaya/PhDNeural/tree/main/BASIL/docs/agents) and its [profile portraits](https://github.com/AdamCankaya/PhDNeural/tree/main/BASIL/assets/agents). Iris is the read-only advisor. The images ship locally. No GitHub account or network access is needed at runtime.

For a project with named Codex conversations, point the Codex watch path at the local sessions directory. Some IntelliJ conversations lack agent_nickname and agent_role. For a roster with **match_thread_titles**, the daemon can also look up the rollout thread ID in the adjacent session_index.jsonl. Use an array of exact conversation titles in each character entry. See the [BASIL preset](agents.basil.roster.json) for examples. A renamed thread, missing index or record outside the bounded lookup may require a manual assignment. Existing bindings remain sticky.

Keep private roster files under the ignored .communicore/ folder. Register them as named profiles in your local config.toml. Avoid putting personal paths, thread IDs or sensitive titles in shared presets.

### Live monitoring or replay?

**Live monitoring** uses configured logs and incoming hooks. If no matching sessions have reported activity, cards can be idle. The launcher does not generate sample tasks to fill them.

**Replay** cycles through simulated events. The banner reads “Fixture replay is running on the local daemon.” A **Live connection** indicator means the browser is connected to the daemon, even during replay. Replay uses the first configured workspace as a display label, so seeing a familiar project name doesn’t mean the tasks are real.

To check the current mode, open [the local configuration summary](http://127.0.0.1:4747/api/config) on the configured port. `"replay": true` means simulated activity. To switch to live monitoring, press **Ctrl+C** in the replay terminal, then start the normal launcher. Neither dropdown changes the data source.

### Manual installation and replay

Skip this section for everyday use. If you already ran the launcher, the virtual environment is ready and you only need the final command for your platform. Add `--roster pavilion` to preview Pavilion Crew.

From PowerShell with the Python launcher installed

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m communicore replay --open
```

On Unix

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m communicore replay --open
```

Replay loops the synthetic [24-event fixture](fixtures/sample_events.jsonl) through the daemon, substitutes the first configured project root, uses fresh timestamps and keeps demo leases in memory. It never starts real watchers. Without config.toml it uses config.example.toml. Stop replay before starting a live server on the same port.

## Configure a project

The editable installation provides the `communicore` console script. The equivalent module commands are `python -m communicore init` and `python -m communicore doctor` using the project interpreter.

```powershell
.venv\Scripts\python.exe -m communicore init
.venv\Scripts\python.exe -m communicore doctor
.venv\Scripts\python.exe -m communicore launch
```

Replace the interpreter with `.venv/bin/python` on Unix. Use `serve` for a daemon without an automatic build or browser launch. All commands accept `--config PATH`.

1. Select the Codex sessions directory and any additional IntelliJ JSONL folders. A directory containing logs can cover many projects.
2. Enter the **workspace roots** you actually want displayed. The prompt defaults to the current directory. If the dashboard lives outside your project, type the project's absolute root here. Separate multiple entries with commas. For paths containing commas edit TOML directly.
3. Accept the loopback IP and port or choose another free port. Set the silence timeout in seconds and history length per runtime.
4. Choose the roster JSON file and portrait folder. Enable both privacy options for live work.
5. Run doctor to validate the config, roster, avatar files and watch locations. A warning about a missing watcher means events from that location will be absent. Fix the path and restart. A malformed roster or invalid configuration stops startup.

### config.toml reference

Paths may be absolute, start with `~`, or be relative to the config file. Use forward slashes or single-quoted literal strings for Windows paths. The [example](config.example.toml) starts with empty watch lists.

```toml
[server]
host = "127.0.0.1"
port = 4747
stale_timeout = 120
history_cap = 100

[paths]
roster = "agents.roster.json"
avatars = "assets/avatars"
codex = ["~/.codex/sessions"]
intellij = []
workspaces = ["C:/Projects/Atlas"]

[privacy]
redact_paths = true
redact_env = true
```

The host must be a loopback IP. Port accepts 1–65535. Timeout and history length must be positive integers. Both watch lists accept JSONL files or folders. The workspaces array is required and can be empty. The privacy flags control home path masking and environment assignment removal. Common credential filtering remains enabled. Restart after editing config.toml.

### Roster and portraits

Validate [agents.roster.json](agents.roster.json) against [agents.roster.schema.json](schemas/agents.roster.schema.json). A complete one-character example using a bundled portrait follows.

```json
[
  {
    "id": "reviewer",
    "name": "Jun Vale",
    "avatar": "03.svg",
    "personality": "Curious and patient.",
    "background": "Checks the evidence behind each change.",
    "role_tags": ["review", "testing"],
    "read_only": true
  }
]
```

Use unique, stable string IDs of up to 64 ASCII letters, digits, underscores or hyphens. Use a filename inside the portrait folder, with an SVG, PNG, JPEG or WebP extension. The optional read-only badge describes the persona. It grants or restricts no Codex permissions.

Pavilion Crew portraits use individual SVG viewports into the shared `assets/avatars/pavilion-crew.png` artwork. Keep the sheet beside the bundled SVG files. Custom portraits can be standalone images.

Edit a portrait or the JSON file and choose **Reload Roster**. The daemon validates the entire set and updates content hashes. Images use HTTP URLs with ETags. Invalid replacements preserve the last valid roster metadata.

## IntelliJ and Codex Astra 6.3

The adapter targets observed rollout fields. It makes no assumption that every IntelliJ installation exports the same hook schema.

- Check `%USERPROFILE%\.codex\sessions` on Windows or `~/.codex/sessions` on Unix. A custom Codex home may place sessions elsewhere.
- For IntelliJ IDEA 2026.3 on Windows, inspect `%LOCALAPPDATA%\JetBrains\IntelliJIdea2026.3\log` for relevant JSONL exports. The standard text idea.log is unsupported. Add an IDE directory only if it contains compatible events. The daemon does not modify the IDE or install a hook automatically.
- Session metadata supplies the thread ID and cwd or workspace root. Turn starts, user messages, tool names and completion records drive the status. Raw tool output and reasoning are omitted. Turn counts reflect observed events and can be partial on long-running threads.
- Different IDE windows for the same project share a workspace. The deepest selected ancestor wins. Equal folder names in different locations receive distinct hashed labels. Each subagent needs its own runtime ID.
- Sticky mappings survive restarts in bindings.sqlite beside config.toml. Choose an available character in Pavilion Notes to reassign it. Occupied characters produce a conflict. Workers beyond roster capacity get numbered overflow slots.
- If your adapter lacks usable session metadata, send normalized events using the [authenticated hook example](docs/api.md). Configure the producer yourself and avoid sending the same activity twice through different sources.

## Accessibility

**Structure and naming.** The header, main region, filter navigation and inspector group related controls. Accessible names identify controls and regions via visible text, aria-label and aria-labelledby. The roster uses aria-describedby for its navigation help. Portrait alternatives identify the character or leave decorative repetition silent. Monochrome icons accompany visible status words. Read-only characters have text labels.

**Keyboard.** Tab and Shift+Tab follow document order. Use Enter or Space to activate a card or filter. The inspector moves focus into the dialog, keeps keyboard navigation inside and closes with Escape or its close button. Closing returns focus to the originating control when available. Focus-visible outlines distinguish keyboard focus. The native select supports keyboard reassignment.

**Announcements.** Polite, atomic updates summarize changing tasks and status in batches. Errors and disconnects use an assertive region. The event history remains available for review without announcing every incoming line.

**Motion and contrast.** The reduced-motion media query suppresses decorative transitions and animation. Text labels and icons carry meaning independently of color. Cream surfaces, slate lettering and pavilion accents target WCAG AA, with a minimum 4.5:1 ratio for normal text and 3:1 for large text and essential UI graphics. Test at browser zoom and with your preferred screen reader. Automated checks cover only part of accessibility.

See [Future ideas](docs/future-ideas.md) for expandable project cards with live team previews.

## Development and verification

Run from the checkout after installing requirements. Angular uses a project-local CLI, standalone components, strict TypeScript, Signals and fetch-backed HttpClient.

```powershell
.venv\Scripts\python.exe -m pytest -q --tb=short --maxfail=3
Set-Location frontend
npm.cmd ci
npm.cmd test -- --watch=false
npm.cmd run build
```

On Unix substitute `.venv/bin/python`, `cd frontend` and `npm`. The Angular production bundle goes to `frontend/dist/communicore/browser`. Start replay to exercise the compiled app against a real event stream. Check the status filters, inspector, tab cycle, Escape focus return, reconnect behavior, portrait reload and reduced-motion settings.

Install the Chromium test browser once with `npx playwright install chromium` from frontend. Run `npx playwright test` there for the mocked accessibility test. From the checkout root, run `node tests/browser-smoke.cjs` with port 4747 free and the production build present. This launches a temporary replay daemon and checks portrait delivery, keyboard focus and axe results on the grid and drawer.

See [architecture and desktop packaging](docs/architecture.md), [REST, SSE and hooks](docs/api.md), and [security and redaction limits](docs/security.md).
