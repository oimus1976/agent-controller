"""Real WinForms controls and a real child process, but never runas or #316.

The launch is replaced by a fixture script that only returns an exit code.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "scripts" / "Issue313-Confirm.ps1"

HARNESS = r"""
$ErrorActionPreference='Stop'
. $env:CONFIRM_ENTRY
$shippedLaunch = ${function:Get-Confirm313Launch}
$shippedHelper = ${function:Invoke-Confirm313Helper}
$script:DuringHelper = $null
$freeze = 'f' * 64
$script:Reads = 0
$script:Launches = 0
$script:Saved = 'YES'
$script:Status = 'READY'
$script:Exit = 0
$nl = [Environment]::NewLine
$allPass = 'CHECK313/1 PASS PASS PASS PASS PASS PASS PASS SKIP' + $nl
function Require($ok, $label) { if (!$ok) { throw $label } }
function Update-Check313($Window) { $script:Reads++ }
function Invoke-Confirm313Helper([string]$Arguments) {
    # Anything queued here waits for the UI thread, like a real click.
    if ($script:DuringHelper) { [void]$script:Form.BeginInvoke([Action]$script:DuringHelper) }
    if ($Arguments -ceq 'plan') {
        $plan = @{status=$script:Status; repository='example/demo'; pr=4; target=('1'*40); freeze=$freeze}
        return 'PLAN313/1 ' + ($plan | ConvertTo-Json -Compress) + $nl
    }
    Require ($Arguments -ceq "saved $freeze") 'helper arguments'
    return 'SAVED313/1 ' + $script:Saved + $nl
}
function Get-Confirm313Launch([string]$Digest) {
    Require ($Digest -ceq $freeze) 'digest'
    $script:Launches++
    [pscustomobject]@{ FileName=$env:FIXTURE_PYTHON; Verb=''
        Arguments='-I -S "' + $env:FIXTURE_CHILD + '" ' + $script:Exit }
}
function Show-Fixture([string]$Line=$allPass) {
    $form = New-Confirm313Window
    $script:Form = $form
    $form.ShowInTaskbar = $false
    $form.Opacity = 0
    $form.Show()
    Set-Check313Result $form $Line
    return $form
}
function Wait-Fixture($Form) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($null -ne $Form.Controls['Plan'].Tag.Process) {
        Require ($clock.Elapsed.TotalSeconds -lt 20) 'timeout'
        [Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 20
    }
}
function Close-Fixture($Form) { $Form.Close(); $Form.Dispose() }
"""


@unittest.skipUnless(os.name == "nt", "Windows PowerShell 5.1 with WinForms")
class ConfirmWindow(unittest.TestCase):
    def check_ps(self, code):
        with tempfile.TemporaryDirectory() as folder:
            child = Path(folder) / "child.py"
            child.write_text(
                "import os, sys, time; time.sleep(0.4)\n"
                "home = os.path.join(os.environ['SystemRoot'], 'System32')\n"
                "sys.exit(int(sys.argv[1]) if os.getcwd().casefold() == home.casefold() else 77)\n"
            )
            env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
            # pythonw has no console window to flash during the test.
            python = Path(sys.base_prefix) / "pythonw.exe"
            env.update(CONFIRM_ENTRY=str(ENTRY), FIXTURE_CHILD=str(child), FIXTURE_PYTHON=str(python))
            harness = Path(folder) / "test.ps1"
            harness.write_text(HARNESS + code + "\n'PASS'\n", encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA",
                 "-ExecutionPolicy", "RemoteSigned", "-File", str(harness)],
                env=env, cwd=folder, capture_output=True, timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            self.assertIn(b"PASS", result.stdout)

    def test_shows_the_plan_and_never_starts_by_itself(self):
        self.check_ps(r"""
