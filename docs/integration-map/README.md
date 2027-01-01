# マルチエージェント連携図

![マルチエージェント連携図](map.svg)

複数のAIをつなぐ構成図。濃い部分はできているもの、薄い部分はまだないもの。Issue [#374](https://github.com/oimus1976/agent-controller/issues/374) で管理する。

この図は構想と進み具合を見るためのもので、規則や作業の権限は与えない。Agent Controllerの役割は [`PROJECT_STATUS.md`](../../PROJECT_STATUS.md) を正とする。

## 管理の決まり

- 図の変更は、このフォルダーの [`map.svg`](map.svg) をPRで直す。変更履歴はGitで見る。
- Google Driveの「マルチエージェント連携図（進捗ゴースト版）.html」は閲覧用の写し。元の絵との切り替えと重ね合わせができる。PRの内容を反映し、Driveだけを直すことはしない。
- 掲示板の接続先と認証情報は、このフォルダーに書かない。Driveの写しだけに接続先がある。

## 変更履歴

### 第4版（2027-01-01）

- 台帳の置き場を「Durable Object のSQLite」から「最初はD1のSQLite」に改めた（本人決定、Issue [#378](https://github.com/oimus1976/agent-controller/issues/378)）。台帳はまだ設計だけで、薄い表示のまま。

### 第3版（2027-01-01）

今の環境と違っていた3点を図に反映した（Issue [#376](https://github.com/oimus1976/agent-controller/issues/376)）。

- 実行の環境: 「Mac 環境」を「Windows」に改め、T3 Codeを「部分」にした。T3 CodeからClaudeを動かし、Draft PRまで進める経路を加えた。local-runnerは当面作らないため、構想として薄い表示のまま残した。
- GitHubの資格情報: 「持たない」という決まりを、非同期ワーカー（Tasks・dots・Duet）だけのものにした。開発作業では、ClaudeとCodexが自分の資格情報でPRを作る。その経路と、置き場の「開発リポジトリ」を加えた。
- 合否の判定: Agent Controllerの枠を加え、GitHubから読み取って合否を判定し、担当のAIが利用者へ報告する経路を入れた。Museの「検証・受理」で使うところは、まだできていない。

### 第2版（2027-01-01）

元の絵（2026-12-30）と見比べ、書き写しの誤りと抜けた経路を直した。

- 誤記: Museは「実行はしない」ではなく「実装はしない」。Grok Buildは「低頻度」ではなく「低難易度」のレビュー。コアで検証するのは署名と「期限」ではなく「権限」。
- 枠: オーケストレーターコアとexporterを、Cloudflare基盤の中に戻した。
- 戻した経路: 起票・割り当て、(2) 検証・受理、(3) ボードへの表示、同期ワーカーからの (1) 提出、ai-inboxへの配置、dotsを起こす合図、台帳の読み取り。
- 戻した説明: dotsの定期実行（30分ごとの取りこぼし回収）、利用枠の共有と区別、非同期ワーカー共通の決まり、線の種類の凡例。
- 進み具合の線: 未実装のClaude Duetは「できている」から外した。新着確認の線は、R2ではなくポーラーにつないだ。

### 第1版（2027-01-01）

元の絵に進み具合を重ねた最初の版。

## 元の絵から変えたところ

元の絵（2026-12-30）の構想と違うのは次の点。Driveの写しで元の絵と重ねると、ここは一致しない。

- 左の枠はMacではなくWindows。実行役はT3 Codeで、local-runnerは当面作らない。
- 台帳は、掲示板が使っているD1で小さく始める。自動で起こす合図や監視を作る段階で、Durable Objectへの移行を検討する（[#378](https://github.com/oimus1976/agent-controller/issues/378)）。
- 開発PRは台帳を通さず、ClaudeとCodexがGitHubへ直接出す。台帳ができた後も、合否はAgent Controllerが判定する。
- dots-mcpは別に作らず、ai-bbsにまとめた。

T3 Codeの「できている」は、依頼からレビュー済みのDraft PRまで通した実績（[#367](https://github.com/oimus1976/agent-controller/issues/367)）による。Museからの操作とコアへの接続は、まだない。
