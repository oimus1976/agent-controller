import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from agent_controller import cli
from agent_controller.advance_pr import advance_pr_once
from agent_controller.inspector import build_canonical_review_evidence
from agent_controller.review_evidence import REQUIRED_GITHUB_SURFACES, ReviewSurfaceStatus


REPO = "oimus1976/agent-controller"
HEAD = "a" * 40
NEW_HEAD = "b" * 40
CODEX = "chatgpt-codex-connector[bot]"


def inspection(verdict="ABSENT", *, ci="PASS", files=None):
    reviews, threads = [], []
    if verdict == "CLEAN":
        reviews = [{"id": 101, "user": {"login": CODEX}, "commit_id": HEAD, "state": "APPROVED", "body": ""}]
    elif verdict in {"BLOCKING", "PENDING"}:
        reviews = [{"id": 101, "user": {"login": CODEX}, "commit_id": HEAD, "state": "COMMENTED", "body": ""}]
    if verdict == "BLOCKING":
        threads = [{"id": "thread-1", "isResolved": False, "comments": {"nodes": [{
            "author": {"login": CODEX}, "body": "[P1] Narrow finding",
            "originalCommit": {"oid": HEAD}, "pullRequestReview": {"databaseId": 101}}]}}]
    canonical = build_canonical_review_evidence(
        repo=REPO, pr_number=215, head_sha=HEAD, reviews=reviews, issue_comments=[],
        review_threads_graphql=threads,
        surfaces=tuple(ReviewSurfaceStatus(name, "COMPLETE", True) for name in REQUIRED_GITHUB_SURFACES),
    )
    files = [{"filename": "agent_controller/example.py", "changes": 1}] if files is None else files
    return {"head_sha": HEAD, "changed_files": len(files), "files": files, "actions_ci_status": ci,
            "canonical_review_evidence": canonical.to_dict()}


def pr_snapshot():
    return {"head": {"sha": HEAD, "ref": "codex/issue-215", "repo": {"full_name": REPO}},
            "base": {"sha": "c" * 40, "ref": "main",
                     "repo": {"full_name": REPO, "default_branch": "main"}},
            "draft": True, "merged": False, "state": "open"}


def run_advance(evidence, pr=None, scope=None):
    with patch("agent_controller.advance_pr.inspect_pr", return_value=evidence), \
         patch("agent_controller.advance_pr.get_pr_details", return_value=pr or pr_snapshot()):
        return advance_pr_once(owner="oimus1976", repo="agent-controller", pr_number=215,
                               scope_policy={"allowed_paths": ["agent_controller/*"]} if scope is None else scope)


