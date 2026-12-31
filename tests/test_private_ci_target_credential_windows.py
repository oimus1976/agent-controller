"""Real Windows regressions for the stored target credential (#265, #270, #362).

They run ``Set-PrivateCiTargetCredential.ps1`` and
``Test-PrivateCiTargetCredential.ps1`` under real Windows PowerShell 5.1 with
throwaway local accounts that the tests create and delete:

* a *broker* that is a plain (non-administrator) user, like the account that
  runs the check on the owner machine; and
* a *target* standing in for ``ac-runner``.

GitHub-hosted Windows runners execute as an elevated administrator, which would
hide #270, so the check is launched as the broker.

The tests need an elevated administrator to create the accounts. They skip on
developer machines without elevation, but fail instead of skipping under CI.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CREDENTIAL_CHECK_SCRIPT = REPO_ROOT / "scripts" / "Test-PrivateCiTargetCredential.ps1"
STORE_PATH = r"C:\Users\c-admin\.agent-controller\private-ci\ac-runner.credential.clixml"


def _powershell_env() -> dict[str, str]:
    # Let Windows PowerShell 5.1 rebuild its own module path (a PowerShell 7
    # PSModulePath breaks Set-Acl and friends).
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
    return env


def _run_powershell(script: str, *, directory: Path) -> subprocess.CompletedProcess[str]:
    path = directory / f"step-{secrets.token_hex(6)}.ps1"
    path.write_text(script, encoding="utf-8-sig")
    try:
        return subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_powershell_env(),
            timeout=300,
        )
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _is_elevated_admin() -> bool:
    if os.name != "nt":
        return False
    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent())"
            ".IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=_powershell_env(),
    )
    return completed.returncode == 0 and completed.stdout.strip() == "True"


def _new_password() -> str:
    return "Aa1!" + secrets.token_hex(12)


def _annotate(title: str, message: str) -> None:
    # CI job logs cannot be downloaded from every review surface; surface the
    # failure as a GitHub check-run annotation instead.
    flat = " ".join(str(message).split())[:1500]
    print(f"::error title=issue265-{title}::{flat}", flush=True)


class _AnnotatedTestCase(unittest.TestCase):
    def run(self, result=None):
        failures_before = len(result.failures) + len(result.errors) if result is not None else 0
        outcome = super().run(result)
        if result is not None and len(result.failures) + len(result.errors) > failures_before:
            _test, trace = (result.failures + result.errors)[-1]
            _annotate(self._testMethodName, trace.strip().splitlines()[-1] + " || " + trace[-1200:])
        return outcome


class PrivateCiTargetCredentialStoreTests(unittest.TestCase):
    def test_both_scripts_use_the_same_store_and_neither_prompts(self):
        for name in ("Set-PrivateCiTargetCredential.ps1", "Test-PrivateCiTargetCredential.ps1"):
            text = (REPO_ROOT / "scripts" / name).read_text(encoding="ascii")
            with self.subTest(name):
                self.assertEqual(text.count(STORE_PATH), 1)
                self.assertNotIn("get-credential", text.lower())


@unittest.skipUnless(os.name == "nt", "real Windows credential regression")
class PrivateCiTargetCredentialWindowsTests(_AnnotatedTestCase):
    @classmethod
    def setUpClass(cls):
        if not _is_elevated_admin():
            if os.environ.get("CI", "").lower() == "true":
                _annotate("setup", "credential regressions must run elevated under CI")
                raise AssertionError("credential regressions must run elevated under CI")
            raise unittest.SkipTest("requires an elevated administrator to create test accounts")

        suffix = secrets.token_hex(3)
        cls.broker_name = f"acbrk{suffix}"
        cls.target_name = f"actgt{suffix}"
        cls.broker_password = _new_password()
        cls.target_password = _new_password()
        cls.work = Path(tempfile.mkdtemp(prefix="ac-credential-"))
        cls.base = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / f"ac-credential-{suffix}"

        created = _run_powershell(
            "\n".join(
                [
                    "$ErrorActionPreference = 'Stop'",
                    f"$Broker = New-LocalUser -Name {_ps_quote(cls.broker_name)} -Password (ConvertTo-SecureString {_ps_quote(cls.broker_password)} -AsPlainText -Force) -PasswordNeverExpires -AccountNeverExpires",
                    f"$Target = New-LocalUser -Name {_ps_quote(cls.target_name)} -Password (ConvertTo-SecureString {_ps_quote(cls.target_password)} -AsPlainText -Force) -PasswordNeverExpires -AccountNeverExpires",
                    "foreach ($Member in @($Broker, $Target)) {",
                    "    try { Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $Member -ErrorAction Stop }",
                    "    catch [Microsoft.PowerShell.Commands.MemberExistsException] { }",
                    "}",
                    "[ordered]@{ broker_sid = $Broker.SID.Value; target_sid = $Target.SID.Value } | ConvertTo-Json -Compress",
                ]
            ),
            directory=cls.work,
        )
        if created.returncode != 0:
            cls._remove_accounts()
            _annotate("setup", "test account creation failed: " + created.stderr)
            raise AssertionError("test account creation failed: " + created.stderr)
        sids = json.loads(created.stdout.strip().splitlines()[-1])
        cls.broker_sid = sids["broker_sid"]
        cls.target_sid = sids["target_sid"]

    @classmethod
    def tearDownClass(cls):
        base = getattr(cls, "base", None)
        work = getattr(cls, "work", None)
        if base is not None and work is not None and base.exists():
            _run_powershell(
                "\n".join(
                    [
                        f"takeown.exe /F {_ps_quote(str(base))} /R /D Y | Out-Null",
                        f"icacls.exe {_ps_quote(str(base))} /reset /T /C /Q | Out-Null",
                        f"Remove-Item -LiteralPath {_ps_quote(str(base))} -Recurse -Force -ErrorAction SilentlyContinue",
                    ]
                ),
                directory=work,
            )
        cls._remove_accounts()
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)

    @classmethod
    def _remove_accounts(cls):
        work = getattr(cls, "work", None)
        if work is None:
            return
        names = [getattr(cls, "broker_name", None), getattr(cls, "target_name", None)]
        script = ["$ErrorActionPreference = 'Continue'"]
        for name in names:
            if not name:
                continue
            script.extend(
                [
                    f"$User = Get-LocalUser -Name {_ps_quote(name)} -ErrorAction SilentlyContinue",
                    "if ($null -ne $User) {",
                    "    Get-CimInstance Win32_UserProfile -Filter (\"SID='\" + $User.SID.Value + \"'\") -ErrorAction SilentlyContinue | Remove-CimInstance -ErrorAction SilentlyContinue",
                    "    Remove-LocalUser -SID $User.SID -ErrorAction SilentlyContinue",
                    "}",
                ]
            )
        _run_powershell("\n".join(script), directory=work)

    def _credential_expression(self, name: str, password: str) -> str:
        return (
            "(New-Object System.Management.Automation.PSCredential("
            f"({_ps_quote(os.environ.get('COMPUTERNAME', '.') + chr(92) + name)}), "
            f"(ConvertTo-SecureString {_ps_quote(password)} -AsPlainText -Force)))"
        )

    def _run_as(self, name: str, password: str, script: str, label: str) -> tuple[int, str, str]:
        """Run ``script`` as a local account through Start-Process -Credential."""
        script_path = self.base / "scripts" / f"{label}.ps1"
        script_path.write_text(script, encoding="utf-8-sig")
        out_path = self.base / "out" / f"{label}.out"
        err_path = self.base / "out" / f"{label}.err"
        launcher = "\n".join(
            [
                "$ErrorActionPreference = 'Stop'",
                f"$Credential = {self._credential_expression(name, password)}",
                "$Child = Start-Process -FilePath 'powershell.exe' -ArgumentList @("
                "'-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "
                f"{_ps_quote(str(script_path))}) -Credential $Credential "
                f"-WorkingDirectory {_ps_quote(str(self.base / 'scripts'))} "
                f"-RedirectStandardOutput {_ps_quote(str(out_path))} "
                f"-RedirectStandardError {_ps_quote(str(err_path))} -Wait -PassThru",
                "Write-Output ('child_exit=' + $Child.ExitCode)",
            ]
        )
        completed = _run_powershell(launcher, directory=self.work)
        if completed.returncode != 0:
            self.fail(f"launcher for {label} failed: {completed.stderr}")
        exit_line = [line for line in completed.stdout.splitlines() if line.startswith("child_exit=")]
        self.assertEqual(len(exit_line), 1, completed.stdout)
        out = out_path.read_text(encoding="utf-8", errors="replace") if out_path.exists() else ""
        err = err_path.read_text(encoding="utf-8", errors="replace") if err_path.exists() else ""
        return int(exit_line[0].split("=", 1)[1]), out, err

    def _prepare_shared_folders(self) -> None:
        """Build scripts/out folders that the broker owns and the target can use."""
        setup = _run_powershell(
            "\n".join(
                [
                    "$ErrorActionPreference = 'Stop'",
                    f"$Base = {_ps_quote(str(self.base))}",
                    "New-Item -ItemType Directory -Path (Join-Path $Base 'scripts') | Out-Null",
                    "New-Item -ItemType Directory -Path (Join-Path $Base 'out') | Out-Null",
                    f"icacls.exe $Base /grant ('*{self.broker_sid}:(OI)(CI)(F)') ('*{self.target_sid}:(OI)(CI)(M)') /T /C /Q | Out-Null",
                    "if ($LASTEXITCODE -ne 0) { throw 'grant failed' }",
                    f"icacls.exe $Base /setowner ('*{self.broker_sid}') /T /C /Q | Out-Null",
                    "if ($LASTEXITCODE -ne 0) { throw 'broker owner failed' }",
                ]
            ),
            directory=self.work,
        )
        self.assertEqual(setup.returncode, 0, setup.stderr)

    def _require_secondary_logon_from_broker(self) -> None:
        """Skip (with an annotation) if the hosted runner cannot nest a logon.

        The broker is itself started through Secondary Logon. If the hosted
        runner cannot start a target child from that broker at all, the #270
        integration cannot be exercised here and the owner-machine logs
        (diag1-4 on #270) remain the evidence.
        """
        cached = getattr(type(self), "_secondary_logon_state", None)
        if cached is None:
            self._prepare_shared_folders()
            script = "\n".join(
                [
                    "$ErrorActionPreference = 'Stop'",
                    f"$Credential = {self._credential_expression(self.target_name, self.target_password)}",
                    "$Parts = $Credential.UserName -split '\\\\', 2",
                    "try {",
                    "    $Info = New-Object -TypeName System.Diagnostics.ProcessStartInfo -Property @{",
                    "        FileName = 'cmd.exe'; Arguments = '/d /c exit 7'; UserName = $Parts[1]; Domain = $Parts[0]",
                    "        Password = $Credential.Password; LoadUserProfile = $true; UseShellExecute = $false",
                    f"        CreateNoWindow = $true; WorkingDirectory = {_ps_quote(str(self.base / 'scripts'))}",
                    "    }",
                    "    $Child = [System.Diagnostics.Process]::Start($Info)",
                    "}",
                    "catch {",
                    "    Write-Output ('CANARY_START_FAILED ' + $_.Exception.Message)",
                    "    exit 0",
                    "}",
                    "$Child.WaitForExit()",
                    "Write-Output ('CANARY_EXIT=' + $Child.ExitCode)",
                ]
            )
            code, out, err = self._run_as(self.broker_name, self.broker_password, script, "secondary-logon-canary")
            if "CANARY_EXIT=7" in out:
                cached = ("ok", "")
            else:
                cached = ("unusable", (out + " " + err).strip())
            type(self)._secondary_logon_state = cached
        state, detail = cached
        if state != "ok":
            _annotate("secondary-logon-unusable", "broker cannot start a target child on this runner: " + detail)
            raise unittest.SkipTest("Secondary Logon from the broker is unusable on this runner: " + detail)

    def _run_credential_script(self, password: str) -> tuple[int, str, str]:
        self.assertTrue(CREDENTIAL_CHECK_SCRIPT.is_file(), "operator credential check script is missing")
        self._require_secondary_logon_from_broker()
        # The operator runs the script from a non-elevated shell: copy it where
        # the broker can read it and run it as the broker.
        script_copy = self.base / "scripts" / CREDENTIAL_CHECK_SCRIPT.name
        shutil.copyfile(CREDENTIAL_CHECK_SCRIPT, script_copy)
        expected = os.environ.get("COMPUTERNAME", ".") + "\\" + self.target_name
        script = "\n".join(
            [
                f"$Credential = {self._credential_expression(self.target_name, password)}",
                f"& {_ps_quote(str(script_copy))} -ExpectedIdentity {_ps_quote(expected)} -Credential $Credential",
                "exit $LASTEXITCODE",
            ]
        )
        return self._run_as(self.broker_name, self.broker_password, script, "credential-script-" + secrets.token_hex(3))

    def test_operator_credential_check_reports_valid_and_invalid_as_non_admin_broker(self):
        code, out, err = self._run_credential_script(self.target_password)
        self.assertEqual(code, 0, out + err)
        self.assertIn("TARGET_CREDENTIAL_VALID", out)
        code, out, err = self._run_credential_script(_new_password())
        self.assertNotEqual(code, 0, out)
        self.assertIn("TARGET_CREDENTIAL_INVALID", out)
        self.assertIn("reason=win32_1326", out)
        self.assertNotIn("TARGET_CREDENTIAL_VALID", out)

    # --- #362: one-time setup of the stored target credential -----------

    def _run_script(self, name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(REPO_ROOT / "scripts" / name), *arguments],
            check=False, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=_powershell_env(), timeout=300,
        )

    def _checked(self, script: str) -> str:
        completed = _run_powershell("$ErrorActionPreference = 'Stop'\n" + script, directory=self.work)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout.strip()

    def test_setup_stores_a_working_non_expiring_credential_nobody_typed(self):
        name = "acset" + secrets.token_hex(3)
        qualified = os.environ.get("COMPUTERNAME", ".") + "\\" + name
        folder = Path.home() / f"ac-issue362-{secrets.token_hex(3)}"
        store = folder / "target.credential.clixml"
        last_set = f"(Get-LocalUser -Name {_ps_quote(name)}).PasswordLastSet.Ticks"
        self._checked(
            f"New-LocalUser -Name {_ps_quote(name)} -Password (ConvertTo-SecureString {_ps_quote(_new_password())} -AsPlainText -Force) | Out-Null"
        )
        try:
            before = self._checked(last_set)
            # A store outside the current user's profile changes nothing.
            refused = self._run_script(
                "Set-PrivateCiTargetCredential.ps1", "-TargetName", name,
                "-StorePath", str(self.work.parent.anchor) + "ac-issue362-outside\\x.clixml",
            )
            self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
            self.assertIn("does not belong to the current user", refused.stdout)
            self.assertEqual(self._checked(last_set), before)

            check = ("Test-PrivateCiTargetCredential.ps1", "-ExpectedIdentity", qualified, "-StorePath", str(store))
            missing = self._run_script(*check)
            self.assertEqual((missing.returncode, missing.stdout.split()), (3, ["TARGET_CREDENTIAL_STORE_INVALID", "reason=missing"]))

            # Leftovers the target owns or can read must not weaken the store.
            pending = Path(str(store) + ".pending")
            self._checked(
                f"New-Item -ItemType Directory -Path {_ps_quote(str(folder))} | Out-Null\n"
                f"Set-Content -LiteralPath {_ps_quote(str(pending))} -Value 'x'\n"
                f"icacls.exe {_ps_quote(str(pending))} /grant '*S-1-5-32-545:(R)' | Out-Null\n"
                f"icacls.exe {_ps_quote(str(folder))} /setowner {_ps_quote(name)} /T | Out-Null\n"
                "if ($LASTEXITCODE -ne 0) { throw 'owner setup failed' }"
            )

            # First setup, then a rotation over the existing store.
            for _ in range(2):
                done = self._run_script(
                    "Set-PrivateCiTargetCredential.ps1", "-TargetName", name, "-StorePath", str(store)
                )
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(
                    done.stdout.split(),
                    ["TARGET_CREDENTIAL_VALID", "identity=" + qualified,
                     "NO_AUTHORITY_CONSUMED_NO_FILES_WRITTEN", "TARGET_CREDENTIAL_STORED"],
                )
                self.assertEqual(done.stderr.strip(), "")
                valid = self._run_script(*check)
                self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
            self.assertEqual([item.name for item in folder.iterdir()], [store.name])
            self.assertEqual(self._checked(f"$null -eq (Get-LocalUser -Name {_ps_quote(name)}).PasswordExpires"), "True")

            self._checked(
                f"icacls.exe {_ps_quote(str(store))} /setowner {_ps_quote(name)} | Out-Null\n"
                "if ($LASTEXITCODE -ne 0) { throw 'owner change failed' }"
            )
            foreign = self._run_script(*check)
            self.assertEqual((foreign.returncode, foreign.stdout.split()), (3, ["TARGET_CREDENTIAL_STORE_INVALID", "reason=untrusted_owner"]))
            self._checked(f"icacls.exe {_ps_quote(str(store))} /setowner '*S-1-5-32-544' | Out-Null")

            opened = _run_powershell(
                f"icacls.exe {_ps_quote(str(store))} /grant '*S-1-5-32-545:(R)' | Out-Null; exit $LASTEXITCODE", directory=self.work
            )
            self.assertEqual(opened.returncode, 0, opened.stderr)
            exposed = self._run_script(*check)
            self.assertEqual((exposed.returncode, exposed.stdout.split()), (3, ["TARGET_CREDENTIAL_STORE_INVALID", "reason=acl_too_open"]))

            # An administrator is never accepted as the target account.
            self._checked(f"Add-LocalGroupMember -SID 'S-1-5-32-544' -Member {_ps_quote(name)}")
            before = self._checked(last_set)
            admin = self._run_script("Set-PrivateCiTargetCredential.ps1", "-TargetName", name, "-StorePath", str(store))
            self.assertEqual(admin.returncode, 1, admin.stdout + admin.stderr)
            self.assertIn("local administrator", admin.stdout)
            self.assertEqual(self._checked(last_set), before)
        finally:
            _run_powershell(f"Remove-LocalUser -Name {_ps_quote(name)}", directory=self.work)
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
