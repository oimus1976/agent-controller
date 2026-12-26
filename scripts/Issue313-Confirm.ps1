# Stage 3B. The buttons are not proof of who clicked. The UAC prompt and the
# #316 credential dialog are the owner boundary; an agent must never answer them.
# Dot sourcing loads functions for isolated tests without opening a window.
. (Join-Path $PSScriptRoot 'Issue313-ReadOnly.ps1')
$ShowCheck313 = ${function:Set-Check313Result}

function Invoke-Confirm313Helper([string]$Arguments) {
    # Read-only modes only. Any failure returns an empty answer.
    $proc = [Diagnostics.Process]::new()
    try {
        $proc.StartInfo.FileName = 'C:\Program Files\Python312\python.exe'
        $proc.StartInfo.Arguments = '-I -B "' + (Join-Path $PSScriptRoot 'issue313_confirm.py') + '" ' + $Arguments
        $proc.StartInfo.UseShellExecute = $false
        $proc.StartInfo.CreateNoWindow = $true
        $proc.StartInfo.RedirectStandardOutput = $true
        $proc.StartInfo.RedirectStandardError = $true
        if (!$proc.Start()) { return '' }
        $stdout = $proc.StandardOutput.ReadToEndAsync()
        $stderr = $proc.StandardError.ReadToEndAsync()
        if (!$proc.WaitForExit(60000)) { $proc.Kill(); return '' }
        if ($proc.ExitCode -ne 0 -or $stderr.Result) { return '' }
        return $stdout.Result
    } catch { return '' } finally { $proc.Dispose() }
}

function Read-Confirm313Plan {
    $unknown = [pscustomobject]@{ status = 'UNKNOWN' }
    $answer = Invoke-Confirm313Helper 'plan'
    if ($answer -cnotmatch '\APLAN313/1 (\{[^\r\n]+\})\r?\n\z') { return $unknown }
    try {
        $plan = $Matches[1] | ConvertFrom-Json
        if ($plan.status -cin 'UAC','TREE','USED') { return $plan }
        if ($plan.status -ceq 'READY' -and $plan.freeze -cmatch '\A[0-9a-f]{64}\z' -and
            $plan.target -cmatch '\A[0-9a-f]{40}\z' -and $plan.repository -and $plan.pr -gt 0) { return $plan }
    } catch { }
    return $unknown
}

function Get-Confirm313Rows($Plan) {
    @(
        ,@('対象', "$($Plan.repository) の PR #$($Plan.pr)（版 $($Plan.target.Substring(0,7))）")
        ,@('操作', '専用アカウント ac-runner で 1 回だけログオンし、実行ポリシーなどを読み取って終了します。')
        ,@('影響', 'Windows がプロファイルの記録や更新日時を変えることがあります。ランナー登録やジョブ実行は行いません。')
        ,@('権限', '読み取りの間、点検プログラムは管理者権限で動きます。')
        ,@('保存', '成功した場合だけ Phase 0 の結果を保存します。ログと実行記録は成否によらず残ります。')
        ,@('本人の操作', 'Windows の昇格確認に答え、次の画面でパスワードを入力します。どちらも取り消せます。')
        ,@('止まる条件', '内容の変化、点検の不合格、復元を確認できない場合は停止します。自動で再試行しません。')
    )
}

function Get-Confirm313Report([string]$Code) {
    switch -CaseSensitive ($Code) {
        'READY' { '点検 7 件にすべて合格しました。内容を読み、実行かキャンセルを選んでください。' }
        'UAC' { '本人の操作を確かめられません。通常の権限で開き直し、昇格確認の設定を確認してください。' }
        'TREE' { 'このフォルダは基準の版と一致しないか、変更があります。正規のフォルダで開いてください。' }
        'USED' { '未解決か実行済みの記録があります。再実行せず、保存先の記録を確認してください。' }
        'RUNNING' { '処理中です。昇格確認とパスワードの画面に答えてください。この画面は閉じられません。' }
        'VERIFIED' { '成功しました。結果の保存と、対象アカウントの復元を確認しました。' }
        'DECLINED' { '昇格確認を取り消しました。何も実行していません。' }
        'NOT_STARTED' { '処理を開始できませんでした。何も実行していません。' }
        'CHANGED' { '実行直前の再点検で停止しました。ログオンしていません。画面を開き直してください。' }
        'BLOCKED' { '完了せずに停止しました。結果は未保存です。この処理は対象に触れていないか、復元を確認済みです。' }
        'PARTIAL' { '復元を確認できません。再実行や修復をせず、保存先のログを確認してください。' }
        'MISMATCH' { '保存した結果が読み戻しと一致しません。使用や上書きをせず、記録を確認してください。' }
        'UNCERTAIN' { '結果を確認できません。再実行せず、保存先のログと実行記録を確認してください。' }
        default { '実行内容を取得できません。実行せず、点検環境を確認してください。' }
    }
}

