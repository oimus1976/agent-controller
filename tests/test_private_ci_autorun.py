from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("private_ci_autorun", ROOT / "scripts" / "private_ci_autorun.py")
autorun = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(autorun)

NOW = datetime(2026, 12, 30, 3, 0, tzinfo=timezone.utc)
REPOSITORY = "owner/private-repo"
MAIN, BLOB, HEAD = "a" * 40, "b" * 40, "c" * 40
DISPATCH = ("dispatch", 17, HEAD, MAIN)


def permission(**changes):
    return {
        "schema": autorun.PERMISSION_SCHEMA, "host": "HOST", "repository": REPOSITORY,
        "workflow_path": ".github/workflows/ci.yml", "workflow_blob_sha": BLOB,
        "target_name": "ac-runner", "target_sid": "S-1-5-21-1-2-3-1001", "daily_limit": 2,
        "created_at": (NOW - timedelta(days=1)).isoformat(),
        "expires_at": (NOW + timedelta(days=30)).isoformat(), **changes,
    }


def pull_request(number=17, head=HEAD, *, draft=True, head_repo=REPOSITORY, base="main"):
    return {
        "number": number, "draft": draft,
        "head": {"sha": head, "repo": head_repo and {"full_name": head_repo}},
        "base": {"ref": base, "repo": {"full_name": REPOSITORY}},
    }


class FakeGitHub:
    """GitHub as one job sees it; every write is recorded in ``effects``."""

    def __init__(self):
        self.private, self.blob, self.prs = True, BLOB, [pull_request()]
        self.registered, self.effects, self.active = [], [], 0
        self.conclusion, self.job_runner, self.never_completes = "success", None, False
        self.fail = set()
        self.cancelled = self.picked_up = self.never_starts = False
        self.run_sha = MAIN

    def _call(self, name):
        if name in self.fail:
            raise autorun.ReadFailure(name)

    def is_private(self):
        self._call("is_private")
        return self.private

    def main_sha(self):
        return MAIN

    def workflow_blob(self, ref):
        assert ref == MAIN
        return self.blob

    def pull_requests(self):
        return self.prs

    def runners(self):
        self._call("runners")
        return list(self.registered)

    def active_runs(self):
        return self.active

    def runner_package(self):
        return {}

    def create_runner(self, name):
        self.effects.append("register")
        self.registered.append({"id": 5, "name": name})
        self._call("create_runner")
        self.picked_up = not self.never_starts
        if self.picked_up and not self.never_completes:
            self.registered = []  # A JIT runner disappears after its job.
        return 5, "jit"

    def delete_runner(self, runner_id):
        self.effects.append("deregister")
        self.registered = [r for r in self.registered if r["id"] != runner_id]

    def dispatch(self, *, pr, head, main, runner):
        self.effects.append(("dispatch", pr, head, main))
        self._call("dispatch")
        self.job_runner = self.job_runner or runner
        self.cancelled = self.picked_up = False
        return 99

    def run(self, run_id):
        self._call("run")
        if self.cancelled or (self.picked_up and not self.never_completes):
            status = "completed"
        else:
            status = "in_progress" if self.picked_up else "queued"
        return {
            "status": status, "head_sha": self.run_sha,
            "event": "workflow_dispatch", "run_attempt": 1, "conclusion": self.conclusion,
        }

    def jobs(self, run_id):
        return [{"runner_name": self.job_runner}]

    def cancel(self, run_id):
        self.effects.append("cancel")
        self.cancelled = True


class FakeProcess:
    def __init__(self, alive=True):
        self.alive, self.ended = alive, False

    def running(self):
        return self.alive

    def end(self):
        self.ended = True


