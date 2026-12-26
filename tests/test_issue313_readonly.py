"""No native account or repository access. The Windows UI test uses fake rows."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agent_controller.private_ci_pilot_identity import (
    build_fresh_pilot_identity_freeze, pilot_identity_freeze_bytes,
)
from scripts import issue313_readonly as check


class ReadOnlyChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.freeze = self.root / check.FREEZE
        self.slot = self.root / check.SLOT
        fixture = build_fresh_pilot_identity_freeze(
            repository="example/demo", pull_request_number=4, target_sha="1"*40,
            workflow_sha="2"*40, workflow_path=".github/workflows/demo.yml",
            nonce="0123456789abcdef", controller_main_sha="a"*40,
            controller_tree=r"C:\Fixture",
        )
        self.freeze.write_bytes(pilot_identity_freeze_bytes(fixture))
        self.state = dict(
            sid="private-test", enabled=True, admin=False, mounted=False, loaded=False,
            sessions=0, profile="private-test", profile_status=0, account_description="secret-test",
            profile_acl="private-test", hive_acl="private-test", password_expired=False,
        )
        self.git = "a"*40
        self.runners = 0
        self.calls = []
        for mock in (
            patch.object(check, "AUTHORITATIVE_EVIDENCE_ROOT", str(self.root)),
            patch.object(check.socket, "gethostname", return_value=check.PRIVATE_CI_HOST),
            patch.object(check, "_run", side_effect=self.fake),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process")),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def fake(self, *args):
        self.calls.append(args)
        if args[0] == check.GIT:
            self.assertEqual(args[1:], ("--no-optional-locks", "rev-parse", "--verify", "refs/heads/main"))
            return subprocess.CompletedProcess(args, 0, self.git, "")
        self.assertEqual(args[0], check.POWERSHELL_EXECUTABLE)
        self.assertIn("-NonInteractive", args)
        script = args[-1]
        self.assertNotRegex(script.lower(), r"get-credential|read-host|start-process|set-item|out-file|invoke-webrequest")
        if "WindowsIdentity" in script:
            result = check.PRIVATE_CI_BROKER_IDENTITY
        elif "Win32_Process" in script:
            self.assertNotIn("CommandLine", script)
            result = self.runners
        else:
            self.assertIn("Get-LocalUser", script)
            result = self.state
        return subprocess.CompletedProcess(args, 0, json.dumps(result), "")

    def test_pass_is_not_live_authority_or_disclosure(self):
        line = check.encode(check.inspect())
        self.assertEqual(line, "CHECK313/1 PASS PASS PASS PASS PASS PASS PASS SKIP")
        self.assertNotIn("secret-test", line)
        self.assertFalse(self.slot.exists())

    def test_other_host_does_not_probe(self):
        with patch.object(check.socket, "gethostname", return_value="unrelated"):
            self.assertEqual(check.encode(check.inspect()), "CHECK313/1 FAIL SKIP SKIP SKIP SKIP SKIP SKIP SKIP")
        self.assertFalse(self.calls)

    def test_expiry_and_session_are_distinct(self):
        self.state.update(sessions=1, password_expired=None)
        rows = check.inspect()
        self.assertEqual((rows["idle"], rows["expiry"]), ("FAIL", "UNKNOWN"))
        self.state.update(sessions=0, password_expired=True)
        rows = check.inspect()
        self.assertEqual((rows["idle"], rows["expiry"]), ("PASS", "FAIL"))

    def test_account_failure_skips_dependent_check(self):
        self.state["admin"] = True
        rows = check.inspect()
        self.assertEqual((rows["account"], rows["idle"]), ("FAIL", "SKIP"))

    def test_access_denied_not_absent(self):
        with patch.object(check, "read_target_profile_state", side_effect=PermissionError("private-test")), \
                patch.object(check, "checked_stat", side_effect=PermissionError):
            rows = check.inspect()
        for key in ("account", "idle", "expiry", "slot", "binding"):
            self.assertEqual(rows[key], "UNKNOWN")
        self.assertEqual(rows["runner"], "PASS")
        self.assertNotIn("private-test", check.encode(rows))

    def test_existing_evidence_preserved_and_drift_visible(self):
        self.slot.write_bytes(b"must stay unchanged")
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir()}
        self.git = "b"*40
        self.runners = 1
        for _ in range(2):
            rows = check.inspect()
            self.assertEqual([rows[k] for k in ("runner", "slot", "binding")], ["FAIL"]*3)
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir()})

    def test_unreadable_baseline_and_bad_types(self):
        self.freeze.write_bytes(b"not valid")
        self.runners = False
        self.state["sessions"] = "0"
        rows = check.inspect()
        for key in ("binding", "runner", "account"):
            self.assertEqual(rows[key], "UNKNOWN")

    def test_missing_freeze_and_unavailable_git(self):
        self.git = "invalid"
        self.assertEqual(check.inspect()["binding"], "UNKNOWN")
        self.freeze.rename(self.root / "other")
        self.assertEqual(check.inspect()["binding"], "MISSING")

    def test_timeout_does_not_trigger_retry(self):
        with patch.object(check, "_run", side_effect=subprocess.TimeoutExpired("private-test", 1)) as run:
            rows = check.inspect()
        run.assert_called_once()
        self.assertEqual(rows["host"], "UNKNOWN")
        self.assertEqual(rows["account"], "SKIP")


class ChildEnvironment(unittest.TestCase):
    def test_reader_does_not_forward_unrelated_variables(self):
        with patch.dict(os.environ, {"DEMO_TOKEN": "private-test", "PSModulePath": "fixture"}), \
                patch.object(subprocess, "run") as execute:
            check._run(check.POWERSHELL_EXECUTABLE, "-NoProfile")
        env = execute.call_args.kwargs["env"]
        self.assertNotIn("DEMO_TOKEN", env)
        self.assertNotIn("PSModulePath", env)
        self.assertNotIn("private-test", env.values())


@unittest.skipUnless(os.name == "nt", "Windows Forms")
class CheckWindow(unittest.TestCase):
    def test_display_only_with_synthetic_statuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
            env["CHECK_ENTRY"] = str(check.ROOT / "scripts/Issue313-ReadOnly.ps1")
            harness = Path(tmp) / "test.ps1"
            harness.write_text(r"""
