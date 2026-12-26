"""Stage 3B relay with synthetic state. No elevation, logon or real evidence root."""
from contextlib import redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from agent_controller.private_ci_phase0_collector import collect_validated_phase0_evidence
from agent_controller.private_ci_phase0_evidence import phase0_canonical_bytes
from agent_controller.private_ci_pilot_identity import (
    build_fresh_pilot_identity_freeze, parse_pilot_identity_freeze_bytes,
    pilot_identity_freeze_bytes,
)
from scripts import issue313_confirm as confirm
from tests.test_private_ci_phase0_collector import FakeRunner, valid_freeze

check = confirm.check
MAIN = "a" * 40
TREE = r"C:\Fixture"
PASSING = dict(zip(check.FIELDS, confirm.ALL_PASS))


class Relay(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.digest = self.write_freeze("1" * 40)
        self.head, self.changes, self.git_code = MAIN, "", 0
        self.elevated = True
        self.addCleanup(patch.stopall)
        for mock in (
            patch.object(check, "AUTHORITATIVE_EVIDENCE_ROOT", str(self.root)),
            patch.object(check, "ROOT", PureWindowsPath(TREE)),
            patch.object(check, "_run", side_effect=self.git),
            patch.object(confirm, "is_elevated", side_effect=lambda: self.elevated),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process")),
        ):
            mock.start()
        self.uac = patch.object(confirm, "uac_prompts", return_value=True).start()
        self.inspect = patch.object(check, "inspect", return_value=dict(PASSING)).start()
        self.one_shot = patch.object(confirm.one_shot, "run", return_value=0).start()

    def write_freeze(self, target):
        raw = pilot_identity_freeze_bytes(build_fresh_pilot_identity_freeze(
            repository="example/demo", pull_request_number=4, target_sha=target,
            workflow_sha="2" * 40, workflow_path=".github/workflows/demo.yml",
            nonce="0123456789abcdef", controller_main_sha=MAIN, controller_tree=TREE,
        ))
        (self.root / check.FREEZE).write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def evidence(self, **changes):
        """Valid result bytes for the freeze on disk, unless changed."""
        freeze = parse_pilot_identity_freeze_bytes((self.root / check.FREEZE).read_bytes())
        sample = valid_freeze()
        result = collect_validated_phase0_evidence(
            Path(sample.controller_tree), pilot_freeze=sample,
            command_runner=FakeRunner(), path_exists=lambda _: False)
        return phase0_canonical_bytes(replace(result, **{
            "controller_main_sha": freeze.controller_main_sha,
            "controller_tree_head_sha": freeze.controller_main_sha,
            "controller_tree": freeze.controller_tree,
            "repository": freeze.repository,
            "pull_request_head_repository": freeze.repository,
            "pull_request_number": freeze.pull_request_number,
            "pull_request_head_sha": freeze.target_sha,
            "workflow_sha": freeze.workflow_sha,
            "workflow_path": freeze.workflow_path,
            "runner_name": freeze.runner_name,
            "environment_generation": freeze.environment_generation,
            "runner_root": freeze.runner_root,
            **changes,
        }))

    def git(self, *args):
        self.assertEqual(args[:2], (check.GIT, "--no-optional-locks"))
        self.assertIn(args[2], ("rev-parse", "status"))
        if args[2] == "status":
            self.assertIn("--ignored", args)
        output = self.head + "\n" if args[2] == "rev-parse" else self.changes
        return subprocess.CompletedProcess(args, self.git_code, output, "")

    def shown(self, *args):
        self.elevated = False
        try:
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(confirm.main(list(args)), 0)
        finally:
            self.elevated = True
        return out.getvalue()

    def status(self):
        return json.loads(self.shown("plan").removeprefix("PLAN313/1 "))["status"]

    def record_texts(self):
        return [p.read_text(encoding="latin-1") for p in sorted(self.root.glob("issue313-run-*"))]

    def assert_no_effect(self, code, records=0):
        self.assertEqual(confirm.main(["run", self.digest]), code)
        self.one_shot.assert_not_called()
        self.assertEqual(len(self.record_texts()), records)

    def test_plan_shows_target_and_writes_nothing(self):
        before = sorted(self.root.iterdir())
        answer = json.loads(self.shown("plan").removeprefix("PLAN313/1 "))
        self.assertEqual(answer, {"status": "READY", "repository": "example/demo", "pr": 4,
                                  "target": "1" * 40, "freeze": self.digest})
        self.assertEqual(sorted(self.root.iterdir()), before)
        self.one_shot.assert_not_called()

    def test_run_calls_the_existing_one_shot_once_and_records(self):
        def effect(digest, *, preflight_only):
            # The claim must exist before any effect.
            self.assertEqual((digest, preflight_only), (self.digest, False))
            self.assertEqual(self.record_texts(), [f"RUN313/1 {self.digest}\n"])
            self.assertEqual(self.status(), "USED")
            (self.root / check.SLOT).write_bytes(self.evidence())
            return 0

        self.one_shot.side_effect = effect
        self.assertEqual(confirm.main(["run", self.digest]), 0)
        self.one_shot.assert_called_once()
        self.assertEqual(self.record_texts(), [f"RUN313/1 {self.digest}\nRESULT 0\n"])
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 YES\n")
        (self.root / check.SLOT).unlink()
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")

    def test_success_needs_a_usable_result_for_this_freeze(self):
        self.assertEqual(confirm.main(["run", self.digest]), 0)
        slot = self.root / check.SLOT
        good = self.evidence()
        for name, raw in {
            "empty": b"", "malformed": b"{}\n", "truncated": good[:-20],
            "not canonical": b" " + good, "oversized": good + b" " * 65536,
            "blocked": self.evidence(runner_process_count=1),
            "other target": self.evidence(pull_request_head_sha="3" * 40),
        }.items():
            with self.subTest(name):
                slot.write_bytes(raw)
                self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")
        slot.unlink()
        slot.mkdir()
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")
        slot.rmdir()
        slot.write_bytes(good)
        original = Path.open

        def denied(path, *args, **kwargs):
            if path == slot:
                raise PermissionError
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", denied):
            self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 YES\n")
        self.write_freeze("4" * 40)
        slot.write_bytes(self.evidence())
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")

    def test_any_check_not_passing_stops(self):
        for field in check.FIELDS[:-1]:
            for value in ("FAIL", "UNKNOWN", "SKIP", "MISSING"):
                with self.subTest(field=field, value=value):
                    self.inspect.return_value = {**PASSING, field: value}
                    self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_unresolved_attempt_is_named_before_a_failed_check(self):
        # A second window must not suggest reopening while an attempt is open.
        self.one_shot.return_value = 3
        self.assertEqual(confirm.main(["run", self.digest]), 3)
        self.one_shot.reset_mock()
        self.inspect.return_value = {**PASSING, "idle": "FAIL"}
        self.assert_no_effect(confirm.EXIT_USED, records=1)

    def test_freeze_changed_after_display(self):
        self.write_freeze("3" * 40)
        self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_tree_drift_or_unreadable_git(self):
        for name, value in (("head", "b" * 40), ("changes", "?? extra.py\n"), ("git_code", 1)):
            with self.subTest(name), patch.object(self, name, value):
                self.assertEqual(self.status(), "UNKNOWN" if name == "git_code" else "TREE")
                self.assert_no_effect(confirm.EXIT_CHANGED)
        with patch.object(check, "ROOT", PureWindowsPath(r"C:\Other")):
            self.assertEqual(self.status(), "TREE")
            self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_only_ignored_bytecode_outside_pycache_is_drift(self):
        # A sourceless .pyc is ignored by Git but importable when elevated.
        self.changes = "!! scripts/__pycache__/a.cpython-312.pyc\n!! .state.json\n"
        self.assertEqual(self.status(), "READY")
        for name in ("scripts.pyc", "agent_controller/yaml.pyc", '"odd name.pyc"'):
            self.changes = f"!! {name}\n"
            self.assertEqual(self.status(), "TREE")
            self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_unresolved_attempt_of_another_freeze_blocks(self):
        other = self.root / ("issue313-run-" + "e" * 16 + "-01.txt")
        for result, status in (("RESULT 0\n", "READY"), ("RESULT 2\n", "READY"),
                               ("RESULT 3\n", "USED"), ("RESULT 1\n", "USED"), ("", "USED")):
            with self.subTest(result):
                other.write_text("RUN313/1 " + "e" * 64 + "\n" + result, newline="\n")
                self.assertEqual(self.status(), status)
        self.assert_no_effect(confirm.EXIT_USED, records=1)

    def test_elevation_must_be_asked(self):
        # A window that is already elevated would never show the prompt.
        self.assertEqual(confirm.plan(elevated=False), ("UAC", {}))
        self.elevated = False
        self.assert_no_effect(confirm.EXIT_CHANGED)
        self.elevated = True
        self.uac.return_value = False
        self.assertEqual(self.status(), "UAC")
        self.assert_no_effect(confirm.EXIT_CHANGED)
        self.uac.side_effect = FileNotFoundError
        self.assertEqual(self.status(), "UNKNOWN")
        self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_only_a_verified_block_allows_another_attempt(self):
        self.one_shot.return_value = 2
        self.assertEqual(confirm.main(["run", self.digest]), 2)
        self.assertEqual(self.status(), "READY")
        self.one_shot.return_value = 3
        self.assertEqual(confirm.main(["run", self.digest]), 3)
        self.assertEqual(self.status(), "USED")
        self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")
        self.one_shot.reset_mock()
        self.assert_no_effect(confirm.EXIT_USED, records=2)
        self.assertEqual([t.splitlines()[-1] for t in self.record_texts()], ["RESULT 2", "RESULT 3"])

    def test_interrupted_or_damaged_record_blocks(self):
        self.one_shot.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            confirm.main(["run", self.digest])
        self.one_shot.reset_mock(side_effect=True)
        self.assertEqual(self.status(), "USED")
        self.assert_no_effect(confirm.EXIT_USED, records=1)
        record = next(self.root.glob("issue313-run-*"))
        for raw in (b"", b"RESULT 2\n", record.read_bytes() + b"RESULT 2\nRESULT 2\n"):
            record.write_bytes(raw)
            self.assertEqual(self.status(), "USED")
        record.write_bytes(b"\xff")
        self.assertEqual(self.status(), "UNKNOWN")
        self.assert_no_effect(confirm.EXIT_CHANGED, records=1)

    def test_simultaneous_claim_loses(self):
        with patch.object(confirm, "write_exclusive", side_effect=FileExistsError):
            self.assert_no_effect(confirm.EXIT_USED)

    def test_attempt_claimed_after_the_plan_check(self):
        original = confirm.plan

        def plan_then_other_attempt(**kwargs):
            answer = original(**kwargs)
            (self.root / f"issue313-run-{self.digest[:16]}-01.txt").write_text(
                f"RUN313/1 {self.digest}\n", newline="\n")
            return answer

        with patch.object(confirm, "plan", side_effect=plan_then_other_attempt):
            self.assert_no_effect(confirm.EXIT_USED, records=1)

    def test_missing_or_stray_record_blocks(self):
        prefix = f"issue313-run-{self.digest[:16]}-"
        blocked = f"RUN313/1 {self.digest}\nRESULT 2\n"
        for name in ("02.txt", "03.txt", "01.bak"):
            with self.subTest(name):
                path = self.root / (prefix + name)
                path.write_text(blocked, newline="\n")
                self.assertEqual(self.status(), "USED")
                self.assertEqual(self.shown("saved", self.digest), "SAVED313/1 NO\n")
                self.assert_no_effect(confirm.EXIT_USED, records=1)
                path.unlink()

    def test_block_with_a_saved_result_is_uncertain(self):
        def saved_then_failed(*_args, **_kwargs):
            (self.root / check.SLOT).write_bytes(b"fixture")
            return 2

        self.one_shot.side_effect = saved_then_failed
        self.assertEqual(confirm.main(["run", self.digest]), confirm.EXIT_UNCERTAIN)
        self.assertEqual(self.status(), "USED")
        self.assertEqual(self.record_texts(), [f"RUN313/1 {self.digest}\nRESULT 1\n"])

    def test_block_with_an_unreadable_slot_is_uncertain(self):
        self.one_shot.return_value = 2
        with patch.object(check, "slot_free", side_effect=PermissionError):
            self.assertEqual(confirm.main(["run", self.digest]), confirm.EXIT_UNCERTAIN)
        self.assertEqual(self.status(), "USED")

    def test_claim_cannot_be_written(self):
        with patch.object(confirm, "write_exclusive", side_effect=PermissionError):
            self.assert_no_effect(confirm.EXIT_CHANGED)

    def test_malformed_arguments(self):
        for args in ([], ["run"], ["run", "A" * 64], ["run", self.digest, "x"], ["other", self.digest]):
            self.assertEqual(confirm.main(args), confirm.EXIT_CHANGED)
        self.one_shot.assert_not_called()


class Entry(unittest.TestCase):
    def test_script_starts_isolated_outside_the_tree(self):
        # Malformed arguments return before any host or evidence access.
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, "-I", "-B", confirm.__file__, "malformed"],
                cwd=folder, capture_output=True, timeout=60,
            )
        self.assertEqual((result.returncode, result.stderr), (confirm.EXIT_CHANGED, b""))


class ElevationPolicy(unittest.TestCase):
    def test_silent_or_unprotected_elevation_is_rejected(self):
        values = {}
        registry = MagicMock()
        registry.QueryValueEx.side_effect = lambda _key, name: (values[name], 4)
        for enabled, secure, consent, expected in (
            (1, 1, 5, True), (1, 1, 2, True), (1, 1, 0, False), (1, 0, 5, False), (0, 1, 5, False),
        ):
            values.update(EnableLUA=enabled, PromptOnSecureDesktop=secure,
                          ConsentPromptBehaviorAdmin=consent)
            with patch.dict("sys.modules", winreg=registry):
                self.assertIs(confirm.uac_prompts(), expected)


if __name__ == "__main__":
    unittest.main()