class FakeMachine:
    def __init__(self):
        self.in_use, self.process, self.remove_error = False, FakeProcess(), None
        self.sweep_error, self.swept = None, False
        self.fetch_error, self.logs_saved = None, False
        self.locked = False

    def account_in_use(self):
        return self.in_use

    def fetch_package(self, item):
        if self.fetch_error:
            raise self.fetch_error
        return Path("package.zip")

    def prepare(self, job_dir, package):
        job_dir.mkdir()
        self.locked = True

    def start_runner(self, job_dir, jit_config):
        return self.process

    def end_account_processes(self):
        self.swept = True
        if self.sweep_error:
            raise self.sweep_error

    def remove_as_target(self, job_dir):
        # Before the sweep, a process of the job could lock the folder again.
        self.locked = not self.swept

    def save_logs(self, job_dir):
        self.logs_saved = job_dir.exists()

    def remove(self, job_dir):
        if self.remove_error:
            raise self.remove_error
        if self.locked:
            raise PermissionError("closed for the broker")
        if job_dir.exists():
            job_dir.rmdir()

    def awake(self):
        return contextlib.nullcontext()


class AutorunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "state"
        self.jobs = Path(folder.name) / "jobs"
        self.jobs.mkdir()
        self.github, self.machine = FakeGitHub(), FakeMachine()
        self.notices, self.seconds, self.time = [], 0.0, NOW
        self.permission = permission()

    def sleep(self, seconds):
        self.seconds += seconds

    def build(self):
        return autorun.Autorun(
            self.permission, self.state, self.jobs, self.github, self.machine, notify=self.notices.append,
            now=lambda: self.time, sleep=self.sleep, clock=lambda: self.seconds)

    def tick(self):
        return autorun.guarded_tick(self.state, self.build, self.notices.append)

    def records(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in (self.state / "records").glob("*.json")]

    def assert_stopped(self, result, *, effects):
        self.assertTrue(result.startswith("STOPPED: "), result)
        self.assertEqual(self.github.effects, effects)
        self.assertEqual(len(self.notices), 1)
        # The next tick must do nothing, however healthy everything looks.
        self.github, self.machine = FakeGitHub(), FakeMachine()
        self.assertEqual(self.tick(), "STOPPED")
        self.assertEqual(self.github.effects, [])

    def test_one_job_runs_once_and_leaves_nothing(self):
        self.assertEqual(self.tick(), "JOB_FINISHED")
        self.assertEqual(self.github.effects, [DISPATCH, "register"])
        self.assertTrue(self.machine.process.ended)
        self.assertEqual(list(self.jobs.iterdir()), [])
        (record,) = self.records()
        self.assertEqual((record["status"], record["conclusion"], record["run_id"]), ("finished", "success", 99))
        self.assertEqual(self.notices, [])
        self.assertEqual(self.tick(), "NOTHING_TO_RUN")
        self.assertEqual(len(self.github.effects), 2)

    def test_a_failed_job_is_a_normal_result(self):
        self.github.conclusion = "failure"
        self.assertEqual(self.tick(), "JOB_FINISHED")
        self.assertEqual(len(self.notices), 1)
        self.github.prs = [pull_request(head="d" * 40)]
        self.github.job_runner = None
        self.assertEqual(self.tick(), "JOB_FINISHED")

    def test_only_same_repository_draft_prs_to_main_are_eligible(self):
        self.github.prs = [
            pull_request(1, draft=False), pull_request(2, head_repo="fork/private-repo"),
            pull_request(3, head_repo=None), pull_request(4, base="release"),
        ]
        self.assertEqual(self.tick(), "NOTHING_TO_RUN")
        self.assertEqual(self.github.effects, [])

    def test_daily_limit_counts_local_days(self):
        for number in (1, 2, 3):
            self.github.prs = [pull_request(number)]
            self.github.job_runner = None
            result = self.tick()
        self.assertEqual(result, "DAILY_LIMIT_REACHED")
        self.assertEqual(len(self.records()), 2)
        self.time += timedelta(days=1)
        self.assertEqual(self.tick(), "JOB_FINISHED")

    def test_a_busy_workflow_only_waits(self):
        self.github.active = 1
        self.assertEqual(self.tick(), "WORKFLOW_BUSY")
        self.assertEqual((self.github.effects, self.notices), ([], []))

    def test_wrong_state_before_a_job_stops_without_effects(self):
        def leftover():
            (self.jobs / "old").mkdir()

        cases = {
            "public repository": lambda: setattr(self.github, "private", False),
            "changed workflow": lambda: setattr(self.github, "blob", "f" * 40),
            "unknown runner": lambda: self.github.registered.append({"id": 1, "name": "other"}),
            "account in use": lambda: setattr(self.machine, "in_use", True),
            "bad package": lambda: setattr(self.machine, "fetch_error", autorun.Stop("sha")),
            "leftover folder": leftover,
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.setUp()
                change()
                self.assert_stopped(self.tick(), effects=[])
                self.assertFalse((self.state / "records").exists())

    def test_an_interrupted_job_is_never_repeated(self):
        autorun._write_json(self.state / "records" / "ac-ci-0.json", {
            "status": "started", "runner_name": "ac-ci-0", "pr": 17, "head": HEAD, "run_id": None,
            "started_at": NOW.isoformat()})
        self.assert_stopped(self.tick(), effects=[])

    def test_read_failures_before_a_job_retry_and_notify_once(self):
        self.github.fail = {"is_private"}
        for _ in range(autorun.READ_FAILURES_BEFORE_NOTICE + 2):
            self.assertTrue(self.tick().startswith("READ_FAILED"))
        self.assertEqual(len(self.notices), 1)
        self.github.fail = set()
        self.assertEqual(self.tick(), "JOB_FINISHED")
        self.assertFalse((self.state / "read-failures.json").exists())

    def test_uncertain_registration_is_cleaned_up_and_stops(self):
        self.github.fail = {"create_runner"}
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register", "cancel", "deregister"])
        self.assertEqual(self.records()[0]["status"], "uncertain")

    def test_uncertain_dispatch_is_not_repeated(self):
        self.github.fail = {"dispatch"}
        self.assert_stopped(self.tick(), effects=[DISPATCH])

    def test_a_dead_runner_is_not_given_a_job(self):
        self.machine.process.alive = False
        self.github.never_starts = True
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register", "cancel", "deregister"])

    def test_a_moved_main_never_gets_a_runner(self):
        self.github.run_sha = "e" * 40
        self.assert_stopped(self.tick(), effects=[DISPATCH, "cancel"])

    def test_a_permission_that_ends_during_preparation_starts_nothing(self):
        prepare = self.machine.prepare

        def slow(job_dir, package):
            prepare(job_dir, package)
            self.time += timedelta(days=31)

        self.machine.prepare = slow
        self.assert_stopped(self.tick(), effects=[])
        self.assertEqual(list(self.jobs.iterdir()), [])

    def test_surviving_account_processes_stop(self):
        self.machine.sweep_error = autorun.Stop("alive")
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register"])

    def test_unreadable_github_does_not_leave_processes_or_files(self):
        machine, start = self.machine, self.machine.start_runner

        def offline(job_dir, jit_config):
            self.github.fail = {"run", "runners"}
            return start(job_dir, jit_config)

        machine.start_runner = offline
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register"])
        self.assertTrue(machine.swept)
        self.assertEqual(list(self.jobs.iterdir()), [])

    def test_a_local_problem_does_not_leave_a_registration(self):
        self.github.fail = {"create_runner"}
        self.machine.sweep_error = autorun.Stop("alive")
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register", "cancel", "deregister"])

    def test_an_endless_job_is_cancelled_and_stops(self):
        self.github.never_completes = True
        machine, process = self.machine, self.machine.process
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register", "cancel", "deregister"])
        self.assertTrue(process.ended)
        self.assertTrue(machine.logs_saved)

    def test_a_job_on_another_runner_stops(self):
        self.github.job_runner = "someone-else"
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register"])

    def test_failed_cleanup_stops_even_after_a_passed_job(self):
        self.machine.remove_error = PermissionError("locked")
        self.assert_stopped(self.tick(), effects=[DISPATCH, "register"])
        self.assertIn("PermissionError: locked", self.records()[0]["problems"])

    def test_recover_cleans_up_and_allows_new_jobs(self):
        self.machine.remove_error = PermissionError("locked")
        self.tick()
        with self.assertRaises(PermissionError):
            self.build().recover()
        self.machine.remove_error = None
        self.build().recover()
        self.assertEqual(self.records()[0]["status"], "recovered")
        (self.state / "stop.json").unlink()
        self.assertEqual(self.tick(), "NOTHING_TO_RUN")

    def test_recover_refuses_foreign_leftovers(self):
        self.github.registered = [{"id": 1, "name": "other"}]
        with self.assertRaises(autorun.Stop):
            self.build().recover()
        self.assertEqual(self.github.effects, [])


class PermissionTests(unittest.TestCase):
    def check(self, value, now=NOW):
        return autorun.check_permission(value, host="host", now=now)

    def test_a_valid_permission_is_accepted(self):
        self.assertEqual(self.check(permission()), permission())

    def test_everything_outside_the_rule_is_refused(self):
        cases = [
            permission(schema="other"), permission(extra=1), permission(host="OTHER"),
            permission(repository="owner"), permission(workflow_path="../ci.yml"),
            permission(workflow_blob_sha="main"), permission(daily_limit=0), permission(daily_limit=11),
            permission(daily_limit=True), permission(target_sid="S-1-5-32-544"),
            permission(expires_at=NOW.isoformat()), permission(expires_at="never"),
            permission(expires_at="2027-01-01T00:00:00"),
            permission(expires_at=(NOW + timedelta(days=90)).isoformat()),
            permission(created_at=(NOW + timedelta(hours=1)).isoformat()), [], None,
        ]
        for value in cases:
            with self.subTest(value), self.assertRaises(autorun.Stop):
                self.check(value)

    def test_a_file_this_process_can_change_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "permission.json"
            path.write_text(json.dumps(permission()), encoding="utf-8")
            with self.assertRaisesRegex(autorun.Stop, "書き換え"):
                autorun.load_permission(path, host="HOST", now=NOW)
            with self.assertRaises(autorun.Stop):
                autorun.load_permission(path.with_name("missing"), host="HOST", now=NOW)


class RemoveAsTargetTests(unittest.TestCase):
    def test_only_a_hanging_removal_stops_here(self):
        with tempfile.TemporaryDirectory() as folder:
            machine = autorun.Machine(permission(), Path(folder), Path(folder))
            for code in (0, 1, None):
                process = mock.Mock(**{"exit_code.return_value": code})
                with self.subTest(code), mock.patch.object(machine, "_launch", return_value=process) as launch:
                    with self.assertRaises(autorun.Stop) if code is None else contextlib.nullcontext():
                        machine.remove_as_target(Path(folder))
                    process.end.assert_called_once_with()
                    self.assertIn(f'remove-folder "{folder}"', launch.call_args.args[0])


class CommandTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_only_the_elevated_setup_can_resume(self):
        with mock.patch.object(autorun, "_elevated", return_value=False), mock.patch.object(
            autorun, "single_instance", side_effect=AssertionError("must not touch any state")
        ), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(autorun.main(["recover"]), 1)


class SetupScriptTests(unittest.TestCase):
    def test_setup_and_program_agree(self):
        raw = (ROOT / "scripts" / "Set-PrivateCiAutorun.ps1").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "Windows PowerShell 5.1 needs the BOM for Japanese text")
        text = raw.decode("utf-8-sig")
        self.assertIn(f"schema = '{autorun.PERMISSION_SCHEMA}'", text)
        self.assertIn(f"[ValidateRange(1, {autorun.MAX_DAILY_LIMIT})]", text)
        self.assertIn(f"[ValidateRange(1, {autorun.MAX_DAYS})]", text)
        block = text.split("$Value = [ordered]@{", 1)[1].split("}", 1)[0]
        self.assertEqual(set(re.findall(r"^\s+(\w+) =", block, re.M)), set(permission()))
        self.assertIn("-RunLevel Limited", text)

    def test_the_program_enforces_the_limits_in_the_rules(self):
        rules = (ROOT / "docs" / "governance" / "rules.md").read_text(encoding="utf-8")
        self.assertIn(f"at most {autorun.MAX_DAILY_LIMIT} jobs", rules)
        self.assertIn(f"at most {autorun.MAX_DAYS} days", rules)


if __name__ == "__main__":
    unittest.main()
