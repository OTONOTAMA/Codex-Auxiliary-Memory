# Portable Codex auxiliary memory v1.2.0

This release uses the shared v1.2 R1 runtime (API 1). Existing schema 3 stores remain supported; new stores use schema 4. A project shares its retained knowledge across chats; chat progress belongs to DEV-STATE. Use a verified Python 3.11+ interpreter and explicit paths. No additional pip dependencies are required. Python 3.12 and 3.14 were used for R1 common-runtime verification; direct Python 3.11 execution remains unverified.

1. Download the release ZIP and SHA256SUMS.txt. Compare the archive SHA-256 with the checksum, then extract to a new directory. Run `python -B -X utf8 build_release.py --verify` there to check shipped files. Run `python -B -X utf8 -m unittest discover -s common -p "test_*.py"` for isolated regression tests.
2. Decide which project is allowed to use memory. Preserve existing stores and settings. Confirm the host's current project identity for each operation. Never copy the example placeholder values into a live configuration.
3. Use a separately chosen data home. OneDrive and comparable paths may be used when accessible. Concurrent live writes to a cloud-synced store from multiple PCs are outside the validated workflow.
4. Initialize a fresh store only when authorized, then check status and bootstrap. For an existing store, check status and the exact project binding first. Upgrading from v1.1 preserves schema 3 and existing binding. Legacy Markdown layouts require a separate, reviewed migration.

Search uses exact or substring matching. Check the operation envelope and retrieve any missing required policy text. For uncertain write outcomes, use the identical saved request via the host's retry option. A response preview is bounded; follow its cursor or view offsets rather than treating it as the full record.

## Codex integration

- Install the contents of `skill/` with the host's Skill installation mechanism as `codex-shared-memory`. Keep the extracted `common/` directory in a stable location.
- Copy `skill/deployment.example.json` to `deployment.json` alongside the installed SKILL.md. Set its runtime to the absolute path of `common/`.
- Merge only the target project entry from `examples/project-route.json` into `<CODEX_HOME>/chat-services/projects.json` (default CODEX_HOME: `~/.codex`). Use the official project ID and its actual workspace path. Use the same runtime path as deployment.json and an explicit memory data home. Preserve existing project entries.
- Follow `skill/references/operations.md` to obtain fresh official app scope, run the entry point, and confirm bootstrap. The scope JSON contains the app results as `threads` and `projects`, and the host must expose `CODEX_SESSION_ID`. If those inputs are unavailable, this Skill cannot verify scope.
- Start/resume/compaction bootstrap can be invoked explicitly using the documented events. The host-specific optional periodic review requires a separately installed and configured notifier; this package installs no hooks or counters.

## Upgrade from v1.1

- Record the current project route, runtime, store ID, schema and generation. Make a consistent backup using the existing runtime and keep the previous code, Skill and configuration.
- Extract v1.2.0 into a new location and verify it. Update the installed Skill and its deployment configuration, and the runtime path in the target project registration. Leave its memory path, project ID and existing binding intact. The registry engine remains `shared-memory-v1`.
- Run status and bootstrap in the target chat. Confirm the original store ID/schema and read required policies. Check ordinary save/search/get as permitted by the project. New stores use schema 4; an older schema-3-only runtime cannot open them.
- For restore, use an explicit import producing a separate unbound store. Bind it using the expected current store ID, or explicitly pass `--expected-old-store-id null` if the scope is unregistered. See the operations reference. Old jobs with uncertain outcomes must retain their original store identity; do not retry them against a replacement store.
- If the update needs reverting, restore the previous code, Skill and routing configuration. Keep schema 4 stores and use a compatible runtime to access them.

The `tests/legacy-reference/` directory contains the three former runtime files used solely by the compatibility regression. The active runtime is `common/`. Tests use disposable stores and simulated app snapshots. The OneDrive placement case uses a disposable synthetic fixture under the configured OneDrive root if available. Actual Codex Skill selection and app lifecycle delivery need verification on the target.

## 日本語

共通ランタイムv1.2 R1を採用したCodex向け配布物です。プロジェクトで補助記憶を共有し、チャットの進捗はDEV-STATEで管理します。既存schema 3は変換せず利用でき、新規ストアはschema 4になります。

1. リリースZIPのSHA-256を照合して展開し、展開先で `python -B -X utf8 build_release.py --verify` を実行します。Python 3.11以上を対象にしています（今回の共通ランタイムの実測は3.12と3.14）。
2. `skill/` をcodex-shared-memoryとして導入し、deployment.jsonと正式なプロジェクト登録のruntimeを、展開済み `common/` の絶対パスに設定します。examplesの値は例です。
3. v1.1からの更新では、既存のストアをバックアップし、旧コード・スキル・設定を保持します。公式project IDとdata-homeを維持したままruntime参照を更新し、状態確認と必須方針の再読を行います。旧Markdown方式の移行は別工程です。
4. 復元時はimportで新しい未登録ストアを生成します。登録済みの切替では現在のストアIDを、未登録scopeへの初回登録では `--expected-old-store-id null` を明示します。省略や対象不一致はエラーになります。
5. 旧版へ戻す場合は旧コード・スキル・経路設定を復元します。schema 4のストアは対応する新版runtimeで扱います。

隔離回帰のコマンドは上記の英語部分を参照してください。操作手順は [operations.md](skill/references/operations.md) に記載しています。実際のCodexチャットで所属、スキルの選択、開始・再開・圧縮後の再読を確認してください。
