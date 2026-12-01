# 10発言ごとの補助記憶点検

この手順は、対象projectでUserPromptSubmit点検フックが設定されている場合に使う。別projectの回数や記憶へ自動適用しない。

`MEMORY_REVIEW_DUE`を受けたら、現在ユーザー指示を優先し、このターンの適切な区切りで前回点検以降に残す目的・制約、決定と理由、設計・調査知見、成果・教訓、資料の入口を確認する。通常のSkill手順で公式app所属を再確認し、対象projectの記録方針に従う。新情報・訂正・補足だけを保存し、既存メモの重複や空の記録を作らない。

点検後は、案内にあるhelper/state_home/project_idと、環境の正確な現在session_id、受け取ったdue_checkpointを使い、次のargvを検証済みPythonで実行する。シェルへ未確認の文字列を展開しない。

```text
[PYTHON, "-I", "-B", "-X", "utf8", HELPER,
 "--state-home", STATE_HOME, "--project-id", PROJECT_ID,
 "ack", "--session-id", CURRENT_SESSION_ID,
 "--checkpoint", RECEIVED_DUE_CHECKPOINT,
 "--outcome", OUTCOME]
```

OUTCOMEは保存・更新を行い確認した場合`saved_or_updated`、新たな保存が不要と判断した場合`no_new_information`。保存失敗や所属未確認のまま点検済みにしない。古いcheckpointへのackは、新しい点検境界を消さない。ackはAIの点検申告で、意味判断の機械証明ではない。

状態だけの確認は同じprefixの後へ`status --session-id CURRENT_SESSION_ID`を渡す。状態確認だけではカウンタを新規作成しない。回数・未点検状態はチャット専用で、共有記憶やDEV_STATEの所有情報を変更しない。

10回ごとの点検に加え、重要な決定・発見・工程の区切りでも点検する。常駐タイマー・会話全文走査・無条件の記憶保存は行わない。フックの信頼確認と実イベント発火は、単体試験とは区別する。
