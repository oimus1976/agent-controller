import base64
import unittest
from unittest import mock

import scripts.run_private_ci_phase5 as phase5
from agent_controller.private_ci_phase5_result import PHASE5_EXPECTED_STEPS
from tests.test_private_ci_phase5_result import binding


def workflow_text(names, newline="\n"):
    lines = ["jobs:", "  exact-head-windows-pilot:", "    steps:"]
    for name in names:
        lines += [f"      - name: {name}", "        run: exit 0"]
    return newline.join(lines) + newline


class Phase5WorkflowStepTests(unittest.TestCase):
    """The step names live in another repository, so check them before dispatch."""

    def check(self, text, **workflow_overrides):
        b = binding()
        repository = f"repos/{b.repository}"
        workflow = {
            "type": "file",
            "path": b.workflow_path,
            "encoding": "base64",
            "content": base64.encodebytes(text.encode("utf-8")).decode("ascii"),
            **workflow_overrides,
        }
        replies = {
            repository: {"visibility": "private", "default_branch": "main"},
            f"{repository}/pulls/{b.pull_request_number}": {
                "state": "open",
                "draft": True,
                "head": {"sha": b.target_sha, "repo": {"full_name": b.repository}},
                "base": {"ref": "main"},
            },
            f"{repository}/branches/main": {"commit": {"sha": b.workflow_sha}},
            f"{repository}/contents/{b.workflow_path}?ref={b.workflow_sha}": workflow,
        }
        with mock.patch.object(phase5, "_gh_json", side_effect=replies.__getitem__):
            phase5._require_repository_pr_workflow_exact(b)

    def test_matching_workflow_passes(self):
        names = [*PHASE5_EXPECTED_STEPS, "Build Core"]
        self.check(workflow_text(names))
        self.check(workflow_text(names, newline="\r\n"))

    def test_names_used_by_the_pilot_workflow_are_expected(self):
        # Copied from the pilot workflow that ran on 2026-12-29 (#229).
        self.check(
            workflow_text(
                [
                    "Validate frozen workflow, runner, and PR binding",
                    "Checkout exact frozen head without persisted credentials",
                    "Verify exact checkout before any target code",
                    "Add pilot tools to PATH and map a short build path",
                ]
            )
        )

    def test_renamed_missing_or_duplicate_step_stops_before_dispatch(self):
        for index, name in enumerate(PHASE5_EXPECTED_STEPS):
            others = [n for n in PHASE5_EXPECTED_STEPS if n != name]
            for names in (
                others,
                [*others, name + " again"],
                [*PHASE5_EXPECTED_STEPS, name],
            ):
                with self.subTest(index=index, names=names):
                    with self.assertRaisesRegex(ValueError, "step name mismatch"):
                        self.check(workflow_text(names))

    def test_unreadable_workflow_content_stops_before_dispatch(self):
        text = workflow_text(PHASE5_EXPECTED_STEPS)
        for overrides in ({"content": None}, {"encoding": "none", "content": ""}):
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(RuntimeError, "workflow path drift"):
                    self.check(text, **overrides)

    def test_names_outside_the_job_steps_do_not_count(self):
        # Codex review on #361: the names only appear inside a block scalar.
        notes = "".join(f"        - name: {n}\n" for n in PHASE5_EXPECTED_STEPS)
        text = workflow_text(["Build Core"]).replace(
            "    steps:\n", "    env:\n      NOTES: |\n" + notes + "    steps:\n"
        )
        with self.assertRaisesRegex(ValueError, "step name mismatch"):
            self.check(text)

    def test_unexpected_job_shape_stops_before_dispatch(self):
        good = workflow_text(PHASE5_EXPECTED_STEPS)
        job = "  exact-head-windows-pilot:\n"
        for text in (
            good.replace(job, "  other-job:\n"),
            good.replace(job, job + "    name: Another name\n"),
            good + "  second-job:\n    steps: []\n",
            "jobs:\n" + job + "    steps: none\n",
            "jobs:\n" + job + "    steps: [text]\n",
            "jobs: [\n",
            "",
        ):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    self.check(text)

    def test_malformed_content_stops_before_dispatch(self):
        good = base64.encodebytes(
            workflow_text(PHASE5_EXPECTED_STEPS).encode("utf-8")
        ).decode("ascii")
        for content in (
            good + "!@#$",
            "!" + good,
            good.rstrip("=\n") + "=====",
            base64.b64encode(b"\xff\xfe").decode("ascii"),
        ):
            with self.subTest(content=content[-12:]):
                with self.assertRaisesRegex(RuntimeError, "content invalid"):
                    self.check("", content=content)


if __name__ == "__main__":
    unittest.main()
