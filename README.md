# CommuniCore Commons

**0.3-alpha-SNAPSHOT** · [Changelog](CHANGELOG.md) · [Roadmap](docs/onboarding-roadmap.md) · [MIT License](LICENSE)

Watch your Codex threads work side by side on a local dashboard. Each character represents a thread. Open its card to see the latest task, turn count and recent redacted activity, or choose a different character.

![Demo Mode with eight Classic characters and their simulated tasks](docs/images/demo.png)

[Download](#1-download) · [Launch the demo](#2-launch-the-demo) · [Connect your agents](#3-connect-your-agents) · [Customize your roster and mappings](#4-customize-your-roster-and-mappings)

## 1. Download

1. [Download the current source ZIP](https://github.com/AdamCankaya/communicore-commons/archive/refs/heads/main.zip) or select **Code → Download ZIP** on GitHub. To use a prebuilt dashboard, look for `CommuniCore-0.3-alpha.zip` under [Releases](https://github.com/AdamCankaya/communicore-commons/releases) when available.
2. Extract the entire ZIP into a writable folder. Open the folder containing `Start-Demo.bat`, `Start-CommuniCore.bat` and `start.sh`. Keep the other files beside them.
3. Install [Python 3.13 or newer](https://www.python.org/downloads/) with the Python launcher on Windows or `python3` and `venv` on macOS and Linux. **GitHub source ZIPs and clones also need [Node.js](https://nodejs.org/) 24.15+ within the 24.x line and npm** to build the dashboard. The prebuilt archive skips that build.

<details>
<summary>Check the extracted files</summary>

![Extracted folder with the Demo and Live Windows launchers and start.sh](docs/images/download.png)

</details>

## 2. Launch the demo

1. On **Windows**, double-click **Start-Demo.bat**. On **macOS or Linux**, open a terminal in the extracted folder and run `sh start.sh --demo`.
2. Keep the terminal open. The first launch needs internet access to install dependencies. If installation fails after automatic retries, check your connection and launch again.
3. The dashboard opens in your browser at [127.0.0.1:4747](http://127.0.0.1:4747). Look for **Demo Mode · Simulated activity**. Open a character card or try another roster. No Codex account, logs or project setup are needed.
4. Select **Connect My Agents** for instructions. Press **Ctrl+C** in the terminal to stop the demo before starting Live Mode. Closing the browser tab leaves the server running.

![The Connect My Agents panel explains how to stop the demo and start live setup](docs/images/setup.png)

**Connected** describes the browser connection to the local server. Demo activity is fictional even when connected. Demo assignments stay in memory and disappear when the server stops.

## 3. Connect your agents

This snapshot targets **IntelliJ IDEA with Codex**. Local Codex logs show conversation activity but can’t confirm which IntelliJ tabs are open. To match your sidebar exactly, use **Manage Agents → Selected agents** and check the conversations you want to see.

1. Double-click **Start-CommuniCore.bat** on Windows or run `sh start.sh` on macOS or Linux. The first live launch asks a few questions in the terminal and saves your choices in `config.toml`.
2. For **Codex log/event folders**, accept the detected sessions folder if correct. The usual location is `%USERPROFILE%\.codex\sessions` on Windows or `~/.codex/sessions` on macOS and Linux. If you use a custom Codex home, enter its `sessions` folder. Leave **IntelliJ JSONL folders** blank unless you have compatible exports. Ordinary `idea.log` files are unsupported.
3. For **Project folders to monitor**, enter the full path to the project where your agents work, such as `C:\Projects\Orchard`. The suggested folder is the launch directory. Replace it if your work is elsewhere. Separate multiple roots with commas. Press Enter for the remaining defaults to use Classic on the local server.
4. Start a task in Codex in the selected project. Look for **Live Mode** and a character showing that task. To add another project, enter its existing folder under **Monitored Projects** and select **Add project**.

![Live Mode showing an example Orchard project and Add project controls](docs/images/connect.png)

CommuniCore observes agents you run yourself. An idle project needs matching activity from a readable session log or [authenticated hook](docs/api.md#hook-adapter). Check the session directory and project folder if no cards update. The live screenshots use a disposable project and synthetic hook activity.

The Live dashboard shows one card per conversation, including idle conversations. Open **Manage Agents** to choose **IDE conversations**, **Selected agents**, or **All activity**. IDE conversations follows a supported IDE's open conversation list. If that list is not available, it uses detected top-level conversations from Codex session logs. The browser saves your selection for each project locally. All activity also shows background workers. The **Project** dropdown filters by project and includes **All projects**. Collapse **Monitored Projects** with the [−] button when you are done configuring it.

![Manage Agents with one conversation selected for a project](docs/images/visibility.png)

## 4. Customize your roster and mappings

1. Use **Roster** beside **Reload roster** to preview Classic, Pavilion Crew or BASIL for the current session. In Live Mode, choose a roster beside a specific project to keep that choice across restarts. **Use session default** removes the project preference.
2. Open a character card that has received activity. In **Pavilion Notes**, choose an available character under **Assign a character**. The change applies immediately. If the selector is disabled, wait for the thread to report activity.
3. Live assignments follow that thread within its project across restarts. For recurring names and roles, see [automatic matching](#how-characters-are-assigned). To change portraits and biographies, see [custom roster files](#roster-and-portraits).

Character specialties appear in Pavilion Notes. A card badge appears only for the role reported by the agent, or when the agent reports read-only permissions. If the agent has not reported a role or read-only access, the card has no role badge.

![The Orchard project pinned to Pavilion Crew](docs/images/roster.png)

<img src="docs/images/mapping.png" width="415" alt="Pavilion Notes showing Reef and the Assign a character selector">

## Roster and project reference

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

### Manage projects and agents

1. Start Live Mode. In **Monitored Projects**, add the project folder containing your agent sessions. A parent folder covers its subfolders.
2. Use **Project** to choose one project or **All projects** to view every selected project. The dashboard shows detected top-level conversations, including idle conversations. Unused character portraits and background workers are hidden by default.
3. Open **Manage Agents** to choose what appears in the project. **IDE conversations** uses the open conversation list when a supported IDE provides one. When that list is unavailable, it falls back to detected top-level conversations from Codex session logs. **Selected agents** lets you save a conversation list for each project. **All activity** includes background workers and their parent conversations.
4. Choose a roster beside each project to save its character set. The main roster picker changes the session default. Project choices persist across restarts.
5. Remove a project to stop monitoring its folder. CommuniCore keeps project files and historical assignment records.

The dashboard stores project paths under `paths.workspaces` and roster choices under `workspace_rosters`. To register a named profile, add a section like this to `config.toml` and restart the server. Paths resolve relative to that file.

```toml
[rosters.lab]
roster = "lab/agents.roster.json"
avatars = "lab/avatars"
```

### How characters are assigned

Manual choices take priority. A unique conversation title match can correct an earlier automatic choice. For a new runtime, CommuniCore looks for a unique character name or nickname match, then a unique role match. Role matching includes both `role_tags` and `match_roles`. When no usable match is available, normal slot allocation handles the assignment. A role never grants additional access. You can correct an assignment in **Pavilion Notes**.

For example, a new `track_worker` can become Rivet in Pavilion Crew or Eli Rowan in Classic. A new `explorer` can become Sprout or Jun Vale. To customize one character, add optional fields like these to its JSON object.

```json
{
  "match_nicknames": ["Surveyor", "Scout"],
  "match_roles": ["explorer", "researcher"]
}
```

### Match named conversations

The BASIL preset uses the [BASIL agent directory](https://github.com/AdamCankaya/PhDNeural/tree/main/BASIL/docs/agents) and its [profile portraits](https://github.com/AdamCankaya/PhDNeural/tree/main/BASIL/assets/agents). The images ship locally. No GitHub account or network access is needed at runtime.

For a project with named Codex conversations, point the Codex watch path at the local sessions directory. Some IDE conversations lack agent_nickname and agent_role. CommuniCore checks the adjacent session_index.jsonl for an exact character name or an alias listed in **match_thread_titles**. For example, a thread titled Sprout matches Sprout when the project uses Pavilion Crew. See the [BASIL preset](agents.basil.roster.json) for examples. A renamed thread, missing index or record outside the bounded lookup may require a manual assignment. Manual choices are recorded separately starting with this update. Older bindings have no manual marker and can be updated by title matching.

Keep private roster files under the ignored .communicore/ folder. Register them as named profiles in your local config.toml. Avoid putting personal paths, thread IDs or sensitive titles in shared presets.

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

The host must be a loopback IP. Port accepts 1–65535. Timeout and history length must be positive integers. Both watch lists accept JSONL files or folders. The project folders array is required and can be empty. The privacy flags control home path masking and environment assignment removal. Common credential filtering remains enabled. Restart after editing config.toml.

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
    "role_tags": ["review", "testing"]
  }
]
```

Use unique, stable string IDs of up to 64 ASCII letters, digits, underscores or hyphens. Use a filename inside the portrait folder, with an SVG, PNG, JPEG or WebP extension. Role tags describe characters. Legacy roster flags such as `read_only` are ignored. The **Read only** badge and filter use the agent's reported sandbox mode for the current turn or an explicit hook report. Missing, conflicting or stale permission data leaves the badge hidden.

Pavilion Crew portraits use individual SVG viewports into the shared `assets/avatars/pavilion-crew.png` artwork. Keep the sheet beside the bundled SVG files. Custom portraits can be standalone images.

Edit a portrait or the JSON file and choose **Reload Roster**. The daemon validates the entire set and updates content hashes. Images use HTTP URLs with ETags. Invalid replacements preserve the last valid roster metadata.

## IntelliJ and Codex Astra 6.3

The adapter targets observed rollout fields. It makes no assumption that every IntelliJ installation exports the same hook schema.

- Check `%USERPROFILE%\.codex\sessions` on Windows or `~/.codex/sessions` on Unix. A custom Codex home may place sessions elsewhere.
- For IntelliJ IDEA 2026.3 on Windows, inspect `%LOCALAPPDATA%\JetBrains\IntelliJIdea2026.3\log` for relevant JSONL exports. The standard text idea.log is unsupported. Add an IDE directory only if it contains compatible events. The daemon does not modify the IDE or install a hook automatically.
- Session metadata supplies the thread ID and cwd or project folder. Turn starts, user messages, tool names and completion records drive the status. Raw tool output and reasoning are omitted. Turn counts reflect observed events and can be partial on long-running threads.
- Different IDE windows for the same project folder share one project. The deepest selected ancestor wins. Hover over a project name to see its full identifier. When two monitored folders share a name, the dashboard shows their hexadecimal identifiers beside the name. Each subagent needs its own runtime ID.
- Sticky mappings survive restarts in bindings.sqlite beside config.toml. Choose an available character in Pavilion Notes to reassign it. A thread can swap characters with a worker or a stale thread. Other current threads are protected from manual reassignment. Workers beyond roster capacity get numbered overflow slots.
- If your adapter lacks usable session metadata, send normalized events using the [authenticated hook example](docs/api.md). Configure the producer yourself and avoid sending the same activity twice through different sources.

## Accessibility

**Structure and naming.** The header, main region, filter navigation and inspector group related controls. Accessible names identify controls and regions via visible text, aria-label and aria-labelledby. The roster uses aria-describedby for its navigation help. Portrait alternatives identify the character or leave decorative repetition silent. Monochrome icons accompany visible status words. Confirmed read-only agents have text labels.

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

On Unix substitute `.venv/bin/python`, `cd frontend` and `npm`. The Angular production bundle goes to `frontend/dist/communicore/browser`. Start Demo Mode to exercise the compiled app against a real event stream. Check the status filters, inspector, tab cycle, Escape focus return, reconnect behavior, portrait reload and reduced-motion settings.

Install the Chromium test browser once with `npx playwright install chromium` from frontend. Run `npx playwright test` there for the mocked accessibility test. From the checkout root, run `node tests/browser-smoke.cjs` with port 4747 free and the production build present. This launches a temporary Demo Mode server and checks portrait delivery, keyboard focus and axe results on the grid and drawer.

See [architecture and desktop packaging](docs/architecture.md), [REST, SSE and hooks](docs/api.md), and [security and redaction limits](docs/security.md).

### Build a release archive

From a trusted checkout with the project dependencies installed, run `.venv\Scripts\python.exe -m tools.release` on Windows or `.venv/bin/python -m tools.release` on macOS or Linux. The command packages Git-tracked files and the compiled dashboard into `dist/CommuniCore-0.3-alpha.zip`. Review tracked files before distributing the archive.
