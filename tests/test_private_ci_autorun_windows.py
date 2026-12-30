"""Real Windows behaviour of the unattended private CI runner host (#362)."""
from __future__ import annotations

import ctypes
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from tests.test_private_ci_autorun import autorun, permission


@unittest.skipUnless(os.name == "nt", "Windows only")
class MachineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def powershell(self, script):
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True, capture_output=True, text=True,
            # PowerShell 7's module path, inherited in CI, breaks Windows PowerShell 5.1.
            env={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}).stdout.strip()

    def tasks(self, pid):
        return subprocess.run(
            ["tasklist.exe", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], check=True, capture_output=True, text=True).stdout

    def test_credential_store_round_trip(self):
        store = self.root / "test.clixml"
        secret = secrets.token_hex(12) + "-_.+"
        self.powershell(
            f"$p = ConvertTo-SecureString '{secret}' -AsPlainText -Force; "
            f"New-Object System.Management.Automation.PSCredential('HOST\\someone', $p) | Export-Clixml -LiteralPath '{store}'")
        self.assertEqual(autorun.read_credential(store), ("HOST\\someone", secret))

    def test_remove_handles_job_leftovers_and_never_follows_links(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("keep")
        job = self.root / "job"
        deep = "\\\\?\\" + str(job / "\\".join(["d" * 60] * 5))
        os.makedirs(deep)
        with open(deep + "\\object", "w") as stream:
            stream.write("x")
        os.chmod(deep + "\\object", 0o444)
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(job / "link"), str(outside)], check=True, capture_output=True)
        self.assertEqual(autorun.main(["remove-folder", str(job)]), 0)
        self.assertFalse(job.exists())
        self.assertEqual((outside / "keep.txt").read_text(), "keep")

    def test_only_one_instance_runs(self):
        with autorun.single_instance(self.root) as first, autorun.single_instance(self.root) as second:
            self.assertEqual((first, second), (True, False))
        with autorun.single_instance(self.root) as again:
            self.assertTrue(again)

    @unittest.skipUnless(
        os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
        "creates a local account; hosted CI only")
    def test_whole_process_tree_of_another_account_ends(self):
        name, password = "ac-test-" + secrets.token_hex(3), secrets.token_hex(10) + "Aa1!"
        self.powershell(
            "$ErrorActionPreference = 'Stop'; "
            f"New-LocalUser -Name '{name}' -Password (ConvertTo-SecureString '{password}' -AsPlainText -Force) | Out-Null; "
            f"Add-LocalGroupMember -SID 'S-1-5-32-545' -Member '{name}'")
        self.addCleanup(subprocess.run, ["net.exe", "user", name, "/delete"], capture_output=True)
        sid = self.powershell(f"(Get-LocalUser {name}).SID.Value")
        store = self.root / "account.clixml"
        self.powershell(
            f"$p = ConvertTo-SecureString '{password}' -AsPlainText -Force; "
            f"New-Object System.Management.Automation.PSCredential('.\\{name}', $p) | Export-Clixml -LiteralPath '{store}'")
        jobs = Path(os.environ["ProgramData"]) / ("ac-test-" + secrets.token_hex(4))
        jobs.mkdir()
        self.addCleanup(subprocess.run, ["cmd.exe", "/c", "rmdir", "/s", "/q", str(jobs)], capture_output=True)
        machine = autorun.Machine(permission(target_name=name, target_sid=sid), self.root, store)

        package = self.root / "package.zip"
        with zipfile.ZipFile(package, "w") as archive:
            # Stands in for the runner: reports what it received, leaves a detached child, then waits.
            archive.writestr("run.cmd", "\r\n".join([
                "@echo off",
                'cd /d "%~dp0"',
                "whoami> who.txt",
                "echo %ACTIONS_RUNNER_INPUT_JITCONFIG%> got.txt",
                # A tested program may keep a folder for its own account only.
                "mkdir _work\\closed",
                "echo x> _work\\closed\\file.txt",
                'icacls.exe _work\\closed /inheritance:r /grant:r "%USERNAME%:(OI)(CI)F" >NUL',
                'start "" /b ping.exe -n 600 127.0.0.1 >NUL',
                # WMI starts this one outside the job object.
                "powershell.exe -NoProfile -Command \"(Invoke-CimMethod -ClassName Win32_Process -MethodName Create"
                " -Arguments @{CommandLine='ping.exe -n 601 127.0.0.1'}).ProcessId\"> escaped.txt",
                "echo ready> ready.txt",
                "ping.exe -n 600 127.0.0.1 >NUL",
            ]))
        job = jobs / "0123456789abcdef"
        machine.prepare(job, package)
        self.assertFalse(machine.account_in_use())
        config = "Q" * 6000
        process = machine.start_runner(job, config)
        try:
            deadline = time.monotonic() + 90
            while not (job / "ready.txt").exists() and time.monotonic() < deadline:
                time.sleep(0.5)
            self.assertTrue((job / "ready.txt").exists())
            self.assertTrue(process.running())
            self.assertTrue(machine.account_in_use())
            self.assertGreaterEqual(process.active_processes(), 4)
            self.assertEqual((job / "who.txt").read_text().strip().split("\\")[1], name)
            self.assertEqual((job / "got.txt").read_text().strip(), config)
            self.assertFalse((job / "jit").exists())
        finally:
            process.end()
        escaped = int((job / "escaped.txt").read_text())
        self.assertIn(str(escaped), self.tasks(escaped))
        machine.program = jobs / "private_ci_autorun.py"
        shutil.copyfile(autorun.__spec__.origin, machine.program)
        machine.end_account_processes()
        self.assertNotIn(str(escaped), self.tasks(escaped))
        deadline = time.monotonic() + 60
        while machine.account_in_use() and time.monotonic() < deadline:
            time.sleep(0.5)
        self.assertFalse(machine.account_in_use())
        with self.assertRaises(PermissionError):
            os.listdir(job / "_work" / "closed")
        machine.remove_as_target(job)
        while machine.account_in_use() and time.monotonic() < deadline:
            time.sleep(0.5)
        self.assertFalse(machine.account_in_use())
        machine.remove(job)
        self.assertFalse(job.exists())

    @unittest.skipUnless(
        os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
        "needs elevation; hosted CI only")
    def test_setup_protects_the_permission_folder(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "Set-PrivateCiAutorun.ps1"
        folder = self.root / "install"
        sddl = self.powershell(
            "$ErrorActionPreference = 'Stop'; "
            f"$ast = [Management.Automation.Language.Parser]::ParseFile('{script}', [ref]$null, [ref]$null); "
            "$found = $ast.FindAll({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] "
            "-and $n.Name -eq 'Set-ProtectedFolder' }, $true)[0]; . ([scriptblock]::Create($found.Extent.Text)); "
            "$all = 'ContainerInherit, ObjectInherit'; "
            f"Set-ProtectedFolder '{folder}' @(@('S-1-5-18', 'FullControl', $all), "
            "@('S-1-5-32-544', 'FullControl', $all), @('S-1-5-32-545', 'ReadAndExecute', 'None')); "
            f"(Get-Acl -LiteralPath '{folder}').Sddl")
        self.assertTrue(sddl.startswith("O:BA"), sddl)
        self.assertRegex(sddl, r"D:P[A-Z]*\(")
        self.assertEqual(
            sorted(sddl[sddl.index("("):].split(")")[:-1]),
            sorted(["(A;OICI;FA;;;SY", "(A;OICI;FA;;;BA", "(A;;0x1200a9;;;BU"]))

    def test_job_structure_sizes_match_windows(self):
        self.assertEqual(ctypes.sizeof(autorun._JobLimits), 144)
        self.assertEqual(ctypes.sizeof(autorun._JobAccounting), 48)
        self.assertEqual(ctypes.sizeof(autorun._StartupInfo), 104)


if __name__ == "__main__":
    unittest.main()
