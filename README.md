# CommuniCore Commons

**0.4-alpha-SNAPSHOT** · [Changelog](CHANGELOG.md) · [Roadmap](docs/onboarding-roadmap.md) · [MIT License](LICENSE)

Watch your Codex threads work side by side on a local dashboard. Each card shows an agent represented by a character. Open it to see the task, turn count and recent redacted activity. A single Character Library groups characters by theme, and reusable teams help match recurring agents automatically.

![Demo Mode with eight Classic characters and their simulated tasks](docs/images/demo.png)

[Download](#1-download) · [Launch the demo](#2-launch-the-demo) · [Connect your agents](#3-connect-your-agents) · [Choose teams and characters](#4-choose-teams-and-characters)

## 1. Download

1. [Download the current source ZIP](https://github.com/AdamCankaya/communicore-commons/archive/refs/heads/main.zip) or select **Code → Download ZIP** on GitHub. For the previous 0.3 dashboard without selectable presets, [download CommuniCore-0.3-alpha.zip](https://github.com/AdamCankaya/communicore-commons/releases/download/v0.3-alpha/CommuniCore-0.3-alpha.zip).
2. Extract the entire ZIP into a writable folder. Open the folder containing `Start-Demo.bat`, `Start-CommuniCore.bat` and `start.sh`. Keep the other files beside them.
3. Install [Python 3.13 or newer](https://www.python.org/downloads/) with the Python launcher on Windows or `python3` and `venv` on macOS and Linux. **GitHub source ZIPs and clones also need [Node.js](https://nodejs.org/) 24.15+ within the 24.x line and npm** to build the dashboard. The prebuilt archive skips that build.

<details>
<summary>Check the extracted files</summary>

![Extracted folder with the Demo and Live Windows launchers and start.sh](docs/images/download.png)

</details>

## 2. Launch the demo

1. On **Windows**, double-click **Start-Demo.bat**. On **macOS or Linux**, open a terminal in the extracted folder and run `sh start.sh --demo`.
2. Keep the terminal open. The first launch needs internet access to install dependencies. If installation fails after automatic retries, check your connection and launch again.
3. The dashboard opens in your browser at [127.0.0.1:4747](http://127.0.0.1:4747). Look for **Demo Mode · Simulated activity**. Open a character card to inspect the fictional activity. No Codex account, logs or project setup are needed.
4. Select **Connect My Agents** for instructions. Press **Ctrl+C** in the terminal to stop the demo before starting Live Mode. Closing the browser tab leaves the server running.

![The Connect My Agents panel explains how to stop the demo and start live setup](docs/images/setup.png)

**Connected** describes the browser connection to the local server. Demo activity is fictional even when connected. Demo assignments stay in memory and disappear when the server stops.

## 3. Connect your agents

CommuniCore targets **IntelliJ IDEA with Codex**. Local Codex logs show conversation activity but can’t confirm which IntelliJ tabs are open. To match your sidebar exactly, use **Manage Agents → Selected agents** and check the conversations you want to see.

1. Double-click **Start-CommuniCore.bat** on Windows or run `sh start.sh` on macOS or Linux. The first live launch asks for Codex session folders, project folders and privacy settings. It saves these in `config.toml`. Character and avatar setup happens in the dashboard.
2. For **Codex log/event folders**, accept the detected sessions folder if correct. The usual location is `%USERPROFILE%\.codex\sessions` on Windows or `~/.codex/sessions` on macOS and Linux. If you use a custom Codex home, enter its `sessions` folder. Leave **IntelliJ JSONL folders** blank unless you have compatible exports. Ordinary `idea.log` files are unsupported.
3. For **Project folders to monitor**, enter the full path to the project where your agents work, such as `C:\Projects\Orchard`. The suggested folder is the launch directory. Replace it if your work is elsewhere. Separate multiple roots with commas. Press Enter to accept the remaining setup defaults. You can add a recurring team after launch.
4. Start a task in Codex in the selected project. Look for **Live Mode** and a character showing that task. Under **Monitored Projects**, select **Browse** to choose an existing project folder or type its full path. Choose a team if needed, then select **Add project** to start monitoring. If the folder contains `AGENTS.md` or `agents.md`, CommuniCore reads it automatically to map documented character roles, personalities, backgrounds and matching teams. Browse requires a desktop session and Python's Tk support on the computer running CommuniCore.

![Live Mode showing an example Orchard project and Add project controls](docs/images/connect.png)

CommuniCore observes agents you run yourself. An idle project needs matching activity from a readable session log or [authenticated hook](docs/api.md#hook-adapter). Check the session directory and project folder if no cards update. The live screenshots use a disposable project and synthetic hook activity.

The Live dashboard shows one card per conversation, including idle conversations. Open **Manage Agents** to choose **IDE conversations**, **Selected agents**, or **All activity**. IDE conversations follows a supported IDE's open conversation list. If that list is not available, it uses detected top-level conversations from Codex session logs. The browser saves your selection for each project locally. All activity also shows background workers. The **Project** dropdown filters by project and includes **All projects**. Collapse **Monitored Projects** with the [−] button when you are done configuring it.

![Manage Agents with one conversation selected for a project](docs/images/visibility.png)

## 4. Choose teams and characters

Open **Character Library** to browse one library organized into themes. Classic, Pavilion Crew and BASIL remain available as themes. Any character can belong to a custom team, including characters from different themes.

![The character library groups portraits into searchable themes](docs/images/library.png)

### Assign a recurring team

1. Add the existing project under **Monitored Projects**.
2. Choose **+ Add team** and select BASIL, Classic, Pavilion Crew, or one of your custom teams. New projects without an `AGENTS.md` start with no team unless you choose one. When adding a folder that contains `AGENTS.md` (or `agents.md`), CommuniCore auto-selects matching teams unless you pick a team explicitly.
3. Start or resume agent conversations. The dashboard matches exact character names and team aliases. An assigned team reserves its characters for those matches.
4. Check detected and matched counts. Only conversations CommuniCore detects receive cards. A partial BASIL session shows its detected agents, not eight placeholders.
5. Open **Manage Agents** to choose which conversations appear. Assignments and team choices persist across restarts.

![A project assigned the BASIL team](docs/images/roster.png)

### Project `AGENTS.md` mapping

If a monitored project root contains `AGENTS.md` (case-insensitive, such as `agents.md`), CommuniCore reads it automatically when the folder is added and whenever the file changes. It supports:

- **Markdown tables** with columns for ID/slot, Name/Agent, Role, Personality, Background/Description, Code/Tags, and Aliases/Thread titles.
- **Heading-per-agent sections** (such as `### 01 — Atlas | Data Acquisition & Clinical Endpoints`) with bulleted `**Role:**`, `**Personality:**`, `**Background:**`, and `**Aliases:**` fields or short prose.
- **Bullet-list rosters** under a team or agents heading, with inline or nested fields.
- **Referenced in-repo guide files** linked from `AGENTS.md` (up to 2 hops and 16 files inside the project root), such as `INVESTIGATOR_GUIDE.md`, `TEAM_DIRECTORY.md`, `PERSONALITY.md`, and structured `agent_registry.json` files.

Matched entries update that project's character cards and add a **Project Guide** section inside **Pavilion Notes** without altering the global Character Library or other projects. Under **Monitored Projects**, each project row shows how many guide entries matched (for example, `agents.md · 8/8 mapped`). Fenced code blocks are skipped, extracted text is redacted, and files over 256 KiB are rejected with a diagnostic warning. Text such as `(Read-Only)` in `AGENTS.md` is display-only and never sets the telemetry `READ ONLY` permission badge. Demo Mode never reads local `AGENTS.md` files.

### Customize characters and teams

Open **Character Library → Characters** to search by theme, inspect profiles, create a character or edit a custom character. Demo Mode shows the character’s specialties and biography. In Live Mode, the portrait and name identify the assigned character. Open the card to see the reported Codex role, file access and up to six recently used tools.

**Inferred from first prompt** shows suggested roles, specialties and traits from explicit instructions such as “You are a careful Python developer specializing in testing.” The local parser uses a limited English vocabulary. It only adds recognized labels to the profile. The existing task and activity views can still show redacted message text. Later messages cannot assign a new profile. A missing or unrecognized first prompt leaves this section empty. These labels never change permissions or character assignments.

Open **Character Library → Teams** to create, rename or delete custom teams, then add characters from any theme. Add aliases such as an IntelliJ conversation title to tell automatic matching which character represents a recurring agent.

![A team with characters selected from multiple themes](docs/images/teams.png)

To manually change a detected agent's character, open its card and choose an available character in **Pavilion Notes**. Manual assignments take precedence and persist across application restarts. Choose **Reset to automatic** to clear that manual choice and try name and team matching again.

<img src="docs/images/mapping.png" width="415" alt="Choosing a character from the portrait picker in Pavilion Notes">

### How matching works

CommuniCore uses this order for detected conversations:

1. Restore a saved manual assignment.
2. Restore an existing valid assignment.
3. Match an exact configured team alias, `AGENTS.md` alias, character name, or conversation title.
4. Match a unique exact character name across the library.
5. Show an unassigned conversation with a generic portrait if there is no unique match.

An active conversation keeps its character. A second active conversation with the same intended character receives a generic identity and is marked for review. Roles are display information and do not drive character matching. Matching is project-scoped, so different projects can use the same character.

The built-in BASIL team includes aliases for its longer IntelliJ conversation titles. Local Codex `session_index.jsonl` titles are considered when available. Local session logs do not report which IntelliJ tabs are open, so use **Manage Agents → Selected agents** when you need an exact open-tab list.

### Upgrading an existing installation

On the first Live launch with existing settings, CommuniCore saves copies of the config and binding database with a `.pre-library` suffix before migration. Keep these backups private. When a project inherited its roster, older manual assignments only recorded a slot number. Open any card marked **Match needs review** and confirm the character, choose a different portrait, or use **Reset to automatic**.

### Configuration compatibility

Existing installations can keep their `[paths]` roster and avatar settings, named profiles, `workspace_rosters`, and `--roster` launch option. Existing project roster choices are carried forward as teams, and old saved character IDs are migrated to namespaced library IDs. The dashboard no longer asks for a roster or avatar directory during first-run setup.

The unified user-editable library is stored in `character-library.json` beside the local binding database. Custom character portraits are kept with that local library. Keep these generated files out of source control. Built-in character and theme definitions remain in the project?s bundled roster files for compatibility and are reloaded automatically when they change.

### Manual installation and Demo Mode

The launcher handles setup. To run the demo manually from a source checkout, use the following commands. The legacy command `replay` remains an alias for `demo`. Both use `config.example.toml` by default, a fictional project and bundled portraits. Check [the local configuration summary](http://127.0.0.1:4747/api/config) for `"demo": true`.

From PowerShell with the Python launcher installed

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m communicore demo --open
```

On Unix

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m communicore demo --open
```

## Configure a project

The editable installation provides the `communicore` console script. The equivalent module commands are `python -m communicore init` and `python -m communicore doctor` using the project interpreter.

```powershell
.venv\Scripts\python.exe -m communicore init
.venv\Scripts\python.exe -m communicore doctor
.venv\Scripts\python.exe -m communicore launch
```

Replace the interpreter with `.venv/bin/python` on Unix. Use `serve` for a daemon without an automatic build or browser launch. All commands accept `--config PATH`.

1. Select the Codex sessions directory and any additional IntelliJ JSONL folders. A directory containing logs can cover many projects.
2. Enter the **project folders** you actually want displayed. The prompt defaults to the current directory. If the dashboard lives outside your project, type the project's absolute root here. Separate multiple entries with commas. For paths containing commas edit TOML directly.
3. Accept the loopback IP and port or choose another free port. Set the silence timeout in seconds and history length per runtime.
4. Enable both privacy options for live work. Character themes and teams are configured in the dashboard.
5. Run doctor to validate the config and watch locations. A warning about a missing watcher means events from that location will be absent. Fix the path and restart. Invalid configuration stops startup. Invalid character data retains the last valid library.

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

The host must be a loopback IP. Port accepts 1–65535. Timeout and history length must be positive integers. Both watch lists accept JSONL files or folders. The project folders array is required and can be empty. The privacy flags control home path masking and environment assignment removal. Common credential filtering remains enabled. Restart after editing config.toml.

### Legacy roster file compatibility

Existing `[paths] roster` and `avatars` settings, named `[rosters.*]` profiles and `--roster` launch flags remain supported for compatibility. Use the Character Library for new and edited profiles. Do not edit the generated user library while the daemon is writing it.

Legacy JSON remains useful as a source for migration. Each old character entry needs a stable string ID, name, avatar filename, personality, background and role tags. Optional `match_nicknames` and `match_thread_titles` are converted into aliases for the corresponding built-in team. The new library assigns theme-prefixed IDs so Classic 01 and BASIL 01 no longer collide.

## IntelliJ and Codex Astra 6.3

The adapter targets observed rollout fields. It makes no assumption that every IntelliJ installation exports the same hook schema.

- Check `%USERPROFILE%\.codex\sessions` on Windows or `~/.codex/sessions` on Unix. A custom Codex home may place sessions elsewhere.
- For IntelliJ IDEA 2026.3 on Windows, inspect `%LOCALAPPDATA%\JetBrains\IntelliJIdea2026.3\log` for relevant JSONL exports. The standard text idea.log is unsupported. Add an IDE directory only if it contains compatible events. The daemon does not modify the IDE or install a hook automatically.
- Session metadata supplies the thread ID and cwd or project folder. Turn starts, user messages, tool names and completion records drive the status. Raw tool output and reasoning are omitted. Turn counts reflect observed events and can be partial on long-running threads.
- Different IDE windows for the same project folder share one project. The deepest selected ancestor wins. Hover over a project name to see its full identifier. When two monitored folders share a name, the dashboard shows their hexadecimal identifiers beside the name. Each subagent needs its own runtime ID.
- Project team choices and manual assignments survive restarts. Custom characters and teams are stored in `character-library.json` beside the local binding database. Open Pavilion Notes for a quick manual correction or use **Reset to automatic** to retry matching. An active character is not taken from another active conversation. Unmatched and conflicting agents receive generic identities until resolved.
- If your adapter lacks usable session metadata, send normalized events using the [authenticated hook example](docs/api.md). Configure the producer yourself and avoid sending the same activity twice through different sources.

## Accessibility

**Structure and naming.** The header, main region, filter navigation and inspector group related controls. Accessible names identify controls and regions via visible text, aria-label and aria-labelledby. The roster uses aria-describedby for its navigation help. Portrait alternatives identify the character or leave decorative repetition silent. Monochrome icons accompany visible status words. Confirmed read-only agents have text labels.

**Keyboard.** Tab and Shift+Tab follow document order. Use Enter or Space to activate a card or filter. The inspector moves focus into the dialog, keeps keyboard navigation inside and closes with Escape or its close button. Closing returns focus to the originating control when available. Focus-visible outlines distinguish keyboard focus. The native select supports keyboard reassignment.

**Announcements.** Polite, atomic updates summarize changing tasks and status in batches. Errors and disconnects use an assertive region. The event history remains available for review without announcing every incoming line.

**Portrait motion.** Use **Motion** in the connection banner in Demo or Live Mode. The browser remembers your choice on this device for the same dashboard address.

| Setting | What you see |
| --- | --- |
| System (default) | Full motion unless your operating system requests reduced motion, in which case the dashboard stays still. |
| Full | All portrait effects, even when the operating system requests reduced motion. |
| Subtle | Gentler effects with slower looping movement. |
| Off | Static portraits and status indicators, with no card or panel entrance animations. |

**Choose a movement style.** Open **Character Library**, create or edit a custom character and scroll to **Animations**. Choose a preset and try the state buttons. Use **Replay** for Done or Error. The preview uses your Motion setting and never changes a live agent. **Reset to Classic** changes the draft. Save the character to keep the choice or cancel to discard it. Built-in characters stay read-only. Demo Mode keeps edits only until the demo server stops.

| Preset | Movement |
| --- | --- |
| Classic | The original balanced motion, used by default for new and existing characters |
| Energetic | Quicker tool activity and a springy bounce |
| Calm | Slow breathing and a soft completion glow |
| Robotic | Stepped tilts and a scanning effect |
| Botanical | Organic sway, a flower bloom on completion and folding leaves on error |
| Cosmic | Floating motion, orbiting particles and stars |
| Static | Still portrait with status indicators, even on Full |

**Change just one state.** Open **Customize individual animations**. For example, choose Botanical, change Done to Star burst and leave the other rows on Inherit. Use **Play lifecycle** or **Play error scenario** to see the character in action. Reset a row to follow the preset again. Choosing **No animation** keeps that state still even if you switch presets. See the [animation customization guide](docs/animation-customization.md) for controls and examples.

With Classic selected, leave the fictional project running in Demo Mode to preview the effects. Idle portraits breathe gently every five seconds. Stale agents display as Idle. Thinking adds a slight tilt and moving dots. Using Tool adds rhythmic movement and a rotating ring. A transition to Done plays a single bounce with sparkles, and Error plays a short shake with a red pulse. Opening the page or reassigning a character skips these one-time effects. One still portrait is enough, including for custom characters and existing rosters.

**Contrast.** Text labels and icons carry meaning independently of color. Cream surfaces, slate lettering and pavilion accents target WCAG AA, with a minimum 4.5:1 ratio for normal text and 3:1 for large text and essential UI graphics. Test at browser zoom and with your preferred screen reader. Automated checks cover only part of accessibility.

In Live Mode under **All projects**, each monitored project appears as an expandable card showing its assigned team(s), active count, up to four agent portraits with text statuses, and overflow counts (idle projects stay visible). Select a project card with mouse or keyboard to expand or collapse its agents in place, keep multiple projects expanded at once, or open **Pavilion Notes** directly from any expanded card. Pick a project in the **Project** dropdown for a focused single-project view.

See [Future ideas](docs/future-ideas.md) and the [Roadmap](docs/onboarding-roadmap.md) for status and release checklist details.

## Development and verification

Run from the checkout after installing requirements. Angular uses a project-local CLI, standalone components, strict TypeScript, Signals and fetch-backed HttpClient.

```powershell
.venv\Scripts\python.exe -m pytest -q --tb=short --maxfail=3
Set-Location frontend
npm.cmd ci
npm.cmd test -- --watch=false
npm.cmd run build
```

On Unix substitute `.venv/bin/python`, `cd frontend` and `npm`. The Angular production bundle goes to `frontend/dist/communicore/browser`. Start Demo Mode to exercise the compiled app against a real event stream. Check the status filters, inspector, tab cycle, Escape focus return, reconnect behavior, portrait reload and reduced-motion settings.

Install the Chromium test browser once with `npx playwright install chromium` from frontend. Run `npx playwright test` there for the mocked accessibility test. From the checkout root, run `node tests/browser-smoke.cjs` with port 4747 free and the production build present. This launches a temporary Demo Mode server and checks portrait delivery, keyboard focus and axe results on the grid and drawer.

See [architecture and desktop packaging](docs/architecture.md), [REST, SSE and hooks](docs/api.md), and [security and redaction limits](docs/security.md).

### Build a release archive

From a trusted checkout with the project dependencies installed, run `.venv\Scripts\python.exe -m tools.release` on Windows or `.venv/bin/python -m tools.release` on macOS or Linux. The command packages Git-tracked files and the compiled dashboard into `dist/CommuniCore-0.4-alpha-SNAPSHOT.zip`. Review tracked files before distributing the archive.
