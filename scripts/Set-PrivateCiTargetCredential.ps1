#requires -Version 5.1
# Owner-run, one-time setup of the private-CI target credential (#362).
#
# Gives the non-admin target account a new random password that nobody types or
# sees, turns off its expiry, and stores it with Windows DPAPI for the current
# (broker) user. Phases 0, 4 and 5 then run without a credential dialog. Run it
# again to rotate the password or to recover from a failed run. It never prints
# the password and changes nothing on GitHub.
#
# Start it as the broker user; it asks for elevation itself.

[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9_-]{1,20}$')]
    [string]$TargetName = 'ac-runner',

    [ValidatePattern('^[A-Za-z]:\\[^"]+\.clixml$')]
    [string]$StorePath = 'C:\Users\c-admin\.agent-controller\private-ci\ac-runner.credential.clixml',

    [switch]$Relaunched
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function New-RandomSecurePassword {
    # 40 characters, about 235 bits. Rejection sampling keeps every character
    # equally likely; characters go straight into the SecureString.
    $Alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789-_.+'
    # Keyed by name: hashtable keys ignore case, so the patterns would collide.
    $Classes = @{ Upper = '[A-Z]'; Lower = '[a-z]'; Digit = '[0-9]'; Symbol = '[-_.+]' }
    $Limit = 256 - (256 % $Alphabet.Length)
    $Random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $Buffer = New-Object byte[] 1
    try {
        while ($true) {
            $Password = New-Object Security.SecureString
            $Seen = @{}
            while ($Password.Length -lt 40) {
                $Random.GetBytes($Buffer)
                if ($Buffer[0] -ge $Limit) { continue }
                $Character = $Alphabet[$Buffer[0] % $Alphabet.Length]
                foreach ($Class in $Classes.Keys) {
                    if ($Character -cmatch $Classes[$Class]) { $Seen[$Class] = $true }
                }
                $Password.AppendChar($Character)
            }
            # The local policy may require every character class.
            if ($Seen.Count -eq $Classes.Count) { return $Password }
            $Password.Dispose()
        }
    }
    finally { $Random.Dispose() }
}

function Set-StoreDirectory([string]$Directory, [Security.Principal.SecurityIdentifier]$BrokerSid) {
    if (-not (Test-Path -LiteralPath $Directory)) {
        New-Item -ItemType Directory -Path $Directory -Force | Out-Null
    }
    $Item = Get-Item -LiteralPath $Directory -Force
    if (-not $Item.PSIsContainer -or ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw 'credential store folder is not a plain folder'
    }
    $Acl = New-Object Security.AccessControl.DirectorySecurity
    $Acl.SetAccessRuleProtection($true, $false)
    # An owner can always rewrite the access rules, so it must be trusted too.
    $Acl.SetOwner((New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'))
    foreach ($Sid in @('S-1-5-18', 'S-1-5-32-544', $BrokerSid.Value)) {
        $Acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule -ArgumentList @(
            (New-Object Security.Principal.SecurityIdentifier $Sid),
            [Security.AccessControl.FileSystemRights]::FullControl,
            ([Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'),
            [Security.AccessControl.PropagationFlags]::None,
            [Security.AccessControl.AccessControlType]::Allow
        )))
    }
    Set-Acl -LiteralPath $Directory -AclObject $Acl
}

function Invoke-Setup {
    $Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    # Elevating with another administrator would encrypt for the wrong user.
    $UserProfileRoot = [Environment]::GetFolderPath('UserProfile')
    if (-not $StorePath.StartsWith($UserProfileRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'the credential store does not belong to the current user; elevate as the broker user'
    }

    $User = Get-LocalUser -Name $TargetName
    if (-not $User.Enabled) { throw 'target account is disabled' }
    if ($User.SID.Value -eq $Identity.User.Value) { throw 'target account is the current user' }
    $Admins = @(Get-LocalGroupMember -SID 'S-1-5-32-544' | ForEach-Object { $_.SID.Value })
    if ($Admins -contains $User.SID.Value) { throw 'target account is a local administrator' }
    $Mount = [Microsoft.Win32.Registry]::Users.OpenSubKey($User.SID.Value, $false)
    if ($null -ne $Mount) {
        $Mount.Dispose()
        throw 'target account is in use; finish the private-CI run first'
    }

    $Directory = Split-Path -Parent $StorePath
    Set-StoreDirectory $Directory $Identity.User
    $Qualified = $env:COMPUTERNAME + '\' + $TargetName
    $Pending = $StorePath + '.pending'
    # Overwriting would keep a leftover file's own access rules and owner.
    if (Test-Path -LiteralPath $Pending) { Remove-Item -LiteralPath $Pending -Force }
    $Password = New-RandomSecurePassword
    try {
        # Save first: a password that is set but not saved would be lost.
        New-Object System.Management.Automation.PSCredential($Qualified, $Password) |
            Export-Clixml -LiteralPath $Pending -Force
        Set-LocalUser -Name $TargetName -Password $Password -PasswordNeverExpires $true
    }
    finally { $Password.Dispose() }

    & (Join-Path $PSScriptRoot 'Test-PrivateCiTargetCredential.ps1') -ExpectedIdentity $Qualified -StorePath $Pending |
        Write-Host
    if ($LASTEXITCODE -ne 0) { throw 'the new credential did not verify; run this setup again' }
    Move-Item -LiteralPath $Pending -Destination $StorePath -Force
}

$Principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    if ($Relaunched) { throw 'elevation failed' }
    $Child = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Verb RunAs -Wait -PassThru -ArgumentList (
        '-NoProfile -ExecutionPolicy Bypass -File "{0}" -TargetName {1} -StorePath "{2}" -Relaunched' -f $PSCommandPath, $TargetName, $StorePath)
    if ($Child.ExitCode -ne 0) {
        Write-Output 'TARGET_CREDENTIAL_SETUP_FAILED'
        exit 1
    }
    Write-Output 'TARGET_CREDENTIAL_STORED'
    exit 0
}

try {
    Invoke-Setup
    Write-Output 'TARGET_CREDENTIAL_STORED'
    exit 0
}
catch {
    Write-Output 'TARGET_CREDENTIAL_SETUP_FAILED'
    Write-Output ('reason=' + (($_.Exception.Message -replace '\s+', ' ').Trim()))
    # The elevated window would close before the reason can be read.
    if ($Relaunched) { Read-Host 'Press Enter to close' | Out-Null }
    exit 1
}
