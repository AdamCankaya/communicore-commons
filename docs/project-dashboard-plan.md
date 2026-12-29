# Project dashboard plan for 0.3-alpha-SNAPSHOT

1. Standardize visible labels, setup prompts, errors and instructions on Project. Retain existing API routes, config keys and database identities.
2. Remove five status filters. Show one card per visible conversation with a character, redacted conversation name and activity. Display stale observations as idle and retain the underlying telemetry.
3. Add Manage Agents per project. Default to IDE conversations when the source reports open state. Otherwise explain that detected top-level threads are shown. Support explicit selections and an advanced All activity view with workers. Keep browser preferences local and separate by project.
4. Check the IDE metadata available on this machine. Never treat recent activity or a title index as a list of open tabs.
5. Verify persistence, agent visibility, title privacy, Demo Mode and accessibility. Run automated checks and two audits. Commit the pending snapshot without publishing a release.