function Set-Confirm313Summary($Window, [string]$Code) {
    $Window.Controls['Summary'].Text = Get-Confirm313Report $Code
    $Window.Controls['Summary'].ForeColor = if ($Code -cin 'READY','RUNNING','VERIFIED','DECLINED') { '#006E61' } else { '#AC341E' }
}

function Show-Confirm313Plan($Window, [bool]$Visible) {
    # Show either the check rows or the plan, never both.
    for ($i=0; $i -lt 8; $i++) {
        foreach ($part in 'Label','Badge','Detail') { $Window.Controls["$part$i"].Visible = !$Visible }
    }
    $Window.Controls['Plan'].Visible = $Visible
}

function Reset-Confirm313($Window) {
    $Window.Controls['Run'].Enabled = $false
    Show-Confirm313Plan $Window $false
    $Window.Controls['Plan'].Tag.Freeze = ''
    $Window.Controls['Summary'].ForeColor = '#164E63'
}

# The stage 3A reader calls this name when it finishes.
function Set-Check313Result($Window, [string]$Line) {
    & $ShowCheck313 $Window $Line
    Reset-Confirm313 $Window
    $Window.Controls['Detail7'].Text = '上の点検がすべて合格した後に、内容を表示して確認します。'
    if ($Line -cnotmatch '\ACHECK313/1 (PASS ){7}SKIP\r?\n\z') { return }
    $plan = Read-Confirm313Plan
    Set-Confirm313Summary $Window $plan.status
    if ($plan.status -cne 'READY') { return }
    $panel = $Window.Controls['Plan']
    $rows = Get-Confirm313Rows $plan
    for ($i=0; $i -lt $rows.Count; $i++) {
        $panel.Controls["PlanLabel$i"].Text = '  ' + $rows[$i][0]
        $panel.Controls["PlanText$i"].Text = $rows[$i][1]
    }
    $panel.Tag.Freeze = $plan.freeze
    Show-Confirm313Plan $Window $true
    # Deliver clicks made before the plan was visible while Run is disabled.
    [Windows.Forms.Application]::DoEvents()
    if ($Window.IsDisposed -or $panel.Tag.Freeze -cne $plan.freeze -or $null -ne $Window.Tag.Reader) { return }
    $Window.Controls['Run'].Enabled = $true
}

function Get-Confirm313Launch([string]$Freeze) {
    [pscustomobject]@{
        FileName = 'C:\Program Files\Python312\python.exe'
        Arguments = '-I -B "' + (Join-Path $PSScriptRoot 'issue313_confirm.py') + '" run ' + $Freeze
        Verb = 'runas'
    }
}

function Set-Confirm313Outcome($Window, [string]$Code) {
    Set-Confirm313Summary $Window $Code
    # A close requested before the result was shown must not discard it.
    [Windows.Forms.Application]::DoEvents()
    $Window.Controls['Plan'].Tag.Busy = $false
    $Window.Controls['Time'].Text = '終了  ' + (Get-Date -Format 'HH:mm:ss')
    $Window.Controls['Close'].Text = '閉じる'
    $Window.Controls['Close'].Enabled = $true
}

function New-Confirm313StartInfo($Launch) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $Launch.FileName
    $info.Arguments = $Launch.Arguments
    $info.WorkingDirectory = [Environment]::SystemDirectory
    $info.UseShellExecute = $true
    $info.Verb = $Launch.Verb
    return $info
}

function Start-Confirm313($Window) {
    $state = $Window.Controls['Plan'].Tag
    # One attempt per window, whatever the outcome.
    if ($state.Started -or !$state.Freeze) { return }
    $state.Started = $true
    $state.Busy = $true
    foreach ($name in 'Run','Refresh','Close') { $Window.Controls[$name].Enabled = $false }
    Set-Confirm313Summary $Window 'RUNNING'
    $Window.Update()
    $launch = Get-Confirm313Launch $state.Freeze
    $proc = [Diagnostics.Process]::new()
    try {
        $proc.StartInfo = New-Confirm313StartInfo $launch
        [void]$proc.Start()
    } catch {
        $proc.Dispose()
        $native = $_.Exception.GetBaseException() -as [ComponentModel.Win32Exception]
        $declined = $null -ne $native -and $native.NativeErrorCode -eq 1223
        Set-Confirm313Outcome $Window $(if ($declined) { 'DECLINED' } else { 'NOT_STARTED' })
        return
    }
    $state.Process = $proc
    $state.Timer.Start()
}