class AdvancePrTests(unittest.TestCase):
    def test_clean_exact_head_is_ready_for_the_gate(self):
        result = run_advance(inspection("CLEAN"))
        self.assertEqual("HUMAN_GATE_READY", result["state"])
        self.assertEqual("CLEAN", result["review_verdict"])
        self.assertEqual("PASS", result["actions_ci_status"])
        self.assertEqual(HEAD, result["head_sha"])
        self.assertEqual("https://github.com/oimus1976/agent-controller/pull/215", result["pr_url"])

    def test_every_other_verdict_stops_before_the_gate(self):
        for verdict, state in (("PENDING", "WAIT_CURRENT_HEAD_REVIEW"), ("BLOCKING", "STOP_FINDINGS"),
                               ("ABSENT", "REQUEST_REVIEW")):
            with self.subTest(verdict=verdict):
                result = run_advance(inspection(verdict))
                self.assertEqual((state, verdict), (result["state"], result["review_verdict"]))

    def test_ci_must_pass_even_when_the_review_is_clean(self):
        for ci, state in (("PENDING", "WAIT_CI"), ("MISSING", "WAIT_CI"), ("FAIL", "STOP_CI"),
                          ("UNAVAILABLE", "STOP_CI"), (None, "STOP_CI")):
            with self.subTest(ci=ci):
                self.assertEqual(state, run_advance(inspection("CLEAN", ci=ci))["state"])

    def test_unusable_review_evidence_stops(self):
        incomplete = inspection("CLEAN")
        incomplete["canonical_review_evidence"]["collection_complete"] = False
        incomplete["canonical_review_evidence"]["surfaces"][0]["status"] = "UNAVAILABLE"
        uncertain = inspection("CLEAN")
        uncertain["canonical_review_evidence"]["verdict"] = "UNCERTAIN"
        other_head = inspection("CLEAN")
        other_head["canonical_review_evidence"]["observed_head_sha"] = NEW_HEAD
        missing = inspection("CLEAN")
        del missing["canonical_review_evidence"]
        for name, evidence in (("incomplete", incomplete), ("uncertain", uncertain),
                               ("other head", other_head), ("missing", missing)):
            with self.subTest(name):
                self.assertEqual("STOP_REVIEW_EVIDENCE", run_advance(evidence)["state"])

    def test_head_change_during_the_read_invalidates_the_verdict(self):
        pr = pr_snapshot()
        pr["head"]["sha"] = NEW_HEAD
        result = run_advance(inspection("CLEAN"), pr)
        self.assertEqual("STOP_HEAD_CHANGED", result["state"])
        self.assertEqual(NEW_HEAD, result["head_sha"])
        self.assertIsNone(result["review_verdict"])

    def test_only_an_open_same_repository_draft_is_a_target(self):
        cases = {
            "PR_CLOSED_OR_MERGED": lambda pr: pr.update(state="closed"),
            "PR_NOT_DRAFT": lambda pr: pr.update(draft=False),
            "UNSAFE_IMPLEMENTATION_REPOSITORY": lambda pr: pr["head"]["repo"].update(full_name="other/fork"),
            "UNSAFE_IMPLEMENTATION_BRANCH": lambda pr: pr["head"].update(ref="main"),
            "PR_SNAPSHOT_MALFORMED": lambda pr: pr.update(head=None),
        }
        for reason, change in cases.items():
            with self.subTest(reason):
                pr = pr_snapshot()
                change(pr)
                result = run_advance(inspection("CLEAN"), pr)
                self.assertEqual(("STOP_TARGET", reason), (result["state"], result["reason"]))
        merged = dict(pr_snapshot(), merged=True)
        self.assertEqual("PR_CLOSED_OR_MERGED", run_advance(inspection("CLEAN"), merged)["reason"])

    def test_changed_files_must_match_the_scope(self):
        renamed_out_of_denied = [{"filename": "agent_controller/key.py", "previous_filename": "secrets/key.py", "changes": 0}]
        cases = (
            ("outside", inspection("CLEAN", files=[{"filename": "docs/x.md", "changes": 1}]), None),
            ("rename source outside", inspection("CLEAN", files=renamed_out_of_denied), None),
            ("no scope given", inspection("CLEAN"), {}),
            ("no files", inspection("CLEAN", files=[]), None),
            ("truncated file list", dict(inspection("CLEAN"), changed_files=2), None),
        )
        for name, evidence, scope in cases:
            with self.subTest(name):
                self.assertEqual("STOP_SCOPE", run_advance(evidence, scope=scope)["state"])

    def test_unreadable_or_malformed_github_evidence_stops(self):
        with patch("agent_controller.advance_pr.inspect_pr", side_effect=Exception("GitHub API Error: 502")):
            result = advance_pr_once(owner="oimus1976", repo="agent-controller", pr_number=215)
        self.assertEqual("STOP_EVIDENCE", result["state"])
        self.assertEqual("STOP_EVIDENCE", run_advance(dict(inspection("CLEAN"), head_sha="abc"))["state"])


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["agent-controller", *argv]), redirect_stdout(out), redirect_stderr(err):
            try:
                cli.main()
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_advance_pr_passes_the_scope_and_prints_json(self):
        with patch.object(cli, "advance_pr_once", return_value={"state": "HUMAN_GATE_READY"}) as mocked:
            code, out, _ = self.run_cli("advance-pr", "--repo", REPO, "--pr", "215", "--allowed-paths", "docs/*")
        self.assertEqual((0, {"state": "HUMAN_GATE_READY"}), (code, json.loads(out)))
        mocked.assert_called_once_with(
            owner="oimus1976", repo="agent-controller", pr_number=215,
            scope_policy={"allowed_paths": ["docs/*"], "denied_paths": None, "allow_docs_only": False})

    def test_inspect_pr_prints_the_classification(self):
        evidence = {"classification": "REVIEW_READY", "head_sha": HEAD, "base_branch": "main",
                    "draft": True, "merged": False}
        with patch.object(cli, "inspect_pr", return_value=evidence):
            code, out, _ = self.run_cli("inspect-pr", "--repo", REPO, "--pr", "215")
        self.assertEqual(0, code)
        self.assertIn("PR State: REVIEW_READY", out)
        self.assertIn(f"Head SHA: {HEAD}", out)

    def test_read_failure_exits_nonzero(self):
        with patch.object(cli, "inspect_pr", side_effect=Exception("GitHub API Error: 502")):
            code, _, err = self.run_cli("inspect-pr", "--repo", REPO, "--pr", "215")
        self.assertEqual(1, code)
        self.assertIn("502", err)

    def test_removed_commands_options_and_bad_targets_are_rejected(self):
        target = ("--repo", REPO, "--pr", "215")
        for argv in (("advance-pr", *target, "--apply"), ("advance-pr", *target, "--follow"),
                     ("request-codex-review", *target), ("reconcile-pr", *target),
                     ("advance-pr", "--pr", "215"), ("advance-pr", "--repo", REPO),
                     ("advance-pr", "--repo", "agent-controller", "--pr", "215")):
            with self.subTest(argv=argv), patch.object(cli, "advance_pr_once") as mocked:
                self.assertEqual(2, self.run_cli(*argv)[0])
                mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
