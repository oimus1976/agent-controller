# Stage 3A is separate from the simulation. No Run control or live adapter.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

function Get-Check313Items {
    # Label, passing detail, failed detail. No native values are interpolated.
    @(
        ,@('端末・操作ユーザー','指定の端末と操作ユーザーです。','指定の端末とユーザーで開き直してください。')
        ,@('対象アカウント','有効な一般ユーザーです。','有効状態と管理者グループへの所属を確認してください。')
        ,@('待機状態','プロファイルは未使用で、セッションはありません。','使用中です。終了後に再確認してください。')
        ,@('パスワード期限','期限切れ・変更要求はありません。','期限切れ、または変更が必要です。本人が確認してください。')
        ,@('ランナー','Listener と Worker は動作していません。','動作中のランナーがあります。終了後に再確認してください。')
        ,@('Phase 0 の保存先','既存の結果はありません。','既存の結果があります。上書きせず、用途を確認してください。')
        ,@('保存済みの基準','保存した版とローカル main が一致します。','ローカル main と版が異なります。次の計画で基準を見直してください。')
        ,@('承認・ログオン','','')
    )
}

function Set-Check313Result($Window, [string]$Line) {
    $codes = @('UNKNOWN') * 7 + @('SKIP')
    if ($Line -cmatch '\ACHECK313/1 ((?:(?:PASS|FAIL|UNKNOWN|SKIP) ){6}(?:PASS|FAIL|UNKNOWN|SKIP|MISSING) SKIP)\r?\n\z') {
        $codes = $Matches[1].Split(' ')
    }
    $missing = $codes[6] -ceq 'MISSING'
    if ($missing) { $codes[6] = 'FAIL' }
    $names = @{PASS='合格'; FAIL='不合格'; UNKNOWN='確認不能'; SKIP='未確認'}
    $colors = @{PASS='#006E61'; FAIL='#AC341E'; UNKNOWN='#885100'; SKIP='#54667D'}
    $items = Get-Check313Items
    for ($i=0; $i -lt $items.Count; $i++) {
        $code = $codes[$i]
        $badge = $Window.Controls["Badge$i"]
        $badge.Text = $names[$code]
        $badge.ForeColor = $colors[$code]
        $text = switch ($code) {
            PASS { $items[$i][1] }
            FAIL { $items[$i][2] }
            UNKNOWN { '情報を取得できません。点検環境や読み取り権限を確認してください。' }
            SKIP { '前提条件を満たしていないため点検を省略しました。' }
        }
        if ($i -eq 6 -and $missing) { $text = '保存済みの基準がありません。対象計画の有無を確認してください。' }
        if ($i -eq 7) { $text = 'この画面では承認、認証、ログオンを行いません。' }
        $Window.Controls["Detail$i"].Text = $text
    }
    $failed = @($codes -ceq 'FAIL').Count
    $unknown = @($codes -ceq 'UNKNOWN').Count
    $skipped = @($codes -ceq 'SKIP').Count
    $passed = @($codes -ceq 'PASS').Count
    $summary = if ($failed) { '条件未達' } elseif ($unknown -or $skipped -gt 1) { '判定保留' } else { '点検完了' }
    $Window.Controls['Summary'].Text = "$summary    /    合格 $passed 件     不合格 $failed 件     確認不能 $unknown 件     未確認 $skipped 件"
    $Window.Controls['Time'].Text = '点検終了  ' + (Get-Date -Format 'HH:mm:ss')
    $Window.Controls['Refresh'].Enabled = $true
}

function Stop-Check313Reader($Window) {
    $state = $Window.Tag
    $state.Timer.Stop()
    if ($null -ne $state.Reader) {
        try {
            if (!$state.Reader.HasExited) { $state.Reader.Kill() }
        } catch {
            # The reader may have already exited. Never retry or touch the target.
        } finally {
            $state.Reader.Dispose()
            $state.Reader = $null
        }
    }
}

function Update-Check313($Window) {
    $state = $Window.Tag
    if ($null -ne $state.Reader) { return }
    $Window.Controls['Refresh'].Enabled = $false
    $Window.Controls['Summary'].Text = '点検しています…'
    $Window.Controls['Time'].Text = ''
    for ($i=0; $i -lt 8; $i++) {
        $Window.Controls["Badge$i"].Text = ''
        $Window.Controls["Detail$i"].Text = ''
    }
    $p = [Diagnostics.Process]::new()
    $state.Reader = $p
    try {
        $entry = Join-Path $PSScriptRoot 'issue313_readonly.py'
        $p.StartInfo.FileName = 'C:\Program Files\Python312\python.exe'
        $p.StartInfo.Arguments = '-I -B "' + $entry + '"'
        $p.StartInfo.UseShellExecute = $false
        $p.StartInfo.CreateNoWindow = $true
        $p.StartInfo.RedirectStandardOutput = $true
        $p.StartInfo.RedirectStandardError = $true
        if (!$p.Start()) { throw 'START' }
        $state.Output = $p.StandardOutput.ReadToEndAsync()
        $state.Errors = $p.StandardError.ReadToEndAsync()
        $state.Clock.Restart()
        $state.Timer.Start()
    } catch {
        Stop-Check313Reader $Window
        Set-Check313Result $Window ''
    }
}

