# Security and redaction

Run under a trusted local account. Never expose the listener through a proxy, container port forward or public interface. The daemon accepts loopback IP configuration only. Host, browser origin and cross-site checks restrict web requests. Local processes can read the dashboard and emulate its controls. This is a single-user service.

The first live start generates .ingest-token beside config.toml. Protect this directory with operating system permissions. To rotate the credential, stop the service, remove the token file and restart, then update hook clients. Replay disables hook ingestion and uses an in-memory database.

Choose only project roots you want displayed. A watch folder is a source of records, not authorization to show every workspace it contains. Avoid watching the whole home directory. Treat selected files and local hook producers as trusted. They can claim project identities. The service reads existing source files without sanitizing those originals.

The rollout adapter discards reasoning, command arguments and output bodies. The redactor masks common credentials, bearer strings, recognized environment assignments and home-directory prefixes. Large Git diffs are suppressed and excerpts are length limited before entering history or SSE. Matching is heuristic. Secret fragments, arbitrary prose, uncommon credentials, filenames, workspace basenames and runtime identifiers can still be sensitive. Use opaque IDs and short, pre-sanitized hook text. Disable optional redaction only for controlled fixtures.

SQLite contains runtime identifiers, character IDs and workspace hashes. These hashes distinguish projects and do not provide anonymity. To reset leases, stop the daemon and move bindings.sqlite and any matching WAL and SHM files to protected storage. Do not commit local config, tokens, databases or real transcripts.

Use trusted portrait assets. The media endpoint scopes filenames to the configured folder and sends a restrictive content security policy. Portrait bytes are served to local clients. Review image metadata before sharing screenshots.
