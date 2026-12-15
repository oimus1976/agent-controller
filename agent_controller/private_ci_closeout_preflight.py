"""Bounded private-CI closeout orchestration. No host or GitHub adapter is supplied.

A real adapter must use trusted, fresh reads and the existing human-final gate.
The journal must durably and exclusively claim an attempt, including on restart.
This module does not publish authoritative Phase 6/7 evidence or final PASS.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Protocol

from agent_controller.private_ci_phase5_result import parse_phase5_result_bytes
from agent_controller.private_ci_phase6_contract import (
    Phase6CleanupPlan,
    build_phase6_cleanup_plan,
    phase6_cleanup_plan_bytes,
)
from agent_controller.private_ci_phase7_result import (
    ZeroResidualObservation,
    zero_residual_reason_codes,
)


@dataclass(frozen=True, slots=True)
class Preflight:
    exact_binding: bool
    local_complete: bool
    github_complete: bool
    active_jobs: int
    matching_registrations: int
    matching_registration_id: int | None


@dataclass(frozen=True, slots=True)
class CloseoutOutcome:
    status: str
    step: str
    plan_sha256: str


class Journal(Protocol):
    def claim(self, phase5_sha256: str, plan_sha256: str) -> bool: ...
    def record(self, phase5_sha256: str, plan_sha256: str, step: str) -> None: ...


class FileAttemptJournal:
    """Local rehearsal journal, not an approval or a production authority store.

    A stale or incomplete claim deliberately blocks. The directory must already
    exist. A production caller must use an independently protected evidence root.
    """

    def __init__(self, root: Path):
        if not root.is_dir():
            raise ValueError("journal directory missing")
        self.root = root

    def _path(self, upstream: str, plan: str) -> Path:
        if not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in (upstream, plan)):
            raise ValueError("invalid attempt identifier")
        # Key by the upstream result so changes to renderer/plan cannot replay it.
        return self.root / f"{upstream}.attempt"

    def claim(self, phase5_sha256: str, plan_sha256: str) -> bool:
        path = self._path(phase5_sha256, plan_sha256)
        try:
            stream = path.open("x", encoding="ascii")
        except FileExistsError:
            return False
        with stream:
            stream.write(plan_sha256 + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        return True

    def record(self, phase5_sha256: str, plan_sha256: str, step: str) -> None:
        claim = self._path(phase5_sha256, plan_sha256)
        if claim.read_text(encoding="ascii") != plan_sha256 + "\n":
            raise ValueError("attempt journal binding mismatch")
        with claim.with_suffix(".jsonl").open("a", encoding="ascii") as stream:
            stream.write(json.dumps({"plan_sha256": plan_sha256, "step": step}) + "\n")
            stream.flush()
            os.fsync(stream.fileno())


class Adapter(Protocol):
    def observe_preflight(self, plan: Phase6CleanupPlan) -> Preflight: ...
    def preserve_evidence(self, plan: Phase6CleanupPlan) -> dict[str, str]: ...
    def consume_approved_cleanup(self, plan: Phase6CleanupPlan, digest: str) -> bool: ...
    def stop_frozen_runner(self, plan: Phase6CleanupPlan) -> bool: ...
    def deregister_frozen_runner(self, plan: Phase6CleanupPlan) -> bool: ...
    def retire_frozen_generation(self, plan: Phase6CleanupPlan) -> bool: ...
    def observe_residuals(self, plan: Phase6CleanupPlan) -> ZeroResidualObservation: ...


def _safe(pre: Preflight, plan: Phase6CleanupPlan) -> bool:
    if type(pre) is not Preflight or not all(
        x is True for x in (pre.exact_binding, pre.local_complete, pre.github_complete)
    ):
        return False
    if type(pre.active_jobs) is not int or pre.active_jobs != 0:
        return False
    if type(pre.matching_registrations) is not int:
        return False
    return (
        pre.matching_registrations == 0 and pre.matching_registration_id is None
        or pre.matching_registrations == 1
        and type(pre.matching_registration_id) is int
        and pre.matching_registration_id == plan.runner_id
    )


def run_closeout(
    raw: bytes, *, expected_plan_sha256: str, adapter: Adapter, journal: Journal
) -> CloseoutOutcome:
    upstream = parse_phase5_result_bytes(raw)
    plan = build_phase6_cleanup_plan(raw)
    digest = sha256(phase6_cleanup_plan_bytes(plan)).hexdigest()
    upstream_sha = plan.phase5_result_sha256

    if expected_plan_sha256 != digest:
        return CloseoutOutcome("BLOCKED", "plan-binding", digest)

    step = "preflight"
    try:
        pre = adapter.observe_preflight(plan)
        if not _safe(pre, plan):
            return CloseoutOutcome("BLOCKED", step, digest)

        # A claim is written before preservation or any effect. An uncertain
        # write/acknowledgment cannot cause the same attempt to run again.
        step = "exclusive-attempt"
        if journal.claim(upstream_sha, digest) is not True:
            return CloseoutOutcome("BLOCKED", step, digest)

        step = "preserve-and-verify"
        journal.record(upstream_sha, digest, step)
        expected = {
            "runner_stdout": upstream.runner_stdout_sha256,
            "runner_stderr": upstream.runner_stderr_sha256,
            "probe_stdout": upstream.security_probe_stdout_sha256,
            "probe_stderr": upstream.security_probe_stderr_sha256,
            "probe_result": upstream.security_probe_result_sha256,
        }
        if adapter.preserve_evidence(plan) != expected:
            return CloseoutOutcome("STOPPED", step, digest)

        step = "approval"
        journal.record(upstream_sha, digest, step)
        if adapter.consume_approved_cleanup(plan, digest) is not True:
            return CloseoutOutcome("STOPPED", step, digest)

        # No mutation if the trusted target or job changed since preflight.
        step = "recheck"
        journal.record(upstream_sha, digest, step)
        fresh = adapter.observe_preflight(plan)
        if not _safe(fresh, plan):
            return CloseoutOutcome("STOPPED", step, digest)

        operations = [("stop-frozen-runner", adapter.stop_frozen_runner)]
        if fresh.matching_registrations == 1:
            operations.append(("deregister-exact-runner", adapter.deregister_frozen_runner))
        for step, operation in operations:
            journal.record(upstream_sha, digest, step)
            if operation(plan) is not True:
                return CloseoutOutcome("STOPPED", step, digest)

        step = "confirm-deregistered"
        journal.record(upstream_sha, digest, step)
        detached = adapter.observe_preflight(plan)
        if not _safe(detached, plan) or detached.matching_registrations != 0:
            return CloseoutOutcome("STOPPED", step, digest)

        step = "retire-exact-generation"
        journal.record(upstream_sha, digest, step)
        if adapter.retire_frozen_generation(plan) is not True:
            return CloseoutOutcome("STOPPED", step, digest)

        step = "zero-residual-readback"
        journal.record(upstream_sha, digest, step)
        if zero_residual_reason_codes(adapter.observe_residuals(plan)):
            return CloseoutOutcome("STOPPED", step, digest)
        step = "readback-validated"
        journal.record(upstream_sha, digest, step)
        return CloseoutOutcome("READBACK_VALIDATED_NOT_PUBLISHED", step, digest)
    except (OSError, TimeoutError, RuntimeError, ValueError):
        return CloseoutOutcome("STOPPED", step, digest)
