# Issue #338 PoC: Issue受付からローカルCodex CLIの無人起動

Authority: [#338](https://github.com/oimus1976/agent-controller/issues/338)（[#336](https://github.com/oimus1976/agent-controller/issues/336) 第6段階の限定先行実証、2026-11-27 本人方針決定 [#issuecomment-7212388010](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7212388010)）。#335、#333、#340 その他のworkstreamは変更しない。この文書は準備状態と実行計画を記録する。受付repo作成、実機変更（スケジュール登録）、実CLI発火は、具体値を埋めた exact plan に対する一回の本人承認が完了するまで行わない。

## 再利用した既存機能

| 用途 | 再利用元 |
| --- | --- |
| GitHub読み取り・非公開判定・コメント投稿 | 既存の `gh` CLIとkeyring認証（`repo` scope）。トークン環境変数は子プロセスへ渡さない |
| Codex容量取得・判定 | `agent_controller.capacity_collect.read_codex_rate_limits_result`、`agent_controller.codex_capacity.parse_codex_rate_limits_capacity`、`agent_controller.provider_capacity.recommend_provider`（5時間枠・週間枠の両枠、鮮度300秒、reset未到達、`ordinaryUsageAllowed`、追加課金禁止） |
| 定期起動 | `scripts/register-ai-usage-task.ps1` と同じScheduled Task構成（Limited、IgnoreNew、実行時間上限） |
| 一回分の消費 | 既存の `O_CREAT|O_EXCL` マーカー方式（`private_ci_*`、`execution_ledger` と同型） |

新規コードは `scripts/issue_dispatch_poc.py`（1回のpollおよび `--preflight` を行う受付）と `tests/test_issue_dispatch_poc.py` だけである。

## 受付規則（実装済み）

- 固定の非公開repo（`gh api repos/<OWNER>/<REPO>` で `full_name` 一致かつ `private == true` を Issue取得前に厳密検証）、完全一致のラベル、許可した作成者の数値ID（`type: User`、正整数）、`armed_at` より後かつ `now` 以下の新規Issueだけを候補にする。
- 本文は `task: <task_type>`（PoC既定: `task: summarize-fixture-v1`）と完全一致する必要がある。Issue本文はCLIにもシェルにも渡さない。プロンプトと入力ファイル（`fixture_dir/fixture.md`）はconfigで固定し、入力ファイルはSHA-256で照合する。
- コメント済み、PR、ロック済み、closedのIssueを除外する。候補が2件以上なら起動しない（`ambiguous`）。
- 認証は `codex login status` の終了コード0かつ `Logged in using ChatGPT`（`stdout` / `stderr` 両ストリームを確認）を必須とし、非0終了コードや API key 認証を拒否する。
- 容量は `additional_paid_usage_required == false` を確認した上で `read_codex_rate_limits_result` を呼び、`ordinaryUsageAllowed` の明示拒否/`null`、片枠欠落（`codex-five-hour` / `codex-weekly`）、複数バケットや未分類窓の曖昧さ、未知観測元、`resetsAt` 欠落または到達、観測時刻の逆転/300秒超、`EXHAUSTED`、残量 `< min_remaining_fraction`（既定 0.2、境界上の浮動小数点丸め誤差のみ許容）のいずれかに当たれば消費せずに停止する。
- `--preflight` または dry-run（`--live` なし）は、候補Issue 0件でも repo非公開性・fixture・認証・容量を検証し、事前設定の不備を検出する。
- 起動直前に現在時刻を再取得して承認期限（`armed_at <= now <= expires_at`）を再検証してから `state_dir/consumed.json` を `O_EXCL` で作成する。以後の実行は、成功・失敗・タイムアウトのいずれでも `already_consumed` で即終了する。
- Codex CLIは `codex exec --sandbox read-only --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check -C <fixture_dir> --color never -o <state_dir>\codex-last-message.txt -` で起動し、固定プロンプトをstdinで渡す。子プロセス環境から `OPENAI_API_KEY`・`OPENAI_BASE_URL`・`OPENAI_ORG_ID`・`OPENAI_ORGANIZATION`・`OPENAI_PROJECT`・`CODEX_API_KEY`・`ANTHROPIC_API_KEY`・`ANTHROPIC_AUTH_TOKEN`・`GITHUB_TOKEN`・`GH_TOKEN` を除く。
- 結果コメントは受付側が投稿する。コメントには終了コード、時刻、検知遅延、起動回数1を記載し、要約は `-o` 出力ファイルから読み取ってトークン（`ghp_` / `github_pat_` / `sk-*` / `Bearer ...`）・メールアドレス・Windowsパス（`\` と `/` の双方・UNCパス）を伏せ字にする。失敗時は標準エラーを載せない。結果は `state_dir/result.json` へ保存する。

## 非liveテスト（AC1）

`python -m unittest tests.test_issue_dispatch_poc` で次を確認する：非対象（作成者・Bot・ラベル・古いIssue・不正本文・別タスク・コメント済み・PR・不正日時・ロック・closed）、複数候補、期限外、非公開repo検証失敗（`private=false` / `null` / API失敗 / リポジトリ名不一致時にIssue取得へ進まないこと）、`--preflight` および候補0件dry-runでの事前検証、認証失敗（非0終了コード・空出力・API key・タイムアウト・CLI欠落・`stderr` 正常系）、容量失敗と境界（追加課金要求・`ordinaryUsageAllowed` 拒否/null・片枠欠落・曖昧バケット・未知窓・`resetsAt` 欠落/到達・枯渇・79.9%/80%/80.1%/100% および非既定 `min_remaining_fraction` 両枠境界・収集例外）、`O_EXCL` 競合、1回起動と再発火なし、タイムアウト/失敗/空出力時の消費と失敗コメント、コメント投稿失敗時の `comment_posted=false`、伏せ字、`main()` の `--preflight` / 設定エラー時 `--log-file` 記録。

## 実機preflight結果（2026-11-29、非破壊・読み取り専用）

| 項目 | 結果 | 判定 |
| --- | --- | --- |
| Codex CLI | `<CODEX_EXE>`（`codex-cli 0.153.4`）が存在、`codex exec --sandbox read-only` 等に対応 | 使用可能 |
| Codex CLI認証 | `codex login status` が終了コード0で `Logged in using ChatGPT` を返却 | 使用可能（ChatGPT定額、G2不要） |
| Codex 容量観測 | `capacity_collect.read_codex_rate_limits_result` で `codex-five-hour` 残83%・`codex-weekly` 残47%（`spendControlReached=false`）を取得 | 使用可能（statusLine不要、G3不要） |
| GitHub認証・所有者ID | `gh` keyring認証有効、`gh api user --jq .id` = `22843471` | 受付とコメントに十分 |
| 受付repo | `oimus1976/agent-dispatch-inbox` は未作成 | 一括承認で新規作成（非公開） |
| スケジューラ・Python | 一致する既存タスクなし。`<PYTHON>`（Python 3.12）および `<PYTHONW>` が利用可能 | 問題なし（コンソール点滅抑止に `<PYTHONW>` を推奨） |

`codex exec` による推論は実行していない。実機での実呼び出しは下記の1回一括承認後に1回だけ行う。

## 実行計画（具体値確定＋1回の本人一括承認が必要）

`rules.md §8` に従い、受付repo作成・タスク登録・1回実証・停止は具体値（対象repo・許可author ID・`fixture_sha256`・`armed_at`/`expires_at`・CLI実測状態）を埋めた exact plan として **1回の本人承認** に束ねて実施する。承認済みの権限は1回限りであり、失敗・タイムアウト時を含め自動再実行しない（`#216` 用の PowerShell AST 検証基盤とは独立であり、本 PoC では `--preflight` PASS と具体値確定を前提条件とする）。

1. **非公開受付repo・ラベル作成（承認範囲内・1回限り）**

```powershell
gh repo create oimus1976/agent-dispatch-inbox --private --description "Issue #338 PoC intake (no code)"
gh label create dispatch-poc --repo oimus1976/agent-dispatch-inbox --description "Issue #338 PoC dispatch" --color B60205
```

2. **作成者アカウント再確認と固定入力・config準備**
   - Chat 側 GitHub 連携で作成するテスト Issue の作成者 ID が `22843471`（`oimus1976` 本人 `type: User`）である前提を専用非公開 repo 上で確認する（万一 App/Bot 名義となる場合は中止し作成者規則を見直す）。
   - 固定入力 `<STATE_ROOT>\fixture\fixture.md` を配置し、`Get-FileHash -Algorithm SHA256` の値を `<STATE_ROOT>\config.json` の `fixture_sha256` へ記入する。`armed_at` は登録時刻、`expires_at` は2時間後とする。
3. **非破壊 preflight PASS 確認（CLI 発火・Issue 作成前）**

```powershell
& "<PYTHON>" "<WORKTREE>\scripts\issue_dispatch_poc.py" --config "<STATE_ROOT>\config.json" --preflight --log-file "<STATE_ROOT>\poll.log"
```

   - 返却 JSON の `"outcome": "preflight_ok"`（`repo_private` / `fixture_ok` / `auth_ok` / `capacity_ok`）を確認する。1項目でも `blocked` の場合はタスク登録へ進まず停止する。
4. **Scheduled Task 登録（1分間隔、2時間上限、`<PYTHONW>` でウィンドウ点滅なし）**

```powershell
$a = New-ScheduledTaskAction -Execute "<PYTHONW>" -Argument '"<WORKTREE>\scripts\issue_dispatch_poc.py" --config "<STATE_ROOT>\config.json" --live --log-file "<STATE_ROOT>\poll.log"'
$t = New-ScheduledTaskTrigger -Once -At "<ARMED_AT_LOCAL>" -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Hours 2)
$t.EndBoundary = "<EXPIRES_AT_LOCAL_ISO>"
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -DeleteExpiredTaskAfter (New-TimeSpan -Days 1)
$p = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "agent-controller issue-338 PoC" -Action $a -Trigger $t -Settings $s -Principal $p
```

5. **受付 Issue 作成（AC3）と結果確認（AC4）**
   - Chat が `oimus1976/agent-dispatch-inbox` にラベル `dispatch-poc`、本文 `task: summarize-fixture-v1` の Issue を1件作成する。以後、人間は介在しない。
   - 確認対象：対象 Issue への結果コメント、`<STATE_ROOT>\state\result.json`（CLI開始/終了時刻、終了コード、検知遅延、`launch_count=1`、`comment_posted`）、`<STATE_ROOT>\state\consumed.json`、`<STATE_ROOT>\poll.log`（`launched` が1行だけで以後の行がすべて `already_consumed` であること）。
6. **停止（証拠保全）**
   - タスクを解除する。`<STATE_ROOT>\state\consumed.json` は再発火防止・非再利用の証拠として削除せず残す。

```powershell
Unregister-ScheduledTask -TaskName "agent-controller issue-338 PoC" -Confirm:$false
```

config例（値は placeholder）：

```json
{
  "repo": "oimus1976/agent-dispatch-inbox",
  "label": "dispatch-poc",
  "allowed_author_id": 22843471,
  "task_type": "summarize-fixture-v1",
  "armed_at": "<ARMED_AT_ISO_WITH_OFFSET>",
  "expires_at": "<EXPIRES_AT_ISO_WITH_OFFSET>",
  "state_dir": "<STATE_ROOT>\\state",
  "codex_exe": "<CODEX_EXE>",
  "gh_exe": "gh",
  "fixture_dir": "<STATE_ROOT>\\fixture",
  "fixture_sha256": "<SHA256>",
  "min_remaining_fraction": 0.2,
  "codex_timeout_seconds": 300,
  "capacity_timeout_seconds": 30.0,
  "additional_paid_usage_required": false
}
```

## 残るリスク

- `codex.exe` のパスや認証状態が変わった場合、受付は `cli_missing` / `auth_not_logged_in` で消費せず見送る。実行承認前に `--preflight` で再確認する。
- タスクはログオン中だけ動く（Interactive）。PCがスリープ中の場合、検知遅延が増えるか、期限切れで終了する。
- 起動前の消費を優先するため、CLI起動後にPCが落ちると結果コメントが投稿されないまま終了する。この場合も再実行はせず、本人が `<STATE_ROOT>\state\result.json` と `<STATE_ROOT>\state\consumed.json` の有無で判断する。
