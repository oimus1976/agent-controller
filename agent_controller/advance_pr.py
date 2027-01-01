"""Read-only verdict on a Draft PR's exact head. Nothing here writes to GitHub."""
import re
from typing import Any, Mapping

from .inspector import evaluate_scope, get_pr_details, inspect_pr
from .review_evidence import canonical_review_from_mapping
from .scope_evidence import normalize_github_scope_files


def _repo_full_name(repo_data: Any) -> str | None:
    if not isinstance(repo_data, Mapping):
        return None
    full_name = repo_data.get("full_name")
    return full_name if isinstance(full_name, str) and full_name else None


def _default_branch(repo_data: Any) -> str | None:
    if not isinstance(repo_data, Mapping):
        return None
    branch = repo_data.get("default_branch")
    return branch if isinstance(branch, str) and branch else None


def _validate_safe_pr_snapshot(
    pr_data: Any,
    expected_head_sha: str,
    expected_repo: str,
) -> str | None:
    if not isinstance(pr_data, Mapping):
        return "PR_SNAPSHOT_MALFORMED"
    head = pr_data.get("head")
    base = pr_data.get("base")
    if not isinstance(head, Mapping) or not isinstance(base, Mapping):
        return "PR_SNAPSHOT_MALFORMED"

    head_sha = head.get("sha")
    head_ref = head.get("ref")
    base_ref = base.get("ref")
    head_repo = _repo_full_name(head.get("repo"))
    base_repo_data = base.get("repo")
    base_repo = _repo_full_name(base_repo_data)
    default_branch = _default_branch(base_repo_data)
    draft = pr_data.get("draft")
    merged = pr_data.get("merged")
    state = pr_data.get("state")

    if (
        not isinstance(head_sha, str)
        or not isinstance(head_ref, str)
        or not head_ref
        or not isinstance(base_ref, str)
        or not base_ref
        or head_repo is None
        or base_repo is None
        or default_branch is None
        or not isinstance(draft, bool)
        or not isinstance(merged, bool)
        or not isinstance(state, str)
    ):
        return "PR_SNAPSHOT_MALFORMED"
    if head_sha != expected_head_sha:
        return "STALE_HEAD_SHA"
    if merged or state == "closed":
        return "PR_CLOSED_OR_MERGED"
    if state != "open":
        return "PR_STATE_NOT_OPEN"
    if draft is not True:
        return "PR_NOT_DRAFT"
    if head_repo != expected_repo or base_repo != expected_repo:
        return "UNSAFE_IMPLEMENTATION_REPOSITORY"
    if head_ref in {base_ref, default_branch}:
        return "UNSAFE_IMPLEMENTATION_BRANCH"
    return None


def _safe_scope_status(
    inspection: Mapping[str, Any], scope_policy: Mapping[str, Any]
) -> str:
    files = inspection.get("files")
    changed_files = inspection.get("changed_files")
    if not isinstance(files, list):
        return "MALFORMED"
    if (
        isinstance(changed_files, bool)
        or not isinstance(changed_files, int)
        or changed_files < 0
        or changed_files != len(files)
    ):
        return "MALFORMED"
    normalized = normalize_github_scope_files(files)
    if normalized is None:
        return "MALFORMED"
    return evaluate_scope(normalized, dict(scope_policy))


def advance_pr_once(*, owner, repo, pr_number, scope_policy=None):
    full_repo = f"{owner}/{repo}"
    result = {"repo": full_repo, "pr": pr_number,
              "pr_url": f"https://github.com/{full_repo}/pull/{pr_number}",
              "head_sha": None, "actions_ci_status": None, "review_verdict": None}

    def finish(state, reason, action):
        return dict(result, state=state, reason=reason, next_action=action)

    scope_policy = scope_policy or {}
    try:
        inspection = inspect_pr(owner, repo, pr_number, scope_policy=scope_policy)
        head = inspection["head_sha"]
        result["head_sha"] = head
        if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head):
            raise ValueError("HEAD_SHA_MALFORMED")
        pr = get_pr_details(owner, repo, pr_number)
        error = _validate_safe_pr_snapshot(pr, head, full_repo)
        if error:
            if error == "STALE_HEAD_SHA":
                result["head_sha"] = pr["head"]["sha"]
            return finish("STOP_HEAD_CHANGED" if error == "STALE_HEAD_SHA" else "STOP_TARGET",
                          error, "Rerun advance-pr against the current open Draft PR.")
    except Exception:
        return finish("STOP_EVIDENCE", "EVIDENCE_FETCH_FAILED", "Rerun advance-pr after GitHub evidence is readable.")

    canonical = canonical_review_from_mapping(inspection.get("canonical_review_evidence"),
                                              repo=full_repo, pr=pr_number, head_sha=head)
    if canonical is None or not canonical.collection_complete:
        return finish("STOP_REVIEW_EVIDENCE", "REVIEW_EVIDENCE_UNAVAILABLE", "Rerun advance-pr after complete review evidence is available.")
    result["review_verdict"] = canonical.verdict
    ci = result["actions_ci_status"] = inspection.get("actions_ci_status")
    if ci in {"PENDING", "MISSING"}:
        return finish("WAIT_CI", "EXACT_HEAD_CI_NOT_PASS", "Rerun advance-pr when this head's CI completes.")
    if ci != "PASS":
        return finish("STOP_CI", "EXACT_HEAD_CI_NOT_PASS", "Inspect this head's CI failure/unavailable evidence.")
    if _safe_scope_status(inspection, scope_policy) != "SATISFIED":
        return finish("STOP_SCOPE", "SCOPE_NOT_SATISFIED", "Check this PR's changed files against the Issue scope.")
    if canonical.verdict == "CLEAN":
        return finish("HUMAN_GATE_READY", "EXACT_HEAD_CI_AND_REVIEW_CLEAN", f"Apply docs/governance/rules.md section 2 to {result['pr_url']}: mark Ready only if every condition holds; otherwise the human decides.")
    if canonical.verdict in {"PENDING", "UNCERTAIN"}:
        return finish("WAIT_CURRENT_HEAD_REVIEW" if canonical.verdict == "PENDING" else "STOP_REVIEW_EVIDENCE",
                      "CURRENT_HEAD_REVIEW_" + canonical.verdict, "Rerun advance-pr after the current-head review completes.")
    if canonical.verdict == "BLOCKING":
        return finish("STOP_FINDINGS", "CURRENT_HEAD_REVIEW_BLOCKING", "Fix or answer the current-head findings, then get a fresh review.")
    return finish("REQUEST_REVIEW", "CURRENT_HEAD_REVIEW_ABSENT", "Ask a reviewer other than the implementer to review this exact head.")
