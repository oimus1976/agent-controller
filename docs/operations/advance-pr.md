# PRの正式判定を読む

`advance-pr` は、Draft PRの最新HEADについて、CI、独立レビュー、変更範囲を毎回GitHubから読み直し、判定をJSONで返す。読み取り専用で、投稿、待機、Ready、マージはしない。レビューの依頼、待機、修正の往復は、T3 Codeと[依頼文のひな形](t3-code-request-template.md)が受け持つ。

リポジトリのrootで実行する。非公開リポジトリの読み取りには、環境変数 `GITHUB_TOKEN` が必要。トークンをファイルや公開の記録に書かない。

```text
python -m agent_controller.cli advance-pr --repo OWNER/REPO --pr 123 --allowed-paths "src/*" "tests/*"
```

`--allowed-paths` には、Issueで決めた変更範囲を渡す。省くと `STOP_SCOPE` になる。範囲外のファイルを禁じる `--denied-paths` も使える。

| state | 意味と次の操作 |
|---|---|
| `HUMAN_GATE_READY` | 最新HEADのCIが成功し、レビューが `CLEAN`。[規則§2](../governance/rules.md)の条件を確かめる |
| `WAIT_CI` | CIの完了を待って、もう一度実行する |
| `STOP_CI` | CIが失敗したか、結果を読めない。原因を調べる |
| `REQUEST_REVIEW` | 最新HEADのレビューがまだない。実装した担当とは別のAIに依頼する |
| `WAIT_CURRENT_HEAD_REVIEW` | レビューの途中。完了後にもう一度実行する |
| `STOP_FINDINGS` | 未解決の指摘がある。直すか答えて、新しいHEADでレビューを受け直す |
| `STOP_SCOPE` | 変更ファイルが範囲外、または範囲を確かめられない |
| `STOP_HEAD_CHANGED` | 読み取り中にHEADが変わった。新しいHEADでやり直す |
| `STOP_TARGET` | 対象が、同じリポジトリの開いているDraft PRではない |
| `STOP_REVIEW_EVIDENCE` / `STOP_EVIDENCE` | GitHubの記録を最後まで読めない。読める状態になってからやり直す |

判定は、最新HEADに付いた指摘だけを見る。マージの前には、[規則§4](../governance/rules.md)に従い、古いHEADのものも含めて全スレッドが解決済みかを別に確かめる。

`inspect-pr` は、同じ記録から分類（`REVIEW_READY` など）とHEADだけを短く表示する。
