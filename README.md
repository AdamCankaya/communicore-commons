# CommuniCore Commons

**Version 0.1-alpha** · [MIT License](LICENSE) · [Alpha testing checklist](docs/alpha-testing.md)

Start with fixture replay before connecting a live workspace. Live IntelliJ integration and clean-machine launches on Windows, macOS and Linux still need field testing.

A local dashboard for the Codex threads working on your project. **The Commons** pairs each runtime with a familiar character. Open **Pavilion Notes** to inspect its last task, turn count, role and recent redacted activity or to change its character.

The eight original portraits and biographies are examples. A project can use any nonempty roster. Only workspaces selected during setup are eligible for live monitoring.

## Quick start

Use a source checkout with Python 3.13 or newer, Node 24.15+ within the 24.x line, and npm. The first build downloads Python and JavaScript dependencies. Later launches reuse the environment and compiled UI until inputs change.

**Windows** — Double-click `Start-CommuniCore.bat` or run `.\start.ps1` in PowerShell. The batch file launches the PowerShell script for this process only.

**macOS and Linux** — From the checkout, run `sh start.sh`. Ensure `python3` resolves to Python 3.13+ and supports venv. Optionally use `chmod +x start.sh` and launch with `./start.sh`.

The launcher prepares a private environment, runs setup when configuration is missing, validates the roster, checks watch paths, builds Angular when needed and starts the foreground daemon. The browser opens after the health check. The default URL is http://127.0.0.1:4747. Keep the terminal open. Press **Ctrl+C** there to stop monitoring. Closing a browser tab leaves the daemon running.

### Manual installation and replay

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

The host must be a loopback IP. Port accepts 1–65535. Timeout and history length must be positive integers. Both watch lists accept JSONL files or folders. At least one workspace is required. The privacy flags control home path masking and environment assignment removal. Common credential filtering remains enabled. Restart after editing config.toml.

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
