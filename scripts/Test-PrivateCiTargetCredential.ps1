#requires -Version 5.1
# Check of the stored target credential (#265, #270, #362).
#
# Reads the DPAPI store written by Set-PrivateCiTargetCredential.ps1. Phase 4
# and Phase 5 run it before they consume their approval; it can also be run by
# hand in a normal (non-elevated) Windows PowerShell 5.1. It proves that the
# target account password is valid by launching whoami.exe as the target through the same launch path the Phase 4
# candidate uses: ProcessStartInfo + [System.Diagnostics.Process]::Start, which
# keeps the creation handle. (Start-Process -Credential cannot be waited on
# from a non-elevated shell and reports a valid password as invalid, #270.)
# It consumes no authority, writes no files, changes no ACLs, and is never
# Phase 4 evidence: Phase 4 re-validates the credential itself before any
# mutation.
#
# Output: TARGET_CREDENTIAL_VALID (exit 0), TARGET_CREDENTIAL_INVALID (exit 1)
# with reason=win32_<code> and message=<text>,
# TARGET_CREDENTIAL_IDENTITY_MISMATCH (exit 2), or
# TARGET_CREDENTIAL_STORE_INVALID (exit 3) with reason=<code>.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [string]$ExpectedIdentity = ($env:COMPUTERNAME + '\ac-runner'),

    [Parameter(Mandatory = $false)]
    [System.Management.Automation.PSCredential]$Credential,

    [Parameter(Mandatory = $false)]
    [string]$StorePath = 'C:\Users\c-admin\.agent-controller\private-ci\ac-runner.credential.clixml'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Stop-InvalidStore([string]$Reason) {
    Write-Output 'TARGET_CREDENTIAL_STORE_INVALID'
    Write-Output ('reason=' + $Reason)
    exit 3
}

if ($null -eq $Credential) {
    if (-not (Test-Path -LiteralPath $StorePath -PathType Leaf)) { Stop-InvalidStore 'missing' }
    $TrustedSids = @('S-1-5-18', 'S-1-5-32-544', [Security.Principal.WindowsIdentity]::GetCurrent().User.Value)
    foreach ($Path in @((Split-Path -Parent $StorePath), $StorePath)) {
        if (((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            Stop-InvalidStore 'reparse_point'
        }
        $Acl = Get-Acl -LiteralPath $Path
        if ($TrustedSids -notcontains $Acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) {
            Stop-InvalidStore 'untrusted_owner'
        }
        foreach ($Rule in $Acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
            if ($TrustedSids -notcontains $Rule.IdentityReference.Value) {
                Stop-InvalidStore 'acl_too_open'
            }
        }
    }
    try { $Credential = Import-Clixml -LiteralPath $StorePath } catch { Stop-InvalidStore 'unreadable' }
    if ($Credential -isnot [System.Management.Automation.PSCredential]) { Stop-InvalidStore 'unreadable' }
}
if ($Credential.UserName -ine $ExpectedIdentity) {
    Write-Output 'TARGET_CREDENTIAL_IDENTITY_MISMATCH'
    exit 2
}
$IdentityParts = @($ExpectedIdentity -split '\\', 2)
if ($IdentityParts.Count -ne 2 -or $IdentityParts[0] -eq '' -or $IdentityParts[1] -eq '') {
    Write-Output 'TARGET_CREDENTIAL_IDENTITY_MISMATCH'
    exit 2
}

$CheckDirectory = $env:SystemRoot + '\System32'
$StartInfo = New-Object -TypeName System.Diagnostics.ProcessStartInfo -Property @{
    FileName = $CheckDirectory + '\whoami.exe'
    UserName = $IdentityParts[1]
    Domain = $IdentityParts[0]
    Password = $Credential.Password
    LoadUserProfile = $false
    UseShellExecute = $false
    CreateNoWindow = $true
    WorkingDirectory = $CheckDirectory
    RedirectStandardOutput = $true
    RedirectStandardError = $true
}

$ExitCode = $null
$ObservedIdentity = ''
try {
    $Check = [System.Diagnostics.Process]::Start($StartInfo)
    $ObservedIdentity = $Check.StandardOutput.ReadToEnd().Trim()
    $Check.WaitForExit()
    $ExitCode = $Check.ExitCode
}
catch {
    $Failure = $_.Exception
    while ($null -ne $Failure.InnerException) {
        $Failure = $Failure.InnerException
    }
    $NativeCode = 'unknown'
    if ($Failure -is [System.ComponentModel.Win32Exception]) {
        $NativeCode = [string]$Failure.NativeErrorCode
    }
    Write-Output 'TARGET_CREDENTIAL_INVALID'
    Write-Output ('reason=win32_' + $NativeCode)
    Write-Output ('message=' + (($Failure.Message -replace '\s+', ' ').Trim()))
    exit 1
}

if ($ExitCode -ne 0) {
    Write-Output 'TARGET_CREDENTIAL_INVALID'
    Write-Output ('reason=whoami_exit_' + $ExitCode)
    exit 1
}
if ($ObservedIdentity -ine $ExpectedIdentity) {
    Write-Output 'TARGET_CREDENTIAL_IDENTITY_MISMATCH'
    Write-Output ('observed=' + $ObservedIdentity)
    exit 2
}

Write-Output 'TARGET_CREDENTIAL_VALID'
Write-Output ('identity=' + $ExpectedIdentity)
Write-Output 'NO_AUTHORITY_CONSUMED_NO_FILES_WRITTEN'
exit 0
