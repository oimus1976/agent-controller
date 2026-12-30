#requires -Version 5.1
# Owner-run setup of unattended private Windows CI (#362).
#
# Shows the scope of the standing permission, and only after the owner accepts
# it: installs scripts\private_ci_autorun.py and the permission file in a folder
# that only administrators can change, cleans up unfinished jobs, and registers
# the scheduled task. Run it again to renew the permission, to install a new
# version, or to continue after the automation stopped itself.
#
# Start it as the broker user from the canonical main checkout; it asks for
# elevation itself.

[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$')]
    [string]$Repository = 'oimus1976/multi-notification-agent',

    [ValidatePattern('^\.github/workflows/[A-Za-z0-9._-]+\.yml$')]
    [string]$WorkflowPath = '.github/workflows/private-ci-windows-pilot.yml',

    [ValidatePattern('^[A-Za-z0-9_-]{1,20}$')]
    [string]$TargetName = 'ac-runner',

    [ValidateRange(1, 10)]
    [int]$DailyLimit = 10,

    [ValidateRange(1, 90)]
    [int]$Days = 90,

    [switch]$Relaunched
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$TaskName = 'AgentController-PrivateCiAutorun'
$InstallRoot = Join-Path $env:ProgramData 'agent-controller-autorun'
$PythonRoot = Join-Path $env:ProgramFiles 'Python312'
$Gh = Join-Path $env:ProgramFiles 'GitHub CLI\gh.exe'

function Read-GitHub([string]$Path, [string]$Query) {
    $Value = & $Gh api $Path --jq $Query
    if ($LASTEXITCODE -ne 0 -or -not $Value) { throw "GitHubを読めません: $Path" }
    return $Value
}

function Set-ProtectedFolder([string]$Path, [object[]]$Rules) {
    if (-not (Test-Path -LiteralPath $Path)) { New-Item -ItemType Directory -Path $Path | Out-Null }
    $Item = Get-Item -LiteralPath $Path -Force
    if (-not $Item.PSIsContainer -or ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "普通のフォルダーではありません: $Path"
    }
    $Acl = New-Object Security.AccessControl.DirectorySecurity
    $Acl.SetAccessRuleProtection($true, $false)
    # An owner can always rewrite the access rules, so it must be trusted too.
    $Acl.SetOwner((New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'))
    foreach ($Rule in $Rules) {
        $Acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule -ArgumentList @(
            (New-Object Security.Principal.SecurityIdentifier $Rule[0]),
            [Security.AccessControl.FileSystemRights]$Rule[1],
            [Security.AccessControl.InheritanceFlags]$Rule[2],
            [Security.AccessControl.PropagationFlags]::None,
            [Security.AccessControl.AccessControlType]::Allow
        )))
    }
    Set-Acl -LiteralPath $Path -AclObject $Acl
}

function Invoke-Setup {
    $Broker = [Security.Principal.WindowsIdentity]::GetCurrent()
    $Store = Join-Path ([Environment]::GetFolderPath('UserProfile')) ".agent-controller\private-ci\$TargetName.credential.clixml"
    & (Join-Path $PSScriptRoot 'Test-PrivateCiTargetCredential.ps1') -ExpectedIdentity "$env:COMPUTERNAME\$TargetName" -StorePath $Store |
        Write-Host
    if ($LASTEXITCODE -ne 0) { throw '保存した資格情報を使えません。先に Set-PrivateCiTargetCredential.ps1 を実行してください' }
    $Target = Get-LocalUser -Name $TargetName
    $Admins = @(Get-LocalGroupMember -SID 'S-1-5-32-544' | ForEach-Object { $_.SID.Value })
    if ($Admins -contains $Target.SID.Value) { throw '専用アカウントが管理者です' }
    foreach ($Tool in @('python.exe', 'pythonw.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $PythonRoot $Tool) -PathType Leaf)) { throw "$Tool がありません" }
    }

    # Install only the merged version, not local edits.
    $Root = Split-Path -Parent $PSScriptRoot
    $Head = (& git -C $Root rev-parse HEAD)
    $Changes = (& git -C $Root status --porcelain)
    if ($LASTEXITCODE -ne 0 -or $Changes -or $Head -ne (Read-GitHub 'repos/oimus1976/agent-controller/commits/main' '.sha')) {
        throw 'このフォルダーは最新のmainと同じではありません'
    }
    if ((Read-GitHub "repos/$Repository" '.private | tostring') -ne 'true') { throw '対象のリポジトリが非公開ではありません' }
    $Blob = Read-GitHub "repos/$Repository/contents/${WorkflowPath}?ref=main" '.sha'

    $Created = [DateTimeOffset]::UtcNow
    $Expires = $Created.AddDays($Days)
    Add-Type -AssemblyName System.Windows.Forms
    $Text = @"
次の範囲で、ジョブごとの確認なしにローカルCIを動かすことを許可しますか？

端末: $env:COMPUTERNAME
リポジトリ: $Repository のDraft PR（フォークは対象外）
ワークフロー: $WorkflowPath（現在の版だけ）
実行アカウント: $TargetName（管理者ではない）
上限: 同時に1件、1日 $DailyLimit 件
期限: $($Expires.ToLocalTime().ToString('yyyy-MM-dd HH:mm'))

PRのコードが、この端末で自動的に実行されます。
"@
    $Answer = [Windows.Forms.MessageBox]::Show($Text, 'ローカルCIの自動運転', 'OKCancel', 'Warning', 'Button2')
    if ($Answer -ne [Windows.Forms.DialogResult]::OK) { throw '許可されませんでした' }

    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Disable-ScheduledTask -TaskName $TaskName | Out-Null
    }
    $All = 'ContainerInherit, ObjectInherit'
    Set-ProtectedFolder $InstallRoot @(
        @('S-1-5-18', 'FullControl', $All), @('S-1-5-32-544', 'FullControl', $All), @('S-1-5-32-545', 'ReadAndExecute', $All))
    Set-ProtectedFolder (Join-Path $InstallRoot 'jobs') @(
        @('S-1-5-18', 'FullControl', $All), @('S-1-5-32-544', 'FullControl', $All),
        @($Broker.User.Value, 'FullControl', $All), @('S-1-5-32-545', 'ReadAndExecute', 'None'))

    $Program = Join-Path $InstallRoot 'private_ci_autorun.py'
    $Permission = Join-Path $InstallRoot 'permission.json'
    foreach ($File in @($Program, $Permission)) {
        # Overwriting would keep an older file's own access rules and owner.
        if (Test-Path -LiteralPath $File) { Remove-Item -LiteralPath $File -Force }
    }
    [IO.File]::WriteAllBytes($Program, [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'private_ci_autorun.py')))
    $Value = [ordered]@{
        schema = 'agent-controller.private-ci-standing-permission.v1'
        host = $env:COMPUTERNAME
        repository = $Repository
        workflow_path = $WorkflowPath
        workflow_blob_sha = $Blob
        target_name = $TargetName
        target_sid = $Target.SID.Value
        daily_limit = $DailyLimit
        created_at = $Created.ToString('yyyy-MM-ddTHH:mm:sszzz')
        expires_at = $Expires.ToString('yyyy-MM-ddTHH:mm:sszzz')
    }
    [IO.File]::WriteAllText($Permission, ($Value | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))

    & (Join-Path $PythonRoot 'python.exe') -I -B $Program recover | Write-Host
    if ($LASTEXITCODE -ne 0) { throw '前回の後片付けが終わっていません。自動運転は止めたままです' }

    $Action = New-ScheduledTaskAction -Execute (Join-Path $PythonRoot 'pythonw.exe') -Argument "-I -B `"$Program`" tick"
    $Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
    # Not elevated: the task must not be able to change its own permission.
    $Principal = New-ScheduledTaskPrincipal -UserId $Broker.Name -LogonType Interactive -RunLevel Limited
    $Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force |
        Out-Null
}

$Principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    if ($Relaunched) { throw 'elevation failed' }
    $Child = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Verb RunAs -Wait -PassThru -ArgumentList (
        '-NoProfile -ExecutionPolicy Bypass -File "{0}" -Repository {1} -WorkflowPath {2} -TargetName {3} -DailyLimit {4} -Days {5} -Relaunched' -f
        $PSCommandPath, $Repository, $WorkflowPath, $TargetName, $DailyLimit, $Days)
    if ($Child.ExitCode -ne 0) {
        Write-Output 'AUTORUN_SETUP_FAILED'
        exit 1
    }
    Write-Output 'AUTORUN_ENABLED'
    exit 0
}

try {
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    Invoke-Setup
    Write-Output 'AUTORUN_ENABLED'
    exit 0
}
catch {
    Write-Output 'AUTORUN_SETUP_FAILED'
    Write-Output ('reason=' + (($_.Exception.Message -replace '\s+', ' ').Trim()))
    # The elevated window would close before the reason can be read.
    if ($Relaunched) { Read-Host 'Enterキーで閉じます' | Out-Null }
    exit 1
}
