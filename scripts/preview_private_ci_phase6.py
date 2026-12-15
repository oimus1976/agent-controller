"""Read-only preview of a Phase 6 plan. Never emits executable commands or grants authority."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from agent_controller.private_ci_phase6_contract import (
    build_phase6_cleanup_plan,
    phase6_cleanup_plan_bytes,
)

MAX_INPUT = 1024 * 1024


def preview(path: Path, evidence_sha256: str, repository: str, pr: int, head: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
        raise ValueError("invalid evidence digest")
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("invalid target head")
    if not path.is_file() or path.is_symlink():
        raise ValueError("input must be a regular evidence file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT or hashlib.sha256(raw).hexdigest() != evidence_sha256:
        raise ValueError("Phase 5 evidence bytes do not match the caller's digest")
    plan = build_phase6_cleanup_plan(raw)
    binding = plan.binding
    if (binding.repository, binding.pull_request_number, binding.target_sha) != (
        repository, pr, head
    ):
        raise ValueError("Phase 5 evidence does not match the expected PR and HEAD")
    return {
        "status": "PREVIEW_ONLY",
        "authority_granted": False,
        "repository": repository,
        "pr": pr,
        "head": head,
        "phase5_evidence_sha256": evidence_sha256,
        "phase6_plan_sha256": hashlib.sha256(phase6_cleanup_plan_bytes(plan)).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase5-evidence", required=True, type=Path)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(preview(args.phase5_evidence, args.evidence_sha256, args.repo, args.pr, args.head)))
    except (OSError, ValueError, TypeError):
        print('{"status":"BLOCKED","authority_granted":false}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
