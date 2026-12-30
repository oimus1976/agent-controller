import unittest
from pathlib import Path


class PrivateCiPhase5CliContractRedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parents[1]
        cls.path = cls.repo_root / "scripts" / "run_private_ci_phase5.py"

    def source(self):
        return self.path.read_text(encoding="utf-8")

    def test_phase5_plan_and_apply_require_post_phase4_generation_snapshot(self):
        source = self.source()
        plan_start = source.index("def command_plan()")
        apply_start = source.index("def command_apply(", plan_start)
        plan_region = source[plan_start:apply_start]
        self.assertIn(
            "_require_phase4_generation_snapshot_exact(phase4)",
            plan_region,
        )

        approval = source.index(
            "approval_raw, approval_sha = _require_phase5_approval(",
            apply_start,
        )
        before_approval = source.rfind(
            "_require_phase4_generation_snapshot_exact(phase4)",
            apply_start,
            approval,
        )
        self.assertGreater(before_approval, apply_start)

        consume = source.index(
            "consumption_raw, consumption_sha = _validate_phase5_consumption(",
            approval,
        )
        execute = source.index(
            '            str(candidate_path),',
            consume,
        )
        after_consume = source.index(
            "_require_phase4_generation_snapshot_exact(phase4)",
            consume,
            execute,
        )
        self.assertLess(consume, after_consume)
        self.assertLess(after_consume, execute)


    def test_candidate_contract_requires_security_probe_evidence_before_listener(self):
        contract = (
            self.repo_root
            / "agent_controller"
            / "private_ci_phase5_contract.py"
        ).read_text(encoding="utf-8")
        probe = contract.index(
            "\"$BridgeSecurityProbeArguments = '-NoProfile"
        )
        self.assertLess(
            probe,
            contract.index('"BridgeSecurityProbeChild",'),
        )
        probe_pass = contract.index(
            "PHASE5_SECURITY_CONTEXT_REVALIDATED",
            probe,
        )
        listener = contract.index(
            '"BridgeChild",',
            probe_pass,
        )
        self.assertLess(probe, probe_pass)
        self.assertLess(probe_pass, listener)
        self.assertIn(
            "BridgePhase5AuthorityMarkerPath",
            contract[probe:listener],
        )
        self.assertIn(
            "BridgeSecurityProbeResult",
            contract[probe:listener],
        )

    def test_apply_consumes_durable_authority_before_single_candidate_execution(self):
        source = self.source()
        apply_start = source.index("def command_apply(")
        ownership = source.index("_acquire_phase5_ownership(", apply_start)
        # #362: an unusable stored credential stops before the approval is used.
        self.assertLess(
            source.index("require_stored_target_credential(", apply_start), ownership
        )
        marker = source.index(
            "consumption_raw, consumption_sha = _validate_phase5_consumption(",
            ownership,
        )
        execute = source.index(
            '            str(candidate_path),',
            marker,
        )
        readback = source.index(
            "_read_exact_phase5_run_job(",
            execute,
        )
        result = source.index(
            "_write_exclusive(result_path, result_raw)",
            readback,
        )
        self.assertLess(ownership, marker)
        self.assertLess(marker, execute)
        self.assertLess(execute, readback)
        self.assertLess(readback, result)

    def test_apply_has_no_dispatch_retry_loop(self):
        source = self.source()
        self.assertEqual(
            source.count(
                '            str(candidate_path),'
            ),
            1,
        )
        self.assertNotIn("retry_dispatch", source)
        self.assertNotIn("rerun_workflow", source)
        self.assertNotIn("rerun_failed", source)
        self.assertIn(
            "dispatch must not be retried",
            source,
        )

    def test_readback_uses_only_returned_workflow_run_id(self):
        source = self.source()
        required = (
            "PHASE5_WORKFLOW_RUN_ID=",
            "expected_workflow_run_id",
            "actions/runs/{workflow_run_id}",
            "actions/runs/{workflow_run_id}/jobs?filter=latest&per_page=100",
            "validate_phase5_run_job_readback",
        )
        for fragment in required:
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, source)
        self.assertNotIn("created_at", source)
        self.assertNotIn("run_number", source)

    def test_plan_is_read_only(self):
        source = self.source()
        plan_start = source.index("def command_plan()")
        apply_start = source.index("def command_apply(", plan_start)
        plan_region = source[plan_start:apply_start]
        self.assertNotIn("_acquire_phase5_ownership(", plan_region)
        self.assertNotIn("run.cmd", plan_region)
        self.assertNotIn("actions/runs/", plan_region)
        self.assertIn("NO_PHASE5_LIVE_EFFECT_PERFORMED", plan_region)


if __name__ == "__main__":
    unittest.main()
