# CommuniCore Commons 0.3-alpha testing checklist

Record the platform, versions and outcome for each check.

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

- [ ] Add two projects and pin different rosters. Verify the Project dropdown selects one project or All projects, and roster choices are independent.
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