function Complete-Confirm313($Window) {
    $state = $Window.Controls['Plan'].Tag
    if ($null -eq $state.Process) { return }
    $code = 'UNCERTAIN'
    try {
        # Never time out or kill: the elevated side must finish its own release.
        # PS 5.1 turns a failing property getter into $null.
        $exited = $state.Process.HasExited
        if ($exited -eq $false) { return }
        $exit = if ($exited) { $state.Process.ExitCode }
        $code = switch ("$exit") {
            '0' { 'VERIFIED' }
            '2' { 'BLOCKED' }
            '3' { 'PARTIAL' }
            '4' { 'MISMATCH' }
            '10' { 'CHANGED' }
            '11' { 'USED' }
            default { 'UNCERTAIN' }
        }
    } catch { $code = 'UNCERTAIN' }
    $state.Timer.Stop()
    $state.Process.Dispose()
    $state.Process = $null
    if ($code -ceq 'VERIFIED' -and
        (Invoke-Confirm313Helper ('saved ' + $state.Freeze)) -cnotmatch '\ASAVED313/1 YES\r?\n\z') { $code = 'UNCERTAIN' }
    Set-Confirm313Outcome $Window $code
}

function New-Confirm313Window {
    $form = New-Check313Window
    $form.Text = 'Agent Controller   /   実機操作の確認'
    $form.Controls['Title'].Text = '実機操作の確認'
    $form.Controls['Note'].Text = '点検は読み取りだけです。実行には、このあと昇格確認とパスワードの入力が必要です。'
    $timer = [Windows.Forms.Timer]::new()
    $timer.Interval = 250
    $timer.Tag = $form
    $timer.Add_Tick({ Complete-Confirm313 $this.Tag })

    $panel = [Windows.Forms.Panel]::new()
    $panel.Name = 'Plan'
    $panel.SetBounds(24,137,762,384)
    $panel.BackColor = '#F3F6FA'
    $panel.Visible = $false
    $panel.Tag = [pscustomobject]@{ Freeze=''; Started=$false; Busy=$false; Process=$null; Timer=$timer }
    for ($i=0; $i -lt 7; $i++) {
        foreach ($part in 'Label','Text') {
            $label = [Windows.Forms.Label]::new()
            $label.Name = "Plan$part$i"
            $label.UseMnemonic = $false
            $label.TextAlign = 'MiddleLeft'
            $label.BackColor = 'White'
            $label.ForeColor = '#162F47'
            if ($part -eq 'Label') {
                $label.SetBounds(0,(54*$i),124,52)
                $label.Font = [Drawing.Font]::new('Yu Gothic UI',11)
            } else {
                $label.SetBounds(124,(54*$i),638,52)
                $label.Font = [Drawing.Font]::new('Yu Gothic UI',10.5)
            }
            $panel.Controls.Add($label)
        }
    }
    $form.Controls.Add($panel)

    $close = $form.Controls['Close']
    $close.Text = 'キャンセル'
    $refresh = $form.Controls['Refresh']
    $refresh.SetBounds(352,538,130,43)
    $refresh.BackColor = '#F3F6FA'
    $refresh.ForeColor = '#24435B'
    $refresh.Add_Click({ Reset-Confirm313 $this.FindForm() })
    $run = [Windows.Forms.Button]::new()
    $run.Name = 'Run'
    $run.Text = '実行'
    $run.SetBounds(648,538,138,43)
    $run.Font = $refresh.Font
    $run.FlatStyle = 'Flat'
    $run.BackColor = '#00695C'
    $run.ForeColor = 'White'
    $run.Enabled = $false
    $run.Add_EnabledChanged({ $this.BackColor = if ($this.Enabled) { '#00695C' } else { '#C9D3DB' } })
    $run.BackColor = '#C9D3DB'
    $run.Add_Click({ Start-Confirm313 $this.FindForm() })
    $form.Controls.Add($run)
    $form.ActiveControl = $close
    $form.Add_FormClosing({
        # Keep the result visible; the elevated side continues either way.
        if ($this.Controls['Plan'].Tag.Busy -and $_.CloseReason -eq 'UserClosing') { $_.Cancel = $true }
    })
    $form.Add_FormClosed({ $this.Controls['Plan'].Tag.Timer.Dispose() })
    return $form
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    [Windows.Forms.Application]::EnableVisualStyles()
    $window = New-Confirm313Window
    try { [void]$window.ShowDialog() } finally { $window.Dispose() }
}
