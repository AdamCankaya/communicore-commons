# Security and redaction

Run under a trusted local account. Never expose the listener through a proxy, container port forward or public interface. The daemon accepts loopback IP configuration only. Host, browser origin and cross-site checks restrict web requests. Local processes can read the dashboard and emulate its controls. This is a single-user service.

The first live start generates .ingest-token beside config.toml. Protect this directory with operating system permissions. To rotate the credential, stop the service, remove the token file and restart, then update hook clients. Demo Mode disables hook ingestion and uses in-memory character, team, project and binding state.

Choose only project roots you want displayed. A watch folder is a source of records, not authorization to show every project it contains. Avoid watching the whole home directory. Treat selected files and local hook producers as trusted. They can claim project identities. The service reads existing source files without sanitizing those originals.

The rollout adapter discards reasoning, command arguments and output bodies. The redactor masks common credentials (including AWS `AKIA`/`ASIA`, Slack `xox...`, Google `AIza...`, Hugging Face `hf_`, npm `npm_`, bearer strings, and embedded URL userinfo), recognized environment assignments and home-directory prefixes. Large Git diffs are suppressed and excerpts are length limited before entering history or SSE. Matching is heuristic. Secret fragments, arbitrary prose, uncommon credentials, filenames, project basenames and runtime identifiers can still be sensitive. Use opaque IDs and short, pre-sanitized hook text. Disable optional redaction only for controlled fixtures.

Exported library packs (`GET /api/library/export`) include only custom characters (with validated portrait data URLs and animation settings) and custom teams; project paths, project-team assignments, SQLite leases, and `.ingest-token` are excluded. Imported packs (`POST /api/library/import`) enforce the same portrait, ID, and animation validation rules and never overwrite built-in characters or teams.

SQLite contains runtime identifiers, character IDs and project hashes. `character-library.json` contains custom character profiles, optional portrait data and custom team definitions. These files are local user data and must not be committed. Project hashes distinguish projects and do not provide anonymity. To reset leases, stop the daemon and move bindings.sqlite and any matching WAL and SHM files to protected storage. Do not commit local config, tokens, databases or real transcripts.

Custom character portraits accept only PNG or JPEG data URLs up to 2 MiB. The library validates the encoded image type before storing it. Portrait bytes are served to local clients. Review image metadata before sharing screenshots.

## Project access

Adding a project authorizes monitoring of telemetry under that root, including subdirectories. Select the narrowest directory you need. Removing a nested root leaves it within scope if you also monitor a parent folder. Remove the parent to exclude its subtree. Removal does not erase project files or historical SQLite leases. Project paths are stored locally in config.toml. The dashboard receives hashed labels and accepts registered team IDs. Character names and configured team aliases can match an agent to a character. Nicknames are hints. Roles remain display information and never grant permissions.

Team aliases may include recurring conversation titles. For matching library characters, the daemon checks up to the last 4 MiB of the adjacent session index and considers up to 50,000 recent thread IDs. It retains only the latest exact allowlisted matches in memory. Character profiles omit matching rules. The local team editor receives configured aliases, which may contain project-specific information. Keep `character-library.json`, its backup, local config and any custom source files outside version control.

Project `AGENTS.md` (case-insensitive) discovery inspects only direct children of an explicitly monitored project root and ignores symlinks that resolve outside that root. Referenced guide files (`.md` and `.json`) are limited to relative paths that resolve inside the project root, matching agent/registry/team/directory/personality filenames, capped at 2 hops, 16 referenced files, and 256 KiB per file. Fenced code blocks are excluded from parsing, extracted fields are length-limited and redacted, and matching aliases are stripped before responses leave the daemon. Markdown descriptions such as `(Read-Only)` are display-only and never grant or assert telemetry permissions. Demo Mode never reads local `AGENTS.md` files.

## Conversation visibility

For monitored Codex rollouts the dashboard displays a shortened, redacted conversation title when the local session index provides one. Avoid sensitive names. Visibility choices are display preferences. They do not stop collection for a monitored project. Browser storage holds the project ID, display mode and chosen runtime IDs. Remove the project to stop monitoring it, taking account of any monitored parent folders.
