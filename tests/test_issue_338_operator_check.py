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
SID = "S-1-5-21-1-2-3-1234"
EFFECTIVE = {"account_sid": SID, "logon_type": 3, "run_level": 0, "manual_start": False,
             "start_when_available": False, "trigger_enabled": True}
TASK_XML = rf"""<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><TimeTrigger><StartBoundary>{START}</StartBoundary><EndBoundary>{END}</EndBoundary>
<Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal><UserId>{SID}</UserId><LogonType>InteractiveToken</LogonType>
<RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
<StartWhenAvailable>false</StartWhenAvailable><AllowStartOnDemand>false</AllowStartOnDemand>
<ExecutionTimeLimit>PT2H10M</ExecutionTimeLimit></Settings>
<Actions><Exec><Command>{PYTHON}</Command><Arguments>"{SCRIPT}" --config "{ROOT}\config.json" --live --poll-until-terminal --log-file "{ROOT}\poll.log"</Arguments></Exec></Actions>
</Task>""".encode()


# Sanitized reconstruction of the independently read, registered DELL XML shape.
# Principal/action paths are examples and this is not an executable task.
NATIVE_XML = rf"""<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task" version="1.2">
<RegistrationInfo><URI>{gate.TASK}</URI></RegistrationInfo>
<Principals><Principal id="Author"><UserId>{SID}</UserId><LogonType>InteractiveToken</LogonType></Principal></Principals>
<Settings><AllowStartOnDemand>false</AllowStartOnDemand>
<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
<ExecutionTimeLimit>PT2H10M</ExecutionTimeLimit><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
<IdleSettings><Duration>PT10M</Duration><WaitTimeout>PT1H</WaitTimeout>
<StopOnIdleEnd>true</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings></Settings>
<Triggers><TimeTrigger><StartBoundary>{START}</StartBoundary><EndBoundary>{END}</EndBoundary></TimeTrigger></Triggers>
<Actions Context="Author"><Exec><Command>{PYTHON}</Command><Arguments>"{SCRIPT}" --config "{ROOT}\config.json" --live --poll-until-terminal --log-file "{ROOT}\poll.log"</Arguments></Exec></Actions>
</Task>""".encode()