$f = Show-Fixture
$c = $f.Controls
Require ($c['Run'].Enabled -and $c['Plan'].Visible -and !$c['Detail0'].Visible) 'ready'
Require ($f.ActiveControl.Name -eq 'Close' -and $null -eq $f.AcceptButton) 'default is cancel'
Require ($f.CancelButton.Name -eq 'Close' -and $c['Close'].Text -eq 'キャンセル') 'escape is cancel'
$text = @(0..6 | ForEach-Object { $c['Plan'].Controls["PlanLabel$_"].Text + $c['Plan'].Controls["PlanText$_"].Text }) -join ' '
foreach ($word in 'example/demo','#4','1111111','1 回だけログオン','ランナー登録','管理者権限','パスワード','復元を確認できない') {
    Require ($text.Contains($word)) $word
}
Require ($script:Launches -eq 0) 'no auto-run'
$c['Close'].PerformClick()
Require ($f.IsDisposed -and $script:Launches -eq 0) 'cancel has no effect'
""")

    def test_run_needs_every_check_and_a_ready_plan(self):
        self.check_ps(r"""
foreach ($word in 'FAIL','UNKNOWN','SKIP') {
    foreach ($i in 0..6) {
        $codes = @('PASS') * 7 + @('SKIP'); $codes[$i] = $word
        $f = Show-Fixture ('CHECK313/1 ' + ($codes -join ' ') + $nl)
        Require (!$f.Controls['Run'].Enabled -and !$f.Controls['Plan'].Visible) "$word $i"
        Start-Confirm313 $f
        Close-Fixture $f
    }
}
foreach ($status in 'UAC','TREE','USED','OTHER') {
    $script:Status = $status
    $f = Show-Fixture
    Require (!$f.Controls['Run'].Enabled -and !$f.Controls['Plan'].Visible) $status
    $shown = if ($status -eq 'OTHER') { 'UNKNOWN' } else { $status }
    Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report $shown)) "$status text"
    Start-Confirm313 $f
    Close-Fixture $f
}
Require ($script:Launches -eq 0) 'never started'
""")

    def test_recheck_withdraws_the_offer(self):
        self.check_ps(r"""
$f = Show-Fixture
$f.Controls['Refresh'].PerformClick()
Require (!$f.Controls['Run'].Enabled -and !$f.Controls['Plan'].Visible) 'withdrawn'
Require ($f.Controls['Plan'].Tag.Freeze -eq '' -and $f.Controls['Detail0'].Visible) 'digest cleared'
Start-Confirm313 $f
Require ($script:Launches -eq 0) 'not started'
Close-Fixture $f
""")

    def test_each_exit_code_is_reported_once(self):
        self.check_ps(r"""
$cases = [ordered]@{ '0'='VERIFIED'; '1'='UNCERTAIN'; '2'='BLOCKED'; '3'='PARTIAL'; '4'='MISMATCH'
                     '10'='CHANGED'; '11'='USED'; '99'='UNCERTAIN' }
foreach ($exit in $cases.Keys) {
    $script:Exit = $exit; $script:Launches = 0
    $f = Show-Fixture
    $f.Controls['Run'].PerformClick()
    Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'RUNNING')) 'running'
    $f.Close()
    Require (!$f.IsDisposed) 'stays open while running'
    $f.Controls['Run'].PerformClick()
    Start-Confirm313 $f
    Wait-Fixture $f
    Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report $cases[$exit])) "exit $exit"
    Require (!$f.Controls['Run'].Enabled -and !$f.Controls['Refresh'].Enabled) 'no retry'
    Start-Confirm313 $f
    Require ($script:Launches -eq 1) 'started once'
    Require ($f.Controls['Close'].Enabled -and $f.Controls['Close'].Text -eq '閉じる') 'can close'
    Close-Fixture $f
}
""")

    def test_success_needs_the_saved_record(self):
        self.check_ps(r"""
$script:Saved = 'NO'
$f = Show-Fixture
$f.Controls['Run'].PerformClick()
Wait-Fixture $f
Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'UNCERTAIN')) 'not a success'
Close-Fixture $f
""")

    def test_early_click_and_early_close_are_ignored(self):
        self.check_ps(r"""
