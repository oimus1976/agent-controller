# Synthetic rehearsal only. The #316 manager uses only simulated state and process adapters.
# Dot sourcing loads functions for isolated tests without opening a window.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

function Get-Demo313Binding {
    # Detect a checkout update between display and click. Not a trust anchor.
    $paths = @('issue313_rehearsal.py', '..\agent_controller\__init__.py',
               '..\agent_controller\private_ci_phase0_target_hold.py')
    try {
        $hashes = foreach ($path in $paths) {
            (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $path) -Algorithm SHA256 -ErrorAction Stop).Hash
        }
        return $hashes -join ':'
    } catch { return '' }
}

function New-Demo313 {
    [pscustomobject]@{
        Plan = [ordered]@{
            caseId = 'demo-313-02'
            binding = Get-Demo313Binding
            target = '架空端末 A'
            action = '一時プロファイルを開き、設定を 1 件確認して閉じます。'
            scope = '操作はメモリ内で行います。実行時だけ、この例の再実行を防ぐ記録と結果をこの PC に保存します。実際の設定やアカウントは変更しません。'
            risk = '復元を確認できない場合は停止します。自動再試行はしません。'
        }
        Clock = [Diagnostics.Stopwatch]::StartNew()
        Closed = $false
        Attempts = 0
    }
}

function Get-Demo313Snapshot($Demo) {
    ConvertTo-Json -InputObject $Demo.Plan -Compress
}

function Invoke-Demo313Manager([ValidateSet('preflight','rehearse')][string]$Mode) {
    $python = 'C:\Program Files\Python312\python.exe'
    $entry = Join-Path $PSScriptRoot 'issue313_rehearsal.py'
    $proc = [Diagnostics.Process]::new()
    try {
        $proc.StartInfo.FileName = $python
        $proc.StartInfo.Arguments = '-I -S -B "' + $entry + '" ' + $Mode
        $proc.StartInfo.UseShellExecute = $false
        $proc.StartInfo.CreateNoWindow = $true
        $proc.StartInfo.RedirectStandardOutput = $true
        $proc.StartInfo.RedirectStandardError = $true
        if (!$proc.Start()) { return 'UNCERTAIN' }
        $stdout = $proc.StandardOutput.ReadToEndAsync()
        $stderr = $proc.StandardError.ReadToEndAsync()
        if (!$proc.WaitForExit(10000)) {
            $proc.Kill()
            return 'UNCERTAIN'
        }
        if ($proc.ExitCode -ne 0 -or $stderr.Result.Length -ne 0) { return 'UNCERTAIN' }
        $line = $stdout.Result
        if ($line -cnotmatch '\ADEMO313/2 (READY|BLOCKED|VERIFIED|FAILED_RESTORED|UNCERTAIN)\r?\n\z') {
            return 'UNCERTAIN'
        }
        return $Matches[1]
    } catch {
        return 'UNCERTAIN'
    } finally {
        $proc.Dispose()
    }
}

function Invoke-Demo313Once($Demo) {
    if ($Demo.Attempts -ne 0) { return 'USED' }
    $Demo.Attempts++
    $result = Invoke-Demo313Manager 'rehearse'
    if ($result -cin 'VERIFIED','BLOCKED','FAILED_RESTORED') { return $result }
    return 'UNCERTAIN'
}

function Write-Demo313Line($File, [string]$Line) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Line + "`n")
    $File.Write($bytes, 0, $bytes.Length)
    $File.Flush($true)
}

function Read-Demo313Record($File) {
    $File.Position = 0
    $reader = [IO.StreamReader]::new($File, [Text.Encoding]::UTF8, $false, 1024, $true)
    try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
}