function Complete-Check313($Window) {
    $state = $Window.Tag
    $p = $state.Reader
    if ($null -eq $p) { return }
    $line = ''
    try {
        $done = $p.HasExited -and $state.Output.IsCompleted -and $state.Errors.IsCompleted
        if (!$done -and $state.Clock.Elapsed.TotalSeconds -lt 65) { return }
        if ($done -and $p.ExitCode -eq 0 -and !$state.Errors.Result) { $line = $state.Output.Result }
    } catch { $line = '' }
    Stop-Check313Reader $Window
    Set-Check313Result $Window $line
}

function New-Check313Window {
    $form = [Windows.Forms.Form]::new()
    $form.Text = 'Agent Controller   /   実機点検'
    $form.StartPosition = 'CenterScreen'
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.BackColor = '#F3F6FA'
    $form.AutoScaleDimensions = [Drawing.SizeF]::new(96,96)
    $form.AutoScaleMode = 'Dpi'
    $form.ClientSize = [Drawing.Size]::new(810,605)
    $timer = [Windows.Forms.Timer]::new()
    $timer.Interval = 150
    $timer.Tag = $form
    $form.Tag = [pscustomobject]@{
        Reader=$null; Output=$null; Errors=$null; Timer=$timer
        Clock=[Diagnostics.Stopwatch]::new()
    }
    $timer.Add_Tick({ Complete-Check313 $this.Tag })

    function Add-Field($Key,$Text,$X,$Y,$Width,$Height,$Size,$Color,$Background) {
        $label = [Windows.Forms.Label]::new()
        $label.Name = $Key
        $label.SetBounds($X,$Y,$Width,$Height)
        $label.Font = [Drawing.Font]::new('Yu Gothic UI',$Size)
        $label.TextAlign = 'MiddleLeft'
        $label.ForeColor = $Color
        $label.BackColor = $Background
        $label.Text = $Text
        $form.Controls.Add($label)
    }

    Add-Field Title '実機の事前点検' 24 12 365 44 18 '#172F48' 'Transparent'
    Add-Field Time '' 620 16 174 36 10 '#4C6278' 'Transparent'
    Add-Field Note '読み取り専用   /   設定を変更せず、結果を保存しません。点検結果は実行許可になりません。' 26 56 760 32 11 '#344E66' 'Transparent'
    Add-Field Summary '点検を準備しています…' 26 88 760 40 12 '#164E63' 'Transparent'
    $items = Get-Check313Items
    for ($i=0; $i -lt $items.Count; $i++) {
        $y = 137 + 48*$i
        Add-Field "Label$i" ('  '+$items[$i][0]) 24 $y 176 46 11 '#162F47' 'White'
        Add-Field "Badge$i" '' 200 $y 92 46 11 '#445C73' 'White'
        Add-Field "Detail$i" '' 292 $y 494 46 10 '#334B62' 'White'
    }
    $refresh = [Windows.Forms.Button]::new()
    $refresh.Name = 'Refresh'
    $refresh.Text = '再確認'
    $refresh.SetBounds(648,538,138,43)
    $refresh.BackColor = '#00695C'
    $refresh.ForeColor = 'White'
    $refresh.Add_Click({ Update-Check313 $this.FindForm() })
    $close = [Windows.Forms.Button]::new()
    $close.Name = 'Close'
    $close.Text = '閉じる'
    $close.SetBounds(500,538,130,43)
    $close.ForeColor = '#24435B'
    $close.Add_Click({ $this.FindForm().Close() })
    foreach ($button in $close,$refresh) {
        $button.FlatStyle = 'Flat'
        $button.Font = [Drawing.Font]::new('Yu Gothic UI',11)
        $form.Controls.Add($button)
    }
    $form.CancelButton = $close
    $form.Add_Shown({ Update-Check313 $this })
    $form.Add_FormClosed({
        Stop-Check313Reader $this
        $this.Tag.Timer.Dispose()
    })
    return $form
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    [Windows.Forms.Application]::EnableVisualStyles()
    $window = New-Check313Window
    try { [void]$window.ShowDialog() } finally { $window.Dispose() }
}