$ErrorActionPreference='Stop'
. $env:CHECK_ENTRY
function Update-Check313($Window) { throw 'unexpected refresh' }
$f=New-Check313Window
try {
    $buttons=@($f.Controls | Where-Object { $_ -is [Windows.Forms.Button] })
    if (($buttons.Text -join ',') -ne '閉じる,再確認') {throw 'unexpected button'}
    Set-Check313Result $f ("CHECK313/1 PASS PASS PASS UNKNOWN FAIL FAIL MISSING SKIP"+[Environment]::NewLine)
    if ($f.Controls['Badge3'].Text -ne '確認不能' -or $f.Controls['Badge7'].Text -ne '未確認' -or
        $f.Controls['Detail6'].Text -notmatch 'ありません' -or $f.Controls['Summary'].Text -notmatch '条件未達') {throw 'labels'}
    Set-Check313Result $f ("CHECK313/1 PASS PASS PASS PASS PASS PASS PASS SKIP"+[Environment]::NewLine)
    if ($f.Controls['Summary'].Text -notmatch '合格 7 件') {throw 'pass'}
    Set-Check313Result $f 'SECRET_TEST'
    if ($f.Controls['Summary'].Text -notmatch '確認不能 7 件' -or
        ($f.Controls.Text -join '') -match 'SECRET_TEST') {throw 'stale or leaked'}
} finally { $f.Tag.Timer.Dispose(); $f.Dispose() }
""", encoding="utf-8-sig")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA",
                 "-ExecutionPolicy", "RemoteSigned", "-File", str(harness)],
                env=env, cwd=tmp, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
