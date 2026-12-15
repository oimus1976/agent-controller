import hashlib
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace

from agent_controller.private_ci_phase5_result import phase5_result_bytes
from agent_controller.private_ci_phase6_contract import (
    build_phase6_cleanup_plan, phase6_cleanup_plan_bytes,
)
from agent_controller.private_ci_phase7_result import ZeroResidualObservation
from agent_controller.private_ci_closeout_preflight import FileAttemptJournal, Preflight, run_closeout
from tests.test_private_ci_phase6_contract import phase5_evidence


class FixtureJournal:
    def __init__(self):
        self.claims = set()
        self.steps = []

    def claim(self, upstream, plan):
        key = (upstream, plan)
        if key in self.claims:
            return False
        self.claims.add(key)
        return True

    def record(self, upstream, plan, step):
        assert (upstream, plan) in self.claims
        self.steps.append(step)


class FixtureRunner:
    def __init__(self, upstream):
        self.calls = []
        self.reads = 0
        self.fault = ""
        self.registered = True
        self.upstream = upstream

    def observe_preflight(self, plan):
        self.reads += 1
        runner_count = 0 if self.fault == "auto-cleared" or not self.registered else 1
        return Preflight(
            not (self.fault == "drift" and self.reads > 1),
            True, self.fault != "missing-preflight",
            int(self.fault == "active-job"), runner_count,
            (plan.runner_id + int(self.fault == "wrong-runner")) if runner_count else None,
        )

    def preserve_evidence(self, plan):
        self.calls.append("preserve")
        u = self.upstream
        return {
            "runner_stdout": u.runner_stdout_sha256,
            "runner_stderr": "a" * 64 if self.fault == "corrupt-evidence" else u.runner_stderr_sha256,
            "probe_stdout": u.security_probe_stdout_sha256,
            "probe_stderr": u.security_probe_stderr_sha256,
            "probe_result": u.security_probe_result_sha256,
        }

    def consume_approved_cleanup(self, plan, digest):
        self.calls.append("approval")
        return self.fault != "no-approval"

    def stop_frozen_runner(self, plan):
        self.calls.append("stop")
        return self.fault != "stop-failed"

    def deregister_frozen_runner(self, plan):
        self.calls.append("deregister")
        if self.fault == "timeout":
            raise TimeoutError()
        if self.fault != "stale-registration":
            self.registered = False
        return True

    def retire_frozen_generation(self, plan):
        self.calls.append("retire")
        return self.fault != "retire-failed"

    def observe_residuals(self, plan):
        self.calls.append("readback")
        o = ZeroResidualObservation(0, 0, False, False, 0, 0, 0, True, True, True, True)
        if self.fault == "process-residual":
            return replace(o, process_count=1)
        if self.fault == "missing-readback":
            return replace(o, local_readback_complete=False)
        return o


