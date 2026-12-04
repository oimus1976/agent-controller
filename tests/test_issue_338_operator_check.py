from datetime import datetime
from hashlib import sha256
import json
import unittest

from scripts import issue_338_operator_check as gate


START = "2026-12-07T10:00:00+09:00"
END = "2026-12-07T12:00:00+09:00"
PREPARE = datetime.fromisoformat("2026-12-07T09:30:00+09:00")
DISPATCH = datetime.fromisoformat("2026-12-07T10:01:00+09:00")
ROOT = r"C:\poc-338"
SCRIPT = r"C:\worktree\scripts\issue_dispatch_poc.py"
PYTHON = r"C:\Python312\pythonw.exe"
TASK_XML = rf"""<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><TimeTrigger><StartBoundary>{START}</StartBoundary><EndBoundary>{END}</EndBoundary>
<Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal><UserId>c-admin</UserId><LogonType>InteractiveToken</LogonType>
<RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
<StartWhenAvailable>false</StartWhenAvailable><AllowStartOnDemand>false</AllowStartOnDemand>
<ExecutionTimeLimit>PT2H10M</ExecutionTimeLimit></Settings>
<Actions><Exec><Command>{PYTHON}</Command><Arguments>"{SCRIPT}" --config "{ROOT}\config.json" --live --poll-until-terminal --log-file "{ROOT}\poll.log"</Arguments></Exec></Actions>
</Task>""".encode()


class OperatorCheckTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "source_sha": "a" * 40, "config_sha256": "b" * 64, "task_sha256": gate.task_digest(TASK_XML),
            "armed_at": START, "expires_at": END, "pythonw": PYTHON,
            "script": SCRIPT, "principal": "c-admin", "state_root": ROOT,
        }
        self.target_task = {"task": gate.TASK, "definition_sha256": self.plan["task_sha256"]}
        self.evidence = {
            "source": {"sha": self.plan["source_sha"], "clean": True},
            "private_repo": {"repository": gate.REPO, "private": True, "issues_enabled": True},
            "label": gate.LABEL,
            "probe_author": {"type": "User", "id": gate.AUTHOR_ID},
            "inputs": {
                "state_root": ROOT, "config_sha256": self.plan["config_sha256"], "fixture_sha256": gate.FIXTURE_SHA,
            },
            "preflight": {
                "outcome": "preflight_ok",
                "checks": {"repo": "repo_private", "fixture": "fixture_ok", "auth": "auth_ok", "capacity": "capacity_ok"},
            },
            "consumed_absent": True,
            "task_absent": True,
            "principal": "c-admin",
        }

    def check(self, candidate, *, evidence=None, now=PREPARE, task_xml=TASK_XML):
        raw = json.dumps(self.plan).encode()
        digest = sha256(raw).hexdigest()
        actual = self.evidence if evidence is None else evidence
        gate.check(
            raw, digest, {"step": "register_task", **candidate},
            {"plan_sha256": digest, "observed_at": now.isoformat(), **actual},
            now=now, task_xml=task_xml,
        )

    def test_registration_positive_and_rejects_target_prior_evidence_or_swap(self):
        self.check(self.target_task)
        with self.assertRaisesRegex(ValueError, "target_mismatch"):
            self.check({**self.target_task, "task": r"\other"})
        for key in ("preflight", "probe_author", "task_absent", "consumed_absent"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "prior_evidence"):
                self.check(self.target_task, evidence={k: v for k, v in self.evidence.items() if k != key})
        with self.assertRaisesRegex(ValueError, "task_definition_mismatch"):
            self.check(self.target_task, task_xml=TASK_XML.replace(b"pythonw.exe", b"other.exe"))
        with self.assertRaisesRegex(ValueError, "stale_or_future"):
            self.check(self.target_task, evidence={**self.evidence, "observed_at": START})

    def test_plan_hash_cannot_allow_restart_or_a_repeating_trigger(self):
        bad_definitions = (
            TASK_XML.replace(b"<Enabled>true", b"<Repetition><Interval>PT1M</Interval></Repetition><Enabled>true"),
            TASK_XML.replace(b"<StartWhenAvailable>false", b"<StartWhenAvailable>true"),
            TASK_XML.replace(b"<AllowStartOnDemand>false", b"<AllowStartOnDemand>true"),
            TASK_XML.replace(b"</Settings>", b"<RestartOnFailure><Count>1</Count></RestartOnFailure></Settings>"),
        )
        for raw in bad_definitions:
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "task_"):
                digest = self.plan["task_sha256"] = gate.task_digest(raw)
                self.check({**self.target_task, "definition_sha256": digest}, task_xml=raw)

    def test_dispatch_and_cleanup_require_the_approved_registered_definition(self):
        dispatch = {
            "step": "create_dispatch", "repository": gate.REPO, "title": "Issue #338 PoC dispatch",
            "body": "task: summarize-fixture-v1", "labels": [gate.LABEL],
        }
        evidence = {**self.evidence, "registered_task": self.target_task, "dispatch_absent": True}
        self.check(dispatch, now=DISPATCH, evidence=evidence)
        with self.assertRaisesRegex(ValueError, "outside_dispatch_window"):
            self.check(dispatch, now=datetime.fromisoformat(END), evidence=evidence)
        self.check({"step": "stop_task", **self.target_task}, now=DISPATCH, evidence=evidence)
        with self.assertRaisesRegex(ValueError, "prior_evidence"):
            self.check({"step": "unregister_task", **self.target_task}, now=DISPATCH, evidence=evidence)
        self.check({"step": "unregister_task", **self.target_task}, now=DISPATCH,
                   evidence={**evidence, "task_stopped": True})


if __name__ == "__main__":
    unittest.main()
