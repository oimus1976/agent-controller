from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import issue_dispatch_poc as poc

ARMED = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
NOW = ARMED + timedelta(minutes=10)
FUTURE_FIVE_HOUR_RESET = int((NOW + timedelta(hours=3)).timestamp())
FUTURE_WEEKLY_RESET = int((NOW + timedelta(days=3)).timestamp())
AUTHOR = 4242
FIXTURE = (Path(__file__).parent / "fixtures" / "issue338" / "fixture.md").read_bytes()
TRUE_FACTS = {
    "team": "Bluebird", "trial_activity": "library room reservation", "reservation_count": 2,
    "separate_sandbox": True, "rejects_conflict": True, "real_calendar_unchanged": True,
}



def rate_limits_payload(
    *,
    five_hour_used=10,
    weekly_used=30,
    five_hour_reset=FUTURE_FIVE_HOUR_RESET,
    weekly_reset=FUTURE_WEEKLY_RESET,
    ordinary_allowed=True,
    include_ordinary=True,
    include_weekly=True,
    include_five_hour=True,
    extra_bucket=False,
    weekly_duration=10080,
):
    bucket = {
        "limitId": "codex",
        "primary": (
            {
                "usedPercent": five_hour_used,
                "windowDurationMins": 300,
                **({"resetsAt": five_hour_reset} if five_hour_reset is not None else {}),
            }
            if include_five_hour
            else None
        ),
        "secondary": (
            {
                "usedPercent": weekly_used,
                "windowDurationMins": weekly_duration,
                **({"resetsAt": weekly_reset} if weekly_reset is not None else {}),
            }
            if include_weekly
            else None
        ),
    }
    by_limit = {"codex": bucket}
    if extra_bucket:
        by_limit["codex_extra"] = {
            "limitId": "codex_extra",
            "primary": {"usedPercent": 0, "windowDurationMins": 300, "resetsAt": FUTURE_FIVE_HOUR_RESET},
            "secondary": {"usedPercent": 0, "windowDurationMins": 10080, "resetsAt": FUTURE_WEEKLY_RESET},
        }
    root = {
        "rateLimits": bucket,
        "rateLimitsByLimitId": by_limit,
    }
    if include_ordinary:
        root["ordinaryUsageAllowed"] = ordinary_allowed
    return json.dumps(root)


def issue(number=7, **overrides):
    base = {
        "number": number,
        "state": "open",
        "locked": False,
        "comments": 0,
        "user": {"id": AUTHOR, "type": "User", "login": "owner"},
        "labels": [{"name": "dispatch-poc"}],
        "created_at": (ARMED + timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
        "body": "task: summarize-fixture-v1",
    }
    base.update(overrides)
    return base


class FakeRunner:
    def __init__(
        self,
        issues,
        *,
        repo_private=True,
        repo_api_rc=0,
        repo_full_name="owner/dispatch-inbox",
        auth_rc=0,
        auth_stdout="Logged in using ChatGPT\n",
        auth_stderr="",
        codex=None,
        comment_exc=None,
    ):
        self.issues = issues
        self.repo_private = repo_private
        self.repo_api_rc = repo_api_rc
        self.repo_full_name = repo_full_name
        self.auth_rc = auth_rc
        self.auth_stdout = auth_stdout
        self.auth_stderr = auth_stderr
        self.codex = codex
        self.comment_exc = comment_exc
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        if argv[:4] == ["gh", "api", "-X", "GET"] and argv[4] == f"repos/{self.repo_full_name}":
            if self.repo_api_rc != 0:
                return subprocess.CompletedProcess(argv, self.repo_api_rc, "", "not found")
            return subprocess.CompletedProcess(
                argv,
                0,
                json.dumps({"full_name": self.repo_full_name, "private": self.repo_private}),
                "",
            )
        if argv[:4] == ["gh", "api", "-X", "GET"] and argv[4].startswith("repos/") and not argv[4].endswith("/issues"):
            if self.repo_api_rc != 0:
                return subprocess.CompletedProcess(argv, self.repo_api_rc, "", "not found")
            return subprocess.CompletedProcess(
                argv,
                0,
                json.dumps({"full_name": self.repo_full_name, "private": self.repo_private}),
                "",
            )
        if argv[:4] == ["gh", "api", "-X", "GET"] and argv[4].endswith("/issues"):
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.issues), "")
        if argv[:3] == ["gh", "issue", "comment"]:
            if self.comment_exc is not None:
                raise self.comment_exc
            return subprocess.CompletedProcess(argv, 0, "", "")
        if argv[1:3] == ["login", "status"]:
            return subprocess.CompletedProcess(argv, self.auth_rc, self.auth_stdout, self.auth_stderr)
        if argv[1:2] == ["exec"]:
            if self.codex is not None:
                return self.codex(argv, kw)
            out_path = Path(argv[argv.index("-o") + 1])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(TRUE_FACTS), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")
        raise AssertionError(f"unexpected command {argv}")

    def issue_polls(self):
        return [argv for argv, _ in self.calls if argv[:2] == ["gh", "api"] and argv[4].endswith("/issues")]

    def launches(self):
        return [(argv, kw) for argv, kw in self.calls if len(argv) > 1 and argv[1] == "exec"]

    def comments(self):
        return [kw["input"] for argv, kw in self.calls if argv[:3] == ["gh", "issue", "comment"]]


class DispatchPocTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        fixture_dir = root / "fixture"
        fixture_dir.mkdir()
        (fixture_dir / poc.FIXTURE_NAME).write_bytes(FIXTURE)
        exe = root / "codex.exe"
        exe.write_bytes(b"")
        self.raw = {
            "repo": "owner/dispatch-inbox",
            "label": "dispatch-poc",
            "allowed_author_id": AUTHOR,
            "task_type": "summarize-fixture-v1",
            "armed_at": ARMED.isoformat(),
            "expires_at": (ARMED + timedelta(hours=2)).isoformat(),
            "state_dir": str(root / "state"),
            "codex_exe": str(exe),
            "fixture_dir": str(fixture_dir),
            "fixture_sha256": hashlib.sha256((fixture_dir / poc.FIXTURE_NAME).read_bytes()).hexdigest(),
            "additional_paid_usage_required": False,
        }
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, **overrides):
        path = self.root / "config.json"
        path.write_text(json.dumps({**self.raw, **overrides}), encoding="utf-8")
        return poc.load_config(path)

    def run_once(self, runner, config=None, *, live=True, preflight_only=False, now=NOW, rate_limits=None):
        payload = rate_limits if rate_limits is not None else rate_limits_payload()
        reader = payload if callable(payload) else (lambda cmd, timeout: payload)
        return poc.run_once(
            config or self.config(),
            live=live,
            preflight_only=preflight_only,
            run=runner,
            clock=lambda: now,
            read_rate_limits=reader,
        )

    def test_rejects_non_target_issues_without_launch(self):
        cases = [
            issue(user={"id": 999, "type": "User"}),
            issue(user={"id": AUTHOR, "type": "Bot"}),
            issue(labels=[{"name": "other"}]),
            issue(created_at=(ARMED - timedelta(minutes=1)).isoformat()),
            issue(body="task: summarize-fixture-v1\nrm -rf /"),
            issue(body="task: other-task"),
            issue(comments=1),
            issue(pull_request={}),
            issue(created_at="not-a-date"),
            issue(locked=True),
            issue(state="closed"),
        ]
        for case in cases:
            with self.subTest(case=case):
                runner = FakeRunner([case])
                self.assertEqual(self.run_once(runner)["outcome"], "no_candidate")
                self.assertEqual(runner.launches(), [])
                self.assertFalse((self.root / "state" / "consumed.json").exists())

    def test_multiple_candidates_are_ambiguous_and_do_not_launch(self):
        runner = FakeRunner([issue(7), issue(8)])
        self.assertEqual(self.run_once(runner)["outcome"], "ambiguous")
        self.assertEqual(runner.launches(), [])

    def test_outside_window_does_not_poll(self):
        runner = FakeRunner([issue()])
        report = self.run_once(runner, now=ARMED + timedelta(hours=3))
        self.assertEqual(report["outcome"], "outside_window")
        self.assertEqual(runner.calls, [])

    def test_blocks_non_private_or_unverified_repo_before_polling_issues(self):
        cases = [
            ("repo_not_private", dict(repo_private=False)),
            ("repo_not_private", dict(repo_private=None)),
            ("repo_unknown", dict(repo_api_rc=1)),
            ("repo_mismatch", dict(repo_full_name="owner/public-repo")),
        ]
        for expected_reason, kwargs in cases:
            with self.subTest(expected_reason=expected_reason, kwargs=kwargs):
                runner = FakeRunner([issue()], **kwargs)
                report = self.run_once(runner)
                self.assertEqual(report, {"outcome": "blocked", "reason": expected_reason})
                self.assertEqual(runner.issue_polls(), [])
                self.assertEqual(runner.launches(), [])
                self.assertFalse((self.root / "state" / "consumed.json").exists())

    def test_preflight_mode_and_dry_run_check_gates_without_candidates(self):
        runner = FakeRunner([])
        preflight = self.run_once(runner, live=False, preflight_only=True)
        self.assertEqual(preflight["outcome"], "preflight_ok")
        self.assertEqual(
            preflight["checks"],
            {
                "repo": "repo_private",
                "fixture": "fixture_ok",
                "auth": "auth_ok",
                "capacity": "capacity_ok",
            },
        )
        self.assertEqual(runner.issue_polls(), [])

        dry_no_candidate = self.run_once(FakeRunner([]), live=False)
        self.assertEqual(dry_no_candidate, {"outcome": "no_candidate", "preflight": "ok"})

        bad_fixture = self.run_once(
            FakeRunner([]),
            self.config(fixture_sha256="0" * 64),
            live=False,
        )
        self.assertEqual(bad_fixture, {"outcome": "blocked", "reason": "fixture_mismatch"})

        bad_preflight = self.run_once(
            FakeRunner([], auth_rc=1, auth_stdout="Not logged in"),
            live=False,
            preflight_only=True,
        )
        self.assertEqual(bad_preflight["outcome"], "blocked")
        self.assertEqual(bad_preflight["reason"], "auth_not_logged_in")

    def test_auth_failures_block_without_consuming(self):
        cases = {
            "auth_not_logged_in_nonzero_even_with_text": (
                dict(auth_rc=1, auth_stdout="Logged in using ChatGPT"),
                "auth_not_logged_in",
            ),
            "auth_not_logged_in_nonzero_even_with_stderr_text": (
                dict(auth_rc=1, auth_stdout="", auth_stderr="Logged in using ChatGPT\n"),
                "auth_not_logged_in",
            ),
            "auth_not_logged_in_empty": (
                dict(auth_rc=0, auth_stdout=""),
                "auth_not_logged_in",
            ),
            "auth_not_logged_in_stderr": (
                dict(auth_rc=0, auth_stdout="", auth_stderr="Not logged in\n"),
                "auth_not_logged_in",
            ),
            "auth_api_key": (
                dict(auth_rc=0, auth_stdout="Logged in using an API key"),
                "auth_method_not_allowed",
            ),
            "auth_api_key_stderr": (
                dict(auth_rc=0, auth_stdout="", auth_stderr="Logged in using an API key\n"),
                "auth_method_not_allowed",
            ),
            "auth_api_key_mixed_streams": (
                dict(auth_rc=0, auth_stdout="Logged in using ChatGPT\n", auth_stderr="Logged in using an API key\n"),
                "auth_method_not_allowed",
            ),
            "auth_unexpected": (
                dict(auth_rc=0, auth_stdout="Unexpected auth output"),
                "auth_method_not_allowed",
            ),
        }
        for label, (kwargs, reason) in cases.items():
            with self.subTest(label=label):
                runner = FakeRunner([issue()], **kwargs)
                report = self.run_once(runner)
                self.assertEqual(report, {"outcome": "blocked", "reason": reason, "issue": 7})
                self.assertEqual(runner.launches(), [])
                self.assertFalse((self.root / "state" / "consumed.json").exists())

        def raise_timeout(argv, **kw):
            if argv[:2] == ["gh", "api"] and argv[4] == "repos/owner/dispatch-inbox":
                return subprocess.CompletedProcess(
                    argv, 0, json.dumps({"full_name": "owner/dispatch-inbox", "private": True}), ""
                )
            if argv[:2] == ["gh", "api"]:
                return subprocess.CompletedProcess(argv, 0, json.dumps([issue()]), "")
            raise subprocess.TimeoutExpired(argv, 60)

        self.assertEqual(
            poc.run_once(
                self.config(),
                live=True,
                run=raise_timeout,
                clock=lambda: NOW,
                read_rate_limits=lambda c, t: rate_limits_payload(),
            )["reason"],
            "auth_unknown",
        )

        missing_cli_cfg = self.config(codex_exe=str(self.root / "missing-codex.exe"))
        self.assertEqual(self.run_once(FakeRunner([issue()]), missing_cli_cfg)["reason"], "cli_missing")

    def test_auth_accepts_chatgpt_login_message_from_stderr(self):
        runner = FakeRunner([issue()], auth_stdout="", auth_stderr="Logged in using ChatGPT\n")
        preflight = self.run_once(runner, live=False, preflight_only=True)
        self.assertEqual(preflight["outcome"], "preflight_ok")
        self.assertEqual(preflight["checks"]["auth"], "auth_ok")

        live_runner = FakeRunner([issue()], auth_stdout="", auth_stderr="Logged in using ChatGPT\n")
        report = self.run_once(live_runner)
        self.assertEqual(report["outcome"], "launched")
        self.assertTrue(report["success"])
        self.assertEqual(len(live_runner.launches()), 1)

    def test_rechecks_expiry_immediately_before_consuming_slot(self):
        expires_at = ARMED + timedelta(hours=2)
        for live in (True, False):
            with self.subTest(live=live):
                times = iter([expires_at - timedelta(seconds=1), expires_at])
                runner = FakeRunner([issue()])
                report = poc.run_once(
                    self.config(),
                    live=live,
                    run=runner,
                    clock=lambda: next(times),
                    read_rate_limits=lambda c, t: rate_limits_payload(),
                )
                self.assertEqual(report, {"outcome": "outside_window"})
                self.assertFalse((self.root / "state" / "consumed.json").exists())
                self.assertEqual(runner.launches(), [])
                self.assertEqual(runner.comments(), [])

        last_second = expires_at - timedelta(seconds=1)
        in_window = iter([last_second, last_second, last_second, expires_at])
        ok_runner = FakeRunner([issue()])
        ok_report = poc.run_once(
            self.config(),
            live=True,
            run=ok_runner,
            clock=lambda: next(in_window),
            read_rate_limits=lambda c, t: rate_limits_payload(),
        )
        self.assertEqual(ok_report["outcome"], "launched")
        self.assertEqual(ok_report["consumed_at"], poc._iso(last_second))
        consumed = json.loads((self.root / "state" / "consumed.json").read_text(encoding="utf-8"))
        self.assertEqual(consumed["consumed_at"], poc._iso(last_second))

    def test_launch_is_denied_if_expiry_crosses_after_consumption(self):
        config = self.config()
        expires = config.expires_at
        times = iter([NOW, expires - timedelta(seconds=1), expires])
        runner = FakeRunner([issue()])
        report = poc.run_once(config, live=True, run=runner, clock=lambda: next(times),
                              read_rate_limits=lambda c, t: rate_limits_payload())
        self.assertEqual(report, {"outcome": "outside_window", "issue": 7, "consumed": True})
        self.assertTrue((config.state_dir / "consumed.json").is_file())
        self.assertEqual(runner.launches(), [])

    def test_capacity_failures_block_fail_closed(self):
        cases = {
            "paid_usage": (
                self.config(additional_paid_usage_required=True),
                rate_limits_payload(),
                "paid_usage_not_authorized",
            ),
            "ordinary_false": (
                self.config(),
                rate_limits_payload(ordinary_allowed=False),
                "ordinary_usage_not_allowed",
            ),
            "ordinary_null": (
                self.config(),
                rate_limits_payload(ordinary_allowed=None),
                "capacity_unknown",
            ),
            "missing_weekly": (
                self.config(),
                rate_limits_payload(include_weekly=False),
                "capacity_pool_missing",
            ),
            "missing_five_hour": (
                self.config(),
                rate_limits_payload(include_five_hour=False),
                "capacity_pool_missing",
            ),
            "ambiguous_extra_bucket": (
                self.config(),
                rate_limits_payload(extra_bucket=True),
                "capacity_ambiguous",
            ),
            "ambiguous_unknown_window": (
                self.config(),
                rate_limits_payload(weekly_duration=1440),
                "capacity_ambiguous",
            ),
            "missing_reset": (
                self.config(),
                rate_limits_payload(weekly_reset=None),
                "capacity_reset_missing",
            ),
            "elapsed_reset": (
                self.config(),
                rate_limits_payload(five_hour_reset=int((NOW - timedelta(seconds=1)).timestamp())),
                "capacity_reset_elapsed",
            ),
            "exhausted_100": (
                self.config(),
                rate_limits_payload(five_hour_used=100),
                "capacity_exhausted",
            ),
            "low_remaining": (
                self.config(),
                rate_limits_payload(weekly_used=90),
                "capacity_low",
            ),
            "collector_exception": (
                self.config(),
                lambda cmd, timeout: (_ for _ in ()).throw(RuntimeError("boom")),
                "capacity_unknown",
            ),
        }
        for label, (cfg, payload, expected_reason) in cases.items():
            with self.subTest(label=label):
                runner = FakeRunner([issue()])
                report = self.run_once(runner, cfg, rate_limits=payload)
                self.assertEqual(
                    report,
                    {"outcome": "blocked", "reason": expected_reason, "issue": 7},
                )
                self.assertEqual(runner.launches(), [])
                self.assertFalse((self.root / "state" / "consumed.json").exists())

    def test_capacity_minimum_remaining_boundaries_across_both_pools(self):
        # Default min_remaining_fraction=0.2: 79.9% and 80% (exact boundary with
        # IEEE-754 1.0 - 80/100.0 == 0.19999999999999996) are allowed across both
        # pools; 80.1% blocks with capacity_low; 100% blocks with capacity_exhausted.
        allowed_default = [
            (79.9, 10),
            (10, 79.9),
            (79.9, 79.9),
            (80, 10),
            (10, 80),
            (80, 80),
        ]
        for five_hour_used, weekly_used in allowed_default:
            with self.subTest(five_hour_used=five_hour_used, weekly_used=weekly_used):
                payload = rate_limits_payload(five_hour_used=five_hour_used, weekly_used=weekly_used)
                report = self.run_once(FakeRunner([issue()]), live=False, rate_limits=payload)
                self.assertEqual(report["outcome"], "would_launch")

        blocked_default = [
            (80.1, 10, "capacity_low"),
            (10, 80.1, "capacity_low"),
            (80.1, 80.1, "capacity_low"),
            (100, 10, "capacity_exhausted"),
            (10, 100, "capacity_exhausted"),
        ]
        for five_hour_used, weekly_used, expected_reason in blocked_default:
            with self.subTest(five_hour_used=five_hour_used, weekly_used=weekly_used):
                payload = rate_limits_payload(five_hour_used=five_hour_used, weekly_used=weekly_used)
                runner = FakeRunner([issue()])
                report = self.run_once(runner, rate_limits=payload)
                self.assertEqual(report, {"outcome": "blocked", "reason": expected_reason, "issue": 7})
                self.assertEqual(runner.launches(), [])

        non_default_cases = [
            (0.1, 90, 90, True, None),
            (0.1, 90.1, 10, False, "capacity_low"),
            (0.1, 10, 90.1, False, "capacity_low"),
            (0.35, 65, 65, True, None),
            (0.35, 65.1, 10, False, "capacity_low"),
            (0.35, 10, 65.1, False, "capacity_low"),
            (1.0, 0, 0, True, None),
            (1.0, 0.1, 0, False, "capacity_low"),
            (1.0, 0, 0.1, False, "capacity_low"),
        ]
        for min_frac, five_hour_used, weekly_used, allowed, expected_reason in non_default_cases:
            with self.subTest(min_frac=min_frac, five_hour_used=five_hour_used, weekly_used=weekly_used):
                cfg = self.config(min_remaining_fraction=min_frac)
                payload = rate_limits_payload(five_hour_used=five_hour_used, weekly_used=weekly_used)
                if allowed:
                    report = self.run_once(FakeRunner([issue()]), cfg, live=False, rate_limits=payload)
                    self.assertEqual(report["outcome"], "would_launch")
                else:
                    runner = FakeRunner([issue()])
                    report = self.run_once(runner, cfg, rate_limits=payload)
                    self.assertEqual(report, {"outcome": "blocked", "reason": expected_reason, "issue": 7})
                    self.assertEqual(runner.launches(), [])

    def test_dry_run_never_launches_or_comments(self):
        runner = FakeRunner([issue()])
        report = self.run_once(runner, live=False)
        self.assertEqual(report["outcome"], "would_launch")
        self.assertEqual(report["argv"][0], "exec")
        self.assertIn("--sandbox", report["argv"])
        self.assertEqual(runner.launches(), [])
        self.assertEqual(runner.comments(), [])

    def test_live_launches_once_with_minimal_privileges_and_never_again(self):
        runner = FakeRunner([issue()])
        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "sk-proj-secret1234567890",
                "GITHUB_TOKEN": "ghp_secret1234567890",
                "GH_TOKEN": "ghp_secret1234567890",
            },
        ):
            report = self.run_once(runner, self.config(model="gpt-5-codex"))

        self.assertEqual(report["outcome"], "launched")
        self.assertTrue(report["success"])
        self.assertEqual(report["detection_latency_seconds"], 300.0)
        launches = runner.launches()
        self.assertEqual(len(launches), 1)
        argv, kw = launches[0]
        self.assertEqual(argv[1:3], ["exec", "--sandbox"])
        self.assertEqual(argv[argv.index("--sandbox") + 1], "read-only")
        self.assertIn("--ephemeral", argv)
        self.assertEqual(argv[argv.index("--disable") + 1], "shell_tool")
        self.assertIn('web_search="disabled"', argv)
        self.assertIn("--ignore-user-config", argv)
        self.assertIn("--ignore-rules", argv)
        self.assertIn("--skip-git-repo-check", argv)
        self.assertEqual(argv[argv.index("-C") + 1], str(self.root / "fixture"))
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-5-codex")
        self.assertEqual(argv[-1], "-")
        self.assertEqual(kw["input"], poc.PROMPT + "\n<fictional_fixture>\n"
                         + FIXTURE.decode("utf-8") + "</fictional_fixture>\n")
        self.assertNotIn("task: summarize-fixture-v1", " ".join(argv) + kw["input"])
        self.assertFalse({"OPENAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN"} & set(kw["env"]))

        self.assertEqual(len(runner.comments()), 1)
        self.assertIn("Bluebird", runner.comments()[0])
        self.assertTrue((self.root / "state" / "result.json").is_file())

        again = FakeRunner([issue()])
        self.assertEqual(self.run_once(again, now=NOW + timedelta(minutes=1))["outcome"], "already_consumed")
        self.assertEqual(again.calls, [])

    def test_concurrent_consume_race_stops_without_launch(self):
        runner = FakeRunner([issue()])
        with patch("scripts.issue_dispatch_poc._consume", return_value=False):
            report = self.run_once(runner)
        self.assertEqual(report, {"outcome": "already_consumed"})
        self.assertEqual(runner.launches(), [])

    def test_failure_timeout_and_empty_output_consume_and_post_failure(self):
        def timeout(argv, kw):
            raise subprocess.TimeoutExpired(argv, kw["timeout"])

        def empty_output(argv, kw):
            return subprocess.CompletedProcess(argv, 0, "ignored stdout", "secret")

        cases = [
            ("timeout", timeout),
            (3, lambda a, k: subprocess.CompletedProcess(a, 3, "", "secret-stderr")),
            (0, empty_output),
        ]
        for code, fn in cases:
            with self.subTest(code=code, fn=fn):
                state = self.root / f"state-{len(os.listdir(self.root))}"
                runner = FakeRunner([issue()], codex=fn)
                report = self.run_once(runner, self.config(state_dir=str(state)))
                self.assertEqual((report["exit_code"], report["success"]), (code, False))
                self.assertIn("失敗", runner.comments()[0])
                self.assertNotIn("secret", runner.comments()[0])
                self.assertTrue((state / "consumed.json").exists())
                self.assertTrue((state / "result.json").exists())

    def test_prompt_defines_literal_activity_and_fixture_acceptance_criteria(self):
        self.assertIn("shortest verbatim activity noun phrase", poc.PROMPT)
        self.assertIn("omit any leading article and terminal punctuation", poc.PROMPT)
        self.assertIn("what the fixture requires for success", poc.PROMPT)
        self.assertIn("not whether a real operation was performed", poc.PROMPT)
        self.assertNotIn("Bluebird", poc.PROMPT)
        self.assertNotIn("library room reservation", poc.PROMPT)

    def test_exit_zero_refusal_or_wrong_content_is_reported_as_failure(self):
        correct = json.dumps(TRUE_FACTS)
        cases = [
            "Please paste the fixture.",
            json.dumps({**TRUE_FACTS, "reservation_count": 1}),
            json.dumps({**TRUE_FACTS, "rejects_conflict": 1}),
            json.dumps({**TRUE_FACTS, "real_calendar_unchanged": False}),
            correct[:-1] + ', "team": "Bluebird"}',
            correct + "\nPlease paste the fixture.",
            "x" * (poc.MAX_RESULT_BYTES + 1),
        ]
        for i, response in enumerate(cases):
            def fake(argv, kw):
                Path(argv[argv.index("-o") + 1]).write_text(response, encoding="utf-8")
                return subprocess.CompletedProcess(argv, 0, "", "")
            with self.subTest(response=response[:60]):
                runner = FakeRunner([issue()], codex=fake)
                report = self.run_once(runner, self.config(state_dir=str(self.root / f"case-{i}")))
                self.assertEqual((report["exit_code"], report["success"], report["summary_status"]),
                                 (0, False, "invalid_or_missing"))
                self.assertNotIn(response, runner.comments()[0])
                self.assertNotIn("Bluebird", runner.comments()[0])

    def test_same_digest_through_redirect_is_rejected(self):
        root = self.root / "fixture"
        link = self.root / "redirect"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(root), str(link))
        else:
            link.symlink_to(root, target_is_directory=True)
        self.assertFalse(poc.fixture_ok(self.config(fixture_dir=str(link))))

    def test_forged_approved_config_hash_cannot_choose_alternate_content(self):
        data = b"alternate content"
        (self.root / "fixture" / poc.FIXTURE_NAME).write_bytes(data)
        runner = FakeRunner([issue()])
        report = self.run_once(runner, self.config(fixture_sha256=hashlib.sha256(data).hexdigest()))
        self.assertEqual(report["outcome"], "blocked")
        self.assertEqual(runner.launches(), [])
        self.assertEqual(runner.comments(), [])

    def test_comment_failure_sets_comment_posted_false_and_preserves_result(self):
        runner = FakeRunner([issue()], comment_exc=subprocess.CalledProcessError(1, "gh"))
        report = self.run_once(runner)
        self.assertEqual(report["outcome"], "launched")
        self.assertTrue(report["success"])
        self.assertFalse(report["comment_posted"])
        saved = json.loads((self.root / "state" / "result.json").read_text(encoding="utf-8"))
        self.assertFalse(saved["comment_posted"])
        self.assertTrue((self.root / "state" / "consumed.json").exists())

    def test_sanitize_redacts_secrets_and_both_path_separators(self):
        text = poc.sanitize(
            "ghp_abcdefghijklmnop sk-proj-abcdefghijkl sk-ant-abcdefghijkl "
            "Bearer abcdefghijklmnop a@b.example C:\\Users\\x\\f.txt "
            "C:/Users/x/f.txt \\\\server\\share\\file.txt ok"
        )
        self.assertEqual(
            text,
            "<REDACTED> <REDACTED> <REDACTED> <REDACTED> <REDACTED> "
            "<REDACTED> <REDACTED> <REDACTED> ok",
        )
        long_text = poc.sanitize("あ" * (poc.MAX_SUMMARY_CHARS + 50))
        self.assertTrue(long_text.endswith("…(truncated)"))

    def test_config_validation_rejects_invalid_values(self):
        bad_cases = [
            {"expires_at": (ARMED + timedelta(hours=25)).isoformat()},
            {"min_remaining_fraction": 0},
            {"min_remaining_fraction": 1.5},
            {"min_remaining_fraction": True},
            {"allowed_author_id": True},
            {"allowed_author_id": 0},
            {"additional_paid_usage_required": "false"},
            {"fixture_sha256": "not-sha"},
            {"codex_timeout_seconds": 0},
            {"capacity_timeout_seconds": 0},
            {"repo": "invalid-repo"},
            {"gh_exe": "   "},
        ]
        for overrides in bad_cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    self.config(**overrides)

        bad_json = self.root / "bad.json"
        bad_json.write_text("[]", encoding="utf-8")
        with self.assertRaises(ValueError):
            poc.load_config(bad_json)

    def test_main_cli_preflight_and_error_logging(self):
        cfg_path = self.root / "config.json"
        cfg_path.write_text(json.dumps(self.raw), encoding="utf-8")
        log_file = self.root / "logs" / "poll.log"

        with patch("scripts.issue_dispatch_poc.run_once", return_value={"outcome": "preflight_ok", "checks": {}}) as mocked:
            stdout = io.StringIO()
            with patch("sys.stdout", stdout):
                rc = poc.main(["--config", str(cfg_path), "--preflight", "--log-file", str(log_file)])
        self.assertEqual(rc, 0)
        self.assertTrue(mocked.call_args.kwargs["preflight_only"])
        self.assertFalse(mocked.call_args.kwargs["live"])
        logged = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(logged["outcome"], "preflight_ok")

        bad_cfg = self.root / "missing-config.json"
        err_log = self.root / "logs" / "err.log"
        stdout = io.StringIO()
        with patch("sys.stdout", stdout):
            rc = poc.main(["--config", str(bad_cfg), "--log-file", str(err_log)])
        self.assertEqual(rc, 1)
        logged_err = json.loads(err_log.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(logged_err["outcome"], "error")

        with self.assertRaises(SystemExit) as ctx:
            poc.main(["--config", str(cfg_path), "--live", "--preflight"])
        self.assertEqual(ctx.exception.code, 2)

    def test_terminal_loop_continues_only_after_no_candidate(self):
        config = self.config()
        for terminal in ("launched", "blocked", "ambiguous", "already_consumed", "outside_window", "error", "future"):
            with self.subTest(terminal=terminal):
                current = NOW

                def sleep(seconds):
                    nonlocal current
                    self.assertEqual(seconds, 60)
                    current += timedelta(seconds=seconds)

                poll = Mock(side_effect=[
                    {"outcome": "no_candidate"}, {"outcome": terminal}, {"outcome": "launched"},
                ])
                reports = []
                result = poc.poll_until_terminal(config, poll, reports.append, clock=lambda: current, sleep=sleep)
                self.assertEqual(poll.call_count, 2)
                self.assertEqual(reports, [{"outcome": "no_candidate"}, result])
                self.assertEqual(result["outcome"], "error" if terminal == "future" else terminal)

    def test_terminal_loop_exception_and_expiry_do_not_poll_again(self):
        config = self.config()
        with self.assertRaises(OSError):
            poll = Mock(side_effect=[OSError("mock read error"), {"outcome": "launched"}])
            poc.poll_until_terminal(config, poll, Mock(), clock=lambda: NOW, sleep=Mock())
        self.assertEqual(poll.call_count, 1)

        current = config.expires_at - timedelta(seconds=10)

        def sleep(seconds):
            nonlocal current
            self.assertEqual(seconds, 10)
            current += timedelta(seconds=seconds)

        poll = Mock(return_value={"outcome": "no_candidate"})
        result = poc.poll_until_terminal(config, poll, Mock(), clock=lambda: current, sleep=sleep)
        self.assertEqual(result, {"outcome": "outside_window"})
        self.assertEqual(poll.call_count, 1)
        run = Mock(side_effect=AssertionError("outside window must not call a subprocess"))
        self.assertEqual(poc.run_once(config, live=True, run=run, clock=lambda: current), result)

    def test_terminal_cli_records_failure_without_polling_after_recovery(self):
        cfg_path = self.root / "config.json"
        cfg_path.write_text(json.dumps(self.raw), encoding="utf-8")
        log_file = self.root / "poll.log"
        reports = [{"outcome": "blocked", "reason": "capacity_unknown"}, {"outcome": "launched"}]
        actual_loop = poc.poll_until_terminal
        with (
            patch.object(poc, "poll_until_terminal", side_effect=lambda *args: actual_loop(*args, clock=lambda: NOW)),
            patch.object(poc, "run_once", side_effect=reports) as poll,
            patch("sys.stdout", io.StringIO()),
        ):
            code = poc.main(["--config", str(cfg_path), "--poll-until-terminal", "--log-file", str(log_file)])
        self.assertEqual(code, 1)
        self.assertEqual(poll.call_count, 1)
        self.assertEqual(json.loads(log_file.read_text(encoding="utf-8"))["outcome"], "blocked")


if __name__ == "__main__":
    unittest.main()
