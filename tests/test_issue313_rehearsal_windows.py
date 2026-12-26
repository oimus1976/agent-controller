"""Exercise real WinForms controls against synthetic data and temporary receipts."""
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "scripts" / "Issue313-Rehearsal.ps1"


@unittest.skipUnless(os.name == "nt", "Windows PowerShell 5.1 with WinForms")
class Rehearsal(unittest.TestCase):
    def check_ps(self, code):
        with tempfile.TemporaryDirectory() as folder:
            env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
            env.update(DEMO_ENTRY=str(ENTRY), DEMO_TEMP=folder)
            harness = Path(folder) / "test.ps1"
            harness.write_text(r"""
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. $env:DEMO_ENTRY
$path = Join-Path $env:DEMO_TEMP 'case.txt'
function Require($ok, $label) { if (!$ok) { throw $label } }
function Run-Fixture($demo) {
    Submit-Demo313 $demo (Get-Demo313Snapshot $demo) $path
}
function Show-Fixture {
    $form=New-Demo313Window $path
    $form.ShowInTaskbar=$false
    $form.Opacity=0
    $form.Show()
    return $form
}
""" + code + "\n'PASS'\n", encoding="utf-8-sig")
            run = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA",
                 "-ExecutionPolicy", "RemoteSigned", "-File", str(harness)],
                env=env, cwd=folder, capture_output=True, timeout=30,
            )
            self.assertEqual(run.returncode, 0, run.stderr.decode(errors="replace"))
            self.assertIn(b"PASS", run.stdout)

    def test_display_and_click(self):
        self.check_ps(r"""
$f = Show-Fixture
$c = $f.Controls
Require ($c.Count -eq 8 -and $f.ActiveControl.Name -eq 'Cancel') 'controls'
Require ($c['Title'].Text.Contains('架空端末 A')) 'target'
Require ($c['Action'].Text.Contains('プロファイル')) 'operation'
Require ($c['Risk'].Text.Contains('復元')) 'risk'
Require ($c['Scope'].Text.Contains('保存')) 'local effect'
Require ($null -eq $f.AcceptButton) 'no default run'
Require (!(Test-Path $path) -and $f.Tag.Demo.Attempts -eq 0) 'no auto-run'
$c['Run'].PerformClick()
Require ($f.Tag.Demo.Attempts -eq 1) 'restoration'
Require ($c['Result'].Text -ceq (Get-Demo313Report VERIFIED)) 'report'
Require (!$c['Run'].Visible -and !$c['Run'].Enabled) 'no second click'
$lines = [IO.File]::ReadAllLines($path)
Require ($lines.Count -eq 2 -and $lines[0] -ceq $f.Tag.Shown -and $lines[1] -ceq 'VERIFIED') 'receipt'
$f.Dispose()
""")

    def test_cancel_and_close(self):
        self.check_ps(r"""
foreach($action in 'cancel','close') {
    $f=Show-Fixture
    $d=$f.Tag.Demo
    if ($action -eq 'cancel') {
        $f.Controls['Cancel'].PerformClick()
        Require ($f.Controls['Result'].Text -ceq (Get-Demo313Report CANCELLED)) 'cancelled'
    } else { $f.Close() }
    Require ($d.Closed -and $d.Attempts -eq 0 -and !(Test-Path $path)) 'no effects'
    Require ((Run-Fixture $d) -eq 'USED') 'terminal'
    $f.Dispose()
}
""")

    def test_change_during_decision_and_expiry(self):
        self.check_ps(r"""
$f=Show-Fixture
$f.Tag.Demo.Plan.target='架空端末 B'
$f.Controls['Run'].PerformClick()
Require ($f.Controls['Result'].Text -ceq (Get-Demo313Report CHANGED)) 'rejected'
Require (!(Test-Path $path) -and $f.Tag.Demo.Attempts -eq 0) 'untouched'
$f.Dispose()
$d=New-Demo313
$d.Clock=[pscustomobject]@{Elapsed=[TimeSpan]::FromMinutes(10)}
Require ((Run-Fixture $d) -eq 'STALE' -and !(Test-Path $path)) 'expired'
""")

    def test_change_after_click_before_effect(self):
        self.check_ps(r"""
$d=New-Demo313
function Write-Demo313Line($File,$Line) { $d.Plan.action='changed' }
Require ((Run-Fixture $d) -eq 'CHANGED' -and $d.Attempts -eq 0) 'changed after claim'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'partial claim retained'
""")

    def test_two_windows_and_restart(self):
        self.check_ps(r"""
$first=Show-Fixture
$second=Show-Fixture
$first.Controls['Run'].PerformClick()
$second.Controls['Run'].PerformClick()
Require ($first.Tag.Demo.Attempts -eq 1 -and $second.Tag.Demo.Attempts -eq 0) 'exclusive'
$third=Show-Fixture
Require (!$third.Controls['Run'].Visible -and $third.Tag.Demo.Attempts -eq 0) 'restart'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'persistent'
foreach ($w in $first,$second,$third) { $w.Dispose() }
""")

    def test_failure_restores_and_does_not_retry(self):
        self.check_ps(r"""
function Invoke-Demo313Manager($Mode) { 'FAILED_RESTORED' }
$d=New-Demo313
Require ((Run-Fixture $d) -eq 'FAILED_RESTORED') 'failed'
Require ($d.Attempts -eq 1) 'restored'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'no retry'
""")

    def test_uncertain_and_storage_failure(self):
        self.check_ps(r"""
$d=New-Demo313
Require ((Submit-Demo313 $d (Get-Demo313Snapshot $d) (Join-Path $path 'missing')) -eq 'NO_STORAGE') 'no storage'
Require ($d.Attempts -eq 0) 'not started'
function Invoke-Demo313Manager($Mode) { 'UNCERTAIN' }
Require ((Run-Fixture (New-Demo313)) -eq 'UNCERTAIN') 'uncertain'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'blocked'
""")


    def test_label_change_blocks_before_claim(self):
        self.check_ps(r"""
$f=Show-Fixture
$f.Controls['Risk'].Text = 'no risk'
$f.Controls['Run'].PerformClick()
Require ($f.Controls['Result'].Text -ceq (Get-Demo313Report CHANGED)) 'label drift'
Require (!(Test-Path $path) -and $f.Tag.Demo.Attempts -eq 0) 'no claim'
$f.Dispose()
""")

    def test_in_progress_and_damaged_receipt_block(self):
        self.check_ps(r"""
$lock=[IO.File]::Open($path,'CreateNew','Write','None')
try {
    $d=New-Demo313
    Require ((Run-Fixture $d) -eq 'USED' -and $d.Attempts -eq 0) 'in progress'
} finally { $lock.Dispose() }
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'empty receipt'
""")

    def test_invalid_claim_stops_before_operation(self):
        self.check_ps(r"""
function Write-Demo313Line($File,$Line) { $File.WriteByte(0) }
$d=New-Demo313
Require ((Run-Fixture $d) -eq 'UNCERTAIN' -and $d.Attempts -eq 0) 'claim mismatch'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'no retry'
""")


    def test_incomplete_result_never_reports_success(self):
        self.check_ps(r"""
$original = ${function:Write-Demo313Line}
function Write-Demo313Line($File,$Line) {
    if ($File.Length -eq 0) { & $original $File $Line } else { $File.WriteByte(0) }
}
$d=New-Demo313
Require ((Run-Fixture $d) -eq 'UNCERTAIN' -and $d.Attempts -eq 1) 'readback mismatch'
Require ((Run-Fixture (New-Demo313)) -eq 'USED') 'no retry'
""")


    def test_preflight_rejection_and_missing_manager(self):
        self.check_ps(r"""
foreach ($response in 'BLOCKED','UNCERTAIN','VERIFIED') {
    function Invoke-Demo313Manager($Mode) { $response }
    $f=Show-Fixture
    Require (!$f.Controls['Run'].Visible -and $f.Tag.Demo.Closed) 'no run'
    Require ($f.Tag.Demo.Attempts -eq 0 -and !(Test-Path $path)) 'not attempted'
    $f.Dispose()
}
""")

    def test_backend_changes_before_click(self):
        self.check_ps(r"""
$f=Show-Fixture
function Get-Demo313Binding { 'different' }
$f.Controls['Run'].PerformClick()
Require ($f.Controls['Result'].Text -ceq (Get-Demo313Report CHANGED)) 'backend changed'
Require ($f.Tag.Demo.Attempts -eq 0 -and !(Test-Path $path)) 'no attempt'
$f.Dispose()
""")

    def test_double_click_launcher_in_disposable_directory(self):
        self.launch_case(False, "VERIFIED")

    def test_poststate_drift_through_launcher(self):
        self.launch_case(True, "UNCERTAIN")

    def launch_case(self, drift, expected):
        # Exercise the shipped cmd and modal loop with a private fixture receipt.
        # Only the disposable copy gets a hidden, automatic test click.
        with tempfile.TemporaryDirectory(prefix="313 demo ") as folder:
            script = ENTRY.read_text(encoding="utf-8-sig")
            hook = "    try { [void]$window.ShowDialog() }"
            self.assertEqual(script.count(hook), 1)
            script = script.replace("[Environment]::GetFolderPath('LocalApplicationData')",
                                    "$PSScriptRoot").replace(hook, r"""
    $window.ShowInTaskbar=$false
    $window.Opacity=0
    $window.Add_Shown({
        $this.Controls['Run'].PerformClick()
        if ($this.Controls['Result'].Text -cne (Get-Demo313Report $env:EXPECTED_RESULT)) {
            [Environment]::Exit(3)
        }
        $this.Close()
    })
""" + hook)
            root = Path(folder) / "scripts"
            root.mkdir()
            backend = ENTRY.with_name("issue313_rehearsal.py")
            source = backend.read_text(encoding="utf-8")
            if drift:
                source = source.replace('hive_acl="fixture-hive"',
                                        'hive_acl="changed" if self.released else "fixture-hive"')
            (root / backend.name).write_text(source, encoding="utf-8")
            package = root.parent / "agent_controller"
            package.mkdir()
            for name in ("__init__.py", "private_ci_phase0_target_hold.py"):
                shutil.copy(ROOT / "agent_controller" / name, package)
            (root / ENTRY.name).write_text(script, encoding="utf-8-sig")
            launcher = ENTRY.with_suffix(".cmd")
            (root / launcher.name).write_bytes(launcher.read_bytes())
            result = subprocess.run(
                ["cmd.exe", "/d", "/c", launcher.name], cwd=root,
                stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
                env={**os.environ, "EXPECTED_RESULT": expected},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = root / "AgentController-313-demo-02.txt"
            self.assertEqual(receipt.read_text(encoding="utf-8").splitlines()[-1], expected)
