"""Read-only binding check for the approved #338 operation and fresh readbacks.

The operator reads effective values from the registered COM definition, independently
of its XML. Resolve a bare local account through the exact host's NTAccount to SID
or use the SID returned by COM directly; a lookup failure is not a readback.
Capture NextRunTime from Scheduler before the one-shot trigger; do not substitute XML.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import re
import xml.etree.ElementTree as ET

if __package__ in (None, ""):
    from issue_dispatch_poc import _reject_duplicate_keys, _utc
else:
    from .issue_dispatch_poc import _reject_duplicate_keys, _utc


REPO = "oimus1976/agent-dispatch-inbox"
LABEL = "dispatch-poc"
AUTHOR_ID = 22843471
TASK = r"\agent-controller issue-338 PoC"
FIXTURE_SHA = "ca27899fbb1e5a1df7bb03d0a1ebc7e54db3a8f69238ad0c7d006a955f61c0ee"
TASK_NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
PREPARE = ("create_repo", "create_label", "probe_author", "stage_inputs", "register_task")
TASK_STEPS = ("register_task", "create_dispatch", "stop_task", "unregister_task")


def _read_json(raw: bytes) -> dict:
    value = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _equal(left: object, right: object) -> bool:
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def task_digest(raw: bytes) -> str:
    xml = ET.fromstring(raw)
    for node in xml.iter():
        if len(node) and node.text is not None and not node.text.strip():
            node.text = None
        if node.tail is not None and not node.tail.strip():
            node.tail = None
    return sha256(ET.canonicalize(ET.tostring(xml, encoding="unicode"), strip_text=False).encode()).hexdigest()


def _check_task(
    raw: bytes, plan: dict, armed: datetime, expires: datetime, *, registered: bool = False,
) -> None:
    key = "registered_task_sha256" if registered else "task_sha256"
    if task_digest(raw) != plan[key]:
        raise ValueError("task_definition_mismatch")
    xml = ET.fromstring(raw)
    triggers = xml.findall("t:Triggers/*", TASK_NS)
    actions = xml.findall("t:Actions/*", TASK_NS)
    principals = xml.findall("t:Principals/*", TASK_NS)
    if len(triggers) != 1 or len(actions) != 1 or len(principals) != 1:
        raise ValueError("task_not_single_action_trigger_principal")
    trigger, action, principal = triggers[0], actions[0], principals[0]
    ns = "{" + TASK_NS["t"] + "}"
    if (
        trigger.tag != ns + "TimeTrigger"
        or action.tag != ns + "Exec"
        or principal.tag != ns + "Principal"
        or trigger.find("t:Repetition", TASK_NS) is not None
        or trigger.findtext("t:RandomDelay", namespaces=TASK_NS) not in (None, "PT0S")
        or trigger.findtext("t:Enabled", namespaces=TASK_NS) not in (None, "true")
        or _utc(trigger.findtext("t:StartBoundary", namespaces=TASK_NS)) != armed
        or _utc(trigger.findtext("t:EndBoundary", namespaces=TASK_NS)) != expires
    ):
        raise ValueError("task_trigger_not_bounded")

    _check_task_shape(xml, registered=registered)
    expected = {
        "t:Actions/t:Exec/t:Command": plan["pythonw"],
        "t:Actions/t:Exec/t:Arguments": (
            f'"{plan["script"]}" --config "{PureWindowsPath(plan["state_root"]) / "config.json"}" '
            f'--live --poll-until-terminal --log-file "{PureWindowsPath(plan["state_root"]) / "poll.log"}"'
        ),
        "t:Principals/t:Principal/t:UserId": plan["principal"],
        "t:Principals/t:Principal/t:LogonType": "InteractiveToken",
        "t:Principals/t:Principal/t:RunLevel": "LeastPrivilege",
        "t:Settings/t:MultipleInstancesPolicy": "IgnoreNew",
        "t:Settings/t:StartWhenAvailable": "false",
        "t:Settings/t:AllowStartOnDemand": "false",
        "t:Settings/t:ExecutionTimeLimit": "PT2H10M",
    }
    # Only the two demonstrated fail-closed defaults may be absent from persisted XML.
    omittable = {
        "t:Principals/t:Principal/t:RunLevel",
        "t:Settings/t:StartWhenAvailable",
    } if registered else set()
    if (
        xml.find("t:Settings/t:RestartOnFailure", TASK_NS) is not None
        or any(xml.findtext(key, namespaces=TASK_NS) != value
               and not (key in omittable and xml.find(key, TASK_NS) is None)
               for key, value in expected.items())
    ):
        raise ValueError("task_policy_mismatch")


def _check_task_shape(xml: ET.Element, *, registered: bool) -> None:
    """Reject unreviewed fields in either Scheduler representation."""
    prefix = "{" + TASK_NS["t"] + "}"

    def children(node: ET.Element, required: set[str], optional: set[str] = frozenset()):
        nodes = {}
        for item in node:
            name = item.tag.removeprefix(prefix)
            if item.tag != prefix + name or name in nodes or name not in required | optional:
                raise ValueError("task_native_shape_mismatch")
            nodes[name] = item
        if not required <= nodes.keys():
            raise ValueError("task_native_shape_mismatch")
        return nodes

    def branch(node: ET.Element, required: set[str], optional: set[str] = frozenset(),
               attrs: dict | None = None):
        if node.attrib != (attrs or {}) or (node.text or "").strip():
            raise ValueError("task_native_shape_mismatch")
        return children(node, required, optional)

    def leaf(node: ET.Element, expected: str | None = None):
        if node.attrib or len(node) or node.text is None or (expected is not None and node.text != expected):
            raise ValueError("task_native_shape_mismatch")

    if xml.tag != prefix + "Task":
        raise ValueError("task_native_shape_mismatch")
    mandatory = {"Principals", "Settings", "Triggers", "Actions"}
    if registered:
        root = branch(xml, mandatory | {"RegistrationInfo"}, attrs={"version": "1.2"})
        leaf(branch(root["RegistrationInfo"], {"URI"})["URI"], TASK)
    else:
        root = branch(xml, mandatory, {"RegistrationInfo"},
                      attrs={"version": "1.2"} if "version" in xml.attrib else {})
        if "RegistrationInfo" in root:
            branch(root["RegistrationInfo"], set())
    principal = branch(root["Principals"], {"Principal"})["Principal"]
    for item in branch(principal, {"UserId", "LogonType"}, {"RunLevel"},
                       {"id": "Author"} if registered else {}).values():
        leaf(item)
    trigger = branch(root["Triggers"], {"TimeTrigger"})["TimeTrigger"]
    for item in branch(trigger, {"StartBoundary", "EndBoundary"}, {"Enabled", "RandomDelay"}).values():
        leaf(item)
    action = branch(root["Actions"], {"Exec"}, attrs={"Context": "Author"} if registered else {})["Exec"]
    for item in branch(action, {"Command", "Arguments"}).values():
        leaf(item)
    safe_authored_defaults = {
        "AllowHardTerminate": "true", "RunOnlyIfNetworkAvailable": "false", "Enabled": "true",
        "Hidden": "false", "RunOnlyIfIdle": "false", "WakeToRun": "false", "Priority": "7",
    }
    properties = branch(
        root["Settings"],
        {"AllowStartOnDemand", "ExecutionTimeLimit", "MultipleInstancesPolicy"},
        {"DisallowStartIfOnBatteries", "StopIfGoingOnBatteries", "IdleSettings", "StartWhenAvailable"}
        | (set() if registered else safe_authored_defaults.keys()),
    )
    if "IdleSettings" in properties:
        idle = branch(properties.pop("IdleSettings"),
                      {"Duration", "WaitTimeout", "StopOnIdleEnd", "RestartOnIdle"})
        for name, expected in {"Duration": "PT10M", "WaitTimeout": "PT1H",
                               "StopOnIdleEnd": "true", "RestartOnIdle": "false"}.items():
            leaf(idle[name], expected)
    for name, item in properties.items():
        leaf(item, "false" if name in {"DisallowStartIfOnBatteries", "StopIfGoingOnBatteries"}
             else safe_authored_defaults.get(name))


def check(
    plan_bytes: bytes,
    approved_sha256: str,
    candidate: dict,
    evidence: dict,
    *,
    now: datetime,
    operation: bytes,
    task_xml: bytes | None = None,
) -> str:
    """Raise on a mismatch. Evidence must come from the operator's fresh reads."""
    digest = sha256(plan_bytes).hexdigest()
    if digest != approved_sha256 or evidence.get("plan_sha256") != digest:
        raise ValueError("plan_binding_mismatch")
    if not timedelta(0) <= now - _utc(evidence.get("observed_at")) <= timedelta(seconds=60):
        raise ValueError("stale_or_future_readback")
    plan = _read_json(plan_bytes)
    armed, expires = _utc(plan["armed_at"]), _utc(plan["expires_at"])
    if (
        not re.fullmatch(r"[0-9a-f]{40}", plan["source_sha"])
        or not re.fullmatch(r"[0-9a-f]{64}", plan["config_sha256"])
        or not re.fullmatch(r"[0-9a-f]{64}", plan["task_sha256"])
        or not re.fullmatch(r"[0-9a-f]{64}", plan.get("registered_task_sha256", ""))
        or not re.fullmatch(r"S-1-5-(?:[0-9]+-)+[0-9]+", plan.get("principal", ""))
        or expires - armed != timedelta(hours=2)
        or any(not PureWindowsPath(plan[key]).is_absolute() or re.search(r'["\r\n]', plan[key])
               for key in ("script", "state_root", "pythonw"))
        or PureWindowsPath(plan["script"]).name != "issue_dispatch_poc.py"
        or PureWindowsPath(plan["pythonw"]).name.lower() != "pythonw.exe"
        or not _equal(evidence.get("source"), {"sha": plan["source_sha"], "clean": True})
    ):
        raise ValueError("source_or_plan_mismatch")
    step = candidate.get("step")
    repo = {"repository": REPO}
    input_task = {"task": TASK, "definition_sha256": plan["task_sha256"]}
    target_task = {"task": TASK, "definition_sha256": plan["registered_task_sha256"]}
    expected_candidates = {
        "create_repo": {**repo, "private": True},
        "create_label": {**repo, "label": LABEL},
        "probe_author": {
            **repo, "title": "Issue #338 author check", "body": "Issue #338 author check.", "labels": [],
        },
        "stage_inputs": {
            "state_root": plan["state_root"], "config_sha256": plan["config_sha256"], "fixture_sha256": FIXTURE_SHA,
        },
        "register_task": input_task,
        "create_dispatch": {
            **repo, "title": "Issue #338 PoC dispatch", "body": "task: summarize-fixture-v1", "labels": [LABEL],
        },
        "stop_task": target_task,
        "unregister_task": target_task,
    }
    if not isinstance(step, str) or step not in expected_candidates:
        raise ValueError("unknown_step")
    if not _equal(candidate, {"step": step, **expected_candidates[step]}):
        raise ValueError("target_mismatch")
    operation_sha = sha256(operation).hexdigest()
    if not operation or plan["operations"].get(step) != operation_sha:
        raise ValueError("operation_artifact_mismatch")
    if step in PREPARE and not armed - timedelta(hours=1) <= now < armed:
        raise ValueError("outside_prepare_window")
    if step == "create_dispatch" and not armed < now < expires:
        raise ValueError("outside_dispatch_window")

    private_repo = {**repo, "private": True, "issues_enabled": True}
    intake = {"private_repo": private_repo, "label": LABEL}
    identity = {**intake, "probe_author": {"type": "User", "id": AUTHOR_ID}}
    requirements = {
        "create_repo": {"repo_absent": True},
        "create_label": {"private_repo": private_repo, "label_absent": True},
        "probe_author": {**intake, "probe_absent": True},
        "stage_inputs": {**identity, "inputs_absent": True},
    }
    intake_ready = {
        **identity,
        "inputs": expected_candidates["stage_inputs"],
        "preflight": {
            "outcome": "preflight_ok",
            "checks": {"repo": "repo_private", "fixture": "fixture_ok", "auth": "auth_ok", "capacity": "capacity_ok"},
        },
        "consumed_absent": True,
    }
    requirements["register_task"] = {**intake_ready, "task_absent": True, "principal": plan["principal"]}
    requirements["create_dispatch"] = {
        **intake_ready, "registered_task": target_task, "dispatch_absent": True, "task_running": True,
    }
    requirements["stop_task"] = {"registered_task": target_task}
    requirements["unregister_task"] = {"registered_task": target_task, "task_stopped": True}
    if any(not _equal(evidence.get(key), value) for key, value in requirements[step].items()):
        raise ValueError("missing_or_mismatched_prior_evidence")
    if step in TASK_STEPS and step != "register_task":
        if not _equal(evidence.get("registered_effective"), {
            "account_sid": plan["principal"], "logon_type": 3, "run_level": 0,
            "manual_start": False, "start_when_available": False, "trigger_enabled": True,
        }):
            raise ValueError("task_effective_policy_unverified")
    if step == "create_dispatch":
        next_run = evidence.get("registered_next_run_at")
        if not isinstance(next_run, str) or _utc(next_run) != armed:
            raise ValueError("task_resolved_start_unverified")
        receiver = evidence["receiver"]
        started_at = _utc(receiver["task_started_at"])
        last_poll = _utc(receiver["last_poll_at"])
        if (
            receiver.get("outcome") != "no_candidate"
            or not armed <= started_at <= last_poll <= now
            or now - last_poll > timedelta(seconds=60)
        ):
            raise ValueError("receiver_not_ready")
    if step in TASK_STEPS:
        if task_xml is None:
            raise ValueError("missing_task_definition")
        _check_task(task_xml, plan, armed, expires, registered=step != "register_task")
    return operation_sha


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--approved-sha256", required=True)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--operation", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--task-xml", type=Path)
    args = parser.parse_args()
    try:
        operation_sha = check(
            args.plan.read_bytes(),
            args.approved_sha256,
            _read_json(args.candidate.read_bytes()),
            _read_json(args.evidence.read_bytes()),
            now=datetime.now(timezone.utc),
            operation=args.operation.read_bytes(),
            task_xml=args.task_xml.read_bytes() if args.task_xml else None,
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        print(json.dumps({"outcome": "BLOCKED", "reason": str(exc)}))
        return 1
    print(json.dumps({"outcome": "PASS_TO_OPERATOR", "operation_sha256": operation_sha}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