function Submit-Demo313($Demo, [string]$Shown, [string]$Receipt) {
    if ($Demo.Closed) { return 'USED' }
    $Demo.Closed = $true
    if (!$Demo.Plan.binding) { return 'UNAVAILABLE' }
    if ($Shown -cne (Get-Demo313Snapshot (New-Demo313)) -or
        (Get-Demo313Snapshot $Demo) -cne $Shown) { return 'CHANGED' }
    if ($Demo.Clock.Elapsed.TotalMinutes -ge 10) { return 'STALE' }
    $stream = $null
    try {
        # A fixed case has one exclusive file even across simultaneous windows.
        $stream = [IO.File]::Open($Receipt, 'CreateNew', 'ReadWrite', 'None')
        Write-Demo313Line $stream $Shown
        if ((Get-Demo313Snapshot $Demo) -cne $Shown) { return 'CHANGED' }
        if ((Read-Demo313Record $stream) -cne ($Shown + "`n")) { return 'UNCERTAIN' }
        if ($Demo.Clock.Elapsed.TotalMinutes -ge 10) { return 'STALE' }
        if ($Demo.Plan.binding -cne (Get-Demo313Binding)) { return 'CHANGED' }
        $outcome = Invoke-Demo313Once $Demo
        Write-Demo313Line $stream $outcome
        $saved = Read-Demo313Record $stream
        if ($saved -cne ($Shown + "`n" + $outcome + "`n")) { return 'UNCERTAIN' }
        return $outcome
    } catch {
        if ($null -ne $stream) { return 'UNCERTAIN' }
        if ([IO.File]::Exists($Receipt)) { return 'USED' }
        return 'NO_STORAGE'
    } finally {
        if ($null -ne $stream) { $stream.Dispose() }
    }
}

function Get-Demo313Report([string]$Code) {
    switch -CaseSensitive ($Code) {
        'VERIFIED' { '設定 1 件を確認しました。模擬プロファイルの解放、復元、結果の保存を確認しました。' }
        'CANCELLED' { 'キャンセルしました。模擬操作も保存も行っていません。' }
        'CHANGED' { '内容が変わったため停止しました。実行せず、表示と記録を確認してください。' }
        'STALE' { '確認画面の有効期限が切れました。実行せずに画面を閉じてください。' }
        'USED' { 'この例には実行済みまたは処理中の記録があります。再実行しません。' }
        'NO_STORAGE' { '記録を作成できないため実行しません。保存先を確認してください。' }
        'BLOCKED' { '事前確認で停止しました。模擬端末の初期状態を確認してください。' }
        'UNAVAILABLE' { '事前確認ができません。Python 3.12 と試作用ファイルの配置を確認してください。' }
        'FAILED_RESTORED' { '設定の確認に失敗しました。復元は確認済みです。再試行しません。' }
        default { '結果または復元を確認できません。再実行せず記録を確認してください。' }
    }
}

function Set-Demo313Outcome($Window, $Code) {
    $Window.Tag.Demo.Closed = $true
    $Window.Controls['Run'].Visible = $false
    $Window.Controls['Cancel'].Text = '閉じる'
    $Window.Controls['Cancel'].Left = 412
    $Window.Controls['Result'].Text = Get-Demo313Report $Code
    if ($Code -notin 'VERIFIED','CANCELLED') {
        $Window.Controls['Result'].ForeColor = '#983C16'
    }
}