class CloseoutRehearsal(unittest.TestCase):
    def setUp(self):
        self.upstream = phase5_evidence()
        self.data = phase5_result_bytes(self.upstream)
        self.digest = hashlib.sha256(
            phase6_cleanup_plan_bytes(build_phase6_cleanup_plan(self.data))
        ).hexdigest()
        self.journal = FixtureJournal()
        self.runner = FixtureRunner(self.upstream)

    def attempt(self, *, digest=None):
        return run_closeout(
            self.data, expected_plan_sha256=self.digest if digest is None else digest,
            adapter=self.runner, journal=self.journal,
        )

    def test_happy_path_requires_reads_and_never_publishes_pass(self):
        result = self.attempt()
        self.assertEqual(result.status, "READBACK_VALIDATED_NOT_PUBLISHED")
        self.assertEqual(self.runner.calls, ["preserve", "approval", "stop", "deregister", "retire", "readback"])
        self.assertEqual(self.runner.reads, 3)
        self.assertEqual(self.attempt().step, "exclusive-attempt")
        self.assertEqual(self.runner.calls.count("stop"), 1)

    def test_wrong_plan_is_blocked_before_any_adapter_call(self):
        self.assertEqual(self.attempt(digest="0" * 64).step, "plan-binding")
        self.assertEqual(self.runner.reads, 0)
        self.assertEqual(self.runner.calls, [])
        self.assertFalse(self.journal.claims)

    def test_bad_preflight_never_claims_or_mutates(self):
        for fault in ("active-job", "missing-preflight", "wrong-runner"):
            with self.subTest(fault=fault):
                self.runner.fault = fault
                self.assertEqual(self.attempt().step, "preflight")
                self.assertEqual(self.runner.calls, [])
                self.assertFalse(self.journal.claims)

    def test_corrupt_preserved_evidence_stops_before_approval(self):
        self.runner.fault = "corrupt-evidence"
        self.assertEqual(self.attempt().step, "preserve-and-verify")
        self.assertEqual(self.runner.calls, ["preserve"])

    def test_missing_approval_stops_before_effect(self):
        self.runner.fault = "no-approval"
        self.assertEqual(self.attempt().step, "approval")
        self.assertEqual(self.runner.calls, ["preserve", "approval"])

    def test_drift_after_approval_stops_before_effect(self):
        self.runner.fault = "drift"
        self.assertEqual(self.attempt().step, "recheck")
        self.assertNotIn("stop", self.runner.calls)

    def test_stop_failure_never_deregisters_or_retires(self):
        self.runner.fault = "stop-failed"
        self.assertEqual(self.attempt().step, "stop-frozen-runner")
        self.assertNotIn("deregister", self.runner.calls)
        self.assertNotIn("retire", self.runner.calls)

    def test_uncertain_remote_result_never_retries_or_touches_generation(self):
        self.runner.fault = "timeout"
        self.assertEqual(self.attempt().step, "deregister-exact-runner")
        self.assertEqual(self.attempt().step, "exclusive-attempt")
        self.assertEqual(self.runner.calls.count("deregister"), 1)
        self.assertNotIn("retire", self.runner.calls)

    def test_persistent_claim_blocks_after_restart_and_during_uncertainty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.journal = FileAttemptJournal(root)
            self.runner.fault = "timeout"
            self.assertEqual(self.attempt().step, "deregister-exact-runner")
            self.journal = FileAttemptJournal(root)
            another_runner = FixtureRunner(self.upstream)
            self.runner = another_runner
            self.assertEqual(self.attempt().step, "exclusive-attempt")
            self.assertEqual(another_runner.calls, [])
            self.assertFalse(self.journal.claim(hashlib.sha256(self.data).hexdigest(), "1" * 64))
            timeline = next(root.glob("*.jsonl")).read_text(encoding="ascii")
            self.assertIn("deregister-exact-runner", timeline)
            self.assertNotIn("retire-exact-generation", timeline)

    def test_missing_registration_skips_only_deregister(self):
        self.runner.fault = "auto-cleared"
        self.assertEqual(self.attempt().status, "READBACK_VALIDATED_NOT_PUBLISHED")
        self.assertEqual(self.runner.calls, ["preserve", "approval", "stop", "retire", "readback"])

    def test_reported_remote_success_without_readback_never_retires(self):
        self.runner.fault = "stale-registration"
        self.assertEqual(self.attempt().step, "confirm-deregistered")
        self.assertIn("deregister", self.runner.calls)
        self.assertNotIn("retire", self.runner.calls)

    def test_rejected_generation_retirement_does_not_call_readback(self):
        self.runner.fault = "retire-failed"
        self.assertEqual(self.attempt().step, "retire-exact-generation")
        self.assertNotIn("readback", self.runner.calls)

    def test_residual_or_incomplete_observation_is_not_pass(self):
        for fault in ("process-residual", "missing-readback"):
            with self.subTest(fault=fault):
                self.journal = FixtureJournal()
                self.runner = FixtureRunner(self.upstream)
                self.runner.fault = fault
                out = self.attempt()
                self.assertEqual((out.status, out.step), ("STOPPED", "zero-residual-readback"))
