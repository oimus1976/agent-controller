# 非公開Windows CI: 専用アカウントの資格情報

状態: 運用メモ（[#362](https://github.com/oimus1976/agent-controller/issues/362)）。実機操作の権限は変えない。登録、Phase 4 / 5、後片付けは、これまでどおり計画ごとの本人の承認が必要（[規則§8](../governance/rules.md)）。例外は、本人が事前に許可した[自動運転](private-ci-autorun.md)だけ。

## 仕組み

- Phase 0 / 4 / 5 は、`ac-runner` の資格情報を保存先から読む。入力画面は開かない。
- 保存先は broker アカウントのプロファイル内の `.agent-controller\private-ci`。Windows の DPAPI で暗号化され、復号できるのは同じ端末の broker アカウントだけ。
- 保存がない、壊れている、権限が広すぎる、ログオンできない場合は停止する。Phase 4 / 5 では1回限りの承認を消費する前に止まる。

## 初期設定（本人が1回だけ実行）

broker アカウントの通常の PowerShell で、正規の main のフォルダーから実行し、昇格確認に答える。入力する文字はない。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\Set-PrivateCiTargetCredential.ps1
```

`TARGET_CREDENTIAL_STORED` と出れば完了。行うことは次の3つ。

1. `ac-runner` に40文字のランダムなパスワードを設定する。以前のパスワードは使えなくなる。
2. パスワードの有効期限をなくす。
3. 資格情報を保存し、実際に使えることを確認する。

`ac-runner` が無効、管理者、使用中の場合は、何も変えずに止まる。失敗した時、またはパスワードを変えたい時は、同じ手順をもう一度実行する。

## 確認

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\Test-PrivateCiTargetCredential.ps1
```

`TARGET_CREDENTIAL_VALID` なら使える。`ac-runner` で `whoami.exe` を1回起動する。

## 残るリスク

broker アカウントで動くプログラムは、保存した資格情報を使える。得られるのは管理者ではない `ac-runner` の権限だけで、broker 自身の権限より小さい。以前はパスワードの入力が本人の操作の証拠にもなっていた。今後の本人の確認は、昇格確認を伴う承認だけになる。

broker アカウントのパスワードを管理者が強制的に変更した場合や、broker のプロファイルを作り直した場合は復号できなくなる。その時は初期設定をやり直す。
