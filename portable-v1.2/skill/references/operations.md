# Codex host 呼出し

Python実行ファイルを確認し、次の引数を配列で渡す。入口は本skillのscripts/run_memory.py。本文をshellコマンドへ埋め込まない。

共通prefix:

```text
[PYTHON, "-I", "-B", "-X", "utf8", SKILL_DIR + "/scripts/run_memory.py",
 "--scope-file", FRESH_APP_RESULTS,
 "--workspace", CONFIGURED_WORKSPACE]
```

FRESH_APP_RESULTSは直前の公式list_threads／list_projects結果。保存fileだけでは真正性・鮮度を証明できないので、公式ツールを呼ぶ手順を省かない。

追加引数:

```text
開始:       ["--event", "start"]
引継ぎ後:   ["--event", "resume"]
clear後:    ["--event", "clear"]
圧縮後:     ["--event", "compaction"]
状態確認:   ["--", "--op", "maintain", "--action", "status"]
検索:       ["--", "--op", "search", "--term-file", QUERY_FILE, "--match", "contains"]
本文取得:   ["--", "--op", "get", "--id", ID, "--revision", REVISION, "--part", "body"]
ページ継続: ["--", "--next-from-job", JOB_ID]
表示継続:   ["--", "--view-job", JOB_ID, "--offset", BYTE_OFFSET, "--max-bytes", "1536"]
保存:       ["--", "--op", "save", "--action", "create", "--request-id", REQUEST_ID,
             "--kind", "fact", "--provenance", "user_stated",
             "--title-file", TITLE_FILE, "--body-file", BODY_FILE]
正確な再送: ["--", "--retry-job", JOB_ID]
```

metadata更新は `--set-file`、本文置換は `--body-replace-file` と `--expected-body-sha256`、patchは `--patch-old-file`／`--patch-new-file`、更新には `--expected-revision` を使う。fileの改行を含め原文を保持する。

隔離領域の初期化を許可された場合だけ:

```text
["--", "--op", "maintain", "--action", "init"]
```

`--check-scope` はscope照合だけを行いdata-home／jobを作らない。返されたproject_idを次回の所属証明にしない。

成功時のstdoutは既存adapter envelopeをそのまま返す。ホスト入力検査の失敗はlayer=codex_host、HOST_SCOPE_OR_INPUT_INVALID、NOT_RUN、exit 4。adapter起動後の輸送／記録失敗はHOST_EXECUTION_UNCONFIRMED、UNKNOWN、exit 4。共通coreのコード契約は変更しない。

job位置は JOB_BASE / CODEX_SESSION_ID / sha256(project_id) / job_id。
各呼出しのhost-*.jsonにイベントとscope証拠hashを記録する。receiptに他チャット一覧や記憶本文は保存しない。

この実装はagent-assisted運用。Hookは再読案内を渡し、AIが公式scopeを取得して本文を読む。実際の圧縮イベント自体が発火・再読を起こすことは、別のホスト導入確認が必要。

共通v1.2 R1では、生成jobにrequest.sha256とtarget.jsonを記録する。保存の応答が欠落・不完全でも、hash・scope・元storeと現在bindingを照合できる場合に保存済みrequest.jsonの同じbytesを再送できる。確認済みの応答が揃っているjobでは従来どおり応答改ざんを拒否する。新しいattemptへ結果を保存し、元の不完全な証拠を上書きしない。

旧jobは検査済み元応答等から元storeを確定でき、現在bindingが一致する場合にだけ従来互換で再試行できる。元の対象storeや要求を検証できない旧jobは自動再送しない。要求の手書き再構成をexact retryと呼ばない。viewのmax-bytesは512～1536、初期viewも最大1536B。

## v1.2 R1: 復元・初回登録

既存schema 3は保持し、新規initはschema 4。backup/exportからのimportは同じscopeに新しい未bind storeを作る。旧storeを上書きしない。検査済みのstage_store_idを取得後、未登録scopeなら次の引数を通常入口へ渡す。

```text
["--", "--op", "maintain", "--action", "bind", "--binding-store-id", STAGE_STORE_ID,
 "--binding-workspace-reference", WORKSPACE, "--expected-old-store-id", "null"]
```

既登録scopeの切替では最後の値を現在のstore IDにする。引数省略はINVALID_PARAMS、現bindingが期待と不一致ならBINDING_CONFLICT。確定した再送試行の表示には `--view-job JOB_ID --attempt-id ATTEMPT_ID --offset OFFSET --max-bytes 1536` を使う。
