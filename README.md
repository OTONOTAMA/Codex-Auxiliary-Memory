# Codex Auxiliary Memory

[English](#english) · [日本語](#日本語)

## English

Save knowledge that should still be useful in the next Codex chat: project decisions, working preferences, verified findings, and links to authoritative documents. For example, record why a project uses a particular build procedure, then ask another chat in the same project to look it up.

Chats in the registered project share those records. Each chat keeps its own development progress and next action in [DEV-STATE](https://github.com/OTONOTAMA/DEV-STATE).

### Download and set up

Download **codex-auxiliary-memory-v1.2.0.zip** and **SHA256SUMS.txt** from the [v1.2.0 release](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/releases/tag/v1.2.0). Use the release ZIP for installation. Check its SHA-256 and extract it to a new directory, then verify the extracted files from that directory:

```text
python -B -X utf8 build_release.py --verify
```

The minimum requirement is Python 3.11 and the standard library; the shared R1 runtime was tested on Python 3.12 and 3.14. Codex needs to provide current project and chat information for the Skill to verify the intended scope.

1. Install the supplied `codex-shared-memory` Skill. Keep the `common/` runtime directory at a stable path and set that path in the Skill's deployment configuration.
2. Register the intended project using its official ID, actual workspace path, runtime path, and chosen storage location. Keep any existing project registrations. [Installation guide](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/README.md#codex-integration)
3. Ask Codex to verify the project scope, check store status, and read the required policies. Confirm host operation in a real chat in the registered project. [Operation reference](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/skill/references/operations.md)

> Read the README in the release ZIP. Verify the package and set up auxiliary memory for this project. Use the current Codex project identity and preserve existing memory. Report the store status and whether you read its required policies in this chat.

### Operating policy example

Place this policy in the project's `AGENTS.md` or in an operating document it references. In auxiliary memory, use an active, required policy record for short rules that the project wants each chat to reread.

```markdown
- At the start of work, on resuming, and after compaction, confirm the current project and read its required policies. Retrieve the full text of a required policy when the first result contains only a preview.
- Keep decisions and their reasons, working preferences, findings that can be reused, and references to authoritative documents. Keep each chat's task progress and next action in that chat's DEV-STATE.
- At milestones, review what is worth retaining. If a ten-user-message reminder is configured, review when it fires as well. Save only new information, corrections, or meaningful additions.
- Search for an existing record before creating one. Update it when it covers the same topic. After saving, retrieve the useful part of the record to check that the intended information is there.
```

### Everyday use

- **“Read this project's auxiliary memory.”** Read required project policies at the start of work, after resuming, or after context compaction.
- **“Find the decision about where to save build artifacts.”** Search for a word or phrase by exact or substring match. Ask for the full record when the result shows only a preview.
- **“Save this decision and its rationale in auxiliary memory.”** Create a record or update the existing entry on that topic.
- **“Check this project's memory status.”** Check the selected store and its registration before troubleshooting or migration.

These examples express intent. Codex uses the Skill to resolve the project and invoke the corresponding operation. The package includes explicit reload commands. If a save returns an uncertain result, the Skill can retry the same saved request. Optional reminders or counters require separate host configuration.

### Example: carry a project decision into a new chat

1. **Save a decision when it is settled.** Suppose you decide that raw test logs belong in the project and that handoffs should contain a summary with links to the relevant evidence. Ask Codex, “Save our test-log policy and why we chose it in auxiliary memory.” It searches for an existing entry, updates it if needed, and reads the saved record back.
2. **Find it in the next chat.** In another chat registered to the same project, ask, “Find the test-log policy and open the source document.” Codex confirms the project, reads its required policies, and retrieves the decision and its source. The active test task and its next action stay in the original chat's DEV-STATE.
3. **Review when it matters.** Check for useful new decisions or findings at a milestone. With a separately configured reminder, the agent can also review every ten user messages. Save a new fact or correction when there is one. A review without new information needs no new entry.

### What changed in v1.2

- Existing schema 3 stores and new schema 4 stores use the same API.
- Requests pin the original store ID, and retries cannot silently write into a different restored store.
- Backup/export/import checks logical integrity as well as hashes; restore creates an unbound store before an explicit binding change.
- Large or heavily escaped text is paged within response limits. R1 fixes first binding after restore into an unregistered data home.

The released ZIP passed 116 of 117 regression tests; one was skipped because Windows denied file-symlink creation. The regression uses isolated stores and synthetic Codex app results. Confirm actual Skill selection, project membership and reload behavior on your target Codex client.

### Storage, upgrades, and license

The store and project registration stay on your system. You can choose an accessible local or synchronized folder. The published checks cover isolated local operation. Concurrent writes to the same synchronized store from several PCs are outside that validation.

v1.2.0 uses shared runtime v1.2 R1 (API 1). Existing v1.1 schema 3 stores remain supported without conversion. New stores use schema 4. Back up existing data and verify the project binding before switching the runtime. Older Markdown-bundle releases require a separate migration. Restore uses a new store and an explicit binding check. The ZIP contains the runtime, Skill, examples, and isolated tests; it contains no personal memory data. The repository retains the older package directories for reference. The current installation package is `portable-v1.2/`.

[Annotated setup and checks](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/README.md) · [MIT license](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/LICENSE)

## 日本語

Codexの補助記憶は、次に同じプロジェクトで作業するときにも役立つ情報を残すための機能です。方針を決めた理由、作業の好み、確認済みの調査結果、正規資料への参照先などを保存し、後から別のチャットで探せます。

記憶は**登録したプロジェクト内で共有**します。いま何を進めているか、次に何をするかは、チャットごとの[DEV-STATE](https://github.com/OTONOTAMA/DEV-STATE)に記録します。

### ダウンロードと導入

[v1.2.0のリリース](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/releases/tag/v1.2.0)から **codex-auxiliary-memory-v1.2.0.zip** と **SHA256SUMS.txt** を取得します。導入にはリリース添付のZIPを使います。SHA-256を照合して新しいフォルダーへ展開し、そのフォルダーで配布ファイルの整合性を確認します。

```text
python -B -X utf8 build_release.py --verify
```

必要なPythonのバージョンは3.11以上です（共通ランタイムR1の実測は3.12と3.14）。pipで追加ライブラリを入れる必要はありません。対象を照合するため、Codexから現在のプロジェクトとチャットの情報を取得できる環境が必要です。

1. 同梱の`codex-shared-memory`スキルを導入します。共通ランタイムの`common/`を所定の場所に置き、そのパスをスキルの設定に指定します。
2. 公式のプロジェクトID、実際の作業フォルダー、ランタイムの場所、記憶の保存先を登録します。既存の登録は保持します。 [導入ガイド](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/README.md#codex-integration)
3. 対象プロジェクトのチャットで所属と記憶の状態を確かめ、必須の方針を読み込めることを確認します。 [操作リファレンス](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/skill/references/operations.md)

> 配布ZIP内のREADMEを読んで、このプロジェクトに補助記憶を導入して。配布物を検証し、現在のプロジェクトを正式な情報で確認して。既存の記憶があれば保持し、状態の確認と、実際にこのチャットで必須の方針を読み込めたかを報告して。

### 運用ポリシーの設定例

プロジェクトの `AGENTS.md`、またはそこから参照する運用文書に置きます。各チャットで読み返す短い共通方針は、有効な必須方針として補助記憶にも登録できます。

```markdown
- 作業開始・再開時とコンテキスト圧縮後に、現在のプロジェクトを確認し、必須の方針を読み返す。概要しか返らない必須方針は本文まで取得する。
- 決めたこととその理由、作業の好み、再利用できる知見、正規資料の参照先を記録する。作業の進捗と次にやることは、そのチャットのDEV-STATEに置く。
- 重要な区切りで記録漏れを点検する。10発言ごとの通知を設定している環境では、通知が来たときも点検する。新情報、訂正、意味のある補足がある場合だけ保存する。
- 新しい記録を作る前に同じ話題を検索する。既存の記録に追記・訂正できる場合はその記録を更新し、保存後に必要な箇所を読み戻して確認する。
```

### 普段の使い方

- **「このプロジェクトの補助記憶を読み込んで」**。作業開始・再開時やコンテキスト圧縮の後に、必須の方針を読み返します。
- **「成果物の保存先を決めたときの記憶を探して」**。語句の完全一致・部分一致で探します。要約だけが表示された場合は、本文も読み出せます。
- **「この決定と理由を補助記憶に残して」**。同じ話題の記録があれば更新し、なければ新しく記録します。
- **「このプロジェクトの補助記憶の状態を確認して」**。利用中の保存先と登録状態を調べます。

ここに挙げた依頼文は自然な言い方の例です。Codexはスキルで対象を確かめて操作します。保存結果が不明なときは、保存済みの同じ要求を使って再試行できます。自動通知や発言数ごとの点検を使う場合は、ホスト側で別途設定します。

### 運用例　決めたルールを次のチャットでも使う

1. **決まった時点で記録する。** たとえば「テストの詳細ログはプロジェクト内に置く。引き継ぎには要約と証拠への参照先を添える」と決めたら、「テストログの保存ルールと、そう決めた理由を補助記憶に残して」と依頼します。Codexは同じ話題の記録を探し、必要なら更新して、保存した内容を読み戻します。
2. **次のチャットで探す。** 同じ登録済みプロジェクトの別チャットで「テストログの保存ルールを探して、元の文書を確認して」と依頼します。Codexは所属と必須方針を確認し、該当する記録と参照先を読みます。進行中のテストと次の作業は、元のチャットのDEV-STATEに残ります。
3. **区切りで記録漏れを確認する。** 工程の区切りで、新しく残す判断や知見があるか確認します。通知を別途設定した環境では、ユーザー発言10回ごとの点検もできます。新しい情報や訂正がある場合に記録し、追加がなければ点検だけで終えます。

### v1.2の主な変更点

- 既存のschema 3と新規schema 4を同じAPIで扱います。
- 要求ごとに元のストアIDを固定し、復元でストアが切り替わった場合に誤って再送しないようにします。
- バックアップ・エクスポート・復元時にハッシュと内容の整合性も確認します。復元先を明示的に登録して切り替えます。
- 長い本文や特殊文字を含む本文を返却量に合わせて分割します。R1では未登録の保存先への復元後の初回登録を修正しました。

配布ZIPの回帰試験は117件中116件成功し、1件はWindowsのシンボリックリンク作成権限不足でスキップしました。試験には隔離ストアと合成したCodexアプリ情報を使っています。実際の利用先ではスキルの選択、プロジェクト所属、再読動作を確認してください。

### 保存先・旧版からの移行・ライセンス

保存先は、実際に読み書きできるローカルフォルダーや同期フォルダーから選べます。複数PCが同期先の同じ記憶を同時に更新する運用は未検証です。

v1.2.0は共通ランタイムv1.2 R1（API 1）を使います。v1.1のschema 3は変換せず引き続き利用でき、新規ストアはschema 4になります。更新前に保存先とプロジェクトの登録を確認し、バックアップを取ります。さらに古いMarkdown方式の記憶は別工程で移行します。復元では新しいストアを作り、明示的に登録先を確認して切り替えます。配布物にはランタイム、スキル、設定例、隔離テストが入り、個人の記憶データは含みません。リポジトリ内の旧版フォルダーは参照用です。現行の導入用パッケージは `portable-v1.2/` です。

[導入と検証の手順](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/portable-v1.2/README.md) · [MITライセンス](https://github.com/OTONOTAMA/Codex-Auxiliary-Memory/blob/v1.2.0/LICENSE)