$script:RunSeen = $null
$script:DuringHelper = { $script:RunSeen = $script:Form.Controls['Run'].Enabled }
$f = Show-Fixture
Require ($script:RunSeen -eq $false) 'queued click meets a disabled button'
Require ($f.Controls['Run'].Enabled) 'then enabled'
$script:DuringHelper = { $script:Form.Close() }
$f.Controls['Run'].PerformClick()
Wait-Fixture $f
[Windows.Forms.Application]::DoEvents()
Require (!$f.IsDisposed -and $f.Visible) 'result stays visible'
Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'VERIFIED')) 'result'
Close-Fixture $f
Require ($f.IsDisposed) 'can close afterwards'
""")

    def test_recheck_queued_while_the_plan_is_read(self):
        self.check_ps(r"""
$script:DuringHelper = { $script:Form.Controls['Refresh'].PerformClick() }
$f = Show-Fixture
Require ($script:Reads -ge 2) 'recheck handled'
Require (!$f.Controls['Run'].Enabled -and !$f.Controls['Plan'].Visible) 'old plan is not offered'
Close-Fixture $f
""")

    def test_unreadable_child_state_is_uncertain(self):
        self.check_ps(r"""
foreach ($case in @(@{HasExited=$null; ExitCode=0}, @{HasExited=$true; ExitCode=$null})) {
    $f = Show-Fixture
    $state = $f.Controls['Plan'].Tag
    $state.Started = $true; $state.Busy = $true
    $state.Process = [pscustomobject]$case | Add-Member ScriptMethod Dispose { } -PassThru
    Complete-Confirm313 $f
    Require ($null -eq $state.Process) 'finished'
    Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'UNCERTAIN')) 'uncertain'
    Close-Fixture $f
}
""")

    def test_helper_rejects_a_failed_program(self):
        # Malformed arguments return before any host or evidence access.
        self.check_ps(r"""
Require ((& $shippedHelper 'saved malformed') -ceq '') 'nonzero exit'
""")

    def test_declined_or_failed_start(self):
        self.check_ps(r"""
function Get-Confirm313Launch($Digest) {
    $script:Launches++
    [pscustomobject]@{ FileName=(Join-Path $env:TEMP 'issue313-missing.exe'); Arguments=''; Verb='' }
}
$f = Show-Fixture
$f.Controls['Run'].PerformClick()
Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'NOT_STARTED')) 'missing program'
Require (!$f.Controls['Run'].Enabled -and $script:Launches -eq 1) 'no retry'
Close-Fixture $f
# Windows reports a refused UAC prompt as Win32 error 1223.
function Get-Confirm313Launch($Digest) { [pscustomobject]@{ FileName='x'; Arguments=''; Verb='' } }
$f = Show-Fixture
function New-Declined { throw [ComponentModel.Win32Exception]::new(1223) }
$code = ${function:Start-Confirm313}.ToString().Replace('[void]$proc.Start()', 'New-Declined')
Set-Item function:Start-Confirm313 ([scriptblock]::Create($code))
$f.Controls['Run'].PerformClick()
Require ($f.Controls['Summary'].Text -ceq (Get-Confirm313Report 'DECLINED')) 'declined'
Close-Fixture $f
""")

    def test_shipped_launch_is_fixed_and_elevated(self):
        self.check_ps(r"""
$l = & $shippedLaunch $freeze
Require ($l.Verb -ceq 'runas' -and $l.FileName -ceq 'C:\Program Files\Python312\python.exe') 'program'
$entry = Join-Path (Split-Path $env:CONFIRM_ENTRY) 'issue313_confirm.py'
Require ($l.Arguments -ceq ('-I -B "' + $entry + '" run ' + $freeze)) 'arguments'
$s = New-Confirm313StartInfo $l
Require ($s.Verb -ceq 'runas' -and $s.UseShellExecute) 'elevation is requested'
Require ($s.FileName -ceq $l.FileName -and $s.Arguments -ceq $l.Arguments) 'command'
Require ($s.WorkingDirectory -eq [Environment]::SystemDirectory) 'directory'
""")


if __name__ == "__main__":
    unittest.main()
