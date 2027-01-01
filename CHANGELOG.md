# Changelog

Agent Controller の意味のある設計変更・Phase 完了・安全境界の変更を記録する。

このファイルは commit log の代替ではない。細かな実装差分は Git 履歴を正とし、ここでは「何を目指し、何が変わり、どの安全境界を維持したか」を Phase 単位で残す。

## 2026-12-31 — `advance-pr` を読み取り専用の判定にする（Issue #367、Draft）

- 本人決定により、レビューと修正の依頼、待機、見張り、通知のコードを削除する。T3 Codeが受け持つ。残すコマンドは `inspect-pr` と `advance-pr` の2つで、どちらもGitHubへ書き込まない。
- `HUMAN_GATE_READY` になる条件は変えない。未解決の指摘がある時は `STOP_FINDINGS`、最新HEADのレビューがない時は `REQUEST_REVIEW` だけを返す。
- 削除前のコードはタグ `archive/orchestration-2026-12-31` に残す。

## 2026-12-31 — Jules接続と使われていない部品を削除（Issue #367、Draft）

- 本人決定により、Julesへの依頼と読み取り、`observe-codex`、`verify-codex-target`、どのコマンドからも使われていない部品（承認の記録、再開の計画、操作手順の検査など）を削除する。削除前の `main` はタグ `archive/orchestration-2026-12-31` に残す。
- 規則§8から、操作手順の検査に合格する条件を外す。検査のコードは、終了した非公開CIの試験の手順しか受け付けなかった。実機操作の承認と、使用済みの権限を再利用しない規則は変えない。
- 正式判定に数えるレビューは、GitHub上のCodexだけになる。`inspect-pr` と `advance-pr` の判定の条件は変えない。

## 2026-12-31 — 役割を規則と合否判定に絞る（Issue #367、Draft）

- 本人決定により、実装の依頼、CIとレビュー待ち、修正の往復、通知は既製のT3 Codeに任せる。Agent Controllerは、AI向けの規則、PRの合否判定、マージ後の点検、稼働中の非公開CI自動運転を持つ。
- 目的を「依頼を1回書けば、途中の操作なしで、レビュー済みのマージできるPRが届く」に定める。根拠は2件の試行で、修正の往復はまだ確かめていない。
- 規則と合否判定はT3 Codeに依存させない。規則§2の条件、人の判断の範囲、非公開CIの許可は変えない。
- 非公開CIの段階制の試験コードは別のPRで削除する。削除前の `main` はタグ `archive/private-ci-pilot-2026-12-31` に残す。

## 2026-12-30 — 自動運転の後片付けで消せないフォルダーを修正（Issue #362、Draft）

- 最初の自動ジョブは成功したが、テストが `ac-runner` 専用のアクセス権で残したフォルダーを消せず、設計どおり止まった。先に `ac-runner` 自身に作業フォルダーを消させる。
- 消せない時に止まる動きと、許可の範囲は変えない。反映には、マージ後に本人が初期設定をやり直す。

## 2026-12-30 — 非公開Windows CIの自動運転（Issue #362、Draft）

- 本人決定により規則§8に例外を加える。本人がリポジトリ、ワークフローの版、1日の上限（10件まで）、期限（90日まで）を定めて事前に許可したローカルCIは、その範囲内に限り、ジョブごとの承認なしで登録、実行、後片付けを行う。
- 許可は、本人が昇格確認と範囲の表示に答えた時だけ作られる。動く処理は管理者ではなく、許可と自分自身のプログラムを変えられない。
- 範囲外、期限切れ、結果や後片付けが不明な時は止まり、本人が再開するまで次を動かさない。同じ版は再試行しない。
- Ready、マージ、公開、課金、ほかの実機操作の承認は変えない。このPRのマージだけでは何も動かない。

## 2026-12-30 — 非公開Windows CIのパスワード手入力を廃止（Issue #362、Draft）

- Phase 0 / 4 / 5 は、`ac-runner` の資格情報をWindowsの暗号化（DPAPI）で保存した1か所から読む。入力画面は開かない。保存がない、または使えない場合は停止し、Phase 4 / 5 では1回限りの承認を消費する前に止まる。
- 保存は、本人が昇格確認に答えて実行する初期設定だけが作る。ランダムなパスワードを設定し、期限をなくす。
- 登録、Phase 4 / 5、後片付けの承認と昇格確認は変えない。この変更は実機操作の権限を与えない。

## 2026-12-29 — 非公開Windows CIの試験後の照合を修正（Issue #229、Draft）

- 実機の試験はGitHub上で全手順成功したが、Controllerが実際と違う手順名を期待していたため、結果は `PHASE5_FAILED_OR_UNCERTAIN` になった。期待する名前を実際のワークフローに合わせる。
- Phase 5の計画時と起動前に、固定した版のワークフローの試験用jobに、期待する手順名が1つずつあるかを照合し、違えば起動せずに停止する。過去の結果の判定は変えない。この変更は実機操作の権限を与えない。

## 2026-12-27 — 非公開Windows CIのランナー更新と期限の点検（Issue #229、Draft）

- 自動更新なしで登録する固定ランナーを2.337.0から2.338.2へ更新する。2.337.0は2026-12-25にGitHubの実行対象から外れ、登録はできても試験が割り当てられない。
- 基準の作成、登録計画の作成、登録の実行の前に、固定した版の期限をGitHubから読み、期限切れ、残り7日以内、読取り不能なら停止する。版の自動更新や自動の再試行は追加しない。この変更は実機操作の権限を与えない。

## 2026-12-26 — 条件を満たしたPRのReady化とmergeをAIに認める（Issue #352、Draft）

- 本人決定により ADR #90 を限定改定する。本人が依頼したworkstreamで、最新HEADの全CI成功、同じHEADのcanonicalレビュー `CLEAN`（実装担当と別）、全スレッド解決、確認済みHEADを指定したmergeを全て満たす場合だけ、AIがReady化・mergeしてよい。条件と例外の正本は [規則§2](docs/governance/rules.md)。
- HEADで修正を確認できた指摘スレッドはAIが解決してよい。未修正・見送りの指摘は人間に残す。
- AIの権限規則、CI設定、認証・承認・レビュー判定を変えるPRのReady化・mergeと、release、deploy、公開設定、認証情報、課金、破壊的操作、実機操作などのLEVEL 3はhuman-finalのまま。
- Controllerにmerge機能、auto-merge、承認機構は追加しない。独立レビューはbranch protectionでは強制されず、規則の遵守に依存する。

## 2026-12-15 — 非公開Windows CIの後片付け試験（Issue #229、Draft）

- 実機やGitHubに触れず、証拠保全から停止・登録解除・残留確認までの順序を試験する。解除の読戻しが不明な場合は作業環境を処分せず、再起動後も同じ試行を再実行しない。本番用の入力・操作・証拠発行には接続しない。

## 2026-12-15 — Life Dashboardの配信中断対策（Issue #333、Draft）

- 配信アセットは一時名への転送・SHA-256照合後に切り替え、同名で内容が異なる既存アセットは上書きせず停止する。index は全アセットの照合後にアトミックに切り替える。応答が途切れても書き込みは繰り返さず、読み戻して判断する。

## 2026-12-10 — Codexの容量再確認時刻（Issue #176、Draft）

- `advance-pr` の `WAIT_CAPACITY` 表示に、枯渇を示す最新の観測と既知の将来リセットが揃う場合だけ、再確認時刻（JST）と回復未確認の注意を追記。既存判定、再試行、予約、代替・有料利用は変更しない。

## 2026-12-08

- #338: Check in a fixed synthetic dispatch fixture and preserve its exact bytes across platforms. A fixture update does not provide live execution authority.

## 記録方針

- 日付は、確認できる場合は merge / commit の日付を基準とする。
- Issue / PR / commit を一次情報として再構成する。
- agent の自己申告や過去チャットだけを履歴上の事実として扱わない。
- 未確認・未復元の期間は推測で補完しない。
- Draft / 未merge の試作は、採用済み実装と混同しないよう明記する。
- provider の完了表示、plan approval、artifact publication、CI、review、Controller PASS は別の事実として扱う。

---

## 2026-12-04 — 消費前異常で受付を終了する限定実証準備（Issue #338、Draft）

- Windowsタスクの単発起動と受付プロセスの `--poll-until-terminal` を組み合わせる。60秒で次の受付に進むのは `no_candidate` のときだけ。終了境界は排他的で、消費と実行の直前に既存の期限を確認する。
- #338の固定操作、先行結果、Task Scheduler定義を照合する読み取り専用チェックを追加。プライベートCI用ゲートを維持する。実証は統合後の新しいexact planに対する本人承認待ち。

## 2026-11-30 — Issue受付からローカルCodex CLIを1回だけ起動する準備（Issue #338、PR #339、2026-12-03 マージ済み）

- 2026-11-27 本人方針決定（`#338`）と PR #339 独立 L2 レビュー指摘に基づき、実証対象を既存 ChatGPT 定額認証済み Codex CLI（`codex exec --sandbox read-only --ephemeral --ignore-user-config --ignore-rules`）へ切り替え、不要な Claude 固有コード・設定前提を除去した。
- 受付対象リポジトリの `private == true` 事前検証（Issue 取得前）、`codex login status` の終了コード 0 かつ `Logged in using ChatGPT` 検証（`stdout` / `stderr` 両ストリーム対応、非0終了コード・API key 拒否を維持）、既存 `capacity_collect` / `codex_capacity` / `provider_capacity` を再利用した 5時間枠・週間枠両枠・`resetsAt`・300秒鮮度・`ordinaryUsageAllowed`・枯渇・最低残量境界（`min_remaining_fraction` 一致時の浮動小数点丸め誤差を許容し 80.1% や 100% 枯渇・容量不明・追加課金禁止の fail-closed を維持）・追加課金禁止の fail-closed 検証、スロット消費直前の時刻再取得による `expires_at` 再検証、candidate 0件時も有効な `--preflight` / dry-run 事前確認、`/` 区切り Windows パス・UNC・`sk-` 系を含む伏せ字、`config` 不正時の `--log-file` 記録を追加した。
- 受付先非公開 repo（`oimus1976/agent-dispatch-inbox`）作成・タスク登録・1回実証・停止は未実施であり、具体値確定と1回の本人一括承認待ちである。あわせて既マージ済み `#340`（PR #341、実利用効果計測継続中）および `#335`（PR #337、AC-7 実利用実証完了によりクローズ）の表記を実態へ整合させた。

## 2026-11-29 — Draft PRの有界followと停止通知（Issue #340、PR #341 マージ済み、実利用効果計測中）

- `advance-pr --follow` はexact HEADでCI・レビュー完了を有界に待ち、既存の操作許可と容量判定を通った要求だけを送る。修正要求後は #200 の人間による確認へ渡す。Readyとmergeは人間が行う。
- follow、単発apply、reconcileでPR単位のローカルロックを共有する。競合した起動は実行中の結果ファイルを保全する。停止結果は原子的に保存し、任意の通知は保存後に一度だけ有界で実行する。起動・再読手順は [runbook](docs/operations/advance-pr.md) に記載。
- PR #341のレビュー対応として、follow中のCodex容量観測には既存の子プロセス終了処理に必要な時間を確保する。残り時間が足りない場合は観測を起動せず、時間切れで停止する。コード統合は 2026-11-29 に `main` へマージ済み（実利用効果の確認は Issue #340 で継続中）。

## 2026-11-26 — 6段階ロードマップ採用（Issue #336）と `advance-pr` の live Codex 容量接続（Issue #335、PR #337 マージ済み・AC-7完了）

