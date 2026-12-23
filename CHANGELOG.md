# Changelog

## v1.2.0

- Shared runtime v1.2 R1, API 1; schema 3 remains supported and new stores use schema 4.
- Pin store identity for jobs and retries; validate staged restores, binding CAS, snapshots and export bundles. Preserve data and revisions.
- Fix first binding into an unregistered data home using explicit CLI `--expected-old-store-id null`.
- Include portable regression fixtures and update the bilingual README and Codex Skill guidance.

## v1.1.0

- Shared Python/SQLite runtime v1.1 r2 and Codex project Skill.

## v0.2.1

- Clarify PROJECT-shared memory versus chat-owned progress in English/Japanese README and agent setup/runtime guidance.
- Document nonstandard GLOBAL review, existing configuration/trust protection, local ownership and Git/privacy exclusions.
- Preflight companion-document conflicts before copying payload; adapter runtime remains v0.2 unchanged.
- Regenerate package integrity metadata and publish under a new version, not by replacing v0.2.0.
- Pin checkout line endings to LF so Windows Git does not invalidate exact template hashes.

## v0.2.0

- Initial public, MIT-licensed, empty-memory distribution.
- Windows PowerShell SessionStart adapter and isolated tests.
- Self-contained standard-library build and verification tools.
- Bilingual English/Japanese README and conservative removal instructions.
- No inherited user memory, host configuration or hook trust.

The v0.2 legacy package used adapter protocol 0.2.
