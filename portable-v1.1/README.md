# Portable auxiliary memory v1.1

This release uses the shared v1.1 r2 runtime (API 1, schema 3). A project shares its retained knowledge across chats; chat progress belongs to DEV_STATE. Use a verified Python 3.11+ interpreter and local, explicit paths. No additional pip dependencies are required.

1. Download the release ZIP and SHA256SUMS.txt. Compare the archive SHA-256 with the checksum, then extract to a new directory. Run `python -B -X utf8 build_release.py --verify` there to check shipped files. Run `python -B -X utf8 -m unittest discover -s common -p "test_*.py"` for isolated regression tests.
2. Decide which project is allowed to use memory. Preserve existing stores and settings. Confirm the host's current project identity for each operation. Never copy the example placeholder values into a live configuration.
3. Use a separately chosen data home. OneDrive and comparable paths may be used when accessible. Concurrent live writes to a cloud-synced store from multiple PCs are outside the validated workflow.
4. Initialize a fresh store only when authorized, then check status and bootstrap. For an existing store, check status and the exact project binding first. Previous public releases use a different layout; upgrading code does not migrate data. Keep the old store and use a separate, reviewed migration if its records are needed.

Search uses exact or substring matching. Check the operation envelope and retrieve any missing required policy text. For uncertain write outcomes, use the identical saved request via the host's retry option. A response preview is bounded; follow its cursor or view offsets rather than treating it as the full record.

## Codex integration

- Install the contents of `skill/` with the host's Skill installation mechanism as `codex-shared-memory`. Keep the extracted `common/` directory in a stable location.
- Copy `skill/deployment.example.json` to `deployment.json` alongside the installed SKILL.md. Set its runtime to the absolute path of `common/`.
- Merge only the target project entry from `examples/project-route.json` into `<CODEX_HOME>/chat-services/projects.json` (default CODEX_HOME: `~/.codex`). Use the official project ID and its actual workspace path. Use the same runtime path as deployment.json and an explicit memory data home. Preserve existing project entries.
- Follow `skill/references/operations.md` to obtain fresh official app scope, run the entry point, and confirm bootstrap. The scope JSON contains the app results as `threads` and `projects`, and the host must expose `CODEX_SESSION_ID`. If those inputs are unavailable, this Skill cannot verify scope.
- Start/resume/compaction bootstrap can be invoked explicitly using the documented events. The host-specific optional periodic review requires a separately installed and configured notifier; this package installs no hooks or counters.