function New-Demo313Window([string]$Receipt) {
    $demo = New-Demo313
    $form = [Windows.Forms.Form]::new()
    $form.Text = 'Agent Controller   /   模擬操作の確認'
    $form.StartPosition = 'CenterScreen'
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.Font = [Drawing.Font]::new('Yu Gothic UI', 11)
    $form.AutoScaleDimensions = [Drawing.SizeF]::new(96,96)
    $form.AutoScaleMode = 'Dpi'
    $form.ClientSize = [Drawing.Size]::new(590, 420)
    $form.BackColor = '#F5F7FA'
    $form.Tag = [pscustomobject]@{
        Demo = $demo
        Shown = Get-Demo313Snapshot $demo
        Receipt = $Receipt
    }

    function Add-DemoLabel($Name, $Text, $Top, $Height, $Size, $Color) {
        $label = [Windows.Forms.Label]::new()
        $label.Name = $Name
        $label.SetBounds(26, $Top, 538, $Height)
        $label.Font = [Drawing.Font]::new('Yu Gothic UI', $Size)
        $label.ForeColor = $Color
        $label.Text = $Text
        $form.Controls.Add($label)
    }

    Add-DemoLabel Badge '第 2 段階    /    実行管理の模擬試験・実機接続なし' 18 26 10 '#00695C'
    Add-DemoLabel Title ($demo.Plan.target + ' の設定を確認') 49 44 18 '#132942'
    Add-DemoLabel Action $demo.Plan.action 102 45 11 '#132942'
    Add-DemoLabel Risk $demo.Plan.risk 151 48 11 '#853910'
    Add-DemoLabel Scope $demo.Plan.scope 202 70 10 '#43566C'
    Add-DemoLabel Result '事前確認に合格しました。実行は 1 回限り、有効時間は 10 分です。' 279 65 11 '#00695C'

    foreach ($name in 'Cancel','Run') {
        $button = [Windows.Forms.Button]::new()
        $button.Name = $name
        $button.FlatStyle = 'Flat'
        if ($name -eq 'Run') {
            $button.SetBounds(386, 353, 176, 44)
            $button.BackColor = '#00695C'
            $button.ForeColor = 'White'
            $button.Text = '模擬実行'
            $button.Add_Click({
                $window = $this.FindForm()
                $this.Enabled = $false
                $state = $window.Tag
                try {
                    $plan = $state.Demo.Plan
                    if ($window.Controls['Title'].Text -cne ($plan.target + ' の設定を確認') -or
                        $window.Controls['Action'].Text -cne $plan.action -or
                        $window.Controls['Risk'].Text -cne $plan.risk -or
                        $window.Controls['Scope'].Text -cne $plan.scope) {
                        $code = 'CHANGED'
                    } else {
                        $code = Submit-Demo313 $state.Demo $state.Shown $state.Receipt
                    }
                }
                catch { $code = 'UNCERTAIN' }
                Set-Demo313Outcome $window $code
            })
        } else {
            $button.SetBounds(220, 353, 150, 44)
            $button.Text = 'キャンセル'
            $button.ForeColor = '#334960'
            $button.Add_Click({
                $window = $this.FindForm()
                if ($window.Tag.Demo.Closed) { $window.Close(); return }
                Set-Demo313Outcome $window 'CANCELLED'
            })
        }
        $form.Controls.Add($button)
    }
    $form.ActiveControl = $form.Controls['Cancel']
    $form.KeyPreview = $true
    $form.Add_KeyDown({
        if ($_.KeyCode -eq 'Escape') { $this.Close() }
    })
    $form.Add_FormClosing({ $this.Tag.Demo.Closed = $true })
    if ([IO.File]::Exists($Receipt)) {
        Set-Demo313Outcome $form 'USED'
    } elseif (!$demo.Plan.binding) {
        Set-Demo313Outcome $form 'UNAVAILABLE'
    } else {
        $check = Invoke-Demo313Manager 'preflight'
        if ($check -ceq 'BLOCKED') { Set-Demo313Outcome $form 'BLOCKED' }
        elseif ($check -cne 'READY') { Set-Demo313Outcome $form 'UNAVAILABLE' }
    }
    return $form
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    [Windows.Forms.Application]::EnableVisualStyles()
    $folder = [Environment]::GetFolderPath('LocalApplicationData')
    if (-not $folder) { throw 'No local application data folder.' }
    $window = New-Demo313Window (Join-Path $folder 'AgentController-313-demo-02.txt')
    try { [void]$window.ShowDialog() } finally { $window.Dispose() }
}
