import unittest
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

from agent_controller.private_ci_closeout_github_readback import (
    PILOT_LABEL, PILOT_WORKFLOW, TARGET_REPO, observe_remote,
)
from tests.test_private_ci_phase6_contract import binding


class GitHubReadbackTests(unittest.TestCase):
    def setUp(self):
        self.b = replace(binding(), repository=TARGET_REPO)
        self.workflow_present = True
        self.private = True
        self.pr_sha = self.b.target_sha
        self.runners = []
        self.runs = []
        self.workflow_queries = 0
        self.unstable_runs = False
        self.truncated_runners = False

    def fetch(self, url):
        p = urlsplit(url)
        root = "repos/" + TARGET_REPO
        self.assertTrue(p.path == root or p.path.startswith(root + "/"))
        if p.path == root:
            return dict(full_name=TARGET_REPO, private=self.private,
                        visibility="private" if self.private else "public",
                        archived=False, default_branch="main")
        if p.path.endswith("/actions/workflows"):
            rows = [dict(id=44, path=PILOT_WORKFLOW, state="active")] if self.workflow_present else []
            return dict(total_count=len(rows), workflows=rows)
        if p.path.endswith("/branches/main"):
            return {"commit":{"sha":self.b.workflow_sha}}
        if p.path.endswith(f"/pulls/{self.b.pull_request_number}"):
            return dict(number=self.b.pull_request_number,state="open",draft=True,
                        head={"sha":self.pr_sha,"repo":{"full_name":TARGET_REPO}},
                        base={"ref":"main","repo":{"full_name":TARGET_REPO}})
        if p.path.endswith("/44/runs"):
            self.workflow_queries += 1
            status = parse_qs(p.query)["status"][0]
            rows = [r for r in self.runs if r["status"]==status]
            if self.unstable_runs and self.workflow_queries > 5 and status=="queued":
                rows = [dict(id=55, status="queued", workflow_id=44, event="workflow_dispatch")]
            return dict(total_count=len(rows),workflow_runs=rows)
        if p.path.endswith("/actions/runners"):
            return dict(total_count=len(self.runners) + int(self.truncated_runners), runners=self.runners)
        self.fail(url)

    def test_inventory_without_workflow_cannot_claim_exact_or_zero_active_runs(self):
        self.workflow_present = False
        result = observe_remote(self.fetch)
        self.assertEqual(result.status, "INVENTORY_ONLY_WORKFLOW_ABSENT")
        self.assertFalse(result.exact_target)
        self.assertIsNone(result.active_run_count)

    def test_bound_readback_lists_only_frozen_runner_and_active_pilot_runs(self):
        self.runners = [dict(id=self.b.runner_id, name=self.b.runner_name, busy=False, labels=[dict(name=PILOT_LABEL)])]
        self.runs = [dict(id=55, status="queued", workflow_id=44, event="workflow_dispatch")]
        result = observe_remote(self.fetch, binding=self.b)
        self.assertTrue(result.exact_target)
        self.assertEqual((result.matching_runner_id,result.active_run_count),(self.b.runner_id,1))

    def test_bound_runner_must_be_idle_on_both_sweeps(self):
        missing = object()
        cases = (
            ("busy-both", True, True),
            ("missing", missing, missing),
            ("false-looking-int", 0, 0),
            ("false-looking-string", "false", "false"),
            ("busy-first", True, False),
            ("busy-second", False, True),
        )
        for label, first, second in cases:
            with self.subTest(case=label):
                sweeps = 0

                def fetch(url):
                    nonlocal sweeps
                    if "/actions/runners?" not in url:
                        return self.fetch(url)
                    sweeps += 1
                    busy = first if sweeps == 1 else second
                    row = dict(id=self.b.runner_id, name=self.b.runner_name,
                               labels=[dict(name=PILOT_LABEL)])
                    if busy is not missing:
                        row["busy"] = busy
                    return dict(total_count=1, runners=[row])

                with self.assertRaisesRegex(ValueError, "idle status is unproven"):
                    observe_remote(fetch, binding=self.b)
                # The second-sweep case must actually reach the second read.
                self.assertEqual(sweeps, 2 if first is False else 1)

    def test_bound_idle_runner_does_not_hold_on_unrelated_busy_runner(self):
        self.runners = [
            dict(id=self.b.runner_id, name=self.b.runner_name, busy=False,
                 labels=[dict(name=PILOT_LABEL)]),
            dict(id=80, name="fixture-unrelated", busy=True,
                 labels=[dict(name="fixture-other")]),
        ]
        result = observe_remote(self.fetch, binding=self.b)
        self.assertEqual((result.exact_target, result.matching_registrations,
                          result.matching_runner_id, result.active_run_count),
                         (True, 1, self.b.runner_id, 0))

    def test_bound_absent_runner_remains_absent_not_busy(self):
        result = observe_remote(self.fetch, binding=self.b)
        self.assertEqual((result.exact_target, result.matching_registrations,
                          result.matching_runner_id, result.active_run_count),
                         (True, 0, None, 0))

    def test_unbound_busy_runner_remains_inventory_only(self):
        self.runners = [
            dict(id=self.b.runner_id, name=self.b.runner_name, busy=True,
                 labels=[dict(name=PILOT_LABEL)]),
        ]
        result = observe_remote(self.fetch)
        self.assertEqual((result.status, result.exact_target,
                          result.matching_registrations, result.active_run_count),
                         ("INVENTORY_ONLY", False, 1, 0))

    def test_unexpected_eligible_runner_blocks(self):
        self.runners = [dict(id=80,name="another",labels=[dict(name=PILOT_LABEL)])]
        with self.assertRaisesRegex(ValueError,"unexpected runner"):
            observe_remote(self.fetch,binding=self.b)

    def test_truncated_page_not_zero(self):
        self.truncated_runners=True
        with self.assertRaisesRegex(RuntimeError,"incomplete"):
            observe_remote(self.fetch)

    def test_head_change_blocks(self):
        self.pr_sha = "f"*40
        with self.assertRaisesRegex(ValueError,"PR or main changed"):
            observe_remote(self.fetch,binding=self.b)

    def test_active_set_change_blocks_instead_of_reporting_zero(self):
        self.unstable_runs=True
        with self.assertRaisesRegex(ValueError,"runs changed"):
            observe_remote(self.fetch,binding=self.b)

    def test_partial_or_disabled_workflows_cannot_claim_absence(self):
        for selected in (
            {"id":44,"state":"active"},
            {"id":44,"path":PILOT_WORKFLOW,"state":"disabled_manually"},
        ):
            with self.subTest(selected=selected):
                def fetch(url):
                    if "/actions/workflows?" in url:
                        return {"total_count":1,"workflows":[selected]}
                    return self.fetch(url)
                with self.assertRaises(ValueError):
                    observe_remote(fetch)

    def test_public_repository_not_even_an_inventory_result(self):
        self.private = False
        with self.assertRaisesRegex(ValueError,"boundary"):
            observe_remote(self.fetch)


if __name__ == "__main__":
    unittest.main()
