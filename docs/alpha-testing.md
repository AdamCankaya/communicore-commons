# CommuniCore Commons 0.4-alpha-SNAPSHOT testing checklist

Record the platform, versions and outcome for each check.

## Expandable project cards

- [ ] With two or more monitored projects in **All projects**, verify each project renders a preview card showing its name, team(s) or `No team`, active count (or `Idle`), up to four agent portraits with text statuses, and overflow/worker counts.
- [ ] Verify an idle project with no detected conversations stays visible with `Idle` status.
- [ ] Expand multiple projects at once using mouse and keyboard (`Enter`/`Space`). Verify `aria-expanded` and `aria-controls` update, focus stays on the toggle button, and each project shows its own agents.
- [ ] Let live telemetry arrive while projects are expanded and verify expansion state does not reset.
- [ ] Open **Pavilion Notes** from an agent card inside an expanded project, press `Escape`, and verify focus returns to that card.
- [ ] Switch the **Project** dropdown to a single project and verify the focused card grid renders. Enable reduced motion (or **Motion: Off**) and verify expand/collapse transitions stay still.

## Project `AGENTS.md` mapping

- [ ] Add a project folder containing an `agents.md` describing the eight BASIL agents with no team selected. Verify BASIL is auto-selected, the row shows `agents.md · 8/8 mapped`, live cards display mapped roles, and Pavilion Notes shows the **Project Guide** section.
- [ ] Add a project with an explicit team selected while `AGENTS.md` exists. Verify the explicit team selection is preserved.
- [ ] Remove an auto-assigned team chip and reload. Verify the team stays removed.
- [ ] Edit and then delete a monitored project's `agents.md`. Verify cards refresh automatically without restarting and clear guide fields once deleted.
- [ ] Include `(Read-Only)` in a character's `AGENTS.md` title or role and confirm the card does **not** display the telemetry `READ ONLY` badge unless telemetry reports `read_only: true`.
- [ ] Verify Demo Mode ignores local `agents.md` files.

## Character library and teams

- [ ] Confirm Classic, Pavilion Crew and BASIL appear as themes in one character library with 24 distinct permanent IDs.
- [ ] Assign BASIL to an empty project, start all eight named BASIL sessions and verify exact character matches.
- [ ] Start only three BASIL sessions and confirm only three agent cards appear. Add a second team and verify its characters remain available.
- [ ] Add an exact character title alias, verify that alias wins over a global name match, then verify a duplicate active match gets a generic identity.
- [ ] Create and edit a custom character. Upload valid PNG and JPEG files, reject unsupported or over-limit images, restart and confirm the profile and portrait persist.
- [ ] Create a team containing characters from different themes. Rename it, restart, and confirm its project assignments remain.
- [ ] Change a manual character assignment, restart and confirm it persists. Select Automatic and verify matching runs again.
- [ ] Edit built-in source files while the service runs. Verify changes load after a valid write and an invalid partial write keeps the last working catalog.
- [ ] In Demo Mode create a character, team and project assignment. Stop the process and verify live library and configuration files are unchanged.
- [ ] Migrate a copy of an old config with Classic, Pavilion Crew and BASIL project selections plus a manual `01` assignment. Verify each project maps that ID using its original roster and the original files are backed up.

## Demo Mode and installation

- [ ] Extract the release archive without Node installed and launch Demo Mode. Interrupt a Python download and confirm retry and repair.
- [ ] Confirm both demo and replay show fictional activity. Open two tabs, restart in Live Mode and verify neither tab retains simulated events.
- [ ] Follow the illustrated README from a fresh download and verify assignment persistence after restarting Live Mode.

## Live conversations and project visibility

- [ ] Select one disposable project in setup. Start a parent conversation and two workers in a supported IDE. Verify distinct runtime IDs, task excerpts, tool names, turn counts and completion status against the IDE or session source.
- [ ] Open an unselected project in another window. Confirm its events never appear in the grid, inspector or API snapshot. Then select both projects and confirm the project filter separates them.
- [ ] Verify the default conversation view shows detected top-level threads only. Confirm background workers appear in All activity. Reassign a worker and restart the daemon. Check overflow beyond roster capacity.
- [ ] Leave a worker silent past the timeout, then resume it. Rotate the log and restart the IDE. Check for missing or duplicated activity.
- [ ] If using a hook, try the [documented request](api.md) with a synthetic task. Verify that an invalid token or unselected project is rejected. Test each source separately before combining them.

## Project and agent visibility

- [ ] Add two projects and assign different teams. Verify the Project dropdown selects one project or All projects, and team assignments are independent.
- [ ] Start a new named conversation with a matching roster title. Verify its character, then manually reassign it and check that the new assignment survives restart.
- [ ] Remove the last monitored project and verify that new events are ignored until a project is added. Confirm that Demo Mode edits leave live settings unchanged.
- [ ] In Manage Agents, test IDE conversations with a supported open-conversation source, then without it and verify fallback to detected top-level sessions.
- [ ] Save Selected agents for two projects, restart and verify each selection. Choose All activity and verify workers appear only in that mode.
- [ ] Confirm idle conversations remain visible with Idle status. Verify the dashboard does not require IntelliJ when Codex session metadata is available.

## First launch and shutdown

Use a fresh checkout with no virtual environment, frontend dependencies or local configuration. Follow the [quick start](../README.md#quick-start) on each platform.

- [ ] Windows — Double-click `Start-CommuniCore.bat` from a folder containing spaces. Repeat with `start.ps1`.
- [ ] macOS — Run `sh start.sh` from Terminal.
- [ ] Linux — Run `sh start.sh` from a graphical desktop session.

For each platform, confirm setup saves the selected paths, doctor reports missing folders, and the browser opens after health succeeds. Press Ctrl+C, check that the port is released, then relaunch with the saved configuration. Try an occupied port and confirm the existing service remains running.

## Privacy and accessibility

- [ ] Use dummy credentials, a synthetic environment assignment and a large fake diff. Check the SSE stream, snapshot and drawer for exposed values. Never test with real credentials.
- [ ] With a screen reader, navigate the filters and drawer. Verify focus containment, Escape focus return, coalesced updates and disconnect announcements. Repeat at 200% zoom and with reduced motion enabled.

## Reporting results

Record the platform, Python and Node versions, IDE and Codex versions, source type, reproduction steps, expected result and observed result. Share only sanitized examples. Omit real transcripts, project paths, identifiers, configuration files, databases and hook tokens.
