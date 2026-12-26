[CmdletBinding()]
param([ValidatePattern('^ac-pilot-[0-9a-f]{16}$')][string] $Generation)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:ProgramData 'agent-controller\private-ci'
$result = [ordered]@{ status='WINDOWS_INVENTORY_ONLY'; authority_granted=$false; host=$env:COMPUTERNAME }
function Get-ExactItem {
    param([string] $Location)
    try {
        $found = Get-Item -LiteralPath $Location -Force -ErrorAction Stop
        if ($found.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'REPARSE_POINT' }
        return $found
    } catch [System.Management.Automation.ItemNotFoundException] {
        return $null
    }
}
try {
    $parent = Get-ExactItem (Join-Path $env:ProgramData 'agent-controller')
    $base = if ($parent) { Get-ExactItem $root } else { $null }
    if ($base -and -not $base.PSIsContainer) { throw 'ROOT_NOT_DIRECTORY' }
    $result.historical_generation_count = if ($base) {
        @(Get-ChildItem -LiteralPath $root -Directory -Filter 'ac-pilot-*' -ErrorAction Stop).Count
    } else { 0 }
    if ($Generation) {
        $result.status = 'WINDOWS_GENERATION_INVENTORY_ONLY'
        $path = Join-Path $root $Generation
        $item = if ($base) { Get-ExactItem $path } else { $null }
        if ($item -and -not $item.PSIsContainer) { throw 'GENERATION_NOT_DIRECTORY' }
        $result.generation_present = [bool]$item
    }
    $runnerNames = @('Runner.Listener.exe','Runner.Worker.exe')
    # List only known runner processes, and, for a frozen generation, processes
    # using its unique path token. Do not emit process command lines.
    $procFilter = "Name='Runner.Listener.exe' OR Name='Runner.Worker.exe'"
    if ($Generation) { $procFilter += " OR CommandLine LIKE '%$Generation%'" }
    $p = @(Get-CimInstance -ClassName Win32_Process -Filter $procFilter -ErrorAction Stop)
    $result.runner_process_count = @($p | Where-Object {$_.Name -in $runnerNames}).Count
    if ($Generation) {
        $result.generation_process_hint_count = @($p | Where-Object {
            $_.ProcessId -ne $PID -and $_.CommandLine -like "*$Generation*"
        }).Count
    }
    $s = @(Get-CimInstance -ClassName Win32_Service -Filter "Name LIKE 'actions.runner.%'" -ErrorAction Stop)
    $result.runner_service_count = $s.Count
    if ($Generation) {
        $tasks = @(Get-ScheduledTask -ErrorAction Stop)
        $result.generation_task_hint_count = @($tasks | Where-Object {
            $_.TaskName -like "*$Generation*" -or @($_.Actions | Where-Object {
                $_.Execute -like "*$Generation*" -or $_.Arguments -like "*$Generation*" -or $_.WorkingDirectory -like "*$Generation*"
            }).Count -gt 0
        }).Count
    }
    $sdk = Get-Command dotnet.exe -ErrorAction SilentlyContinue
    $result.dotnet10_on_path = $false
    if ($sdk) {
        $versions = @(& $sdk.Source --list-sdks)
        if ($LASTEXITCODE -ne 0) { throw 'SDK_READBACK_FAILED' }
        $result.dotnet10_on_path = [bool]($versions -match '^10\.0\.')
    }
    $result | ConvertTo-Json -Compress
} catch {
    # A partial or denied query must not be presented as a zero count.
    [ordered]@{ status='WINDOWS_INVENTORY_BLOCKED'; authority_granted=$false; host=$env:COMPUTERNAME } | ConvertTo-Json -Compress
    exit 2
}