class OperatorCheckTests(unittest.TestCase):
    def setUp(self):
        self.operations = {step: f"approved {step}".encode() for step in (
            "register_task", "create_dispatch", "stop_task", "unregister_task",
        )}
        self.plan = {
            "source_sha": "a" * 40, "config_sha256": "b" * 64, "task_sha256": gate.task_digest(TASK_XML),
            "registered_task_sha256": gate.task_digest(NATIVE_XML),
            "armed_at": START, "expires_at": END, "pythonw": PYTHON,
            "script": SCRIPT, "principal": SID, "state_root": ROOT,
            "operations": {step: sha256(raw).hexdigest() for step, raw in self.operations.items()},
        }
        self.target_task = {"task": gate.TASK, "definition_sha256": self.plan["task_sha256"]}
        self.registered_task = {"task": gate.TASK, "definition_sha256": self.plan["registered_task_sha256"]}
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
            "principal": SID,
        }

    def check(self, candidate, *, evidence=None, now=PREPARE, task_xml=None, operation=None):
        raw = json.dumps(self.plan).encode()
        digest = sha256(raw).hexdigest()
        actual = self.evidence if evidence is None else evidence
        request = {"step": "register_task", **candidate}
        if task_xml is None:
            task_xml = TASK_XML if request["step"] == "register_task" else NATIVE_XML
        return gate.check(
            raw, digest, request,
            {"plan_sha256": digest, "observed_at": now.isoformat(), **actual},
            now=now, task_xml=task_xml, operation=operation if operation is not None else self.operations[request["step"]],
        )

    def test_registration_positive_and_rejects_target_prior_evidence_or_swap(self):
        self.assertEqual(self.check(self.target_task), self.plan["operations"]["register_task"])
        with self.assertRaisesRegex(ValueError, "target_mismatch"):
            self.check({**self.target_task, "task": r"\other"})
        for key in ("preflight", "probe_author", "task_absent", "consumed_absent"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "prior_evidence"):
                self.check(self.target_task, evidence={k: v for k, v in self.evidence.items() if k != key})
        with self.assertRaisesRegex(ValueError, "task_definition_mismatch"):
            self.check(self.target_task, task_xml=TASK_XML.replace(b"pythonw.exe", b"other.exe"))
        with self.assertRaisesRegex(ValueError, "operation_artifact_mismatch"):
            self.check(self.target_task, operation=self.operations["register_task"] + b"\nStop-OtherTask")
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
        evidence = {
            **self.evidence, "registered_task": self.registered_task,
            "registered_effective": EFFECTIVE,
            "registered_next_run_at": "2026-12-07T01:00:00Z", "dispatch_absent": True, "task_running": True,
            "receiver": {"task_started_at": START, "last_poll_at": START, "outcome": "no_candidate"},
        }
        self.check(dispatch, now=DISPATCH, evidence=evidence)
        with self.assertRaisesRegex(ValueError, "prior_evidence"):
            self.check(dispatch, now=DISPATCH, evidence={**evidence, "task_running": False})
        with self.assertRaisesRegex(ValueError, "receiver_not_ready"):
            self.check(dispatch, now=DISPATCH, evidence={
                **evidence, "receiver": {**evidence["receiver"], "outcome": "blocked"},
            })
        with self.assertRaisesRegex(ValueError, "outside_dispatch_window"):
            self.check(dispatch, now=datetime.fromisoformat(END), evidence=evidence)
        self.check({"step": "stop_task", **self.registered_task}, now=DISPATCH, evidence=evidence)
        with self.assertRaisesRegex(ValueError, "prior_evidence"):
            self.check({"step": "unregister_task", **self.registered_task}, now=DISPATCH, evidence=evidence)
        self.check({"step": "unregister_task", **self.registered_task}, now=DISPATCH,
                   evidence={**evidence, "task_stopped": True})


    def test_post_registration_rejects_incorrect_fingerprint_or_effective_defaults(self):
        candidate = {"step": "stop_task", **self.registered_task}
        effective = EFFECTIVE
        facts = {**self.evidence, "registered_task": self.registered_task, "registered_effective": effective}
        self.check(candidate, evidence=facts, now=DISPATCH)
        with self.assertRaisesRegex(ValueError, "task_definition_mismatch"):
            self.check(candidate, evidence=facts, now=DISPATCH, task_xml=TASK_XML)
        for key, bad in (("run_level", 1), ("run_level", False), ("start_when_available", True),
                         ("trigger_enabled", False), ("manual_start", True), ("logon_type", 2),
                         ("account_sid", "S-1-5-21-1-2-3-9999"), ("account_sid", r"TESTHOST\operator")):
            with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, "effective_policy"):
                self.check(candidate, evidence={**facts, "registered_effective": {**effective, key: bad}},
                           now=DISPATCH)
        with self.assertRaisesRegex(ValueError, "effective_policy"):
            self.check(candidate, evidence={**facts, "registered_effective": {}}, now=DISPATCH)

    def test_matching_native_xml_sid_does_not_replace_independent_com_sid_readback(self):
        candidate = {"step": "stop_task", **self.registered_task}
        facts = {**self.evidence, "registered_task": self.registered_task}
        # Windows can return a short username via COM. A machine-qualified SID lookup
        # must actually succeed. A literal name or XML by itself is not evidence.
        self.check(candidate, evidence={**facts, "registered_effective": EFFECTIVE}, now=DISPATCH)
        for value in (None, "", "synthetic-operator", r"SYNTHETIC-HOST\synthetic-operator"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "effective_policy"):
                self.check(candidate, evidence={**facts, "registered_effective":
                           {**EFFECTIVE, "account_sid": value}}, now=DISPATCH)


    def test_native_shape_rejects_unknown_fields_even_if_rebound(self):
        effective = EFFECTIVE
        for raw in (
            NATIVE_XML.replace(b'</Settings>', b'<RestartOnFailure/><WakeToRun>true</WakeToRun></Settings>'),
            NATIVE_XML.replace(b'</Settings>', b'<StartWhenAvailable>true</StartWhenAvailable></Settings>'),
            NATIVE_XML.replace(b'</Principal>', b'<RunLevel>HighestAvailable</RunLevel></Principal>'),
            NATIVE_XML.replace(b'</Exec>', b'<WorkingDirectory>C:/other</WorkingDirectory></Exec>'),
            NATIVE_XML.replace(b'</Exec>', b'</Exec><Exec/>'),
            NATIVE_XML.replace(b'</TimeTrigger>', b'<Repetition/></TimeTrigger>'),
            NATIVE_XML.replace(b'10:00:00+09:00', b'10:00:00Z'),
            NATIVE_XML.replace(b'<URI>', b'<URI injected="true">'),
            NATIVE_XML.replace(b'</RegistrationInfo>', b'<URI>duplicate</URI></RegistrationInfo>'),
        ):
            target = {**self.registered_task, "definition_sha256": gate.task_digest(raw)}
            self.plan["registered_task_sha256"] = target["definition_sha256"]
            facts = {**self.evidence, "registered_task": target, "registered_effective": effective}
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "task_"):
                self.check({"step": "stop_task", **target}, evidence=facts, now=DISPATCH, task_xml=raw)

    def test_dispatch_rejects_missing_or_wrong_resolved_start(self):
        dispatch = {"step": "create_dispatch", "repository": gate.REPO, "title": "Issue #338 PoC dispatch",
                    "body": "task: summarize-fixture-v1", "labels": [gate.LABEL]}
        facts = {
            **self.evidence, "registered_task": self.registered_task,
            "registered_effective": EFFECTIVE,
            "receiver": {"task_started_at": START, "last_poll_at": START, "outcome": "no_candidate"},
            "dispatch_absent": True, "task_running": True,
        }
        for next_start in (None, "2026-12-07T10:00:00Z"):
            with self.assertRaisesRegex(ValueError, "resolved_start"):
                self.check(dispatch, now=DISPATCH, evidence={**facts, "registered_next_run_at": next_start})


if __name__ == "__main__":
    unittest.main()