- **6段階開発ロードマップと評価指標の採用（[Issue #336](https://github.com/oimus1976/agent-controller/issues/336)）:** 2026-11-25 の本人指示により、実利用フェーズの6段階ロードマップを開発優先順位の正本として採用し、`PROJECT_STATUS.md` に反映（旧 [#55](https://github.com/oimus1976/agent-controller/issues/55) の優先順位表は履歴として保全）。評価基準として全体所要時間、実装・CI・レビュー/修正・**人間判断待ち時間**の内訳、人間介在回数、AIクレジット・CI費用を記録対象とした（未測定項目は未測定と明記し、新規監視基盤や常駐監視は追加しない）。ADR #90 の human-final 規則・ADR #199 の独立 exact-head レビュー・各 workstream Issue の仕様/権限境界は変更しない。
- **`advance-pr` への live Codex 容量観測接続（[Issue #335](https://github.com/oimus1976/agent-controller/issues/335)、PR #337 マージ済み）:** `--codex-live-capacity`（および `--codex-command` / `--codex-timeout`）を明示 opt-in として追加。既存 `capacity_collect.read_codex_rate_limits_result`、`codex_capacity.parse_codex_rate_limits_capacity`、`provider_capacity.recommend_provider` を直接再利用し、ダッシュボード JSON 経由や policy ファイル書き換えを行わない。
- **遅延収集と fail-closed:** 既存 planner が `EXECUTABLE` かつ `additional_paid_usage_required: false` と確認できたレビュー／修正要求に限り収集する。`ordinaryUsageAllowed` の明示拒否（`false` -> `ORDINARY_USAGE_NOT_ALLOWED`）や `null`、`codex` バケットの `codex-five-hour` と `codex-weekly` 両枠の枯渇・枠欠落・曖昧（複数バケットや未分類窓など）・取得失敗・`UNKNOWN`・期限切れ／`resetsAt` 欠落または到達では `WAIT_CAPACITY` で停止し、手動 `capacity` や追加課金への暗黙 fallback を行わない（L2 レビュー指摘対応）。
- **独立観測・最終ゲート鮮度・既存境界の維持:** dry-run と `--apply` は独立して観測し、`execute_codex_review_request` / `execute_codex_remediation_request` の投稿直前ゲートでも executor 読込済み最新 policy との整合性（`additional_paid_usage_required: false` を含む）・300 秒鮮度・reset 未到達を再検証する。従来の手動 policy 方式（任意 `reset_at` および `--codex-bin` 互換を含む）・1回最大1要求・exact-head・指摘集合ハッシュ・重複防止・手順書（[advance-pr.md](docs/operations/advance-pr.md)）を維持。AC-7（実利用での手動容量転記削減）は PR #339 実利用にて手動転記 0回を確認し、2026-11-30 に Issue #335 を `completed` でクローズした。

## 2026-11-18 — Windows AI Usage refresh preview (Issue #333, unmerged)

- Prepare changes from actual quota observations, preserve unavailable provider data with its original observation time, and run dashboard validation before any publication.
- Stage an opt-in data-only publication and public-key SFTP path for review. The production scheduler and separate approval boundary remain pending.
- Publish the dashboard index by staged upload plus server-side rename, never by overwriting the live file, so an interrupted transfer cannot truncate the production page (PR #334 review remediation).

## 2026-11-17 — Draft PRを1操作進める入口（Issue #215, Draft / unmerged）

- `advance-pr` が最新HEADのCI・canonicalレビュー証拠を読み、CI待ち、レビュー／修正要求、タスク観測・適用待ち、HEAD変更、容量不足、Ready判断待ちをJSONで区別する。既存planner/executorを再利用し、`--apply` でも1回最大1要求。Ready/mergeは人間の操作。
- 同一source-head要求markerで重複を抑止。修正には現HEADの意味的スコープ確認と有限予算が必要。容量は既存policyに5分の鮮度制限を適用し、不明・期限切れ・追加課金が必要な経路では停止する。
- スコープ確認をHEADと指摘集合SHA256へ結び、同一HEADでも指摘編集後には再確認する。既存executorの最終確認で照合し、P1確認後にP3へ変わった指摘へ要求する再現経路を防ぐ。
- Cloud Codexのタスク完了／Update branch可否は自動取得できない。UI観測を任意入力し、未確認と適用待ちを区別する。新HEADで以前のCI・レビューを再利用しない。回帰テストと[単一入口の手順](docs/operations/advance-pr.md)を追加。

## 2026-11-16 — Phase 6 ACL lock is proven by read-back (Issue #327, Draft / unmerged)

- #216 の Phase 6 実行（pilot `ed95e72a61b9f31b`、昇格コンソール）で、`icacls <generation> /remove:g <target> /T /C` が 181 件でアクセス拒否となったが、icacls は exit 0 を返し、候補はそのまま進んだ（fail-open）。直前の `/grant:r … (OI)(CI) /T` がファイルを空の保護 DACL にし、所有者が `ac-runner` のファイル（Phase 5 の runner ログ、`run-helper.cmd` など）に対して昇格 broker が WRITE_DAC を失ったため。Phase 4（#265）と同じ原因。ホストの icacls 出力は日本語なので、出力の件数行で判定する方法は採らない。
- ACL の固定方法を Phase 4 と同じにした：generation root だけを保護して SYSTEM / Administrators に継承付きのフル制御を与え、配下は `icacls <generation>\* /reset /T /C` で root からの継承だけに戻す。runner 停止の前と後（削除・登録解除・generation 退避の前）の 2 回行う。
- icacls の exit code を信用せず、generation 配下の全要素を `Get-Acl` で読み戻す。root は保護され SYSTEM / Administrators の明示 `OI`+`CI` フル制御だけ、配下は保護されず両者の継承エントリだけであること。列挙・読取できない要素、対象 ID を含むそれ以外の主体、拒否エントリがあれば、runner 停止・登録解除・generation 退避の前に止まる。
- 実 Windows 回帰（CI の昇格環境、使い捨ての対象アカウント）を追加：#216 と同じ形の対象所有ツリーは通り対象 ACE が残らないこと、昇格 broker が再設定も読取もできない要素があると止まること。
- 独立レビュー MAJOR-1 への対応：既存のリンクをたどらない reparse point 走査を ACL 固定ブロックの先頭に移し、runner 停止の前と後の 2 回とも、最初の昇格 `icacls` より前に generation 全体を走査する（`icacls /T` は junction をたどるため）。回帰として、generation 内に外部の兄弟ディレクトリへ向く junction を置くと停止し、外部 sentinel の ACL・内容、generation root の ACL が変わらないことを実 Windows（昇格）で確認する。走査から `icacls` までの間に runner がリンクを作る競合（TOCTOU）は残存リスクであり、原子的に防ぐことは証明していない。
- 運用メモ `docs/operations/private-ci-pilot-invocation.md` に、pilot スクリプトはリポジトリ root から `python -m scripts.<module>` で起動することを明記した（ファイルパス起動は `ModuleNotFoundError: agent_controller`）。
- Phase 6/7 の全体設計、承認・消費の境界、#216 の記録（1 ジョブ成功・Phase 6 `NOT_PASS`・手動復旧・Phase 7 読み取り PASS）は変更しない。マージは実機の Phase 6 を承認しない。

## 2026-11-16 — Phase 6 handles auto-deregistered ephemeral runners (#229, Draft / unmerged)

- #216 の private-CI pilot では、Phase 5 が成功した one-job / `--ephemeral` runner が GitHub 側で自動登録解除される。その通常経路で Phase 6 候補が runner 0 件を拒否していたため、当該 STOP を解除する。
- 正規の Phase 5 PASS 証拠から生成した Phase 6 plan に限り、リモートの一致 runner が 0 件なら DELETE だけを省略する。1 件ある場合は従来どおり ID・名前・ラベル・busy の一致を検証して必要な削除を実施する。複数・曖昧な一致、読取異常、未終了の Actions run は BLOCKED のまま。
- 既存の generation / target-process / service / scheduled-task / reparse / ACL / 事後 runner 確認と、一回限りの本人承認境界は変更しない。新規の Phase 6/7 CLI、持続する承認消費、失敗時 cleanup 手順は #229 の別作業として残る。
- 回帰テストは生成される PowerShell 候補の 0 件経路と DELETE 条件、重複・ID ずれ・事後残存の停止条件を固定する。実機 cleanup、freeze、workflow dispatch、runner 登録は行わない。

## 2026-11-14 — Session Manager trust in archive quiescence (Issue #322, Draft / unmerged)

- #216 の旧証拠アーカイブで、本人承認の 1 回限りの apply（plan `ab5e8f91…`、NordVPN の Malware scanner OFF・アプリ終了の条件下）が、最初の外部ハンドル走査で `uninspectable external mutation handle: pid=<smss>` により `BLOCKED` となった。アーカイブへの効果はなく、証拠・ACL は変わっていないことを読み取りで確認した。
- `smss.exe`（ブート時のセッションマネージャー）は WinTcb で保護された TCB プロセスで、起動中ずっと書き込み可能な File ハンドルを持つ。保護プロセスのハンドルは検査できないため、従来の実装では PID 4 以外は必ず止まり、実ホストでは通らない構造だった（#263 の PID 4 と同じ理由）。
- `_require_no_external_mutation_handles` で、検査不能な候補を信頼する条件を、PID 4 に加えて「本物のセッションマネージャー」にも広げた。条件は次のすべて：画像パスが信頼済みシステムディレクトリの `smss.exe`、親 PID 4、セッション 0、署名者 WinTcb の保護レベル（WinTcb-Light または WinTcb。windows-latest の実 smss は WinTcb-Light だった。`PROCESS_QUERY_LIMITED_INFORMATION` だけで照会し、失敗は信頼しない）、その Object の保持者がそのプロセスだけ、#263 と同じ新しい SMB 公開チェックで証拠ルートが非特殊共有から到達できないこと。
- それ以外（ほかの保護プロセス、セッションごとの子 smss、受け渡されたハンドル、複製できないハンドル、SMB 公開を否定できない場合）は従来どおり止まる。NordVPN などのアプリ個別の許可は追加していない（#294 の範囲）。
- 実 Windows 回帰（ランナーの実 smss と PID 4 のハンドルを対象にする）、実 smss の身元証明、身元・排他性・SMB の単体テストを追加した。修正前の head（`373c070`）では、ランナーの実 smss（書き込み可能な File 候補 9 件）で `uninspectable … pid=<smss>` となり失敗することを CI で確認した。
- アーカイブの対象・承認と消費・ソースとハッシュの束縛・UAC 転送・トランザクション順序は変更していない。マージは archive apply を承認しない。マージ後は main 同期 → 新しい plan → plan 確認 → 新しい 1 回限りの本人承認が必要。Ready / merge は人間が行う。

---

## 2026-11-12 — #316 one-shot diagnosability (Issue #318, Draft / unmerged)

- 2026-11-11 の本人実行は資格情報ダイアログの 0.3 秒後に `TARGET_START_FAILED` で `BLOCKED` となり、読み取り専用の診断で対象パスワードの期限切れが原因と判明した。ログオンを消費せずにこれを検出・記録できるようにした。
- 読み取り専用の状態スクリプトが `password_expired`（ADSI `PasswordExpired`、`UF_PASSWORD_EXPIRED`、`PasswordExpires` と現在時刻の比較。同一 SID の ADSI エントリに限る）を返す。証明できない場合は `null`。事前確認は `false` のときだけ通過し、`true` / `null` は資格情報ダイアログと一切の効果の前に `BLOCKED` で停止する（`--preflight-only` でも同様）。この項目は idle 判定と baseline / poststate の比較には含めない。
- ホールド子プロセスは対象の起動失敗時に、例外連鎖中の `Win32Exception.NativeErrorCode`（整数）だけを `start_error_code` として報告し、`TargetProfileHold.outcome` 経由でトランスクリプトに残す。例外メッセージやパスワード由来の値は記録しない。
- 厳格なコレクター、freeze、evidence v3、PASS 不変条件、昇格要件は変更していない。マージは `main` を動かし、待機中の pilot freeze を無効にするため、Ready / merge の時期は本人が決める。

---

## 2026-11-12 — Phase 3 config.cmd launch independent of NoDefaultCurrentDirectoryInExePath (Issue #320, Draft / unmerged)

- #216 の Phase 3 runner 登録 apply が、runner root に `config.cmd` が存在するにもかかわらず子プロセスの stderr `'config.cmd' is not recognized ...` で失敗した。起動シェルのプロセス環境に `NoDefaultCurrentDirectoryInExePath=1` があり、cmd.exe が裸のコマンド名をカレントディレクトリから探さなかったことが原因である。
- `WindowsEphemeralRegistrationRuntime.run_registration` の argv を `config.cmd` から `.\config.cmd` に変えた（cwd は runner root のまま）。レビュー済み candidate の記載（`.\config.cmd`）と実装が一致するようになった。
- 実 cmd.exe と既定のコマンドランナーで、その変数を設定した状態から `config.cmd` を起動する Windows 回帰テストを追加し、`windows-junction` CI ジョブに 1 ステップ追加した。修正前のコードでは失敗し、修正後に通ることを確認した。
- 子プロセス環境の削除・書き換え、plan / evidence スキーマ、RUNNER_* ピン、candidate / spec の文言（attested digest）は変更していない。Phase 5 の `run.cmd` 起動（対象ユーザーとして CreateProcessWithLogonW、環境ブロックを渡さない）は、ブローカーの環境を引き継がないと判断して変更していない。
- 実 runner 登録、トークン取得、GitHub への接続、dispatch などの live effect は行っていない。Ready / merge は人間が行う。

---

## 2026-11-11 — One-shot Phase 0 with target-profile hold (Issue #316, Draft / unmerged)

- #216 の Phase 0 は対象 `ac-runner` の SID ハイブが読み込まれている間しか通らない。#305 診断スーパーバイザーとの接続（A）、手動 `runas`（C）と比較し、本人が起動する一回限りのコマンド（B）を採用した。#305 の別個の診断実行・Decision A/B・UTC 時間枠は主経路から外した。
- `scripts/collect_private_ci_phase0_with_target_hold.py` が、読み取り専用の事前確認 → Windows 資格情報ダイアログ（人間が入力）→ 固定の非管理者ターゲット子プロセスによるプロファイル保持 → 既存の厳格な Phase 0 v3 収集（メモリ内に保留）→ 解放 → 保持ハンドルでの終了確認と独立した事後状態確認 → 排他書き込み、の順で実行する。canonical `PHASE0_PASS` は事後確認が成功した後にしか書かれない。
- 復元を証明できない場合は `STOP_PARTIAL_PROFILE_STATE` で停止し、再試行・アンロード・修復は行わない。コレクター、freeze、evidence v3、#305 の成果物、#195 の汎用ゲートは変更していない。
- #195 の AST 認証はこの起動形を扱えないため `PASS_TO_OPERATOR` ではない。実行には、マージ後の正確な commit に対する本人の一回限りの承認（#195 例外を含む）が必要。期限切れの #305 Decision B は再利用しない。
- 独立レビュー（L2・別モデル）で、非昇格（UAC フィルター済みトークン）のブローカーは他ユーザーの読み込み済みハイブを開けない見込みであることが判明した（実機の読み取り専用観測: `S-1-5-19` / `S-1-5-20` は拒否）。Phase 0 v3 と #305 に共通する前提であり、このままの実機実行は誤 PASS にはならないが `BLOCKED` で終わる可能性が高い。本人の判断（2026-11-11）により、この読み取り専用収集に限りブローカーアカウントの昇格コンソールから一回実行する方式とした。コレクターと証拠の意味は変えず、非昇格での起動は資格情報ダイアログの前に効果なしで停止する。昇格トークンで対象ハイブを読めることも実機では未測定である。
- テストは二重化した境界と実 PowerShell 5.1 での構文解析・フレーム通信・子プロセスのリースを検証する。実ターゲットのログオン、資格情報、freeze、canonical 書き込み、runner 登録、dispatch は行っていない。Ready / merge は人間が行う。

---

## 2026-10-22 — Exact owner-present #305 handoff (Issue #310, Draft / unmerged)

- Added a deterministic prospective NON_EXECUTABLE proposal-to-live-schema assembler and a narrowly scoped Windows PowerShell 5.1 human entry. A new direct-human B must pin packet/plan/code bytes, invocation and fixed window; true flags and historical GitHub prose confer no authority.
- Added pre-prompt and post-input authority/native/hash/time gates, retained input locks, one fixed-operation exclusive no-retry claim, human-only secure credential entry and conservative independent diagnostic postread. Existing #305 candidate/template/renderer and Controller/Phase0 logic are unchanged.
- Added portable and native synthetic tests, concurrent disposable claim tests and Windows CI coverage. Fixtures do not prove loaded-hive access or restoration. Original A remains unused; expired B is not reusable. No real diagnostic/credential/profile/runner/dispatch action; Ready/merge remain human-final.
- Independent review remediation pins unchanged A scope independently of supplied baseline and attempts bounded readback on every invoked outcome, retaining partial evidence.
- Owner design approval #6339925221 replaces universal process-owner interrogation with bounded metadata discovery and owner queries only for operation-related candidates. Unqueried unrelated ownership is counted as non-exhaustive visibility, never host quiescence. Target-state/relevant-owner uncertainty, unknown exit and restoration still stop. Synthetic PS5.1 regressions cover selection, 139 unqueried owners, target/runner activity, ambiguity and retained observations; native metadata feasibility remains a human gate. Original A/candidate/scope bytes and effects are unchanged.

---

## 2026-10-14 — Required PR review-thread resolution before merge (docs-only Draft)

- A real branch-protection rejection on [PR #308](https://github.com/oimus1976/agent-controller/pull/308) showed that a fixed old-head Codex P2 could remain `is_resolved=false` and block merging even after current-head CI PASS and review CLEAN. Explicit human-authorized Resolve, followed by complete thread readback, cleared the gate; PR #308 was human-merged at `ef867228f6fa36922327592e32e0565216a2fc55`.
- Workers must re-read **all** inline review threads, including outdated threads, require each `is_resolved=true` before recommending merge, and report unresolved links instead of inferring readiness from green checks or `mergeable=true`. Human controls review-state mutations and merge. Standing rule is in `docs/governance/rules.md` §4.

---

## 2026-10-14 — Verified checkpoint advisory resume (#307, PR #308 merged)

- Added a bounded read-only resume classifier using existing task/workstream and trusted human approval validation contracts. Externally verified completed outcomes and unchanged scope decisions remain planning context; fresh facts, scope drift, revocation, expiry and partial effects determine the first actionable stage with structured reasons.
- The plan cannot grant execution authority or reuse a spent attempt. Effect-bearing retries require a fresh human action, and stale completed mutations only request read-only rechecking. Synthetic restart/isolation and decision fixtures plus existing one-shot regressions run in deterministic Linux/Windows CI. No live adapter, database, ledger, issuer, or executor is added; Ready/merge remain human-final.

---

## 2026-10-11 — One-off target-context profile-load probe (Issue #305, Draft / unmerged)

- Added a review-only PowerShell 5.1 diagnostic using the supported credential/profile-loading target creation shape and unchanged strict broker Phase 0 policy reader. Fixed channels, lease/release, retained process handles, deadlines and independent poststate observation prevent a diagnostic result from becoming canonical Phase 0 evidence. Unknown startup/cleanup remains `STOP_PARTIAL_PROFILE_STATE`.
- Frozen LF/CRLF candidate hashes and a design plan have no live binding or decisions. Non-live fixtures mock target process/profile boundaries; no target credentials, real ac-runner process/profile load, freeze, canonical collection, runner registration or dispatch is performed. #195's general gate and #302 consumed authority are unchanged; the historical STOP branch is preserved. Human Ready/merge and separate exact-scope Decisions A/B remain required.

---

## 2026-10-08 — Phase 0 binds target Windows PowerShell Group Policy (Issue #303, Draft / unmerged)

- Canonical Phase 0 evidence v3 records MachinePolicy, the resolved target identity/SID's UserPolicy, and the effective policy with process-scoped Bypass. Unknown/unreadable policy, a substituted broker subject, or a Group Policy that prevents effective Bypass blocks Phase 0. Historical v2 evidence is not upgraded into fresh authority.
- The Windows PowerShell 5.1 collector strictly reads MachinePolicy from HKLM and UserPolicy only from the target's already-loaded SID hive; malformed registry values cannot be normalized to Undefined. An unloaded/inaccessible hive is a precise blocker; no hive loading, logon, registry write, or account/profile mutation is added. Existing fresh-freeze bindings and exclusive canonical output remain enforced.
- Fixture regressions execute the policy probe under Windows PowerShell 5.1 without real policy writes or target execution, and cover canonical bytes, historical shapes, freeze digest binding, and no-overwrite behavior. No fresh pilot freeze, registration, credential acquisition, dispatch, old-generation/profile/account cleanup, or #302 archive/authority change was performed. Independent review and human Ready/merge remain required.

---

## 2026-10-04 — Archive planner accepts canonical linked worktrees (Issue #300, Draft / unmerged)

- Source verification resolves ordinary `.git` directories and linked-worktree gitfiles within the trusted profile, rejecting malformed pointers, symlink/reparse paths, invalid common-directory topology, mismatched backlinks, and metadata drift during verification.
- Trusted Git/environment, clean-tree and fresh remote-main equality, canonical source-blob authentication, and strict CRLF materialization checks remain in place. This change grants no archive Apply or live pilot authority.

---

## 2026-10-02 — Phase 5 permits broker GitHub auth environment names (Issue #298, Draft / unmerged)

- The rendered Phase 5 broker gate permits `GH_TOKEN` and `GITHUB_TOKEN` for the broker's own authenticated GitHub CLI operations. Other forbidden broker authority names still fail closed.
- Target environment rejection, `gh_authenticated=false`, credential isolation, queue/readiness checks, exactly-one-dispatch and no-retry behavior are unchanged. This fix grants no live retry authority; #216 needs a fresh pilot identity/authority sequence after human merge.
- Focused PowerShell regressions execute the broker and target name gates with name-only fixtures; no token values are read or created.

---

## 2026-10-01 — Agent Controller North Star is restated as an end-to-end provider-neutral product path (Issue #292, Draft / unmerged)

Related: Issue #292; ADR #12; ADR #90; #55; #168; #178; #183; #200; #215; #216; #279

- Added `docs/NORTH_STAR.md` as a concise product compass connecting human intent, canonical task specification, task/risk/reasoning classification, provider/model eligibility, capacity/cost-aware routing, heterogeneous-agent execution, GitHub-authoritative evidence, CI, independent review, bounded remediation, and the final human gate.
- The document distinguishes current building blocks from designed-but-not-yet-composed capabilities and from future/not-yet-specified user experience. Natural-language intake, automatic provider/model fallback, and unattended end-to-end orchestration are explicitly not described as current behavior.
- Multi-agent intent remains specialization across heterogeneous providers under one control plane rather than provider-native state becoming Controller truth.
- Issue #216 is explicitly positioned as an execution-substrate milestone for one private/local CI channel, not as the Agent Controller product end-state.
- The personal/single-owner cost-effectiveness priority from #279 remains the decision filter. No production code, provider dispatch, routing implementation, TaskSpec implementation, authority expansion, or #216 behavior is changed by this documentation-only workstream.

---

## 2026-10-01 — Phase 5 waits for frozen runner readiness and cleans up pre-dispatch failures (Issue #277, Draft / unmerged)

Related: Issue #277, parent #216

- The rendered Windows candidate polls the exact frozen runner for online + idle readiness, with a 30-second deadline and at most 30 reads. Offline is the only retryable state; malformed/incomplete readback, binding/cardinality drift, busy state, listener exit, and timeout fail closed before dispatch.
- Once the listener child handle exists, pre-dispatch and unconfirmed-dispatch failures best-effort call that held child's `Kill()` and preserve the original error. No name-based process killing or new authority/effect family is introduced; dispatch is never retried.
- The newly authorized runner-read child uses only the trusted broker gh executable and the frozen read-only runners endpoint. It drains both pipes asynchronously within the remaining readiness budget; timeout or listener exit stops that exact read child before listener cleanup. AST guards admit only this launch/control shape and reject executable/endpoint/argument/identity changes and unrelated targets. Other gh calls and dispatch transport are unchanged.
- Windows PowerShell 5.1 execution regressions cover delayed readiness, timeout/cleanup, readback and local-owner failures, listener exit, immediate readiness, and cleanup failure. Existing AST/effect guards still apply.
- Ready/merge and live pilot continuation remain human-final. The consumed #216 identity cannot be reused.

---

## 2026-10-01 — Archive UAC transport growth headroom (#290 / #216, Draft / unmerged)

- WOBBUFFET planning at canonical main `923f8ca5cd1ab9759db400da32132c08da3ae666` was reported blocked at 31,719 argument characters. A RED regression using that bootstrap and a valid full supported inventory reproduced the ceiling failure at 32,147 characters (`safe_limit=30000`). Its deterministic placeholder plan is representative, not a copy of private host evidence.
- Transport the fixed ASCII decompression stub and gzip Base64 through a quoted `-Command`, avoiding the second UTF-16LE/Base64 expansion. Verify the compressed payload digest and then the exact reconstructed bootstrap SHA-256 before ScriptBlock creation/execution. Both representations stay in memory; mutable-checkout `-File` execution remains forbidden.
- Measured Windows production-shaped regression after the fix: 12,384 argument characters, leaving 17,616 below the unchanged 30,000 ceiling. A stricter regression budget of 15,000 makes future growth visible; the runtime still blocks oversized commands.
- Windows PowerShell 5.1 regressions cover exact byte reconstruction through `Start-Process` argument quoting, corrupted header/trailer, truncation, and reconstructed-source digest mismatch. Planning stays read-only with `NO_MUTATION_PERFORMED`; source/plan bindings, UAC elevation, trusted paths/runtime isolation, diagnostics, ACL/quiescence, archive and approval/consumption semantics remain unchanged.
- No archive apply, runner registration, workflow dispatch, or other live pilot action is authorized. Independent exact-head review precedes human Ready/merge; any later live retry needs fresh explicit authority.

---

## 2026-09-29 — Canonical review evidence becomes a code-level authority boundary（Issue #194, Draft / unmerged）

関連: Issue #194, Issue #199, PR #255

### Changed

- GitHub formal reviews、top-level comments、inline threads、reactions の取得完了状態を、exact PR head と結び付けた immutable canonical review snapshot にした。各surfaceの unreadable / malformed / truncated 相当と収集中のhead driftは、空の結果ではなく `UNCERTAIN` として保持する。
- `classify_pr` はcanonical snapshotなしに `REVIEW_READY` またはreview-absence由来の `IMPLEMENTATION_READY` を返さない。review-request planner、published-Draft composition、attention queueもcanonical evidenceを検証し、snapshotのhead bindingには40文字のGit SHAを必須にする。attention queueの `IMPLEMENTATION_READY` はcompleteかつcurrent-headの `ABSENT` を必須にして、任意のclassification文字列や部分的なraw API readから安全な次状態やReady/mergeのhuman actionを作らない。
- Jules review evidenceは、Controller-boundなfresh review operation、boolean `True` で確認したcompleteなsession/activity read、exact expected head、structured clean/finding result、実装operationとの独立性を別々に検証する。owner名義で転載したJules文面だけはadvisoryのまま。
- Codex review activityの `PENDING` / `BLOCKING` 判定もcurrent headだけに束縛し、GraphQLのbot login表現を正規化した。旧headのcomment/review/reaction、dismiss済みreview、人間起点threadへのbot replyはcurrent-head findingにならない。
- remediation plannerとmutation直前gateは同じcanonical snapshotを必須にし、raw review/threadの部分読みからremediationを認可しない。snapshotはCodex-origin blockerをprovider blockerと分けて保持し、`@codex address that feedback` はactionableなCodex blockerがある場合だけ許可する。reaction取得はcurrent-head marker付き `@codex review` commentだけに限定し、無関係なcomment数によるAPI call増幅を除いた。
- GraphQLがusableな `data` とtop-level `errors` を同時に返す部分応答は、thread/commentのどのpageでも取得完了とせずfail closedにした。serialized provider snapshotも、検証済みの別operation、既存のexact-head binding、conclusiveな `CLEAN` / `BLOCKING` verdictをcomplete evidenceとして示し、top-level verdictがproviderのclean/blocking verdictと矛盾しない場合だけconsumer boundaryを通る。

- Issue #282: a current-head Codex-rooted thread with a valid review ID missing from the same snapshot's formal reviews now preserves `INLINE_THREAD_REVIEW_NOT_IN_FORMAL_REVIEWS` and yields incomplete / `UNCERTAIN` evidence through the existing fail-closed builder, without extra API reads or retries.

- Issue #283: relevant current-head Codex thread resolution now requires a boolean `isResolved`; missing or non-boolean values preserve `INLINE_THREAD_RESOLUTION_MALFORMED` through the existing incomplete / `UNCERTAIN` path. Existing origin/head filtering and boolean resolution semantics remain unchanged.

- Issue #284: current-head review-request candidates require a positive integer comment ID (excluding booleans) before reaction lookup; missing/malformed IDs mark the reactions surface unavailable through the existing fail-closed path, while irrelevant comments remain excluded.

- Issue #285: the structured Jules review result requires a positive integer `reviewed_pr` matching the target PR; missing/malformed/mismatched PR identity fails closed through existing provider errors. Repository/head checks and canonical provider identity remain intact; generic `TaskBinding` is unchanged.

### Authority boundary

- Jules APIがbranch指定後の実checkout SHAを返さない制約を `CONTROLLER_PRE_DISPATCH_EXACT_HEAD` として明示し、provider-observed exact SHAと混同しない。欠落・stale・self-review・不完全paginationはfail closed。
- Ready / merge、Jules sessionの新規dispatch、provider publication、live/owner-machine effectは追加していない。

---

## 2026-09-29 — Personal-development cost-effectiveness and release speed become standing decision priorities (Issue #279)

Related: Issue #279, ADR #90

### Changed

- `AGENTS.md` now tells every worker to assume a personal, single-owner development context unless the owner says otherwise, and to treat cost-effectiveness and time to a usable release as the primary decision criteria.
- `docs/governance/rules.md` prefers minimum sufficient controls, existing supported paths, and concise human steps over speculative automation or organization-scale governance. New ceremony or control code must justify the recurring burden, realistic loss, or release blocker it removes against implementation and maintenance cost.
- `PROJECT_STATUS.md` records the policy as a standing decision.

### Preserved boundaries

- The priority does not relax human-final Ready/merge/release/deploy authority, credential and secret protection, destructive-action boundaries, consumed live-effect authority, or evidence integrity.
- This documentation-only change adds no provider dispatch, orchestration, automation, or approval mechanism.

---

## 2026-09-28 — The Phase 4 target probe checks gh without native stderr redirection, and is now executed under PS 5.1 in CI（Issue #273 / PR #274）

関連: Issue #273, Issue #216, Issue #265, Issue #270

### Background（WOBBUFFET実機, canonical main `21ec440a`）

- 2 回目の pilot identity `ac-pilot-0351dfe703139932` は、Phase 4 で失敗して退役した(Phase 4 の承認は消費済み)。#265 と #270 の修正は実機で機能した(資格情報の確認が変更より前、ACL の再設定と SDDL の読み戻しが成功、broker から読める)。
- 原因:target probe の `& $TrustedGhPath auth status --hostname github.com *> $null`。Windows PowerShell 5.1 では、`$ErrorActionPreference = 'Stop'` の状態でネイティブコマンドの stderr をリダイレクトすると、stderr の各行が終了エラー `NativeCommandError` になる。ac-runner の gh が出した正しい結果(未ログイン)で、probe が `$LASTEXITCODE` を読む前に自分で終了した。authority マーカーへの書き込み拒否の確認は、実機では一度も実行されていない。
- 既存の `test_private_ci_phase4_target_probe_windows.py` は構文解析と文字列の照合だけで、probe を実行していなかった。

### Changed

- `scripts/Invoke-PrivateCiPhase4TargetProbe.ps1`:gh の確認を、`ProcessStartInfo` + `[System.Diagnostics.Process]::Start` による起動に変えた。stdin・stdout・stderr はリダイレクトして非同期に読み、待機は 30 秒まで。exit 0、タイムアウト(子プロセスは Kill する)、起動の失敗は、いずれも fail-closed。完了して 0 以外で終わった場合だけ、未認証とみなす。result の schema は変えていない。Phase 5 の security probe も同じファイルを使うので、Phase 5 も同じ修正を受ける。
- 新しいテスト `tests/test_private_ci_phase4_target_probe_exec_windows.py`(Windows ジョブの最後のステップ。ジョブのタイムアウトは 10 分 → 15 分):
  - 追跡中の probe を、使い捨ての非管理者ローカルユーザーとして PS 5.1 で**実際に実行する**。gh は、コンパイルしたスタブ(未認証、認証済み、stderr にも出力する認証済み、応答しない)と、ランナーイメージにある本物の未認証 gh を使う。authority マーカーに書き込める場合は fail-closed になることも確かめる。
  - PS 5.1 の AST で、`scripts/*.ps1` のすべてと、生成した Phase 4/5/6 の candidate を調べ、ネイティブコマンドへの `2>`・`*>` のリダイレクトを拒否する静的ガード。既存の `Archive-PrivateCiBurnedEvidence.ps1`(#259)の 1 か所だけは、直前でローカルに `Continue` にしている間に限って許可する。

### Validation / authority boundary

- RED(`620bdd3`):未認証スタブと本物の gh の両方で、実機と同じ `NativeCommandError`(probe の 81 行目)になった。stderr にも出力する認証済みスタブと、書き込めるマーカーのケースは、誤った理由(同じ行)で失敗した。応答しない gh では probe が戻らなかった。静的ガードは probe の 81 行目を検出した。
- GREEN(`060b739`):同じテストがすべて成功。
- Phase 4/5 の spec と target probe のハッシュは変わる。この修正の merge は、Phase 4 の再試行を承認するものではない。次の試行は、merge 後の `main` から、まったく新しい identity freeze で始める。

---

## 2026-09-27 — Target children are launched with Process.Start so the non-elevated broker keeps the process handle（Issue #270 / PR #271）

関連: Issue #270, Issue #216, Issue #265, PR #267, PR #271

### Background（WOBBUFFET実機, canonical main `79cfd53e`）

- 昇格していない broker から `Start-Process -Credential` で target(ac-runner)の子プロセスを起動すると、PowerShell 5.1 は作成時のハンドルを持たない `Process` を返す(PID から作り直す)。`-Wait`、実行中の `HasExited`、`ExitCode` は、そのたびに target 所有のプロセスを `OpenProcess` し直し、アクセス拒否(5)になる。`Stop-Process -Id` も同じ理由で失敗する。
- 影響:#267 で追加した Phase 4 の資格情報確認は、正しいパスワードでも必ず失敗する(Phase 4 の承認を消費したうえで)。Phase 4 の target probe、Phase 5 の security probe と runner、`Test-PrivateCiTargetCredential.ps1` も同じ形だった。
- オーナーが実機で切り分けた(diag1〜4、#270)。.NET の `Process.Start`(`ProcessStartInfo` の `UserName`/`Domain`/`Password`)は作成時のハンドルを保持し、待機、終了コード、出力の取得が昇格なしで動くことを確認した。
- #265 の CI 回帰テストは、資格情報の確認ブロックを昇格した管理者のまま実行していたため、表面化しなかった。

### Changed（オーナー承認の設計 #270 comment 5852616248、方針 1。Codex レビュー後にオーナー承認の案 A で改訂）

- Phase 4 の資格情報確認と target probe、Phase 5 の security probe と runner を、`$<n> = [System.Diagnostics.Process]::Start((New-Object -TypeName System.Diagnostics.ProcessStartInfo -Property @{…}))` で起動するようにした。`ProcessStartInfo` は変数に入れずインラインで渡す(案 A:param の既定値、`-OutVariable`、Variable プロバイダーで差し替えられる変数を作らない)。タイムアウト時は、保持しているハンドルで `Kill()` する(`Stop-Process -Id` をやめた)。
  - probe の標準出力と標準エラーは .NET のパイプ(`ReadToEndAsync`)で読み、終了後に broker が従来と同じパスへ `Set-Content -Encoding UTF8` で書く。
  - Phase 5 の runner は、長時間動くのでパイプを使わない。`cmd.exe /d /s /c "run.cmd 1>"<stdout>" 2>"<stderr>""` で、target 自身が出力ファイルを書く。パスは Python 側で、`"%^&|<>!` と制御文字を含まないことを確かめる。probe の引数に埋め込む値も、`"` と制御文字を含まず、末尾が `\` でないことを確かめる。
  - broker が書く probe の出力は、新しい狭い効果の種類 `EVIDENCE_OUTPUT_WRITE` とした。Phase 4 と Phase 5 の許可リストに加えた。Phase 5 には `FILESYSTEM_WRITE_MUTATION`(`Copy-Item` も含む)を与えない(案 A:途中の head `53b4c5e` で一時的に Phase 5 へ加えていた退行を戻した)。
- operator-step AST gate に、決まった形だけを許可として加えた。起動名は `BridgeChild`、`BridgeSecurityProbeChild`、`BridgeCredentialCheck` に限る。
  - ルートでの `$<n> = [System.Diagnostics.Process]::Start((New-Object …))`(PROCESS_LAUNCH)。インラインの `ProcessStartInfo` は、起動名と形ごとにキーの集合が**完全に一致**し(資格情報確認 8、probe 11、Phase 5 runner 9)、値も固定する:`FileName`・`Arguments`・`WorkingDirectory` は形ごとの値(資格情報確認は `$BridgeCredentialCheckPath`/`$BridgeCredentialCheckDirectory`、Phase 4 probe は `'powershell.exe'`/`$BridgeTargetProbeArguments`/`$BridgeRunnerRoot`、Phase 5 security probe は `'powershell.exe'`/`$BridgeSecurityProbeArguments`/`$BridgeRunnerRoot`、runner は `'cmd.exe'`/上記の形の文字列定数/`$BridgeRunnerRoot`)、`Password` は `$BridgeTargetCredential.Password`、`UserName`/`Domain` は空でない文字列定数、`UseShellExecute = $false`、`CreateNoWindow = $true`、Redirect* は `$true`、`LoadUserProfile` は資格情報確認だけ `$false`(Codex P1 × 2)。
  - `$<n>.Kill()`(PROCESS_CONTROL)、`$<n>.StandardOutput/StandardError.ReadToEndAsync()` と `$<n>.WaitForExit()`(読み取り)。
  - 起動名は、検証済みのルートの起動でちょうど 1 回だけ束縛されなければならない。別の代入、スコープ付きの代入、param(関数の param を含む)、foreach、変数を束縛する共通パラメーター(`-OutVariable`/`-ErrorVariable`/`-WarningVariable`/`-InformationVariable`/`-PipelineVariable`、別名・省略形・`+` 付き・計算した値を含む)は `DYNAMIC_OR_UNKNOWN_COMMAND` にする(Codex P1)。
  - `Set-Content -LiteralPath $Bridge…Std(out|err)Path -Value $Bridge…Std(out|err)Text -Encoding UTF8`(EVIDENCE_OUTPUT_WRITE)。
  - 上記以外のメソッド呼び出し、`New-Object`、`Set-Content` は、従来どおり `DYNAMIC_OR_UNKNOWN_COMMAND`。
  - 子プロセスの終了コードとハートビートの証明は、`Start-Process -PassThru` に加えて、この `Process::Start` の形も受け付ける。
- `Start-Process` に `-Credential`(省略形と別名 `-RunAs`、スプラッティングを含む)を付けると、gate は `START_PROCESS_CREDENTIAL_REJECTED` を出す。Python 側は、spec の許可リストにかかわらず `AST_START_PROCESS_CREDENTIAL_REJECTED` で止める。
- `scripts/Test-PrivateCiTargetCredential.ps1` も同じ .NET の形にした(gate の対象外)。失敗時は `reason=win32_<コード>` とメッセージを出す。ログオン後に whoami の出力が期待した identity と一致することも確かめる。

### Validation / authority boundary

- RED(commit `a6067ec`):CI の Windows ランナーで、非管理者の broker として実行した資格情報確認ブロックが実機と同じ `Start-Process : Access is denied`(Win32Exception)で失敗し、オペレーター用スクリプトも正しいパスワードを `TARGET_CREDENTIAL_INVALID` と判定した。従来の `-Wait` の形が broker では native 5 になることを、特性テストとして固定した。gate の許可形はすべて `DYNAMIC_OR_UNKNOWN_COMMAND` になり、`Start-Process -Credential` は拒否されなかった。
- GREEN:資格情報確認ブロック、Phase 4 の probe 起動ブロック(新しい区切りコメント `phase4-target-launch`)、オペレーター用スクリプトを、非管理者の broker として実行する。終了コードと出力が読めること、非 0 の終了で止まること、タイムアウト時に probe が `Kill()` で終了することを確かめる。
- gate の役割:gate は効果の種類を分類する多層防御の一層であり、実行内容や identity の完全性は保証しない(引数を見ない `Start-Process` も PROCESS_LAUNCH になる)。完全性は、Python 側の candidate の正規形との完全一致の照合(Phase 4 plan と runtime、Phase 5 runtime)が担う。Variable プロバイダー経由の変数の差し替え(`Copy-Item`/`New-Item` と `variable:`)と、`using assembly`/`using module` は gate では検出できず、別 Issue で扱う。
- Codex round 1(`ea13afd`)の P1(キーの部分集合)は RED `b798aad` → GREEN `53b4c5e`。round 2(`53b4c5e`)の P1 × 2(start info 変数の差し替え、値の差し替え)と、敵対的見直しで見つけた Phase 5 の許可範囲の退行は、RED `c9911ac` → 案 A で修正。
- Phase 6 の `Stop-Process -Id $BridgeRunnerProcessId` は対象外(Phase 6 が昇格して動くかどうかの確認は別途)。
- この修正の merge は、Phase 4 の再試行を承認するものではない。次の試行は、merge 後の `main` から、まったく新しい identity freeze で始める。

## 2026-09-27 — Phase 4 ACL preparation keeps broker access with a verified read-back, and validates the target credential before any mutation（Issue #265 / PR #267）

関連: Issue #265, Issue #216, PR #267

### Background（WOBBUFFET実機, canonical main `9ef5ebf7`）

- 新しい pilot identity `ac-pilot-4370190227c56b37` は、freeze、Phase 0、登録(runner id 24)、registration handoff まで通った。Phase 4 の apply は承認を消費した(consumption `9b188769…`)が、candidate が exit 1 で終了し、Phase 4 の result は作られなかった。この identity は手作業で退役させた(ランナーの登録解除、世代ディレクトリの削除、スロットの退避)。
- candidate の不具合は 2 つ。
  1. 昇格していない broker が `icacls … /inheritance:r /grant:r … /T /C` を実行すると、root 自体は処理できるが、その時点で broker 自身のアクセス権がなくなり、`runner\*` への再帰がアクセス拒否で失敗した。それでも icacls は **exit 0** を返したため、`$LASTEXITCODE` のチェックでは検出できなかった(fail-open)。
  2. 資格情報の確認が、承認の消費と ACL の変更の後にしか行われなかった。そのため、ac-runner のパスワードを打ち間違えると、承認が失われ、ACL も書き換わったまま残る。
- さらに、Phase 4 の ACL には broker が含まれていなかった。Phase 4 apply は probe の出力を読み戻し、Phase 5 は runner の出力ファイルを作って読むが、どちらも昇格していない broker が runner ツリーの中で行う。つまり、パスワードが正しくても後続の処理で必ず失敗する設計だった。CI の Windows ランナーは昇格した管理者で動くので、Administrators のフルコントロールに隠れて表面化しなかった。

### Changed

- ACL の準備で、broker 自身の SID に Modify(継承あり)を付与するようにした。SID は `whoami.exe /user` から取得し、名前が binding の broker identity と一致することを確かめる。ACL は SYSTEM と Administrators がフルコントロール、broker と target が Modify になる。
- ACL の付け方を変えた。`/grant:r … (OI)(CI) … /T` で全要素に同じ許可を付けるのをやめ、root だけを保護して 4 者を継承付きで許可し、配下は `icacls <root>\* /reset /T` で「root から継承するだけ」に戻す。CI で確かめたところ、従来の再帰付与は、継承フラグを付けられないファイルを「処理成功」と報告しながら、エントリのない保護 DACL(`D:PAI`)にしていた。
- icacls の exit code を信用せず、runner ツリーの全要素について `Get-Acl` の SDDL を読み戻して検証する。root は保護され、エントリはすべて明示の `OI`+`CI` であること。配下は保護されておらず、エントリはすべて root から継承したもの(フォルダは `OI`+`CI`+`ID`、ファイルは `ID`)であること。継承専用(`IO`)のエントリはどこにあっても失敗にする(Codex P1 の指摘:`/reset` が黙って失敗したフォルダに、明示エントリと継承専用の Everyone が残っていても通ってしまっていた)。失敗時は、その要素の SDDL をメッセージに含める。root は継承が保護されていること、各要素について、許可エントリだけで上記 4 者がちょうどその権限を持ち、それ以外の主体がいないこと。列挙できない要素があれば、その時点で止まる。
- `Get-Credential` の直後、probe のコピーと ACL の変更より前に、`whoami.exe` を target として `Start-Process -Credential -Wait` で起動し、ログオンできることを確かめる。出力ファイルは作らない。
- 承認を発行する前にオペレーターが実行する `scripts/Test-PrivateCiTargetCredential.ps1` を追加した。承認は消費せず、ファイルも書かない。Phase 4 の証跡としては扱わない。
- operator-step AST gate の読み取り専用コマンドの許可リストに `Get-Acl` を加えた(`Set-Acl` は従来どおり `ACL_MUTATION` として扱う)。gate はメソッド呼び出しを未知の効果として扱うため、candidate はメソッドを使わず、演算子だけで SDDL を解析する。

### Validation / authority boundary

- RED→GREEN:使い捨ての非管理者 broker と target のローカルアカウントを CI の中で作成・削除し、レンダリングされた ACL ブロックをその broker として実行する Windows 回帰テストを追加した。RED commit `93a8ebc` / `00ded5d` では、実機と同じ 2 つの現象が annotation に出た。broker が ACL ブロックの後に `config.cmd` を読めない(`Access … is denied`)ことと、ロックしたサブツリーがあると `Failed processing 2 files` でも exit 0 でブロックが完了してしまうこと。
- 資格情報の確認ブロックについて、誤ったパスワードでは止まり、正しいパスワードでは通ることを確かめた。オペレーター用スクリプトについても、valid と invalid を正しく判定することを確かめた。Linux の契約テストでは、資格情報の確認が probe のコピーと ACL の変更より前にあることを確かめる。
- 既存の Phase 4 隔離検査(target probe の 6 項目)と、効果の分類(ACL_MUTATION、FILESYSTEM_WRITE_MUTATION、PROCESS_CONTROL、PROCESS_LAUNCH)は変えていない。
- この修正の merge は、Phase 4 の再試行を承認するものではない。次の試行は、merge 後の `main` から、まったく新しい identity freeze で始める。

## 2026-09-26 — Archive quiescence trusts System (PID 4) handles only without SMB exposure（Issue #263 / PR #264）

関連: Issue #263, Issue #216, Issue #261, PR #262, PR #264

### Background（WOBBUFFET実機, canonical main `b261ecb1`）

- #262後のread-onlyのpre-mutation probe（script SHA-256 `febbec55…6af3b2a5`）はPASSした。新しいplan `e3de750c…eb8045` を独立に検証したうえで、ownerの明示的承認（UACコマンド SHA-256 `ca683d7b…0f6ddf5`、1回のみ）でapplyした。archiveの効果はゼロ。承認は消費済みで、再利用しない。
- #259の診断記録で、#262によってWindows Searchのボリュームハンドルは通過したことを確認した。そのうえで、`uninspectable external mutation handle: pid=4 live_pids=4` でfail-closedしていた。
- pid 4はSystemプロセス。ページファイルやレジストリハイブなどのカーネルのファイルハンドルを、書き込み系権限付きで常に保持しており、brokerからは複製して調べられない。従来の設計では、実機のWindowsではarchiveが一度も通らない。CIの回帰テストはpid 4を意図的に除外していたため、実機で初めて表面化した。

### Changed（owner決定：選択肢1）

- 調べられない（uninspectable）候補を除外するのは、次の条件をすべて満たす場合だけにした。
  - 元のPIDが4で、そのObjectを保持しているliveなPIDが `{4}` だけであること。この排他性は、アクセス権を問わずすべての保持者で判定する（読み取り専用で他プロセスが保持していても信頼しない）。
  - その場で行う `NetShareEnum`（level 2）の結果で、エビデンスルートそのもの、またはその祖先をパスに持つ「管理用ではない」ディスク共有が1つもないことを証明できること。パスは生の形と解決後の形の両方で比べ、対象となる共有のパスが解決できない場合はfail-closedする。
- カーネルとドライバーは、管理者と同じく信頼の基盤（TCB）に含まれる。ただし、SMBサーバーはリモートのクライアントに代わってSystemプロセス内でファイルを開く。そのため、SMB共有でエビデンスルートに届く場合は信頼しない。管理用の特殊共有（`C$`、`ADMIN$` など）は管理者しか使えないので、信頼する側に含める。
- SMBサーバーが停止している（`NERR_ServerNotStarted`）場合は、公開なしとみなす。それ以外の列挙エラーはfail-closedする。
- pid 4以外のuninspectable、保護プロセス、複製できないハンドル、他プロセスへ引き渡されたハンドルは、従来どおりfail-closedする。

### Validation / authority boundary

- RED→GREEN：自プロセスとpid 4の実際のハンドルだけを対象に、実物の静止確認を実行するWindows回帰テストを追加した。このテストは、pid 4が書き込み系のファイルハンドルを実際に持っていることを先に確かめる。RED commit `04f4c4f`（CI #1050）では、実機と同一のエラー（`pid=4 live_pids=4`）で失敗した。
- 既存のpid 4ガードテストは、新しい契約に合わせて「SMB公開がある場合は止まる」ことを確認する形に変えた。追加したテストは次のとおり：SMB公開なしなら通る、公開の有無が不明なら止まる、pid 4のObjectが他プロセスにも渡っていれば止まる、pid 4以外は止まる、実際の共有列挙が動く。パスと共有の判定はLinuxでも走るテストで確認する。
- 修正後の最初のCI（#1051）は、既存テスト `test_query_only_protected_process_candidate_blocks` がpid 4を「保護プロセス一般」の代表として使っていたため失敗した。このテストの意図を保つため、pidをSystem以外に変えた。CI #1052（`e186494`）でunittest・windows-junctionともsuccessになった。
- Codexの独立review（exact head）で3件の指摘を受け、すべて対応した。
  - P1：共有パスの解決に失敗すると、生のパスだけで判定を続けていた。対象となる共有ではfail-closedにした（修正前の実装で失敗する回帰テストを追加）。
  - P2：Windowsのテストが、`%TEMP%` が共有されていない環境を前提にしていた。ホストの共有から期待値を導く形にし、公開されている場合は実機のpid 4テストをスキップするようにした。
  - P1：pid 4の排他性の判定が、書き込み系権限でフィルタした保持者だけを見ていた。全保持者で判定するようにした（読み取り専用の共同保持者がいれば止まる回帰テストを追加）。
  - 対応後の `a95339c` でCodexは「Didn't find any major issues」。
- WOBBUFFETでのarchive plan/applyを承認するものではない。merge後は、canonical mainへの同期 → read-onlyのpre-mutation probe → 新しいplan → 独立したplanのreview → 人間による新たな明示的承認、の順。消費済みのplan `0eef230d…`、`89ca4496…`、`7f8df70b…`、`e3de750c…` は再利用しない。Ready / merge は ADR #90 により human-final。

## 2026-09-26 — Archive quiescence classifies external volume-open handles by proof（Issue #261 / PR #262）

関連: Issue #261, Issue #216, Issue #259, PR #260, PR #262

### Background（WOBBUFFET実機, canonical main `9b13edab`）

- #260後のread-onlyのpre-mutation probe（script SHA-256 `2f9f1471…557568`）はPASSした。新しいplan `7f8df70b…225b35` を独立に検証したうえで、ownerの明示的承認（UACコマンド SHA-256 `f134d2c4…70b3a19c`、1回のみ）でapplyした。archiveの効果はゼロ。承認は消費済みで、再利用しない。
- #259の診断記録（`stage=child`、`child_exit_code=2`）により、#259のローダー修正で子プロセスが `apply-internal` まで到達したことを確認した。そのうえで、静止確認（quiescence）が次の理由でfail-closedしていた。
  - pid 1420（`SearchIndexer.exe`、Windows Searchサービス `WSearch`）が、書き込み系権限付きのファイルハンドルを保持していた。
  - そのハンドルへの `FileStandardInformation` 問い合わせが `STATUS_INVALID_PARAMETER`（0xc000000d）を返し、ディレクトリかどうか判定できなかった。

### Changed

- ボリュームそのものを開いたハンドル（volume open）は、`FileStandardInformation` を `STATUS_INVALID_PARAMETER` で拒否する。Windows Searchは変更ジャーナルのために、このハンドルを書き込み系権限付きで保持している。
- 同一Objectと確認済みのディスク系の候補で、このステータスが返った場合に限り、複製したハンドルのオブジェクト名を `NtQueryObject` で問い合わせるようにした。問い合わせはタイムアウト付き（2秒）のdaemonスレッドで行う。
  - 名前がパスを持たないデバイス名そのもの（例：`\Device\HarddiskVolume3`）で、問い合わせが完了した場合だけを「volume openである」という証明とみなし、その候補を除外する。volume openはエビデンスルートのディレクトリにはなりえない。
  - タイムアウト、問い合わせの失敗、パスを含む名前の場合は、従来どおりfail-closedする。
  - `STATUS_INVALID_PARAMETER` を無条件に「ディレクトリではない」とみなすことはしない。非ディスクハンドルの扱いと、エビデンスルートそのものへのハンドルの検出は変えていない。

### Validation / authority boundary

- RED→GREEN：別プロセスが書き込み系権限付きのvolume openハンドル（`\\.\<SystemDrive>`）を保持した状態で、実物の静止確認を実行するWindows回帰テストを追加した。RED commit `0b6bf85`（CI #1047）では、実機と同一のエラー（`FileStandardInformation` の `ntstatus=0xc000000d`）で失敗した。修正後の `e45426a`（CI #1048）ではunittest・windows-junctionともsuccessになった。
- 証明が得られない場合（`_proven_volume_open` がFalse）には、同じvolume openハンドルでも従来のエラーで止まることを、Windows回帰テストで確認する。名前判定、タイムアウト、問い合わせ失敗は、Linuxでも走るテストで確認する。
- 既存の静止確認の回帰テスト（エビデンスルートへの外部ハンドルがあると止まること、保護プロセス、PID 4、スロット再利用など）はすべてsuccessのまま。
- 実装workerの自己確認はL0。独立reviewはまだ行っていない。
- WOBBUFFETでのarchive plan/applyを承認するものではない。merge後は、canonical mainへの同期 → read-onlyのpre-mutation probe → 新しいplan → 独立したplanのreview → 人間による新たな明示的承認、の順。消費済みのplan `0eef230d…`、`89ca4496…`、`7f8df70b…` は再利用しない。Ready / merge は ADR #90 により human-final。

## 2026-09-26 — Archive bootstrap loader quoting fix and durable elevated diagnostics（Issue #259 / PR #260）

関連: Issue #259, Issue #216, Issue #243, PR #244, PR #260

### Background（WOBBUFFET実機, canonical main `1c291878`）

- #244後のread-onlyのpre-mutation probe（script SHA-256 `b499541e…ecf0b4`）はPASSした。本番の `Assert-TrustedPythonRuntime` ゲートは実機でも通る。
- 新しいarchive plan `89ca4496…771479` を生成し、独立に検証した。ownerの明示的承認（UACコマンド SHA-256 `5f4ee5a1…a2b0d3`、1回のみ）でapplyしたが、archiveの効果はゼロだった（canonical 5件は残存、archiveディレクトリなし、evidence rootのACLは元のまま）。分類は `BLOCKED_OR_UNCERTAIN`。この承認は消費済みで、再利用しない。
- read-onlyの突き合わせ（script SHA-256 `1e773d1d…2b2987`）により、失敗箇所を絞り込んだ。事前ゲートはすべて通過し、失敗したのはsnapshotのコピー、evidence rootのロック、Python子プロセスをまたぐ約0.4秒の区間。エラー本文は閉じた昇格ウィンドウにしか出ていなかった。

### Changed

- 原因：Windows PowerShell 5.1は、ネイティブコマンドに渡す引数に含まれる `"` をエスケープしない。昇格側のPythonローダー（`r"\scripts\…"`、`run_name="__main__"`）はクォートを失い、Pythonに `SyntaxError` として届いていた。#244以前の試行はランタイムACLゲートで止まっていたため、ここまで到達していなかった。
- ローダーはPythonの単一引用符リテラルだけを使うように変えた。
- 昇格側の診断を耐久化した。host/identity/昇格の確認より後の昇格実行は、必ず1件の終端記録（PASSまたはFAILED）を残す。記録の中身は、stage、例外の型とメッセージ、cleanupのエラー、Python子プロセスの終了コード、上限付きのstdout/stderr。記録先はAdministrators/SYSTEM専用のbootstrap親ディレクトリの下にある `diagnostics`。ここには期待するbroker identityだけに読み取りACEを付け、低権限SIDには何も与えない。
  - 記録ファイルはcreate-newで作る。名前はplan SHAを接頭辞にした一意のもの。
  - `diagnostics` がreparse point（junction等）なら拒否する。
  - 記録の書き込みに失敗しても、失敗をPASSに変えず、元のエラーも隠さない。
- Python子プロセスのstdout/stderrはファイルに捕捉する。PS 5.1がネイティブのstderrを終了エラー（`NativeCommandError`）に昇格させないようにし、成否は実際の終了コードだけで判定する。
- UAC引数の大きさ：代表planで23099文字から28435文字に増えた。実際のplan（前回23655文字）では約29000文字の見込みで、安全上限30000は変えていない。

### Validation / authority boundary

- RED→GREEN：本物のPS 5.1でローダー行を実行する回帰テストは、RED commit `dfbc97d`（CI #1043）で失敗し、修正後の `600305a`（CI #1044）で `ok` になった。
- Windows CIの回帰テストは、本番の子プロセスブロックをそのまま切り出して実行する（成功時のstdout捕捉、失敗時のstderr捕捉と終了コード）。ほかに、診断ディレクトリのACL（保護ありで低権限SIDなし、readerは読み取りのみ、親ディレクトリにはreaderなし）、junctionの拒否、記録のcreate-newと上限、bootstrap失敗時にFAILED記録を残したうえで失敗し続けることを確認する。
- CI #1044の失敗3件は、テスト環境の問題だった。PowerShell 7のPSModulePathが5.1に引き継がれ、`Set-Acl` を読み込めなかった。既存の `_windows_powershell_env` の慣例に合わせてPSModulePathを除いて起動し、CI #1045（`56169c6`）でunittest・windows-junctionともsuccessになった。
- 実装workerの自己確認はL0。独立reviewはまだ行っていない。
- WOBBUFFETでのarchive plan/applyを承認するものではない。merge後は、canonical mainへの同期 → read-onlyのpre-mutation probe → 新しいplan → 独立したplanのreview → 人間による新たな明示的承認、の順。消費済みのplan `0eef230d…` と `89ca4496…` は再利用しない。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Worker-neutral entry point and handoff（Issue #256 / PR #257）

関連: Issue #256, ADR #12, ADR #90, ADR #199, Issue #194, Issue #200, Issue #120

### Changed

- 目的：Codex / Claude Code / Antigravity / Jules / チャット系のどのworkerからでも、GitHub上の状態だけで作業を引き継げるようにする。これまではChatGPTを必ず起点にしていたため、入口が暗黙だった。
- `AGENTS.md` を短いbootloaderに書き換えた（8 KiB以内）。読む順序（`PROJECT_STATUS.md` → workstream Issueの最新checkpoint → `docs/governance/rules.md`）と、破ってはいけないルール（evidence authority、human-final、独立review、重複実装の禁止、live effectの個別承認、scope）を、それぞれの所有Issue/ADRへのリンク付きで置いた。`CLAUDE.md` / `GEMINI.md` を置かない理由も明記した（既定設定では、`CLAUDE.md` があるとClaude Codeは `AGENTS.md` を読まない。Antigravityは `AGENTS.md` を自分で読む）。
- 旧 `AGENTS.md` のpost-merge closeout規則は、本文を変えずに `docs/governance/post-merge-closeout.md` へ移した。
- `docs/governance/` を新設：`rules.md`（13規則、各規則に所有記録）、`checkpoint-template.md`（Verified と Agent-reported を分けるhandoff checkpoint）、`review-record.md`（独立性レベルL0–L3と、GitHub identityがownerアカウントに集約されている制約）、`README.md`。
- 固定のWIP上限2件を廃止し、providerの利用量を確認してから新規作業を始めるcapacity policyに置き換えた（owner決定 2026-09-25）。
- repo直下に `PROJECT_STATUS.md` を追加した。状態ではなく「どこに権威があるか」の索引であり、PR/CI/review/承認の状態は持たない（表に状態列を置かない）。
- `.github/pull_request_template.md` を追加し、review record（実装worker・reviewer worker・exact head・独立性レベル）を毎PRで記入させる。
- `docs/PUBLIC_REPOSITORY_READINESS.md` の分類を、#196 の closeout（2026-09-15）に合わせて `PUBLISHED` に更新した（過去のBLOCKED記述は履歴として残した）。

### Validation / authority boundary

- `tests/test_worker_entry_contract.py`（22件）を追加した：`AGENTS.md` のサイズ上限、必須見出しと必須規則文言（該当セクションのリスト項目にあること）、`PROJECT_STATUS.md` が索引である宣言と状態列の不在、各規則の `Owner:` 行が規則ごとに決めた所有記録へリンクしていること、入口文書の相対リンク（インライン形式と参照形式）の解決、`CLAUDE.md` 等が `AGENTS.md` を覆い隠さないこと（全階層を走査し、`CLAUDE.md` / `CLAUDE.local.md` はimport先が各ファイルの位置から見てrootの `AGENTS.md` を指すこと。`GEMINI.md` と `AGENTS.override.md` は禁止）。コードブロックやHTMLコメント内の文言は数えない。
- 各チェッカーには違反を含むfixtureでのテストも付け、チェッカーが違反を見逃すようになれば失敗するようにした。
- Codex（OpenAI、L2、agent-reported）による独立レビューの指摘3件（MAJOR）を反映した：規則5（重複実装の禁止）を #200 の範囲どおりCodexに限定し、フォールバックの条件を明記した。shadowファイル検査を全階層・位置依存のimportに対応させた。契約テストを文字列一致からMarkdown構造の検査に変えた。
- 新しいheadでのCodex再レビュー（GPT-5.6 Sol・medium、L2、agent-reported）の指摘3件（MAJOR）も反映した：リスト項目の中の引用（`- > …`）やインデントコードに置かれた必須文言は、読まずに「未対応の書式」として失敗させる（fail closed）。一方、正しい書式である行頭からの続き行は受け入れる。各規則の所有記録を規則番号ごとに固定し、`Owner:` 行がその記録にリンクしていることを確認する。ファイルは改行コードを正規化して読むので、WindowsのCRLF checkoutでも同じ結果になる（#253で記録した落とし穴を再発させていた）。
- 3回目のCodex再レビュー（同モデル）の指摘4件（MAJOR 2・MINOR 2）も反映した：空行のあとにインデントしたコードブロックや打ち消し線（`~~`）を含むリスト項目も、未対応の書式として失敗させる。Active workstreams表の列は、決めた4列だけを許可する（「Current status」列などを追加させない）。各規則の `Owner:` 行は、決めた所有記録をすべて含み、それ以外のIssueや文書にリンクしないことを確認する。`AGENTS.md` の Claude Code に関する記述を、公式ドキュメントに合わせて「既定では」に直した。
- 4回目のCodex再レビュー（同モデル）の指摘（MAJOR 2・MINOR 1・NOTE 1）も反映した：リスト項目の中に入れ子にしたフェンスコードブロックも未対応の書式として失敗させ、インラインコード内の文言は数えず、`<del>` 等も失敗させ、タブを展開してからインデントを判定する。`GEMINI.md` はimportのshimとしても認めず禁止にした（Antigravityの `@filename` は内容を読み込まず、`AGENTS.md` は自分で読むため）。
- 5回目のCodex再レビュー（同モデル）の指摘（MAJOR 1・NOTE 1）も反映した：リンクのタイトルが単一引用符や括弧の形式だと、リンク先が壊れていても検査から漏れていた。CommonMarkの3形式すべてのタイトルを読むようにし、読めない `](` は読み飛ばさず「未対応のリンク書式」として失敗させる。NOTE（構造検査だけでは指示内容の正しさまでは保証しない）は変更不要とし、Ready時の人間レビューで補う。
- 6回目のCodex再レビュー（同モデル）の指摘（MAJOR 1・NOTE 1）も反映した：shadowファイル検査が大文字小文字の違う名前（`claude.md` など）と、公式ドキュメントで自動読み込みされるproviderごとの場所（Claude Codeの `.claude/AGENTS.md` と `.claude/rules/`、Antigravityの `.agents/AGENTS.md`・`.agents/rules/`・旧 `.agent/rules/`）を見ていなかった。名前は大文字小文字を区別せずに比べ、これらの場所の `.md` は禁止とし、`AGENTS.md` にも1文で明記した。NOTE（意味の正しさは人間レビューで補う）は変更不要とした。
- 本番コードは変更していない。`PROJECT_STATUS.md` と checkpoint は指し示すものであって証拠ではなく、事実は引き続きGitHubとCIから再確認する。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Pilot freeze end-to-end behavior tests replace source-text assertions（Issue #254 / PR #255）

関連: Issue #254, Issue #246, Issue #216, PR #255

### Changed

- `scripts/create_private_ci_pilot_freeze.py` は #216 の pilot identity freeze を作るスクリプト。Linux上の行カバレッジは0%で、保証の根拠はソース中の部分文字列テストだけだった。
- `tests/test_private_ci_pilot_freeze_behavior.py`（12件）を追加し、実物の `main()` を最後まで実行する。
  - fakeにするのは、プロセス境界（`_completed` 経由の `gh.exe` / `git.exe` / `powershell.exe`）、authoritativeな出力先、controller treeの場所、Windowsのrunner root probe だけに絞った。
  - スクリプト自身のreadback検証、workflow runner exclusivity の検証、2回のsweepによるrunner readback、freezeの生成とシリアライズは実物がそのまま動く。
- 確認する内容：
  - readbackの順序（controller main → ローカルのzero-residual → 対象PR → workflowの一覧と排他性 → ローカルgenerationの確認 → リモートrunner → freezeの書き込み1回）。
  - target / workflow SHA がfreshなreadbackから取られること。引数で渡すことはできないこと。
  - 実行のたびに新しいidentityが作られること。
  - 既存のfreezeを上書きしないこと（その場合は何も読みに行かない）。
  - 失敗条件のどれに当たっても書き込みが行われないこと。対象は、controllerのdirty/stale、ホストや実行者の不一致・残留プロセス、public repo・draftでないPR・fork head、競合する/動的な/汎用self-hostedのrunner指定、古いローカルgeneration、残っているリモートrunner。
- 上記に置き換わった部分文字列テスト3件を削除した。静的な境界チェック（live操作の呼び出し口がないこと）は残した。
- スクリプトのLinux上の行カバレッジは0%から76%になった。

### Validation / authority boundary

- リポジトリ全体をコピーし、regressionを1件ずつ注入して全スイートを実行した。本物のregression 11件のうち、新スイートはすべて検出し、main上のスイートが検出したのは1件だけだった。main側が見逃したのは、残留カウントの無視、adminかどうか不明な状態の受理、dirtyなtreeの受理、draft要件の削除、fork headの受理、排他性違反の握りつぶし、古いrunnerのラベル無視、上書き前チェックの削除、古いgenerationの無視、nonceの固定。
- 無害なローカル変数の改名2件では、新スイートは失敗しなかった（mainのスイートは1件で失敗した）。どちらのスイートも、注入しない状態ではpassすることを確認済み。
- 自己レビューで、順序確認に使っていたprefix一致が、信頼済みworkflowファイルの読み取りをworkflow一覧の読み取りと取り違え、順序チェックを弱めうることに気づいた。exact一致に直し、排他性チェックの順序を入れ替えるregressionを検出できることを確認した。
- ローカル（Python 3.12.3）では1341件がpassした（Windows専用の104件はskip）。本番コードは変更していない。
- live pilot freezeの作成、runnerの登録、workflowのdispatchを承認するものではない。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Archive CLI behavior tests replace source-text assertions（Issue #252 / PR #253）

関連: Issue #252, Issue #246, Issue #216, PR #253

### Changed

- `scripts/archive_private_ci_burned_evidence.py` は #216 で実行を控えている burned-evidence archive の入口。plan と elevated apply の保証の多くは、ソースの部分文字列でしか確認していなかった（Linux上の行カバレッジは23%）。
- `tests/test_private_ci_burned_evidence_archive_cli_behavior.py`（14件）を追加し、実物の `command_plan` と `command_apply_internal` を呼ぶ。
  - reviewed source は一時ツリー上の実ファイルを、実物のbinding/bound-read処理で固定して使う。出力されたUACコマンドは、`-EncodedCommand` → stub → gzip → bootstrap の順に実際に復号して検証する。
  - git、Windowsの識別/昇格、Pythonランタイムのbinding、reviewed archive module は記録用のfakeに置き換える。applyでは、git・PowerShell・mutable checkout の検証処理が呼ばれた時点で失敗するようにした。
- plan で確認する内容：reviewed module を読み込む前にsourceを2回検証すること、その2回の間にdriftがあれば読み込み前に止まること、空のinventoryを成功と報告しないこと、canonicalでないsourceを拒否すること、bootstrapはbindingしたbytesから生成し、binding後の変更は拒否すること、テンプレートのマーカーがちょうど1回ずつであること、復号したbootstrapがreviewed planのbytesとdigestを正確に埋め込んでいること。
- apply で確認する内容：digestかエンコードが不正なら昇格チェックより前に止まること、昇格チェックに失敗したら何も読み込まず何も適用しないこと、昇格 → module読み込み → planの解析 → runtimeのbinding → apply の順序、runtimeにdriftがあれば適用しないこと、PASSでない結果をPASSと報告しないこと、git・PowerShellを再実行しないこと。PowerShell bootstrap が実際に使う `apply-internal --expected-plan-sha256 … --expected-plan-base64 …` の形を bootstrap のソースから取り出し、実物の `main()` に通して dispatch されることも確認する。
- これらに置き換わった部分文字列テスト5件と、1件の中の順序比較部分を削除した。静的な境界チェック（plan内に破壊的操作やpilotの経路がないこと、呼び出し側がsource pathを渡せないこと、trusted gitの呼び出し形）と、実行にWindowsが必要なPowerShell bootstrap系のテストは残した。
- CLIのLinux上の行カバレッジは23%から48%になった。

### Validation / authority boundary

- リポジトリ全体をコピーし、regressionを1件ずつ注入して全スイートを実行した。本物のregression 11件のうち、新スイートはすべて検出し、main上のスイートが検出したのは2件だけだった。main側が見逃したのは、tree driftの無視、空inventoryを成功扱いにする、埋め込むSHAの不一致、重複マーカーの受理、昇格失敗の握りつぶし、digestチェックの無効化、Python SHA driftの無視、PASSでない結果をPASSと報告する、applyからのgit再実行。
- 無害なローカル変数の改名2件では、新スイートは失敗せず、mainのスイートは2件とも失敗した。どちらのスイートも、regressionを注入しなければpassすることを確認済み。
- 自己adversarial reviewで、削除した部分文字列テストがCLI引数名（`--expected-plan-sha256`）の唯一の保護になっていたことに気づき、上記のbootstrap呼び出しの再生テストを追加した。フラグ名・サブコマンド名・bootstrap側引数の変更は、いずれも検出できる。また、テンプレート比較が `read_text` の改行変換でWindowsのCRLF checkout上だけ誤って失敗する問題を、bytesのdecodeに直した（CRLF化したコピーで、修正前は失敗し修正後はpassすることを確認済み）。
- ローカル（Python 3.12.3）では1333件がpassした（Windows専用の104件はskip）。本番コードは変更していない。
- WOBBUFFETでのarchive plan/applyを承認するものではない。#216の手順どおり、read-onlyのpre-mutation probe、新しいplanの作成、人間による新たな明示的承認が引き続き必要。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Guard-specific assertions for fallback-only classification and schema tests（Issue #250 / PR #251）

関連: Issue #250, Issue #246, PR #251

### Changed

- `PublicationStateEvidence.classify()` のテスト3件（invalid observed SHA、provider branch = bound branch、provider branchのない observed SHA）は、最終結果が共通のfallback（`PUBLICATION_AMBIGUOUS`）になる入力しか使っていなかった。そのため、対象のguardを消しても結果が変わらなかった。各ケースに、対象の性質だけが異なるpositive control（`NEW_PROVIDER_BRANCH_EXPOSED` / `WORKSPACE_COMPLETE_PUBLICATION_UNKNOWN` / `BOUND_BRANCH_ADVANCED`）を加え、guardがないと分類が変わる入力に変更した。
- durable authority のスキーマテスト2件は例外の型しか確認しておらず、後段の別のチェックが同じ型を投げても通っていた。失敗理由を `assertRaisesRegex` で固定した。
- 部分unique index（`WHERE`付き）の拒否は、前段の schema object 集合チェックが常に先に発火するため、どのテストでも単独では確かめられていなかった。`_validate_schema` を直接呼ぶassertionを追加し、条件なしのunique indexなら通るというpositive controlを1件追加した。
- 監査で検出0件とされた `test_allowlist_is_exact_and_excludes_authority_files` は、module import時に実行されるdataclass decoratorの引数（`frozen=True` / `slots=True`）がミューテーションの対象になっていただけで、テストの対象とは無関係だった。監査指標の偽陽性と判断し、変更していない。

### Validation / authority boundary

- 完全なコピー上で、対象のguardを1つずつ除去して全スイートを実行した。変更前のスイートは5件中4件を見逃した（invalid observed SHA のguard除去だけは既存の別テストが検出した）。強化後は5件すべてを検出した。いずれのコピーも、guardを除去しない状態では全件passすることを確認済み。
- ローカル（Python 3.12.3）では、全スイートが1件増えてpassした（Windows専用の104件はskip）。本番コードは変更していない。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Phase 4 harness behavior tests replace source-offset ordering tests（Issue #248 / PR #249）

関連: Issue #248, Issue #246, PR #249

### Changed

- `run_private_ci_phase4.py`（実行可能597行）と `build_private_ci_registration_handoff.py`（270行）は、Linuxの決定論スイートで一度も実行されていなかった（0%）。順序とfail-closedの保証は、ソース中の部分文字列の位置を比べる5件のテストでしか確認していなかった。
- `tests/test_private_ci_phase4_harness_behavior.py`（13件）を追加した。実物の `command_plan`、`command_apply`、ハンドオフ `main` を呼び出し、Windows・PowerShell・GitHub・ACLの境界だけを記録用のfakeに置き換える。成果物は実際の一時ファイルを使う。そのうえで、次の2点を確認する。
  - 実際の呼び出し順：generation snapshot → approval → operator gate → ownership → consumption readback → controller/remote/snapshotの再検証 → candidate実行 → probe結果の検証 → result公開。
  - 失敗したときに後続の効果が一切起きないこと：snapshot drift、ownership取得後の改ざん（plan/handoff/candidate/probe/approval）、consumption後の再検証失敗、昇格helperの失敗、不正なprobe結果、protected handoffの不一致、既存出力の上書き。
- 上記に置き換わった部分文字列の順序テスト5件を削除した。静的な境界チェック（listener/dispatchの呼び出し口がないこと）の2件は残した。
- 2つのスクリプトのLinux上の行カバレッジは、0%からそれぞれ42%、34%になった。残りは意図的にfakeに置き換えたWindows・GitHubの境界部分。

### Validation / authority boundary

- スクラッチのコピーにregressionを注入して比較した。新テストは12件の実バグをすべて検出し、旧テストが検出したのは2件だけだった。旧テストが見逃したのは、チェックを `and False` で無効化する、例外を握りつぶす、上書きガードを削除する、などのケース。
- 無害なリファクタ3件（ローカル変数の改名、引数のタプル化）では、新テストは失敗せず、旧テストは3件とも失敗した。
- 最初に書いた版では、「昇格helperの失敗を無視する」regressionを見逃した。ownership関数そのものをfakeにしていたのが原因で、実関数を通すテストを追加して検出できるようにした。
- ローカル（Python 3.12.3）では1323件がpassした（Windows専用の104件はskip）。本番コードは変更していない。
- Phase 4のplan/apply、live Windows操作、pilotを承認するものではない。Ready / merge は ADR #90 により human-final。

## 2026-09-25 — Deterministic suite hygiene from test audit（Issue #245 / PR #247）

関連: Issue #245, Issue #246, PR #247

### Changed

- テスト棚卸し（全 `test_*` のAST走査、テスト単位の行カバレッジ、`agent_controller/` に対する6,673件のミューテーション）の結果を記録した。重複・同名上書きのテストは0件、ミューテーション検出率は約89%。量の問題はなく、信頼性上の欠陥3件だけをこのPRで修正する。強化・引退候補は Issue #246 に分離した。
- `test_private_ci_live_registration_apply_lock.py` の19個の `mock.patch.object` を1つの `with` に入れた構成は、Python 3.12.3 では `SyntaxError: too many statically nested blocks` になる。そのためモジュールごとimportできず、4件が実行されていなかった。CIは新しい3.12系のためpassしていた。`contextlib.ExitStack` に置き換え、patch対象・戻り値・assertionは同一のまま維持した。
- `tests/test_reconciler.py` は実際のシステムtempディレクトリにある固定名のlock（`agent_controller_pr_<sha256(testowner/testrepo#1)>.lock`）を共有していた。中断されたrunが残したlockがあると、手動で消すまで27件が `CONCURRENT_RECONCILIATION` で落ち続けた。各テストに専用のlockディレクトリを割り当て、lockの識別子（owner/repo/prのhash）と並行lock判定のassertionは変更していない。lockの配置先を固定する回帰テストを1件追加した。
- 構文チェックだけを行う個別テスト4件（archive CLI / phase4 / phase5 / pilot freeze）を削除し、`scripts/*.py` をすべて `compile()` する `tests/test_scripts_compile.py` に置き換えた。これまで構文チェックがなかった `collect_private_ci_phase0.py`、`verify_local_closeout.py` なども対象になる。

### Validation / authority boundary

- 本番コード（`agent_controller/`、`scripts/`）は変更していない。`ReconcilerLock` にstale lockからの回復機構がない点は、プロダクト判断として Issue #246 に記録した。
- Python 3.12.3 のローカル実行：1315件がimport・実行でき、passした（Windows専用の104件はskip）。変更前はCIで1317件（削除4件、追加2件）。
- システムtempに古いlockがある状態で、変更前の `tests.test_reconciler` は failures=20 / errors=7、変更後はOK。新しいlock隔離テストは、変更前のsetUpでは `'/tmp' != '<per-test dir>'` でREDになる。
- `scripts/` に構文エラーを注入すると、`test_scripts_compile` は `SyntaxError` でREDになる。
- Windows専用テスト、CI workflow、live Windows操作の権限は変更していない。Ready / merge は ADR #90 により human-final。

## 2026-09-24 — Archive ACL translation ordering and generic-right hardening（Issue #243 / PR #244）

関連: Issue #243, Issue #216, Issue #241, PR #244

### Changed

- PR #242 merge後のWOBBUFFET read-only pre-mutation probeで、granular classifier自体は `ReadAndExecute | Synchronize -> mutation=false` と正しく動作する一方、`APPLICATION PACKAGE AUTHORITY` のread-only ACE 4件がlocalized NTAccountからSIDへ変換できず、`Assert-NoLowPrivilegeWriteAcl` がmutation判定前のprincipal translationでfail closedする別のfalse positiveを確認。
- 同ACLをSID-nativeで列挙すると13件すべて取得でき、変換不能だったread-only principalは `S-1-15-2-1` / `S-1-15-2-2` と確認。4件ともmutation-capable rightsを持たない。
- Allow ACEの処理順を、mutation-capable判定 -> non-mutationなら即continue -> mutation-capable ACEだけprincipalをSIDへ変換、へ変更。mutation-capable ACEでprincipal変換に失敗する場合は従来どおりfail closedを維持。
- 同じ実機ACLでraw inherited rights `0x10000000` が `mutation=false` と観測されたため、Windows generic ACCESS_MASKも明示的に扱う。GENERIC_WRITE (`0x40000000`) / GENERIC_ALL (`0x10000000`) はmutation、GENERIC_READ / GENERIC_EXECUTE単独はnon-mutationとして分類する。
- granular write/create/delete/ACL/owner-change bitsの判定、low-privilege SID set、runtime ancestry/reparse/source/Python bindingは変更しない。

### Validation / authority boundary

- test-only ordering head `eb2c290db55393ee3e222c4b86b44b02e075e24f` / deterministic-tests #1018で、Linux deterministic suite 1317件中、新しいtranslation-order regression 1件だけが `mutation_check=1108` / `principal_translation=811` によりREDとなることを確認。
- Windows PowerShell 5.1 regressionにraw GENERIC_READ / GENERIC_EXECUTE / GENERIC_WRITE / GENERIC_ALL casesを追加し、production classifier semanticsを直接実行する。
- WOBBUFFETでの実機再確認はmerge後のcanonical mainに対するread-only pre-mutation probeで行い、PASSするまでfresh archive plan生成・archive retryへ進まない。
- この修正はarchive applyをauthorizationしない。旧plan/承認は再利用不可。
- Ready / mergeはADR #90によりhuman-final。

## 2026-09-24 — Granular archive runtime ACL mutation classification（Issue #241 / PR #242）

関連: Issue #241, Issue #216, Issue #227, PR #242

### Changed

- PR #240 merge後のWOBBUFFET #227 archive applyで、exact saved UAC commandはreturnしたもののcanonical 5件・archive・manifest/resultが完全に未変更のまま終了する実機事象を再確認。
- read-only pre-mutation probeで、`WOBBUFFET\\ac-runner` SID解決、controller/evidence root、Python binding、controller source bindingは正常だが、`Users (S-1-5-32-545)` の `ReadAndExecute, Synchronize` ACEをlow-privilege write accessとして誤判定することを確認。
- 旧判定は `Write | Modify | FullControl | Delete | ChangePermissions | TakeOwnership` の複合値をoverlap maskとして使っており、`Modify` のread bitsや `FullControl` の `Synchronize` bitがread-only ACEにも交差するためfalse positiveとなっていた。
- runtime ACL判定を、`WriteData/CreateFiles`、`AppendData/CreateDirectories`、`WriteExtendedAttributes`、`WriteAttributes`、`DeleteSubdirectoriesAndFiles`、`Delete`、`ChangePermissions`、`TakeOwnership` のgranular mutation bitsだけを見るclassifierへ変更。
- `Read` / `ReadAndExecute` / `ExecuteFile` / `ReadPermissions` / `Synchronize` 単独はmutation authorityとして扱わず、実write/create/delete/ACL/owner変更は引き続きfail closedで拒否する。

### Validation / authority boundary

- test-only head `6e8beb63c270ce04f7eb33cbcb6b2b92df67e446` / deterministic-tests #1014で、Linux `unittest` SUCCESS、Windows `windows-junction`は新規2 regressionだけがmissing classifierによりFAILするREDを確認。
- Windows PowerShell 5.1 regressionは `ReadAndExecute | Synchronize` を非mutationとして受理し、granular mutation rightsおよびそれらを含む `Write` / `Modify` / `FullControl` をmutationとして検出するexact bootstrap classifier semanticsを直接実行する。
- unresolved `ac-runner` SID / ACL principal、reparse/runtime ancestry、trusted Python/source bindingのfail-closed境界は維持する。
- この修正はWOBBUFFET archive applyのretryをauthorizationしない。merge後はexact canonical main同期 -> fresh archive plan -> read-only preflight -> 新しいexplicit human archive-apply authorizationが必要。
- Ready / mergeはADR #90によりhuman-final。

## 2026-09-24 — Embedded reviewed plan across UAC archive boundary（Issue #239 / PR #240）

関連: Issue #239, Issue #216, Issue #227, PR #240

### Changed

- WOBBUFFETで#237修正後の#227 archive applyがUAC起動までは進むものの、canonical 5件・archive・manifest/resultが完全に未変更のまま終了する実機事象を確認。
- read-only UAC probeで、親processに一時設定した `AGENT_CONTROLLER_ARCHIVE_PLAN_BASE64` が `Start-Process -Verb RunAs` のelevated childから見えず、exit code 11となることを確認。archive helper/evidence mutationは実行していない。
- exact reviewed plan base64を `__EXPECTED_PLAN_BASE64__` tokenとしてreviewed PowerShell bootstrap templateへ直接renderし、plan SHAとともに#237のgzip/SHA-guarded in-memory transportへ含める方式へ変更。
- elevated bootstrapはprocess environmentをplan authorityとして読まず、embedded base64をdecodeしてexact plan SHA-256を再検証してからsnapshot/archive処理へ進む。
- outer `uac_apply_command` から一時environment設定とcleanupを除去。mutable checkoutの`-File`実行には移行しない。

### Validation / authority boundary

- test-first head `05d94093953c236c27acb15632756312b7e306fc` / deterministic-tests #1007で、新 `__EXPECTED_PLAN_BASE64__` contract不在により新規testだけがREDとなることを確認。
- exact code/test head `f8773644e3a77c4c9a0518190e224ac1b06d7e65` / deterministic-tests #1012はLinux `unittest` / Windows `windows-junction`ともSUCCESS。
- Windows PowerShell 5.1で、process environmentを明示的に持たない状態でもembedded plan payloadのdecode/SHA verificationが成功し、embedded payload mutationはsnapshot前のSHA mismatchでfail closedすることを実行確認。
- fully rendered bootstrapには代表的plan base64も含めたうえで#237の30,000文字safe ceilingをtestし、production plannerでも同ceilingと32,767文字full-command limitを引き続き強制する。
- source binding、trusted PowerShell、elevated Python isolation、snapshot/ACL、atomic archive authority boundariesは維持する。
- このPRはWOBBUFFET archive applyをauthorizationしない。merge後に新canonical mainへ同期し、fresh archive plan生成と別human apply authorizationを必要とする。
- Ready / mergeはADR #90によりhuman-final。

## 2026-09-23 — Bounded UAC bootstrap transport for burned-evidence archive（Issue #237 / PR #238）

関連: Issue #237, Issue #216, Issue #227, PR #238

### Changed

- WOBBUFFETの#227 archive apply実機試行で、elevated helper開始前の`Start-Process -Verb RunAs`がWindows「パラメーターが間違っています」で失敗する事象を確認。
- canonical `Archive-PrivateCiBurnedEvidence.ps1`は16,491文字で、旧方式のUTF-16LE/Base64 `-EncodedCommand`は約43,976文字となり、Windows CreateProcessの32,767文字上限を超える。
- mutable checkoutの`-File`実行へ退避せず、exact plan-bound bootstrap bytesをgzip圧縮し、短いfixed PowerShell stubがメモリ上で展開・SHA-256再照合してからScriptBlock実行するtransportへ変更。
- UAC argumentは30,000文字をsafe ceilingとして生成時にfail closedし、full process command lineについても32,767文字未満を再確認する。
- compressed payload破損またはreconstructed bootstrap SHA不一致は、bootstrap本体実行前にfail closedする。

### Validation / authority boundary

- test-first head `e2ec370bdb47d364090f296a0dae1ed38c0f83a6` / deterministic-tests #1001で、旧full-source transportが32,767文字を超えるcharacterizationはPASS、新transport API不在だけがREDとなることを確認。
- exact head `0eab888b17a2cdde93dfe2b55742e9f52df9402b` / deterministic-tests #1005はLinux `unittest` / Windows `windows-junction`ともSUCCESS。Windows PowerShell 5.1で正常compressed payloadの展開・実行、payload破損拒否、reconstructed bootstrap SHA不一致拒否を実行確認。
- reviewed source binding、exact plan SHA、trusted Windows PowerShell、elevated Python isolation、snapshot/ACL境界は変更しない。
- このPRはWOBBUFFET archive applyの再実行をauthorizationしない。merge後にfresh preflightと別human retry approvalが必要。
- Ready / mergeはADR #90によりhuman-final。

## 2026-09-23 — Windows CRLF canonical-source compatibility（Issue #235 / PR #236）

関連: Issue #235, Issue #216, Issue #227, PR #236

### Changed

- WOBBUFFETでの#216 restart時、clean/current-main checkoutでも `core.autocrlf=true` によりtracked sourceのworking bytesがCRLF化し、#227 archive plannerのraw Git-blob比較がcanonical LF blobを誤ってrejectする実機事象を確認。
- characterizationでは `scripts/Archive-PrivateCiBurnedEvidence.ps1` のraw blobはcanonicalと不一致、Git filtered blobはcanonicalと一致した。
- arbitrary Git clean filterをauthorityとして信頼せず、canonical source equivalenceを「raw exact blob一致」または「CRLF -> LFだけを正規化したblob一致」に限定する。lone CRやその他のbyte mutationは引き続きrejectする。
- archive planへ記録するsource SHA-256 / sizeはcanonicalized bytesではなく、snapshot/applyで実際に使用するexact working bytesへ引き続きbindingする。

### Validation / authority boundary

- test-firstでLF exact / CRLF materialization accept、content mutation / lone-CR rejectのregressionを追加。test-only head `6f0b555e4c744f4686c489864857b0ec79f6fa87` のdeterministic-tests #994で新規2テストがmissing matcherによりREDとなることを確認してから実装へ進んだ。
- exact head `030053eb1cc3b187b79c6f3003110d308f4bc4ca` / deterministic-tests #999はLinux `unittest` / Windows `windows-junction`ともSUCCESS。Windows CI上の一時Git repoで`core.autocrlf=true`を実際に再現し、clean working treeでraw blob != canonical / filtered blob == canonicalかつbounded matcher acceptを確認。
- local `.git/config` / `.git/info/attributes`由来のarbitrary filterはcanonical authorityとして採用しない。
- この修正はWOBBUFFET archive apply、runner registration、workflow dispatch、target execution、fresh pilot authorityをauthorizationしない。merge後もexact canonical mainへ再同期し、archive planをfresh生成してから別human apply gateを必要とする。
- Ready / mergeはADR #90によりhuman-final。

## 2026-09-23 — Controller-owned Phase 6/7 cleanup and zero-residual classification（Issue #230 / PR #232）

関連: Issue #230, Issue #216, PR #232

### Added / changed

- #216 fresh private-CI pilotのPhase 5後をcontroller-ownedに閉じるため、Phase 6 cleanup plan / authority / result、Phase 7 zero-residual evidence、final classifierを追加。
- Phase 6 planはexact canonical Phase 5 evidenceからだけ導出し、repository / PR / target SHA / workflow SHA+path / runner id-name-label / generation / runner root-work folder / host / broker / target identityへ固定。caller-supplied arbitrary cleanup targetをauthorityとして受け付けない。
- destructive Phase 6は専用human approval + protected durable single-use consumptionを必須化し、mutation前のfresh GitHub/local readbackでrunner/generation/process/service/task/workspace drift・duplicate・uncertaintyをfail closedする。
- runner absentを無条件successにせず、同一consumed authorityによるexact prior cleanup evidenceがある場合だけ受理する。
- generation retirementはreviewed exact generation/root bindingとWindows handle identityへ結び、no-follow / reparse-aware scan、same-parent tombstone rename、stable identity verificationを経て対象generationだけをretireする。
- operator-step authenticated AST bindingにexpected environment generation / generation rootを追加し、post-render reassignmentだけでなくvalid-looking sibling generationへの単発置換も拒否する。
- Phase 6/7 result authorityはcontroller-owned authenticated single-use publication capabilityへ結び、caller自身がPASS result markerを自己発行できない構造へ変更。
- Phase 7はrunner/job/generation/workspace/process/service/task/credential lifecycle/target binding/GitHub-local readbackの全zero-residual postconditionをfresh evidenceとして要求し、missing/unreadable/ambiguous stateをPASSへ推定しない。
- final classifierはexact Phase 5 -> Phase 6 -> Phase 7 hash/binding chainだけを受け付け、`SELF_HOSTED_PRIVATE_CI_PASS`をdurable replay guardの下でexactly onceだけpublishする。
- authority root / result marker / final-PASS markerはactual Windows filesystem ACLをcontroller-owned `Get-Acl` readbackで検証し、ReparsePoint/symlinkをrejectする。new markerはexclusive create/write/fsync/close後、protected explicit DACLを設定してからpost-create ACLを再検証する。
- Windows PowerShell 7 -> Python -> Windows PowerShell 5.1 child境界でinherited `PSModulePath`がinbox Security module autoloadを壊す実CI事象を受け、WinPS child envから`PSModulePath`を除去してWinPS自身にdefault module pathを再構築させる。
- controller-owned `TARGET_MARKER_PATH` / `TARGET_ACL_PATH`等はcase-insensitive Windows env boundaryでcanonicalizeし、親環境の全case variantをscrubしてからexactly one canonical valueを挿入する。case-colliding controller updatesはfail closedする。

### Safety / authority boundary

- Phase 6 cleanup approvalはregistration / Phase 4 / Phase 5 approvalから独立し、consumptionはfirst destructive mutation前に行う。consumed/failed/uncertain cleanup authorityを自動retryしない。
- Phase 6/7 result JSON、console output、provider/agent claimはauthorityではない。protected controller-owned publication capabilityとactual protected marker stateを通過したevidenceだけをfinal classifierへ進める。
- final PASSはPhase 5 target job success単独、cleanup success単独、zero-residual単独では発行しない。
- implementation/review/CIはWOBBUFFET cleanup、runner deregistration、workflow dispatch、target executionを一切authorizationしない。actual owner-machine mutationは別のexact human-final action。
- public repository側のReady / mergeはADR #90によりhuman-final。

### Validation / review history

- Requirement / AC baseline -> RED -> implementationの順で進め、Phase 6 runner absence ambiguity、generation path replacement、result publication provenance、authority-root ACL、generation binding等のP1をadversarial reviewで順次検出・remediation。
- P1-Aではresult-authority marker発行をcontroller-owned authenticated single-use capabilityへ変更。
- P1-Bではauthority root / marker ACLをcaller-supplied dictからactual filesystem readbackへ変更し、result/final markerへprotected explicit Windows DACLを適用してから検証するproduction pathを追加。
- P1-CではPhase 6 expected generation/rootをoperator specへ固定し、AST observed valueとのexact matchとsibling-generation substitution regressionを追加。
- Codex final review of exact head `981282eb967fd27ef205dade3451f570bed42042` がresult-authority marker / final-PASS markerのprotected DACL未設定P1を2件検出。Antigravity remediation後、real Windows production-path regressionをWindows CIへ追加した。
- GitHub Windows CIでWinPS 5.1 `Microsoft.PowerShell.Security` autoload failureを実測し、PowerShell 7由来`PSModulePath`隔離をproduction helperへ追加。exact head `e6989cef53c7004999679d9ef947591240fa7dec` / deterministic-tests #988はLinux/WindowsともSUCCESS。
- Jules independent review of `e6989cef53c7` はcase-variant environment poisoning concernを報告。Windows CPython `os.environ`のnormalizationに依存せずauthority boundaryを強化するためcase-insensitive reserved-key scrubを追加。
- remediation後exact head `2587abc4abe249d1125c537319d17c4ac97124ba` / deterministic-tests #990はLinux/WindowsともSUCCESS。real Windows authority-marker ACL publication regressionもSUCCESS。
- Jules focused rereview of `2587abc4abe2`: **NO P1/P2 BLOCKER FOUND**。
- PR #232はhuman Ready / merge gateを経て2026-09-23にsquash merge commit `40ca7fb4f97c8329741fec797cf3d1e583e24015` で `main` へマージ済み。Issue #230も`Closes #230`によりclose済み。
- merge commit tree `45af798ff9c1bde5dab9fc90767be87b967f551e` はfinal PR head `b8a72a4d81428adaba78cc33ef3f3818f0c0afbc` のtreeと完全一致し、squash merge後の内容包含を確認。
- merge後の`main` commitにはworkflow runが発生していない。これはdeterministic-tests workflowが`main` pushをtriggerしない既存contractどおり。
- WOBBUFFET live cleanup/applyは未実施。#230のmergeはowner-machine mutationをauthorizationせず、#216再開時はfresh authority chainと別human live gateを必要とする。

## 2026-09-22 — Burned canonical evidence archival hardening（Issue #227 / PR #228）

関連: Issue #227, Issue #216, PR #228

### Added / changed

- #216 restart時の固定canonical evidenceを、approval / protected consumption authorityを除外したstrict allowlistだけでgeneration-scoped archiveへ退避するcontroller-owned helperを追加。
- plan/apply間のsource hash・size・controller source binding、elevated Windows runtime、handle-bound source retirement、handle-relative archive creation、authoritative PASSの遅延publishをfail-closedで固定。
- read-only empty inventoryは逐次scanだけではatomic absenceを証明できないためclear/no-opを主張せずBLOCKする。locked authoritative boundaryでのみabsenceをauthorityとして扱う。
- incomplete prior helper archive residueを検出し、manifest / retirement-complete / archived copyの整合がない場合はmanual recoveryを要求してreuse/no-opをBLOCKする。
- trusted Git environmentとlocal object-sensitive commandの双方でreplacement objectsを無効化し、reviewed controller source bytesをcanonical remote-main tree/blobと同一handleから再認証する。
- UAC bootstrapはexact plan-bound source bytesから生成し、administrator-only CreateNew snapshotへ固定。trusted Program Files Python runtime、reparse/ACL検査、isolated cwd/PATH、`-I -S -B`を要求する。
- evidence-root DACLをtransaction中だけAdministrator/Systemへ制限し、元ACLをfail-closedで復元する。
- pre-open external mutation handle quiescenceを追加。SeDebugPrivilegeを必須化し、native system handle tableの初回snapshotと必要時のfinal snapshotの最大2回だけでlineageを確認する。
- Object-manager File handleのaccess-mask bit aliasをそのままdirectory authorityと見なさず、authoritative rootをdisk directoryへbindingし、candidateはGetFileType + native FileStandardInformation + stable 128-bit FileIdで分類する。
- cross-process duplicated mutation-only directory handleではWin32 FileIdInfoが失敗し得る実機characterizationを受け、同じ64-bit volume serial + 128-bit FileIdを返すnative FileIdInformation fallbackを追加。query failure / unstable identity / zero FileIdはfail-closed。
- successful DuplicateHandle後のslot reuse / handle handoffを見逃さないよう、retained duplicateとsnapshotted kernel Object lineageをfinal snapshotまで保持し、元Objectが別PID/slotでliveならBLOCKする。
- uninspectable / unduplicable candidateはlive original Object lineageが残る限りBLOCKする。PID 4およびprotected processも例外扱いせずpendingへ保持する。
- ambient host-global File handlesによるreal regressionの偽陽性を避けるため、controlled cross-process lifecycle testだけはcurrent test process + spawned child PIDへraw snapshotをtest-onlyで絞る。productionのfail-closed global inspectionは変更しない。
- authoritative PASS resultはnon-authoritative pending nameへ書いた後、full canonical allowlist gate・archive/manifest再検証・quiescence再確認を通過してからatomic publishする。

### Safety / authority boundary

- helperはGitHub mutation、runner mutation、credential取得/利用、workflow dispatch、target execution、pilot final PASSを行わない。
- approval filesとprotected consumption markersはarchival scope外のまま維持し、burned authorityの再利用を許可しない。
- actual WOBBUFFET archive applyは別のexact human action。PR上の実装・CI・review・mergeはowner-machine mutationを許可しない。
- Ready / mergeはADR #90によりhuman-final。

### Validation / review history

- earlier CI/review roundsで、archive residue/no-op bypass、source retirement TOCTOU、destination/reparse containment、elevated runtime trust、canonical-name recreation、premature PASS、Git replacement objects、pre-open writers、handle handoff/slot reuse、duplicated-handle identity failure、PID 4/protected-process exemptions等のP1/P2を順次検出・remediation。
- run #898 / #900のreal external-handle regression failureは、test writerがREADY後30秒でhandleを自発closeするtest-lifetime defectと判明。productionの追加full scanは採用せず、test writerをparent terminateまで保持する形へ修正。
- run #923以降のWindows characterizationで、directory access bitsとordinary-file write bitsのalias、cross-process duplicate時のWin32/native query差、ambient host-global candidate偽陽性を切り分け、disk/directory classification・128-bit identity・Object-lineage contractを固定。
- exact head `ceebfba18629ebee05d9a3b4ec4ba68a2a0449bf` / run #931 はLinux/Windows SUCCESS。Codex rereviewでPID 4 uninspectable candidate exemptionのP1を検出。
- exact head `fd0fb5b931406210830c981ec2f1a4027457f71c` / run #933 はLinux/Windows SUCCESS。Codex rereviewでprotected-process candidate exemptionのP1を検出。
- protected-process remediation後、controlled real regressionをtest-only isolationした exact head `2ab220e418a2f8768d070b9b79f0e0582cc42de9` / deterministic-tests #936 はLinux/WindowsともSUCCESS。
- Codex exact-head rereview of `2ab220e418`: **Didn't find any major issues.**
- documentation-only final head `98c71f1db531df4a03b61ad4f724ba94a3362866` / deterministic-tests #937 はLinux/WindowsともSUCCESS。Codex final confirmation of `98c71f1db5`: **Didn't find any major issues.**
- PR #228はhuman Ready / merge gateを経て2026-09-22にmerge commit `2d396fc1dfd2154f071970341ca4a40d7649d9a7` で `main` へマージ済み。Issue #227もclose済み。
- merge直後の `main` はmerge commitとidentical。workflowは `main` pushをtriggerしないためpost-merge CI runは発生しない。これはworkflow contractどおり。
- WOBBUFFET archive applyは未実施。canonical evidence retirementは別のexact human-authorized actionとして残る。

## 2026-09-19 — Phase 4/5 gated private-CI harness foundation（Issue #225 / Draft PR #226）

関連: Issue #225, Issue #216, Issue #207, Issue #195, PR #226

### Added / changed

- #216の実機pilotでPhase 3 registration PASS後にPhase 4/5のcontroller-owned live harnessが存在しないことが判明したため、Requirement -> AC -> planned testsのtraceability baselineをIssue #225へ固定。
- Phase 3 -> Phase 4 -> Phase 5で共有するcross-phase pilot bindingを追加し、repository / PR / target SHA / trusted workflow SHA+path / runner id-name-label / environment generation / runner root-work folder / host / broker identity / target identityを明示的に保持する。
- consumed済みhistorical #216 runner/generationをfuture pilotで再利用しないfresh pilot identity contractを追加。controller-owned freeze builder/CLIはGitHub/owner-machineのfresh readbackからtarget/workflow SHAを凍結し、16桁nonceからrunner name / generation / canonical runner rootを一度だけ生成する。
- successful registrationからPhase 4へ渡すsecret-free canonical registration handoffをv2へ更新。Phase 0 / registration plan / human approval / protected consumption / registration result / local runner settingsに加え、fresh generation全体のcanonical tree snapshot SHA-256をhash-chainへ含める。
- generation snapshotはgeneration root直下がcanonical `runner` 1ディレクトリだけであること、`_work`がまだ存在しないこと、symlink/reparse pointがないこと、全file path/content/sizeが凍結snapshotと一致することを検査する。Phase 4はplan時、human approval前、durable consumption後かつmutation直前にsnapshotを再検証する。
- Phase 4に独立human approval、restart-safe durable consumption、target-side `ac-runner` runtime probe、broker/provider credential isolation、durable-authority write denial、workspace/reparse/process/service/task freshness check、canonical Phase 4 evidenceを実装。
- #202のWOBBUFFET実測を正本として、target launchはcharacterized `Start-Process -Credential -LoadUserProfile -WorkingDirectory`境界を維持。同hostで失敗済みの`-UseNewEnvironment`は使用せず、target-side environment probeとPhase 5のactual `Runner.Listener.exe` owner readbackで補強する。
- Phase 5にregistration/Phase 4とは別のhuman approvalとdurable one-attempt consumptionを追加。markerをdispatch前に`CreateNew`し、timeout/transport uncertainty/malformed responseを含む失敗後のredispatchを禁止する。
- GitHub.com REST API `2026-03-10`の現行workflow-dispatch contractへ更新。旧`return_run_details` parameterを削除し、POSTのHTTP 200 responseが返すexact `workflow_run_id`だけをrun/job correlationに使用する。
- Phase 5はactual runner listener PID/owner=`WOBBUFFET\\ac-runner`、GitHub runner id/name/label唯一性、online/idle状態、prior exact workflow dispatch 0件をdispatch直前にfresh rereadする。その後exactly one POSTだけを許可し、returned run idに対してrun_attempt=1、trusted workflow SHA/path、actor/triggering actor、exactly one expected job、runner binding、expected metadata-only stepsのterminal successをauthoritativeにread backする。
- Phase 5 resultはconsole markerだけではPASSせず、real child exit、runner stdout/stderr hashes、local runner process identity、workflow run/job bindingをcanonical evidenceへ保持する。
- exact-head `01a39ca...` に対するCodex independent reviewでP1を2件受領し、remediationを実装。workflow runner-label exclusivityは行指向regexを廃止し、pinned PyYAML + duplicate-key rejectionで全workflow/jobを構造解析する。inline/quoted/merge-anchor/duplicate/list/dynamic/reusable-workflow jobを含むunsupported shapeはfail closedする。
- Phase 5はPhase 4後のtarget security-context driftを許容しない。Phase 5 durable authority consumption後、同じ`ac-runner` credential/profileでPhase 4のhash-bound security probeをlistener起動直前に再実行し、admin/high-integrity/environment/broker-credential/gh-auth/durable-authority isolationをfreshに再確認する。probe hashはcredential入力後にも再確認し、controller側もresultを独立parseしてprobe/result/stdout/stderr hashesをcanonical Phase 5 evidenceへ記録する。

### Safety / authority boundary

- handoff/result JSONはevidenceであり、それ自体を再利用可能なauthorityとして扱わない。Phase 4/5のlive effectは各専用human approval + protected durable consumption + authenticated AST/effect gateをすべて通る必要がある。
- registration approvalはPhase 4/5を許可せず、Phase 4 approvalはPhase 5 dispatchを許可しない。失敗・timeout・unknown state・process restart後に同じconsumed authorityを復活させない。
- current #216 historical runner/generation/Phase0/plan/approval/consumptionは再利用禁止。#225 merge後の#216 pilotはcontroller-owned fresh freezeからPhase 0-5を新規authority chainでやり直す。
- #225は`SELF_HOSTED_PRIVATE_CI_PASS`を発行しない。Phase 6 cleanup + Phase 7 zero residualを含むfinal pilot classificationは#216の責務。
- public `agent-controller`はGitHub-hosted onlyのまま。Ready / merge / destructive cleanup / live dispatch / target executionはADR #90によりhuman-final。

### Validation status

- Initial RED run #617からRequirement/ACごとのRED -> implementationを継続。
- Phase 5 API/authority/runtime実装後、run #735でLinux deterministic suiteとWindows PowerShell 5.1 AST / Phase 4 / Phase 5 candidate / authority regressionsがSUCCESS。
- generation snapshot追加後のrun #749ではWindows laneはSUCCESS、LinuxはPath concrete-type判定だけがREDとなり、`isinstance(..., Path)`へ修正済み。
- exact-head `01a39ca2c1fc97c7e1804d7131d67e0941923b47` / run #774 はLinux/WindowsともSUCCESS。そのheadへのCodex independent reviewでP1 2件（workflow YAML runner-label exclusivity、Phase 5 pre-launch target security revalidation）を受領した。
- P1 remediation後のexact head `ad741ef4c20a8d610687256633fadb3e413fa197` / run #800 はLinux/WindowsともSUCCESS。review threadへ修正根拠を返信済み。追加の記録更新後にnew exact-head CIとCodex rereviewを行う。
- PR #226はDraftのまま。human Ready / mergeは未実施で、#216 live pilotは再開していない。

---
## 2026-09-19 — Real Actions Runner `.runner` schema contract（Issue #223）

関連: Issue #223, Issue #216, Issue #221, PR #222

### Added / changed

- #216の2回目のhuman-authorized live registrationで、`config.cmd`がexit 0かつ`Runner successfully added` / `Settings Saved.`を返した後、`runner_readback_attempts=0`のままgeneric `RUNNER_READBACK_FAILED`となった実機事象を根拠にlocal `.runner` validation contractを修正。
- owner-machine read-only characterizationでActions Runner 2.337.0が生成した実ファイルを確認し、authoritative keysが`agentName` / `workFolder` / `ephemeral` / `disableUpdate`のlower camelCaseであることを確定。従来runtimeとdeterministic testsは存在しないPascalCase `AgentName` / `WorkFolder` / `Ephemeral` / `DisableUpdate`を相互に正当化していた。
- runtime validatorを実schemaへ合わせ、wrong name / wrong work folder / non-ephemeral / disable-update missingのfail-closed invariantは維持。
- runtime test fixturesを実schemaへ更新し、旧PascalCase fixtureが再び正当なrunner stateとして通らないregressionを追加。

### Safety / authority boundary

- remote runner stabilization (#221) のbounded retry / wall-clock / attempt evidence contractは変更しない。
- consumed #216 plan/approvalの再利用やregistration retryを許可しない。次回live pilotにはremote runner id 22とlocal generationのhuman-authorized cleanup、merge後のfresh Phase 0 / plan / human approvalが必要。
- Ready / mergeはADR #90によりhuman-finalのまま。

### Validation status

- このentryはIssue #223 Draft実装の一部。exact-head CIとindependent rereviewが完了するまでhuman Ready judgmentへ進まない。

---

## 2026-09-19 — Bounded post-registration runner readback stabilization（Issue #221）

関連: Issue #221, Issue #216, Issue #219, PR #220, Issue #195

### Added / changed

- first human-authorized private-CI live registrationで、registration child exit 0の後に`RUNNER_READBACK_FAILED`となり、fresh reconciliationではexact runner registrationが確認できた実機事象を受け、post-registration runner readbackにbounded stabilizationを追加。
- strict two-sweep primitive `read_all_runner_items()` は弱めず、sweep間runner set変化だけをtyped transientとして識別する。
- post-registrationでは最大6 attempt、1秒間隔に加え、remote readback全体へ15秒のmonotonic wall-clock deadlineを設定する。各`gh api` subprocessにも残り時間をtimeoutとして渡し、delay合計も最大5秒に限定する。deadlineはstrict snapshot完了後とacceptance-time local binding再検証後にも再確認し、期限後のREGISTEREDを禁止する。
- `runner_readback_attempts`は最初のremote requestを実際に開始する境界でのみ加算し、deadline切れでAPIを開始しなかったiterationを証跡上のattemptに数えない。
- retry対象は、(1) sweep間set変化、(2) stable snapshotだがfrozen runnerがまだ見えない場合のみ。duplicate eligible runner、wrong name/label、malformed/pagination異常などは即fail closedし、registration/token/configを再実行しない。
- remote exact snapshotをacceptする直前にlocal `.runner` binding（name / work folder / ephemeral / DisableUpdate）を再検証し、stabilization中のlocal driftをfail closedする。stable snapshot全体はexact eligible runner 1件へ縮約してreadbackを構築し、その構築後にfinal deadline checkを行うことで、大規模snapshot変換や後段scanがdeadline後のREGISTEREDを生まないようにする。
- bounded exhaustionを`RUNNER_READBACK_STABILIZATION_EXHAUSTED` / `RUNNER_VISIBILITY_STABILIZATION_EXHAUSTED`として既存`RUNNER_READBACK_FAILED`に追加記録する。
- live result schemaをv2へ更新し、`runner_readback_attempts`をresult/transcriptへ記録して、実際に何回read-only stabilizationしたかを監査可能にする。

### Safety / authority boundary

- stabilization loopはread-onlyであり、registration credential取得・runner config・workflow dispatch・target executionを含まない。
- consumed human authorizationに対するregistration mutationはexactly-onceのままで、readback uncertaintyを理由に自動再登録しない。
- stable snapshot primitive自体のfail-closed structural validationは維持する。
- #216の既存live attemptはFAILのままで、#219/#220のmergeおよび本修正だけでは再pilotを許可しない。次回live mutationにはfresh Phase 0 / plan / human authorizationが必要。

### Validation status

- このentryはIssue #221 Draft実装の一部。exact-head CIとindependent rereviewが完了するまでhuman Ready judgmentへ進まない。

---

## 2026-09-19 — Windows native-output decoding hardening after live pilot failure（Issue #219）

関連: Issue #219, Issue #216, Issue #207, Issue #195

### Added / changed

- #216のfirst human-authorized private-CI live registrationで、runner登録child自体はexit 0かつGitHub/local runner identityも一致した一方、post-registration readbackが`UnicodeDecodeError`でfail closedした実機事象を根拠に、Windows native process output captureをbytes-firstへ変更。
- UTF-8 strict decodeを優先し、失敗時のみWindows preferred encodingへstrict fallbackする。どちらでもdecodeできないbyte列は明示的uncertaintyとして扱う。
- Ready後Codex reviewで判明したCP932 multibyte境界のtoken-redaction bypassを受け、registration tokenはnative outputのraw bytes段階でdecoderより先に検出・置換し、その検出事実を別フラグで保持して必ずFAILEDへ分類する。decode後の文字列redactionもdefense in depthとして維持する。
- registration childのnative output decodeがuncertainでもchild exit codeを保持し、remote runner mutationが観測された場合はそのrunner idを記録したFAILED resultを返す。registrationの自動retryは行わない。
- CP932 fallback、完全にundecodableなnative output、decode uncertainty後のobserved mutation / no-retryを回帰テストへ追加。

### Safety / authority boundary

- decode fallbackはreplacement decodeで成功扱いにしない。UTF-8 / preferred encodingのどちらでもstrict decodeできない場合はauthoritative PASSへ進めない。
- registration tokenのargv非露出・durable evidence非記録・output redaction境界を維持する。
- #216の2026-09-19 live attemptはFAILのままで、zero-residual safety cleanup完了後も`SELF_HOSTED_PRIVATE_CI_PASS`へ再分類しない。
- 本修正は新しいlive pilot authorizationを与えない。次回live mutationはfresh Phase 0 / deterministic gate / human authorizationを改めて必要とする。

### Validation status

- このentryはIssue #219 Draft実装の一部。exact-head CIとindependent rereviewが完了するまでhuman Ready judgmentへ進まない。

---

## 2026-09-18 — Mutation-time live-registration harness（Issue #217 / Draft PR #218）

関連: Issue #217, Draft PR #218, Issue #216, ADR #90

### Added / changed

- first #216 private-CI pilot向けに、exact canonical planへ結び付いたelevated human approval artifactと、administrator-protectedなone-time consumption markerを導入。
- live mutation境界でexact host / broker / frozen targetを再検証し、非injectableなfrozen-target revalidationをrunner準備前とregistration token取得直前の双方で実施。
- GitHub runner readbackを、2回のcomplete sweepが同一runner setを返すことを要求するstable snapshotに変更し、frozen runner nameまたはscheduler labelのどちらか一方でもcollisionとしてfail closed。
- registration child完了後のmutation reconciliationをboundedに行い、child failure、観測済みremote mutation、readback uncertaintyを区別してauthoritative evidenceへ記録。
- one-time registration tokenをargv・transcript・durable evidenceへ残さないsecrecy boundaryを維持し、runner packageをversionとSHA-256でpinしたfresh ephemeral runner preparationに限定。

### Safety / authority boundary

- このentryおよびPR #218はDraft / 未mergeであり、それ自体ではreal runner registrationもfirst #216 pilotも実行しない。
- harnessはworkflow dispatchとtarget repository code executionを行わない。real credential acquisition、runner registration、pilot executionはこの変更の境界外。
- Ready / mergeの判断はADR #90に従いhuman-finalのまま。

### Validation status

- prior implementation head `932d0e890a1111c60233309b81ee30d1ac6e7daa` でdeterministic-tests #581はSUCCESSし、同exact headに対するclean Codex rereviewでmaterial issueなし。
- このCHANGELOG追加はdoc-onlyの新commitになるため、新しいexact headに対するfresh CIとfinal Codex rereviewを完了するまでhuman Ready judgmentへ進まない。

---

## 2026-09-14 — Public publication: retire self-hosted exact-head fallback

Related: Issue #196

### Changed

- removed the private-era `self-hosted-exact-head` GitHub Actions workflow from the publication candidate;
- retired the implementation-specific self-hosted workflow regression suite and replaced it with a publication regression that rejects any active `self-hosted` / `ac-ci-*` runner path;
- converted the self-hosted runbook into a historical retirement record;
- narrowed the remaining public-readiness path to exact-head validation/review, merge, refreshed publication inventory, the human visibility gate, and post-public protection/hosted-CI verification.

### Boundary

- PR #193 implementation remains isolated and is not modified by this change;
- historical self-hosted design/evidence remains in Git history;
- Ready, merge, repository visibility, history rewrite, and destructive cleanup remain human-final.

---
## 2026-09-14 — Alternate-user launch environment repair（Issue #202 / Draft candidate）

関連: Issue #202, PR #193, Issue #201

### Added / changed

- fresh standard-user characterization on Windows PowerShell 5.1 confirmed that `Start-Process -Credential` with explicit `-WorkingDirectory` launches under the target SID with target-user `PATH` / `TEMP` / `TMP` / `USERPROFILE`, while synthetic parent `GITHUB_*`, `GH_TOKEN`, and GitHub command-file environment variables are absent.
- the same alternate-credential launch with `-LoadUserProfile` remained successful and isolated.
- adding `-UseNewEnvironment` caused exit `-65536` before target payload execution, with or without `-LoadUserProfile`.
- self-hosted fallback target launch therefore removes only `-UseNewEnvironment`; `-Credential`, `-LoadUserProfile`, explicit workspace `-WorkingDirectory`, and target `-NoProfile` remain.
- focused regression rejects any reintroduction of `-UseNewEnvironment` and keeps the target-side forbidden-environment and command-file negative checks.

### Safety / authority boundary

- no silent environment sanitization is added. The target still fails closed if `GITHUB_*` or `GH_TOKEN` appears, so a future launch-boundary regression cannot be hidden by cleanup.
- runner command-file paths remain trusted-parent probe literals and target write access must still fail.
- control/target SIDs, checkout ACL boundary, one-time credential deletion contract, human-final Ready/merge authority, and PR #193 implementation remain unchanged.
- no new real PR #193 pilot is allowed until Issue #202 is merged and a fresh nonce/SID/ephemeral runner is provisioned.

### Validation status

- this entry describes a Draft candidate until exact-head local validation and independent review complete; it does not claim adoption on `main`.

---

## 2026-09-13 — One-time credential deletion contract repair（Issue #201 / Draft PR #204）

関連: Issue #201, Draft PR #204, Issue #202, Draft PR #193

### Added / changed

- real self-hosted pilotで、`ac-runner` が one-time target credential を読取後に `Remove-Item -Force` で削除しようとした箇所が access denied で停止した事象を、Issue #201の独立workstreamとして修正。
- pilot相当の実機characterizationで、credential fileに `Read + Delete + Synchronize`、親directoryに delete-child権限なしという既存の最小authority境界を再現し、plain `Remove-Item` と `[IO.File]::Delete()` は成功、`Remove-Item -Force` のみ失敗する `FORCE_ONLY_FAILURE` を確認。
- workflowのcredential削除を plain `Remove-Item -LiteralPath $credentialFile` に限定し、削除後の `Test-Path` absence checkを維持。削除失敗時はtarget launch前にfail closedする。
- regression testでcredential削除commandのplain formを拘束し、`-Force`再導入と削除失敗時のlaunch到達を拒否。
- runbookに実機characterization結果と、shared credential directoryのwrite/delete-child authorityを広げない方針を記録。

### Safety / authority boundary

- credential fileの既存authority（`Read + Delete + Synchronize`）を維持し、shared parent directoryへのwrite/delete-child権限は追加しない。
- target SIDへのcredential accessは追加しない。characterizationではtarget read、protected sibling delete/write/replace、parent file createがすべてBLOCKされた。
- PR #193の実装は変更しない。`-UseNewEnvironment` によるalternate-user launch問題はIssue #202へ分離。
- Ready / mergeはADR #90に従いhuman-finalのまま。

### Validation status

- code/test/runbook head `eb652f7e2327a9868f22c65ca4697e42e82ff281` で、changed-file scope、focused workflow/ACL regressions、full deterministic suite、Windows junction regression、exact-HEAD保持、clean-tree postconditionがPASS。
- 同headに対するCodex exact-head reviewはmajor issueなし、inline review thread 0。
- このCHANGELOG追加はdoc-onlyの新commitになるため、新headに対するexact-head validationとCodex rereviewを完了するまで、上記prior-head evidenceを最終証拠として流用しない。
- この項目はDraft PR #204の未merge状態を記録し、mainへの採用済み状態を意味しない。

---

## 2026-09-13 — Public repository readiness audit / hosted CI hardening（Issue #196 / Draft PR #203）

関連: Issue #196, Draft PR #203, Issue #201, Issue #202

### Added / changed

- private repository を public へ変更するための repository-local publication contract として `docs/PUBLIC_REPOSITORY_READINESS.md` を追加。
- normal hosted CI の `actions/checkout` を pinned SHA のまま `persist-credentials: false` に固定し、`contents: read` を維持。全 hosted checkout block が credential persistence を無効化することを deterministic regression で保護。
- README に project purpose、active development status、validation command、trust boundary、public-readiness document、MIT License を明示。
- publication audit の bound main を `98d4bb9d9c8396c89c3be7b235a04dd4348e3a03` とし、authenticated mirror を `fetch=0` / `fsck=0` で確認。157 refs（うち76 PR refs）、707 commits を inventory。
- Gitleaks 8.30.1 の full-history scan で5件の `generic-api-key` finding を検出したが、全件を Ed25519 public fixture key と個別確認し、unresolved secret finding 0、history rewrite 不要と判定。
- author/committer identity inventory は707 commits 全件を対象とし、owner / GitHub / Jules bot の期待された identity のみを確認。historical owner Gmail metadata は明示的な human publication decision により受容。
- historical filename/path/blob audit は245 unique paths、secret-like path 0、machine/infrastructure identifier path 0、binary/archive/database path 0 を確認。
- retained Actions artifact は fresh inventory 8件（review artifact 7 + package-lock 1）を全件確認し、credential/private-key publication blocker 0。
- Actions run inventory は479 runs / 5 workflow files を全件取得。430 runs の取得可能な log body を private-key marker / common token-key-secret pattern で走査し candidate run 0 / match group 0。残る49 runs は98 hosted jobs（49 `unittest` + 49 `windows-junction`）すべて runner assignment / workflow step execution 前に終了しており、log body 自体が生成されていないことを確認。
- self-hosted `workflow_dispatch` 2 runs は full log を個別確認し、GitHub auth は masked、one-time password content は未出力。historical machine/runner/SID/nonce/path metadata の実値露出は既存 non-secret infrastructure diagnostics として human decision により受容。

### Safety / authority boundary

- historical non-secret identity/infrastructure metadata の受容は、secret、credential、private key、unrelated personal data の受容を意味しない。
- 新たに durable/public-facing evidence を書く場合は、不要な実機値を `<HOST>` / `<CONTROL_SID>` / `<TARGET_SID>` / `<RUNNER>` / `<NONCE>` / `<WORKSPACE>` / `<CREDENTIAL_ROOT>` 等へ正規化する。commit SHA、Issue/PR/run ID、workflow name、result、failure boundary 等の audit fact は必要に応じて exact に保持する。
- repository visibility change、Ready、merge、history rewrite、destructive cleanup はこの change では行わず、human-final authority を維持。
- human decision により MIT License を選択し、root `LICENSE` を追加。copyright holder は GitHub 公開アカウント名 `oimus1976` とした。
- public repository に bare-metal self-hosted runner を露出しないことを publication blocker として維持。fallback は publication 前に retire/disable するか、#201/#202 および failure/cancellation cleanup contract を含めて remediation + re-verification が必要。
- private-plan capacity block により hosted exact-head CI が runner assignment 前に停止する場合、それを implementation PASS/FAIL とみなさない。public 化後に canonical hosted jobs が実際に GitHub-hosted runner 上で開始・完走することを post-public verification で証明する。
- visibility change 後、`main` protection/ruleset を即時設定して read back するまで publication closeout としない。

### Validation status

- `docs/PUBLIC_REPOSITORY_READINESS.md` は full-history / identity / path / retained artifact / Actions log audit の completed evidence と残る blockers に同期済み。
- prior docs-synchronized head `e0051b6fe638c94ef094d2f56763985cfaa8cc2c` に対する run `34745313182` は `unittest` / `windows-junction` とも `steps=null` で runner execution 前に failure。`HOSTED_CI_NOT_EXECUTED / PRIVATE_CAPACITY_BLOCKED` と分類し、implementation test failure / PASS のいずれにも数えない。
- この項目は Draft PR #203 の未merge状態を記録する。license gate は MIT 選択と root `LICENSE` 追加により完了。最終 Ready gate は self-hosted posture の解決、current exact-head local validation、independent review、および human judgment を要求する。

---

## 2026-08-30 — Codex request amplification observation（Issue #113 / Draft PR #114）

関連: Issue #55, Issue #113, Draft PR #114

### Added / changed

- GitHub-authoritative issue comment / PR review evidenceから、trusted exact-head `@codex review` request、trusted source-head `@codex address that feedback` request、Codex review submissionのexact `commit_id`をread-onlyに集計するobservationを追加。
- serial multi-head review/remediation loopとsame-head duplicate replayを分離し、distinct reviewed heads、distinct loop heads、per-head counts、duplicate countsをconcise JSONで出力する。
- standalone read-only CLI `python -m agent_controller.codex_amplification --repo OWNER/REPO --pr N --policy PATH` を追加し、既存policyの `trusted_review_request_authors` を再利用する。
- malformed / ambiguous GitHub evidenceは `UNCERTAIN` にfail closedし、推測で補完しない。

### Efficiency / authority boundary

- GitHub request数はprovider turn、token、5-hour/weekly allowance、costではない。`provider_turn_count`、token fields、allowance unitsはauthoritative provider/account telemetryがない限りUNKNOWNのままとする。
- UI scraping、interactive `/status` parsing、token estimation、automatic throttling/model downgrade/provider routing/review skippingを追加しない。
- provider write、remediation/review trigger、Ready、merge、Update-branch automationを追加しない。read-only observationのみ。
- PR #112-shaped regression fixtureでserial amplificationとsame-head duplicatesを分離し、deterministic suiteで検証する。
- この項目はDraft PR #114の未merge実装を記録しており、mainへの採用済み状態を意味しない。

---

## 2026-08-29 — Bounded Codex remediation request（Issue #111 / Draft PR #112）

関連: ADR Issue #12, ADR Issue #90, Issue #111, Draft PR #112

### Added / changed

- unresolvedなtrusted Codex findingに対し、固定本文 `@codex address that feedback` だけを投稿するbounded action `REQUEST_CODEX_REMEDIATION` を追加。arbitrary prompt/comment capabilityは公開しない。
- 実行gateをDraft/open/unmerged PR、明示的なnon-base implementation branch、exact current head、exact-head Actions `PASS`、safe scope `SATISFIED`、current-headのunresolved trusted Codex findingに限定。old-head findingやstale evidenceはauthorizationに使用しない。
- authenticated posting identityのallowlist確認後、POST直前にcurrent-headのunresolved trusted Codex finding、head/state/Draft/base ref/repository/commit SHA、policy、およびexact-head Actions `PASS`をfreshに再検証し、計画時のauthorization evidenceから変化していればwriteせずfail closedする。fresh evidence sweep前のbase driftもcallerの元planに対して検出する。threadはroot commentがCodex由来の場合だけCodex findingとし、originating reviewと関連付け、dismissed reviewのthreadはauthorizationから除外する。resolved Codex threadが残すstaleな`CHANGES_REQUESTED` review stateはそのthreadのoriginating reviewに限ってunresolved findingとして扱わず、unrelated threadや別reviewのthreadはreview-level fallbackを抑止しない。
- request publicationのpostconditionは、固定remediation request markerが公開されたことと、その公開後にfreshに再読したPR snapshotがauthorization対象のhead/base/repository/Draft/open targetと一致し続けることの両方を証明する。再読のuncertaintyまたはdrift検出を`REQUEST_PUBLISHED` / `PASS`として報告しない。ただしremediation成功、finding解消、code trust、review approvalを意味しない。
- trustedなsame-source-head markerによりretry/replay/serial requestをdedupeする。ただしGitHub comment creationにdistributed atomic claimはなく、真に同時の複数instanceに対するglobal exactly-onceは保証しない。

### Observed Codex Cloud boundary

- live observationでは、Codex Cloudを利用するにはrepository environmentの作成が必要だった。またCodexが変更を生成した後も、GitHub上のPR headを変更するには独立したbranch-publication step（`Update branch`）が必要であり、remediation requestの投稿やCloud task完了だけではGitHub headは更新されない。
- publication後のresulting codeもuntrustedな新しいcandidateであり、更新されたexact headに対するCI、scope検証、independent reviewへ再投入する。以前のheadに対するevidenceを流用しない。

### Authority / safety boundary

- auto thread resolution、automatic retry/polling、local model turn、Ready、mergeは追加しない。request publication後のfinding状態やbranch publicationをControllerが成功として推定しない。
- Ready / mergeはADR #90に従いhuman-finalのまま。この項目はDraft PR #112の未merge実装を記録しており、mainへの採用済み状態を意味しない。

---

## 2026-08-28 — Exact-head Codex review request（Issue #109 / Draft PR #110）

関連: ADR Issue #12, ADR Issue #90, Issue #55, Issue #109, Draft PR #110

### Added / changed

- repositoryで既に利用しているCodex GitHub integrationの `@codex review` triggerを再利用し、current PR headに対する独立review要求をControllerから行うbounded action `REQUEST_CODEX_REVIEW` を追加。
- `request-codex-review` CLIを追加し、明示policy allowlist、Draft/open PR、exact current head、exact-head Actions `PASS`、safe scope `SATISFIED`、current-head review/request不存在を満たす場合だけ実行可能にする。
- comment write capabilityは汎用化せず、固定本文 `@codex review` と deterministicな不可視exact-head markerだけを投稿する専用mutatorに限定。
- apply直前にpolicyとGitHub evidenceをfreshに再読し、head/state/CI/scope/review evidenceが変化した場合はwriteせずBLOCKED/NOOPへ落とす。
- same-head markerまたはcurrent-head Codex review evidenceがGitHubに存在する場合、再実行・後続別instanceはNOOPとしてreview quotaの重複消費を抑制する。
- PR #107 reviewで見つかったrename/malformed changed-file classを再導入しないよう、新actionはlegacy `inspect_pr.scope_status`をauthorityにせず、raw GitHub filesを検証し `previous_filename` を含むsource/destination双方をscope評価する。

### Safety / efficiency boundary

- Codex review requestはコード承認・Controller PASS・Ready/merge authorizationではない。human-final境界はADR #90のまま。
- Codex local SDK/model turn、provider dispatch、Ready、merge、auto-merge、workflow dispatch/re-run、deploy/releaseは追加しない。
- arbitrary PR comment capabilityを公開せず、review trigger以外の本文をcallerから注入できない。
- GitHub comment creationには「same-head markerが存在しない」こととのatomic compare-and-setがないため、**global exactly-onceは主張しない**。2 Controller、またはreview結果到着とrequest writeが完全同時に競合すると、同一headへ重複review要求が発生し得る。
- marker/review evidenceがGitHubへ反映された後のretry/replay/serial cross-instance runはdeterministicにdedupeする。完全同時raceの残余効果はreview/quota重複に限定され、Ready/merge等のauthorityへ昇格しない。
- このbounded raceだけを消すためのdistributed lock/claim serviceは、実運用で痛みが確認されるまで導入しない。
- token数は推定・捏造せず、review requestの存在とhead bindingをGitHub evidenceとして扱う。

### Validation status

- deterministic testsでpolicy/PR state/exact-head CI/scope/review evidence gates、old-head vs current-head semantics、fixed comment surface、pre-write stale detection、policy revocation、postcondition、replay dedupeを検証する。
- concurrency testは同じpre-write snapshotを同時に見た2 instanceが双方EXECUTABLEになり得ることを意図的に固定し、このsliceがdistributed exactly-onceを保証しないことを契約化する。
- self-reviewで、PR #107のsafe rename normalizationが`objective_target.py`のprivate pathに閉じ、legacy `inspect_pr.scope_status`には波及していないことを検出。新review-request経路ではraw filesを独立にsafe normalizeしてから既存`evaluate_scope()`へ渡すよう修正。
- initial deterministic CI #186は391 tests中1件失敗。pre-write policy revocationでGitHub headを未読のまま`None`を`STALE_HEAD_SHA`と誤分類していたため、「fresh headを実際に観測した場合だけstale判定する」よう修正し、次headのCI #187はSUCCESS。
- この項目はDraft PR #110の未merge実装を記録しており、mainへの採用済み状態を意味しない。
- final merge gateはCHANGELOG反映後のexact-head deterministic CIと、同headへのindependent Codex review。Ready / mergeはhuman-final。

---

## 2026-08-28 — Objective GitHub target verification after live Codex completion（Issue #106 / Draft PR #107）

関連: ADR Issue #12, ADR Issue #90, Issue #55, Issue #91, Issue #106, Draft PR #107

### Added / changed

- live Codex の terminal `ARTIFACT_READY` + `SUCCESS` を、成果物の成功証明ではなく **objective GitHub verification を開始する trigger** として利用する one-shot composition を追加。
- Controller が明示的に保持する `GitHubTargetExpectation(repo, ref)` と、GitHub fresh read から得る `ObjectiveGitHubTargetEvidence` を分離。
- explicit branch ref を GitHub から fresh resolve し、immutable candidate SHA、`expected_start_sha` からの ancestry、changed-file scope を独立検証する read-only 経路を追加。
- GitHub evidence に `github_observed_at` を保持し、point-in-time の objective evidence として freshness / audit の基礎を残す。
- `verify-codex-target` CLI を追加し、PR #105 の disposable Codex snapshot observation と objective GitHub target verification を接続。
- GitHub read adapter は既存 authenticated GET transport を再利用し、branch ref / compare の read-only surface のみに限定。
- GitHub compare の changed-file set が 300 件に達する場合は truncation の可能性を理由に scope PASS を推定せず fail closed。

### Authority / safety boundary

- `ArtifactEvidence.provider_reported_ref` / `provider_reported_sha` に Controller 設定値を偽装して流用しない。
- Codex assistant prose、command output、item content、thread `gitInfo` は final GitHub artifact identity の authority としない。
- target identity は Controller-owned task/config input、resolved SHA / ancestry / scope は GitHub-owned objective facts として区別する。
- provider terminal success だけでは Controller PASS にしない。provider completion後も GitHub target が unchanged / divergent / scope violation / malformed / unavailable なら PASS しない。
- provider observation / binding が不整合・malformed・unavailable の場合、GitHub verification を開始せず BLOCKED / UNCERTAIN に fail closed。
- source Codex home isolation、approval reject、finite timeout、SDK pin、unknown-status fail-closed は PR #105 の境界を維持する。
- provider dispatch / continued turn / remediation、GitHub write、review trigger、Ready、merge、auto-merge、workflow dispatch、release / deploy は追加しない。
- Ready / merge は ADR #90 に従い human-final のまま。

### Validation status

- deterministic testsで terminal provider success が必要条件だが十分条件ではないこと、Controller explicit target が provider `gitInfo` より優先されること、unchanged / divergent / scope violation / read failure / malformed observation が PASS しないことを検証する。
- self-review で初期実装の GitHub evidence に観測時刻がない freshness / audit 欠落を検出し、`github_observed_at` を追加して修正。
- exact-head `efa94a0904217f67fdc6ecbf329ac46b6278ff4b` のCodex reviewで、rename時に`previous_filename`をscope判定していないP1と、malformed changed-file entryがdenied-only policyでPASSし得るP2を検出。
- P1/P2は、GitHub changed-file entryの`filename` / `changes` / 任意`previous_filename`をscope評価前に検証し、renameのsource/destination双方を既存`evaluate_scope()`へ渡すよう修正。denied sourceからallowed destinationへのrenameとmalformed entryの回帰テストを追加。
- この項目は Draft PR #107 の未merge実装を記録しており、mainへの採用済み状態を意味しない。
- final merge gate は review remediation反映後の exact-head deterministic CI と exact-head independent re-review。Ready / merge は human-final。

---

## 2026-08-27 — Codex observation source-home isolation（Issue #104 / Draft）

関連: ADR Issue #12, ADR Issue #90, Issue #102, PR #103, Issue #104

### Safety-boundary correction

- PR #103 merge 後の Windows 実機 negative smoke で、公式 app-server に送った provider RPC が `thread/read` だけでも、app-server 起動時に `CODEX_HOME` へ `installation_id`、SQLite state/log/memory/queue DB、system skills、temporary helper files 等が作成されることを確認。
- したがって、PR #103 でいう「read-only」は **provider lifecycle / model turn / approval / task mutation を行わない**という意味では維持されるが、**owner-machine / local filesystem write-free** を意味しない。以前の表現をこの点で訂正する。
- exact upstream `0.147.0` を確認した結果、app-server startup の state persistence を無効化する公式 read-only / non-persistent mode は見つからなかった。`installation_id` は起動時に read+write+create で開かれ、state runtime も初期化/backfill される。
- このため、実ユーザーの Codex Desktop / CLI `CODEX_HOME` を app-server に直接渡す運用を禁止し、positive real-thread smoke も source-home isolation 実装まで停止した。

### Draft implementation

- `CodexOfficialSdkReadClient` は app-server のローカル書込み先となる **明示的な absolute `codex_home`** を必須化し、継承/defaultの `CODEX_HOME` に依存しないよう変更。
- 公式 Python SDK の `CodexConfig.env` を使い、app-server 子プロセスにのみ disposable `CODEX_HOME` を注入する。
- 新しい `CodexSnapshotReadClient` は、明示した source Codex home から対象threadの persisted rolloutだけを検索し、一時 `CODEX_HOME` へ相対pathを保ってコピーしてから公式 `thread/read` を実行する。
- source home の `state_*.sqlite`、WAL/SHM、installation state、skills、その他threadは snapshotへコピーしない。app-serverが必要とするDB/backfillは disposable snapshot側だけで生成させる。
- rolloutは `sessions/` / `archived_sessions/` 配下の canonical UUID に一致する単一 `.jsonl` または `.jsonl.zst` に限定。missing / ambiguous / symlink / source-home外へのpath escape は fail closed。
- source rolloutを copy前・copy後・観測後に SHA-256 で照合し、copy mismatch または観測中のsource変更を stale evidence としてfail closedする。
- `observe-codex` CLI は `--source-codex-home` を必須化し、ユーザー向け経路を `CodexSnapshotReadClient` のみに変更。source homeそのものをSDK/app-serverへ渡す直接経路をCLIから除外。

### Safety / trust boundary

- `provider_read_only` と `owner_machine_write_free` を別の性質として扱う。公式 app-server のstartup writeは disposable Controller-owned pathのみに閉じ込める。
- source Codex homeはController自身が対象rolloutをread/hash/copyするだけで、公式 app-server processには渡さない。
- snapshotは evidence-at-copy-time として扱い、source evidenceが観測中に変化した場合は成功を推定しない。
- provider completionは引き続き `ARTIFACT_READY` / terminal claimまでで、Controller `PASS` ではない。
- approval handler reject、SDK version pin、timeout、unknown-status fail-closed、LEVEL 3 human-finalはPR #103の境界を維持する。

### Validation status

- deterministic testsを追加し、target rolloutのみのcopy、source DB/other rollout非copy、disposable SDK home、plain/compressed rollout、ambiguous/missing/invalid ID、観測中source変更のfail-closed、CLIのsnapshot-only routingを検証する。
- この項目は Issue #104 の Draft 実装を記録しており、mainへの採用済み状態を意味しない。
- initial Codex reviewで、snapshot parentがsource home配下へ解決される場合にapp-server startup writeが実homeへ戻り得るP1を検出した。
- P1は、effective temp parentをTemporaryDirectory作成前にresolveし、source homeと同一・配下・symlink経由・default temp経由のoverlapをSDK起動前にfail closedするよう修正。exact-head `0769b4607a9f13824a643da0086055e846e9998f` のCodex re-reviewでmajor issueなしを確認し、review threadをresolvedとした。
- 同code treeをWindows実機で deterministic suite 335 tests 実行し、全件OKを確認した。
- merge gateとしてfinal exact-head CI、final exact-head independent review、positive real-thread smokeを要求し、prior-head evidenceから成功を推定しない。Ready / merge はADR #90に従いhuman-finalのまま。

---

## 2026-08-27 — Live Codex read-only observation（Draft PR #103）

関連: ADR Issue #12, ADR Issue #90, Issue #102, Draft PR #103

### Added / changed

- 既存の `ProviderReadClient -> CodexObservationAdapter -> map_codex_observation()` 経路へ、実Codex threadを一回だけ読む `CodexOfficialSdkReadClient` を追加。
- 当初検討した bespoke stdio / JSON-RPC transport は採用せず、公式 `openai-codex` Python package 内の app-server client と typed `thread_read()` を再利用。
- `observe-codex --thread-id ...` を追加し、既存thread IDを明示して一回だけ観測できるCLI境界を追加。
- optional live-provider dependency を `requirements-codex.txt` に `openai-codex==0.147.0` として固定。低レベルapp-server client依存のversion driftはfail closedする。
- optional `--codex-bin` で明示的なCodex executable pathを指定可能。未指定時は公式SDKがbundled/resolved runtimeを選ぶ。
- official `thread/read` responseからprovider prose/item contentを保持せず、thread/turn statusとopaque thread IDだけを既存mapper vocabularyへ投影。
- finite Controller-side timeoutを追加。upstream low-level request waiterが無期限に待つ場合はofficial clientをcloseしてfail closedする。

### Safety / trust boundary

- `thread.status` は既知の `notLoaded` / `idle` / `systemError` / `active` だけを受理し、missing/unknown statusは過去turnが`completed`でも成功claimへ昇格させない。
- `active` は実行中、`systemError` はfailure、`idle/notLoaded`単独は成功と推定しない。
- latest turn `completed` はprovider terminal success claim / `ARTIFACT_READY`までであり、Controller `PASS` ではない。
- thread ID不一致、malformed response、SDK version/API drift、timeoutは成功へ推定せずfail closed。
- official low-level `CodexClient` の既定approval handlerがapproval requestをacceptし得るため、その既定handlerを使用しない。read-only observerではserver-initiated requestを明示的に例外化し、approval/mutationへ進ませない。
- このsliceは `start` / `initialize` / `thread_read` / `close` のapp-server lifecycle/read以外のprovider操作を要求しない。thread/turn start、resume、send、steer、interrupt、approval、dispatch、GitHub Ready/merge、deploy/release等は追加しない。
- deterministic CIはfake SDK clientのみを使用し、live Codex account/binaryを要求しない。

### Review remediation

- initial exact-head Codex reviewで、live dependency未宣言（P1）とunknown thread statusからhistorical completed turnをsuccessへ昇格できる問題（P2）が指摘された。
- P1は `requirements-codex.txt` の追加とSDK version固定で修正。
- P2はknown thread status validationをterminal-turn判定より先に行うよう修正し、regression testを追加。
- self-reviewで、公式low-level clientのconstructor契約・request timeout欠如・既定auto-approval handlerを一次ソースから確認し、explicit config / timeout / reject handlerへ修正。

### Validation status

- この項目はDraft PR #103の未merge実装を記録しており、mainへの採用済み状態を意味しない。
- Ready / merge はADR #90に従いhuman-finalのまま。

---

## 2026-08-26 — MVP human-final loop（Draft PR #101）

関連: ADR Issue #90, Issue #100, Draft PR #101

### Added / changed

- watcher の fresh objective observation に `current_draft` / `current_merged` / `current_state_enum` を明示的に含める。
- human-attention queue に表示専用の `human_action` を追加。
- verified `REVIEW_READY` の Draft PR は `MARK_READY_FOR_REVIEW`、non-Draft open PR は `MERGE` を一つの明示的な人間操作として提示する。
- human action 後は acknowledgement token を作らず、次の通常の read-only watch が GitHub authoritative state を再読して次の action または `DONE` へ進む。
- closed-without-merge と merged terminal state を区別して表示する。
- GitHub PR details で `draft` / `merged` が欠落した場合、`False` に補完せず unknown のまま fail closed する。

### Safety / trust boundary

- `human_action` は authorization ではなく表示情報のみ。
- `human_action` の提示には nonempty current head、exact-head Actions `PASS`、`scope_status=SATISFIED`、`graphql_error=false`、coherent current PR state を要求する。
- inspection/API failure 時は last-known-good の draft/merged/state を current action basis として再利用しない。
- contradictory / missing evidence は `NEEDS_ATTENTION` に fail closed し、Ready / merge を提示しない。
- Controller code に Ready / merge / auto-merge その他の LEVEL 3 mutation capability を追加しない。
- Phase 4B の write-capable reconciler は LEVEL 3 human-final flow には再利用しない。

### Validation status

- exact head `ae1b2427af4924910dd6300237b3b2ab03bca210` で deterministic Actions CI success。
- 同 head に対する Codex independent review は major issue なし。
- この項目は Draft PR #101 の未merge実装を記録しており、main への採用済み状態を意味しない。

---

## 2026-08-30 — Live official Jules API adapter slice (v1alpha)

関連: ADR Issue #12, ADR Issue #90, Issue #116

### Added / changed

- 既存の `ProviderDispatchClient` および `ProviderReadClient` 抽象の背後に、公式 Jules REST API (`v1alpha`) に直接接続する `JulesApiClient` (`agent_controller/jules_live.py`) を追加。`urllib.request` のみを使用し外部依存を持たない。
- `JulesDispatchClient` を追加し、明確に指定された `controller_task_id` / `operation_id` / `repo` / `expected_start_ref` / `expected_start_sha` から `POST /v1alpha/sessions` (`requirePlanApproval=True`, `automationMode="AUTOMATION_MODE_UNSPECIFIED"`) を呼び出して `ProviderOperationRef` を生成。
- `JulesReadClient` を追加し、`GET /v1alpha/sessions/{id}` から生の Jules セッションデータを取り出し。
- `map_jules_observation` を更新し、公式 `v1alpha` API の `state` フィールド (`QUEUED`, `IN_PROGRESS`, `AWAITING_USER_FEEDBACK`, `PAUSED`) および `updateTime` を認識・マッピング可能に拡張。不明なステータスは `UNCERTAIN` へ fail closed。
- CLI コマンド `dispatch-jules` および `observe-jules` を追加。

### Safety / credential boundary

- 認証キーは `JULES_API_KEY` 環境変数または明示設定からのみ取得し、`X-Goog-Api-Key` HTTP ヘッダーとして送信。
- ネットワーク要求前にキーの存在をチェックし、キーが欠落している場合は即座に fail closed。
- エラーハンドリングにおいて例外メッセージ中の API キー文字列をサニタイズ (`[REDACTED]`) し、キーの漏洩・ログ・出力・永続化を防止。
- テストおよび CI はインジェクトされた偽のトランスポートを用い、外部の Jules ライブ API に一切依存しない。
- 検出された `COMPLETED` ステータスは provider の成果物準備完了の主張 (`ARTIFACT_READY` / `TerminalClaim.SUCCESS`) であり、Controller の最終評価 (Controller PASS) や GitHub への自動公開証明ではない。
- Ready / merge は ADR #90 に従い human-final のまま。

---

## [Unreleased] — Phase 4C-PN1 provider-neutral proof

### 2026-08-24 — provider-neutral contract proof を実装中

関連: Issue #14, ADR Issue #12, reset Issue #13

#### Added

- `agent_controller/provider_contract.py` を追加し、provider-neutral な最小モデルを導入。
  - `TaskBinding`
  - `ProviderOperationRef`
  - `AgentObservation`
  - `ArtifactEvidence`
  - `ObjectiveScope`
  - provider-neutral `ControllerState` の必要最小 subset
  - `AwaitingInput`
  - `TerminalClaim`
  - `VerificationResult`
  - `VerificationSource`
- `AgentAdapter` Protocol を導入。
- provider-neutral contract tests を追加。
- Jules と Codex の二つの異なる provider fixture が、同じ Controller contract / flow を通る dual-provider proof を追加。
- `agent_controller/provider_mappers.py` を追加。
  - `map_jules_observation()`
  - `map_codex_observation()`
- Jules / Codex の provider-native raw state を pure mapper で `AgentObservation` に正規化するテストを追加。
- fixture adapter の `observe()` を pure mapper 経由へ変更し、adapter が `AgentObservation` を直接組み立てない責務分離を固定。
- `agent_controller/provider_clients.py` を追加し、観測専用の `ProviderReadClient` Protocol を導入。
  - mandatory surface は `get_operation_raw()` の1メソッドのみ。
  - official SDK / CLI / Action result / fixture のいずれでも薄くラップできる read-only 境界とした。
- `agent_controller/provider_adapters.py` を追加。
  - `JulesObservationAdapter`
  - `CodexObservationAdapter`
- production側の観測専用adapterを、`ProviderReadClient -> raw payload -> pure mapper -> AgentObservation` の構造で追加。
- provider target mismatch を client read 前に拒否する deterministic test を追加。
- `agent_controller/provider_artifacts.py` を追加。
  - `ProviderArtifactReadClient`
  - `map_jules_artifact()`
  - `map_codex_artifact()`
  - `JulesArtifactAdapter`
  - `CodexArtifactAdapter`
- provider-reported artifact の取得を observation client とは別 capability に分離。
- `ProviderArtifactReadClient -> raw artifact -> pure artifact mapper -> ArtifactEvidence` の read-only 経路を追加。
- Codex の review-only artifact を code publication なしで表現できる deterministic test を追加。
- `agent_controller/artifact_verifier.py` を追加。
  - read-only `GitHubArtifactReadClient` Protocol
  - `verify_github_artifact()`
- provider-reported artifact を provider 名に依存せず、GitHub objective facts で独立検証する共通経路を追加。
- GitHub ref resolution、provider-reported SHA 一致、start SHA からの freshness、ancestry、changed-file scope を順に検証。
- Phase 3A の `evaluate_scope()` を再利用し、path-scope policy を二重実装しない構造とした。

#### Changed

- 当初 `AgentAdapter` に含まれていた `capabilities` property を mandatory surface から除外。
- core が必須とする adapter surface を次の3操作だけに縮小。
  - `dispatch()`
  - `observe()`
  - `collect_artifacts()`
- optional capability は provider asymmetry を保ったまま、core mandatory protocol とは別に扱う方針を明確化。
- read-only observation adapter は、不要な `dispatch()` のダミー実装を持たせず、現段階では意図的に full `AgentAdapter` を満たさない設計とした。
- artifact read capability も operation observation と分離し、provider が一方だけを提供する場合に不要な capability を強制しない設計とした。
- artifact verification は provider adapter 内では行わず、共通の GitHub verifier へ分離した。

#### Safety / trust boundary

- Jules / Codex / Manus 固有の lifecycle state を Controller core state に入れない。
- provider raw state は opaque evidence として保持し、core が provider 名で分岐しない構造を目標とする。
- unknown / malformed provider state は推測で成功状態へ寄せず `UNCERTAIN` に fail closed。
- provider が成功・完了・commit 作成を主張しても、それだけでは Controller PASS にしない。
- `provider_reported_sha` と `verified_sha` を分離し、provider 自己申告 artifact を独立検証済みとして扱わない。
- provider-specific network transport はこの proof slice では実装しない。
- `ProviderReadClient` は approve / send / retry / cancel / dispatch / create / update / delete / merge / deploy 等の mutation surface を持たない。
- observation adapter も dispatch / mutation authority を持たず、read-only slice に不要な権限を導入しない。
- `ProviderArtifactReadClient` は artifact read のみを持ち、mutation surface を持たない。
- provider が ref / SHA / content hash を報告しても、artifact mapper / adapter は `independently_verified=True` を設定しない。
- unparseable artifact は `artifact_kind="unknown"` / `freshness_basis="provider_report_unparseable"` として保持し、成功や検証済み状態へ推定しない。
- artifact adapter の provider target mismatch は client read 前に拒否する。
- GitHub verifier だけが `independently_verified=True` / `verification_result=PASS` へ昇格できる。
- ref / SHA / ancestry / scope の明確な不一致は `FAIL`、必要binding不足は `BLOCKED`、GitHub read/compare不確実性は `UNCERTAIN` として区別する。
- unchanged start SHA は fresh artifact と認めない。
- Jules と Codex で verifier rules を分岐しない。

#### Commits reconstructed for this slice

- `6eeded2aa3ea93be7b0dfd7306829377b2e23f13` — provider-neutral contract models を追加。
- `a3e59e23244f91d033d1550f8a04c1a7233ff9ea` — `AgentAdapter` mandatory surface を3操作へ修正。
- `816ea118835f20694f730574375c1b5ab98c3620` — provider-neutral contract tests を追加。
- `1ac0d5c35d8369bc467951df512fb4617ad0c93f` — Jules / Codex dual-provider contract flow proof を追加。
- `f2133e060e04a9a5b580e1662a8d9f4d0d408623` — pure Jules / Codex observation mapper を追加。
- `9c6592502b85102d5ffbde4459ffa2ced9dc4cbd` — provider mapper tests を追加。
- `f203a9e4611d78c3295c9449c4a5934ac04d2284` — fixture adapter を pure mapper 経由へ変更。
- `20d4c77db832a7095863cc27ad0e3c747a69d420` — reconstructed `CHANGELOG.md` を導入。
- `b55196f7ea7efbc874c8fa5a408073133570dd77` — read-only `ProviderReadClient` contract を追加。
- `48bb4f823bdecae3d4807434ce686c7fcbfc2fdc` — fixture flow を injected read client 経由へ変更。
- `506e5548545e3a3339e5119e7deb5ed04f4c1447` — read-only client boundary tests を追加。
- `bed1d852c7f9d155bf3b33b032ba5ad419a4ce13` — production read-only Jules / Codex observation adapters を追加。
- `6460387d70d9eb95f51b01e51a1769cf15c9d517` — observation adapter responsibility / authority boundary tests を追加。
- `9b3ba83ee51f180f819650d4d16c8bcf3611e5c8` — read-only observation boundary を CHANGELOG に記録。
- `a1d244d017407787fbaf4023c15b5744bf3f5f9b` — provider artifact read / mapping / adapter boundaries を追加。
- `200e29f51dd72c041f99f17a0e7f136cd3466491` — artifact trust / capability boundary tests を追加。
- `2e50e81d662268b17efffccf1b5f3e1e963bfecf` — provider artifact boundary を CHANGELOG に記録。
- `5cc1588158e6b7cf52f12f8f2f8cf72b6df760a2` — provider-neutral GitHub artifact verifier を追加。
- `6c7a35f1ca30fea6f47d4b3b0b47e22e37afca3b` — artifact verifier tests を追加。

---

## [Unreleased]

関連: Issue #168, PR #169

### Added

- provider-capacity observation/recommendation boundaryを明示。
- bounded freshness semantics (有効期限) の導入によるstale observation失効の確実化。
- paid-usage boundary、review-provider preservation の要件を明示。
- recommendation-only / no-side-effect authority を維持する設計。

---

## 2026-08-23 — Phase 4C architecture reset / provider-neutral decision

関連: Issue #10, Draft PR #11, ADR Issue #12, Issue #13, Issue #14

### Background

Phase 4B 後、残っていた人手の relay は Jules session の作成・状態確認・plan approval・message transport・GitHub artifact handoff だった。

そのため Issue #10 では、Jules REST transport と GitHub artifact handoff を Controller 内に実装する方向を定義した。

Draft PR #11 `Phase 4C: Automate Jules REST transport and GitHub artifact handoff` が作成され、Jules REST transport / lifecycle / persistence / GitHub verification をまとめて実装する prototype が進んだ。

### Architecture correction

その後、ADR Issue #12 で standing architecture を変更・明文化。

- Agent Controller は **provider-neutral control plane** とする。
- Jules 固有 orchestrator にしない。
- Jules / Codex / owner-machine execution / future providers は adapter 後段の heterogeneous worker とする。
- provider transport は reuse-first とし、次の優先順位を採用。
  1. official stable API / CLI / Action
  2. official or vendor-maintained SDK / extension
  3. established OSS
  4. thin wrapper / adapter
  5. custom implementation は Controller 固有の gap に限定
- 少なくとも二つの materially different provider で検証するまで、provider-neutral contract を固定しない。
- agent は untrusted worker とし、agent claim は advisory とする。

Issue #13 で Phase 4C を reset。

- PR #11 を requirements-discovery / Jules-adapter prototype と再分類。
- PR #11 の内容を KEEP / REPLACE / DELETE の観点で監査。
- bespoke Jules REST transport を Controller core として継続しない方針を採用。
- Jules は公式 `@google/jules-sdk` 等を優先。
- Codex は公式 SDK / CLI / GitHub integration / Action を優先。
- Controller 固有 custom code は approval / evidence / stale detection / GitHub authority / freshness / audit 等へ限定。

Issue #14 で Phase 4C-PN1 を定義し、provider-neutral contract を Jules と Codex の双方で証明する方向へ移行。

### PR #11 status

- Draft
- open
- unmerged
- historical prototype / requirements-discovery evidence として保持
- PN1 中には merge / remediation push を行わない方針

---

## 2026-08-23 — Phase 4B: deterministic reconciliation

関連: Issue #8, PR #9

Merged main: `1cda192b8013f40faa3deabfe44955a1394630e5`

### Added

- Phase 3B observation と Phase 4A executor を接続する one-cycle reconciliation primitive を追加。
- `reconcile-pr` CLI を追加。
- objective transition を action planning / execution へ接続。
- first observation は baseline establishment のみとし、初回観測で mutation しない semantics を導入。
- duplicate action suppression 用の action receipt persistence を導入。
- verified postcondition 後にのみ success receipt を記録する設計を採用。

### Safety / trust boundary

- Phase 4B 自体は新しい GitHub write capability を追加しない。
- mutation capability は Phase 4A の `ENSURE_DRAFT` のみ。
- fail-closed observation で last-known-good state を上書きしない。
- stale target/head/state は execution 前に再確認し block。
- duplicate / consumed transition からの再mutationを抑制。
- agent-authored token を receipt authority として使わない。

### Notable remediation

- reconciliation target に lock identity を binding し、concurrency leak を修正。

---

## 2026-08-22 — Phase 4A: deterministic low-risk executor

関連: Issue #6, PR #7

Merged main: `f979ea2c5705553d78370d711bc8c30f960234d0`

### Added

- 初の write-capable Controller slice を追加。
- mutation は `ENSURE_DRAFT` のみに限定。
- explicit local policy による allowlist gate を追加。
- dry-run / apply separation を導入。
- plan と execution を target/head に binding。
- mutation 直前の GitHub re-read と stale detection を導入。
- mutation 後の objective postcondition verification を追加。
- repeated execution の idempotency をテスト。

### Safety / trust boundary

- policy absent / malformed / action not allowlisted は BLOCKED。
- closed / merged / stale / contradictory evidence / API failure は fail closed。
- merge、Ready-for-review、comment、label、review request、branch/ref/file write、workflow dispatch、Jules/Codex trigger、release/deploy 等の capability を executor に持たせない。
- `--apply` は action set を広げず、単一cycleの既承認 low-risk action だけを許可。

---

## 2026-08-22 — Phase 3B: read-only PR watcher

関連: Issue #4, PR #5

Merged main: `574877c6758864a6e92b275d46d41c2570fab042`

### Added

- Phase 3A inspector を繰り返し利用する read-only PR watcher を追加。
- `watch-pr` / deterministic `--once` behavior を追加。
- previous / current observation の比較と state-transition detection を追加。
- head SHA、classification、Draft/open/merged、evidence availability の変化を transition evidence として扱う。
- local state persistence を導入。

### Safety / trust boundary

- identical observation は duplicate transition を発生させない。
- head SHA の変更だけを progress / success と見なさず、必ず再inspection。
- inspector/API failure は explicit fail-closed observation として扱う。
- inspection failure 時に last-known-good state を synthetic uncertainty で上書きしないよう remediation。
- corrupt prior local state を明示的に検出。
- GitHub write / agent trigger は導入しない。

---

## 2026-08-20 — Phase 3A: read-only GitHub PR completion detector

関連: Issue #2, PR #3

Merged main: `dea58b77480e925237a5bfd3b1015741cde122bc`

### Added

- `inspect-pr` CLI を追加。
- GitHub の objective evidence から PR orchestration state を判定する read-only inspector を実装。
- PR state / Draft / base / head SHA / changed files / comments / reviews / review threads / reactions / CI checks を観測。
- `IMPLEMENTATION_READY` / `REVIEW_READY` / `NEEDS_REVIEW` 等の分類を導入。
- current-head SHA に review evidence を binding。
- changed-file scope policy (`allowed_paths`, `denied_paths`, docs-only handling) を導入。
- GraphQL review thread pagination、check-run error handling、diff summary 等を追加。

### Safety / trust boundary

- agent self-report は advisory only。
- commit count / head change だけでは meaningful implementation と判定しない。
- stale review を current head に適用しない。
- reaction-only clean review は SHA binding の信頼性が不足する場合 fail closed。
- scope policy がない / evidence が不明な場合は成功へ推定しない。
- Phase 3A は GitHub write capability を持たない。

### Validation rationale

初期 validation target として `oimus1976/calendar-csv2ics-converter` PR #5 を利用する設計が Issue #2 に記録されている。

---

## 2026-08-20 — Trust-boundary specification / pre-Controller experiment reconstruction

関連: Issue #1

Agent Controller 本体の実装以前に、`oimus1976/calendar-csv2ics-converter` を使い、Jules を implementation worker、Codex を independent reviewer とする実験を実施。

Issue #1 に保存された主要観測:

- Jules は repository inspection、実装、test追加、commit、push、PR作成まで実行できた。
- 指示では Draft PR が要求されていたが、Jules が non-Draft PR を作成し delivery boundary violation が発生。
- Codex が independent review で test discovery / execution に関する P2 concern を検出。
- Jules が remediation を行い clean clone validation を報告。
- follow-up Jules commit の一つは parent SHA は変わったが effective diff が空であり、commit 数だけでは progress を証明できないことを確認。
- Codex を latest head に対して再実行し、最新SHAに対する clean result を得る必要があった。
- implementation / review / fix / re-review の loop を GitHub artifacts から観測可能であることを確認。

### Core rules derived

- GitHub artifacts / refs / SHA / diffs / checks / review state を primary evidence とする。
- agent self-classification / UI state / completion message を authority としない。
- LEVEL 3 は capability-gated とし、merge / production / irreversible effect 等には explicit human approval を要求する。
- indirect / cumulative effects も risk classification に含める。
- implementation readiness は artifact-based predicate とする。
- independent review は reviewed SHA に binding する。
- human-gate readiness と agent completion を分離する。

### Historical gap

Issue #1 は次の experiment として Phase 1B Jules REST API observation を示唆しているが、現時点の `agent-controller` repository で検索できた durable Issue / PR からは、Phase 1B および Phase 2 の独立した実装履歴を十分に再構成できていない。

この期間は推測で補完せず、追加の一次情報が見つかった場合に追記する。

---

## 2026-08-20 — Repository initialized

Initial commit: `1b5a4b5423a22e1e31ecc4e76a8ede19b28a8674`

Agent Controller repository の初期commit。

---

## Historical references

主要な durable records:

- Issue #1 — GitHub-grounded completion detection / trust boundaries
- Issue #2 / PR #3 — Phase 3A PR Inspector
- Issue #4 / PR #5 — Phase 3B PR Watcher
- Issue #6 / PR #7 — Phase 4A deterministic `ENSURE_DRAFT` executor
- Issue #8 / PR #9 — Phase 4B reconciliation
- Issue #10 / Draft PR #11 — original Jules-centric Phase 4C prototype
- Issue #12 — provider-neutral / reuse-first architecture ADR
- Issue #13 — Phase 4C architecture reset and PR #11 KEEP / REPLACE / DELETE audit
- Issue #14 — Phase 4C-PN1 provider-neutral proof slice

今後は、意味のある Phase / architecture / authority boundary の変更を merge する際に、この CHANGELOG も同じ変更系列で更新する。
