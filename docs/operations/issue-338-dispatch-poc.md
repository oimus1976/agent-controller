# Issue #338 PoC: Issue受付からローカルCodex CLIの無人起動

Authority: [#338](https://github.com/oimus1976/agent-controller/issues/338)（[#336](https://github.com/oimus1976/agent-controller/issues/336) 第6段階の限定先行実証、2026-11-27 本人方針決定 [#issuecomment-7212388010](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7212388010)）。#335、#333、#340 その他のworkstreamは変更しない。この文書は準備状態と実行計画を記録する。受付repo作成、実機変更（スケジュール登録）、実CLI発火は、具体値を埋めた exact plan に対する一回の本人承認が完了するまで行わない。

## 再利用した既存機能

| 用途 | 再利用元 |
| --- | --- |
| GitHub読み取り・非公開判定・コメント投稿 | 既存の `gh` CLIとkeyring認証（`repo` scope）。トークン環境変数は子プロセスへ渡さない |
| Codex容量取得・判定 | `agent_controller.capacity_collect.read_codex_rate_limits_result`、`agent_controller.codex_capacity.parse_codex_rate_limits_capacity`、`agent_controller.provider_capacity.recommend_provider`（5時間枠・週間枠の両枠、鮮度300秒、reset未到達、`ordinaryUsageAllowed`、追加課金禁止） |
| 定期起動 | `scripts/register-ai-usage-task.ps1` と同様のScheduled Task設定（Limited、IgnoreNew、実行時間上限）に、#338専用の単発トリガーを使用 |
| 一回分の消費 | 既存の `O_CREAT|O_EXCL` マーカー方式（`private_ci_*`、`execution_ledger` と同型） |

新規コードは `scripts/issue_dispatch_poc.py`（1回のpollおよび `--preflight` を行う受付）と `tests/test_issue_dispatch_poc.py` だけである。

## 受付規則（実装済み）

- 固定の非公開repo（`gh api repos/<OWNER>/<REPO>` で `full_name` 一致かつ `private == true` を Issue取得前に厳密検証）、完全一致のラベル、許可した作成者の数値ID（`type: User`、正整数）、`armed_at` より後かつ `now` 以下の新規Issueだけを候補にする。
- 本文は `task: <task_type>`（PoC既定: `task: summarize-fixture-v1`）と完全一致する必要がある。Issue本文はCLIにもシェルにも渡さない。プロンプトと入力ファイル（`fixture_dir/fixture.md`）はconfigで固定し、入力ファイルはSHA-256で照合する。
- コメント済み、PR、ロック済み、closedのIssueを除外する。候補が2件以上なら起動しない（`ambiguous`）。
- 認証は `codex login status` の終了コード0かつ `Logged in using ChatGPT`（`stdout` / `stderr` 両ストリームを確認）を必須とし、非0終了コードや API key 認証を拒否する。
- 容量は `additional_paid_usage_required == false` を確認した上で `read_codex_rate_limits_result` を呼び、`ordinaryUsageAllowed` の明示拒否/`null`、片枠欠落（`codex-five-hour` / `codex-weekly`）、複数バケットや未分類窓の曖昧さ、未知観測元、`resetsAt` 欠落または到達、観測時刻の逆転/300秒超、`EXHAUSTED`、残量 `< min_remaining_fraction`（既定 0.2、境界上の浮動小数点丸め誤差のみ許容）のいずれかに当たれば消費せずに停止する。
- `--preflight` または dry-run（`--live` なし）は、候補Issue 0件でも repo非公開性・fixture・認証・容量を検証し、事前設定の不備を検出する。
- 消費直前とCLI起動直前に現在時刻を再取得して承認期限（`armed_at <= now < expires_at`）を再検証してから `state_dir/consumed.json` を `O_EXCL` で作成する。以後の実行は、成功・失敗・タイムアウトのいずれでも `already_consumed` で即終了する。
- Codex CLIは `codex exec --sandbox read-only --ephemeral --ignore-user-config --ignore-rules --disable shell_tool -c web_search="disabled" --skip-git-repo-check -C <fixture_dir> --color never -o <state_dir>\codex-last-message.txt -` で起動し、固定プロンプトをstdinで渡す。子プロセス環境から `OPENAI_API_KEY`・`OPENAI_BASE_URL`・`OPENAI_ORG_ID`・`OPENAI_ORGANIZATION`・`OPENAI_PROJECT`・`CODEX_API_KEY`・`ANTHROPIC_API_KEY`・`ANTHROPIC_AUTH_TOKEN`・`GITHUB_TOKEN`・`GH_TOKEN` を除く。
- The receiver posts exit code, timestamps, detection latency, and launch count. A validated result is rendered from the checked fields; a failed result reports a fixed reason. Raw model responses and stderr are never posted. The outcome is saved to `state_dir/result.json`.


### Fixed input and result verification

The receiver, not the model, reads only the exact approved fictional fixture. It rejects redirected or non-regular paths, checks the byte limit, checks the fixed SHA-256, and passes those same bytes as quoted data on stdin. No Issue text, paths, or credentials are placed in the prompt. The CLI keeps the read-only sandbox and adds explicit shell-tool and web-search restrictions. It is instructed to return a structured extraction without calling tools or asking for input.

Transport is not success. Exit 0, a nonempty response, or a posted GitHub comment alone is not enough. The receiver strictly checks the model-returned match for the Bluebird team, sandboxed library room reservation, count of two, conflict rejection, and no modification to the real calendar. It formats a concise Japanese summary of those validated fields only. Missing/wrong facts, a refusal, a request to paste text, unexpected fields, or malformed output causes a failure reply without publishing unverified raw text. PASS requires the verified summary and confirmed delivery, then the standard task closeout.

## 非liveテスト（AC1）

`python -m unittest tests.test_issue_dispatch_poc tests.test_issue_338_operator_check` で次を確認する：非対象（作成者・Bot・ラベル・古いIssue・不正本文・別タスク・コメント済み・PR・不正日時・ロック・closed）、複数候補、期限外、非公開repo検証失敗（`private=false` / `null` / API失敗 / リポジトリ名不一致時にIssue取得へ進まないこと）、`--preflight` および候補0件dry-runでの事前検証、認証失敗（非0終了コード・空出力・API key・タイムアウト・CLI欠落・`stderr` 正常系）、容量失敗と境界（追加課金要求・`ordinaryUsageAllowed` 拒否/null・片枠欠落・曖昧バケット・未知窓・`resetsAt` 欠落/到達・枯渇・79.9%/80%/80.1%/100% および非既定 `min_remaining_fraction` 両枠境界・収集例外）、`O_EXCL` 競合、1回起動と再発火なし、タイムアウト/失敗/空出力時の消費と失敗コメント、コメント投稿失敗時の `comment_posted=false`、伏せ字、`main()` の `--preflight` / 設定エラー時 `--log-file` 記録。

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

## 実行計画（新しい exact plan への本人一括承認が必要）

[前回枠の実行前中止](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7380841368) と [後続計画候補](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7414127786) は履歴。統合後の実行SHA、証拠、時刻、固定ファイルを新しい計画に束ね、本人の一括承認を得る。12月7日 10:00–12:00 JST は候補枠。実証は既存認証、既存の対話ユーザー、専用のタスクとリポジトリ1件ずつに限定する。

1. GitHub担当が専用repoを初めからprivateで作成し、Issues有効と `dispatch-poc` ラベルをAPIで再取得する。Chat担当がラベルなしの確認Issueを作成し、現物の作成者 `User/22843471` を再取得する。認証・権限の不足や作成者の不一致で停止する。
2. 実機担当が固定fixture/configを照合し、既存 `--preflight` のJSONが `preflight_ok` かつ各内訳も成功であることを確認する。タスクは `pythonw.exe` で固定受付を `--live --poll-until-terminal --log-file` 付きで起動する。開始時刻のトリガー1件、繰り返しなし、終了境界、Interactive / Limited / IgnoreNew、手動開始・遅延開始・再起動なし、実行時間上限2時間10分。登録後にXMLを再取得して照合する。
3. 起票前の照合を終え、受付開始を過ぎてからChat担当がラベル `dispatch-poc`、本文 `task: summarize-fixture-v1` の実証Issueを1件作る。起票直前に対象タスクが稼働中で、その開始時刻以後の最新ログが60秒以内の `no_candidate` であることを確認する。受付プロセスは `no_candidate` の場合だけ60秒間隔で続ける。異常、未知の結果、例外、成功、期限切れは終端。受付終了以降は新規に起動せず、起動済みCLIは300秒上限を適用する。
4. 検証担当は同じIssueの結果コメント、`result.json`、`consumed.json`、`poll.log` を照合する。起動1回、終了コード0、コメント成功、検知遅延を記録する。実機担当は異常発見時に照合済みのタスクだけを停止し、終了済みを確認して解除する。成功時も終了を確認して解除する。タスクの不在を読み戻し、証拠と消費マーカーを保持する。

### #338限定の決定的照合

`scripts/issue_338_operator_check.py` binds the approved plan hash, exact candidate JSON, SHA-256 of each reviewed operation artifact, and fresh authoritative readbacks. Use CLI arguments `--plan`, `--approved-sha256`, `--candidate`, `--operation`, `--evidence`, and `--task-xml` for task steps. The plan fixes `source_sha`, `config_sha256`, `task_sha256`, `registered_task_sha256`, `armed_at`, `expires_at`, `pythonw`, `script`, `principal` (SID), `state_root`, and the `operations` digest map. Recheck the returned `operation_sha256` against the exact bytes immediately before applying that effect.

- `task_sha256` pins the authored registration XML. Before registering, recheck the authored file with `task_digest`. `registered_task_sha256` separately pins the expected persisted representation, derived from an independently verified native round-trip. For dispatch, stop and unregister, read the named task's registered XML again and compare it against the pinned persisted digest. A rewrite by Windows does not authorize changing either pin, silently relaxing checks, or proceeding with a different definition.
- Read effective settings directly from the registered COM definition, independently of the XML. The evidence object `registered_effective` carries `account_sid`, `logon_type` (3, interactive token), `run_level` (0, least privilege), `manual_start` (false), `start_when_available` (false), and `trigger_enabled` (true). Use the literal SID returned by COM, or translate a bare local account using an NTAccount qualified to the exact local host; verify that the result and the persisted XML SID both match the approved SID. Unavailable, malformed, or conflicting fields fail closed.
- **Before the one-shot trigger runs**, read actual `NextRunTime` from the registered Scheduler COM object, resolve it to an offset-aware absolute instant using the host time zone, and check it equals `armed_at`. Retain the exact task path, registered fingerprint, absolute value in UTC and local time, and timestamp when you read it, together with its associated plan hash. Do not substitute the XML start boundary or recalculate a theoretical schedule. At dispatch use that recorded value as `registered_next_run_at` only if it is tied to this same verified registration/fingerprint; combine it with the currently read registered XML and effective settings, actual running state, and a post-start `no_candidate` heartbeat no older than 60 seconds. Never pass the old pre-trigger record itself off as fresh dispatch evidence.
- If the gate refuses, do not dispatch, start again, or edit an approved definition in place. If a task was just created and its exact path, provenance, identity, action, and state demonstrably point to this invocation's task, use only the authorized safe rollback for that task and verify absence. A mismatch in the registered digest is a failed attempt, not permission to substitute a different hash; if rollback identity is uncertain, do not change another task and report the condition immediately.

候補は `step` とその固定引数、読戻しは `plan_sha256`、`observed_at`（60秒以内）、最新の `source`、各工程で要求する事前結果を持つ。同ファイルの `expected_candidates` と `requirements` を入出力の契約とする。作成前の不在は認証済み一覧等と照合し、アクセス拒否や単独の404を不在として扱わない。作成者は実際の確認Issue、タスクは正確なパスで新規取得した結果から構成する。運用側は成功した照合と同じ引数・定義で直ちに標準操作を行い、読戻しで条件を再確認する。不一致・不明で後続工程を停止する。PowerShellを運用者に提示する場合は同じ候補をWindows PowerShell 5.1で構文解析し、固定操作との一致を確認する。判定は操作の実行・承認発行・読戻しの取得を行わない。#216専用ゲートには変更を加えない。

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


## Replacement fixed fixture (candidate)

Use the exact raw bytes in [the synthetic fixture](../../tests/fixtures/issue338/fixture.md).
The gate still pins a single literal SHA-256; this change does not authorize a live run, reuse an old plan, or allow arbitrary input. Merger and a newly approved time-bound plan are required before use.
