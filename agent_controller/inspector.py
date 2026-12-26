import fnmatch
import json
import math
import os
import re
import urllib.error
import urllib.request

from .review_evidence import (
    CANONICAL_REVIEW_SCHEMA,
    CanonicalReviewEvidence,
    ProviderReviewEvidence,
    REQUIRED_GITHUB_SURFACES,
    ReviewSurfaceStatus,
    canonical_review_from_mapping,
)


DEFAULT_GITHUB_REQUEST_TIMEOUT_SECONDS = 30.0
_CODEX_BOT_LOGINS = {
    "chatgpt-codex-connector[bot]",
    "chatgpt-codex-connector",
}


def _is_codex_login(value):
    return isinstance(value, str) and value in _CODEX_BOT_LOGINS


def _mentions_head(body, head_sha):
    return bool(
        head_sha
        and isinstance(body, str)
        and (head_sha in body or head_sha[:10] in body)
    )


def _validated_request_timeout(timeout=DEFAULT_GITHUB_REQUEST_TIMEOUT_SECONDS):
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("GitHub request timeout must be a finite positive number")
    timeout = float(timeout)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("GitHub request timeout must be a finite positive number")
    return timeout


def _github_api_request_paginated(url, headers=None, timeout=DEFAULT_GITHUB_REQUEST_TIMEOUT_SECONDS):
    """Make a paginated request to the GitHub API with a finite per-request timeout."""
    request_timeout = _validated_request_timeout(timeout)
    results = []
    current_url = url

    while current_url:
        req = urllib.request.Request(current_url)
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept", "application/vnd.github.v3+json")
        if headers:
            for k, v in headers.items():
                req.add_header(k, v)

        try:
            with urllib.request.urlopen(req, timeout=request_timeout) as response:
                data = json.loads(response.read().decode())
                if isinstance(data, list):
                    results.extend(data)
                else:
                    return data  # Not a paginated list

                link_header = response.headers.get("Link")
                current_url = None
                if link_header:
                    links = link_header.split(",")
                    for link in links:
                        parts = link.split(";")
                        if len(parts) == 2 and 'rel="next"' in parts[1]:
                            current_url = parts[0].strip("<> ")
                            break
        except urllib.error.HTTPError as e:
            raise Exception(
                f"GitHub API Error: {e.code} {e.reason} for URL {current_url or url}"
            )

    return results


def _github_api_request(url, timeout=DEFAULT_GITHUB_REQUEST_TIMEOUT_SECONDS):
    """Make a request to the GitHub API."""
    return _github_api_request_paginated(url, timeout=timeout)


def _github_graphql_request(
    query, variables=None, timeout=DEFAULT_GITHUB_REQUEST_TIMEOUT_SECONDS
):
    """Make a request to the GitHub GraphQL API with a finite timeout."""
    request_timeout = _validated_request_timeout(timeout)
    url = "https://api.github.com/graphql"
    req = urllib.request.Request(url, method="POST")
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")

    data = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    try:
        with urllib.request.urlopen(req, data=data, timeout=request_timeout) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        raise Exception(f"GitHub GraphQL API Error: {e.code} {e.reason}")


def _require_complete_graphql_response(response):
    if not isinstance(response, dict):
        raise Exception("GraphQL response structure unexpected: response is not an object")
    if response.get("errors"):
        raise Exception("GraphQL response contains top-level errors")
    return response


def get_pr_review_threads_graphql(owner, repo, pr_number):
    query = """
    query($owner: String!, $repo: String!, $pr: Int!, $cursor: String) {
      repository(owner: $owner, name: $repo) {
        pullRequest(number: $pr) {
          reviewThreads(first: 100, after: $cursor) {
            pageInfo { hasNextPage, endCursor }
            nodes {
              id
              isResolved
              comments(first: 100) {
                pageInfo { hasNextPage, endCursor }
                nodes {
                  author { login }
                  originalCommit { oid }
                  pullRequestReview { databaseId }
                  body
                }
              }
            }
          }
        }
      }
    }
    """

    comment_query = """
    query($threadId: ID!, $cursor: String) {
      node(id: $threadId) {
        ... on PullRequestReviewThread {
          comments(first: 100, after: $cursor) {
            pageInfo { hasNextPage, endCursor }
            nodes {
              author { login }
              originalCommit { oid }
              pullRequestReview { databaseId }
              body
            }
          }
        }
      }
    }
    """

    all_threads = []
    has_next_thread = True
    thread_cursor = None

    while has_next_thread:
        variables = {
            "owner": owner,
            "repo": repo,
            "pr": pr_number,
            "cursor": thread_cursor,
        }
        response = _require_complete_graphql_response(
            _github_graphql_request(query, variables)
        )

        try:
            threads_data = response["data"]["repository"]["pullRequest"]["reviewThreads"]
            nodes = threads_data["nodes"]
            for thread in nodes:
                has_next_comment = thread["comments"]["pageInfo"]["hasNextPage"]
                comment_cursor = thread["comments"]["pageInfo"]["endCursor"]

                while has_next_comment:
                    c_vars = {"threadId": thread["id"], "cursor": comment_cursor}
                    c_resp = _require_complete_graphql_response(
                        _github_graphql_request(comment_query, c_vars)
                    )
                    c_data = c_resp["data"]["node"]["comments"]
                    thread["comments"]["nodes"].extend(c_data["nodes"])
                    has_next_comment = c_data["pageInfo"]["hasNextPage"]
                    comment_cursor = c_data["pageInfo"]["endCursor"]

                all_threads.append(thread)

            has_next_thread = threads_data["pageInfo"]["hasNextPage"]
            thread_cursor = threads_data["pageInfo"]["endCursor"]
        except (KeyError, TypeError) as e:
            raise Exception("GraphQL response structure unexpected: " + str(e))

    return all_threads


def get_pr_details(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"
    return _github_api_request(url)


def get_pr_files(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/files?per_page=100"
    return _github_api_request_paginated(url)


def get_pr_reviews(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/reviews?per_page=100"
    return _github_api_request(url)


def get_pr_review_comments(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/comments?per_page=100"
    return _github_api_request_paginated(
        url, headers={"Accept": "application/vnd.github.squirrel-girl-preview+json"}
    )


def get_pr_issue_comments(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments?per_page=100"
    return _github_api_request_paginated(
        url, headers={"Accept": "application/vnd.github.squirrel-girl-preview+json"}
    )


def get_pr_commits(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/commits"
    return _github_api_request(url)


def get_issue_comment_reactions(owner, repo, comment_id):
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/comments/{comment_id}/reactions?per_page=100"
    return _github_api_request_paginated(
        url, headers={"Accept": "application/vnd.github.squirrel-girl-preview+json"}
    )


def get_actions_runs(owner, repo, ref):
    url = (
        f"https://api.github.com/repos/{owner}/{repo}/actions/runs"
        f"?head_sha={ref}&event=pull_request&per_page=100"
    )
    return _github_api_request(url)


def evaluate_actions_ci(actions_response, expected_head_sha):
    """Return PASS/FAIL/PENDING/MISSING/UNAVAILABLE for exact-head PR Actions runs."""
    if not isinstance(actions_response, dict):
        return "UNAVAILABLE"

    runs = actions_response.get("workflow_runs")
    total_count = actions_response.get("total_count")
    if not isinstance(runs, list) or not isinstance(total_count, int) or total_count < 0:
        return "UNAVAILABLE"
    if total_count != len(runs):
        return "UNAVAILABLE"
    if not runs:
        return "MISSING"

    saw_pending = False
    saw_failure = False
    for run in runs:
        if not isinstance(run, dict):
            return "UNAVAILABLE"
        if run.get("head_sha") != expected_head_sha or run.get("event") != "pull_request":
            return "UNAVAILABLE"

        status = run.get("status")
        if not isinstance(status, str):
            return "UNAVAILABLE"
        if status != "completed":
            saw_pending = True
            continue

        conclusion = run.get("conclusion")
        if conclusion != "success":
            saw_failure = True

    if saw_failure:
        return "FAIL"
    if saw_pending:
        return "PENDING"
    return "PASS"


def evaluate_scope(files, policy):
    if not policy or (
        policy.get("allowed_paths") is None
        and policy.get("denied_paths") is None
        and not policy.get("allow_docs_only")
    ):
        return "UNKNOWN"

    if not files:
        return "UNKNOWN"

    allowed_paths = policy.get("allowed_paths") or []
    denied_paths = policy.get("denied_paths") or []
    allow_docs_only = policy.get("allow_docs_only", False)

    docs_extensions = [".md", ".txt", ".json", ".yml", ".yaml", ".ini", ".cfg", ".toml"]
    has_non_doc_change = False

    for f in files:
        filename = f.get("filename", "")

        for pattern in denied_paths:
            if fnmatch.fnmatch(filename, pattern):
                return "VIOLATION"

        if allowed_paths:
            matched = False
            for pattern in allowed_paths:
                if fnmatch.fnmatch(filename, pattern):
                    matched = True
                    break
            if not matched:
                return "VIOLATION"

        if f.get("changes", 0) > 0:
            _, ext = os.path.splitext(filename)
            if ext.lower() not in docs_extensions:
                has_non_doc_change = True

    if not allowed_paths and not allow_docs_only and not has_non_doc_change:
        return "VIOLATION"

    return "SATISFIED"


def _surface_status(surface, error=None):
    return ReviewSurfaceStatus(
        surface=surface,
        status="UNAVAILABLE" if error else "COMPLETE",
        pagination_exhausted=error is None,
        error=str(error) if error else None,
    )


_CODEX_SUMMARY_MARKER = "<!-- codex-pull-request-review-summary -->"
_CODEX_STATE_PREFIX = "<!-- codex-review-state:"
_CODEX_STATE_KEYS = {"commit_sha", "status", "has_any_findings", "has_unresolved_findings"}


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _codex_summary_state(body, head_sha):
    """Read only the versioned top-level connector summary, never its prose."""
    if body.count(_CODEX_SUMMARY_MARKER) != 1 or body.count(_CODEX_STATE_PREFIX) != 1:
        raise ValueError("ambiguous summary")
    first, _, rest = body.lstrip().partition("\n")
    line = rest.splitlines()[0] if rest.splitlines() else ""
    marker = re.fullmatch(r"<!-- codex-review-state:v1 (.+) -->", line)
    if first.rstrip() != _CODEX_SUMMARY_MARKER or marker is None or len(line) > 8192:
        raise ValueError("unknown summary format")
    data = json.loads(marker[1], object_pairs_hook=_unique_json_object)
    if not isinstance(data, dict) or data.keys() != {"code_review", "security_review"}:
        raise ValueError("unknown review lanes")
    for lane in data.values():
        if not isinstance(lane, dict) or lane.keys() != _CODEX_STATE_KEYS:
            raise ValueError("malformed review lane")
        sha, status = lane["commit_sha"], lane["status"]
        any_findings, unresolved = lane["has_any_findings"], lane["has_unresolved_findings"]
        if all(value is None for value in lane.values()):
            continue
        if not isinstance(sha, str) or re.fullmatch(r"[0-9a-f]{40}", sha) is None:
            raise ValueError("invalid review SHA")
        if not isinstance(status, str) or not status:
            raise ValueError("invalid review status")
        if any(value is not None and type(value) is not bool for value in (any_findings, unresolved)):
            raise ValueError("invalid finding flags")
        if unresolved is True and any_findings is False:
            raise ValueError("inconsistent finding flags")
        if status == "completed" and any(type(value) is not bool for value in (any_findings, unresolved)):
            raise ValueError("missing completed finding flags")
    if not isinstance(head_sha, str) or re.fullmatch(r"[0-9a-f]{40}", head_sha) is None:
        raise ValueError("invalid current HEAD")
    code, security = data["code_review"], data["security_review"]
    current = [lane for lane in data.values() if lane["commit_sha"] == head_sha]
    if any(lane["has_unresolved_findings"] is True for lane in current):
        return "BLOCKING"
    if len(current) == 0:
        return "ABSENT"
    if code["commit_sha"] == head_sha and code["status"] == "completed" and (
        code["has_any_findings"] is False and all(value is None for value in security.values())
    ):
        return "CLEAN"
    return "PENDING"


def _codex_review_flags(head_sha, reviews, issue_comments, review_threads_graphql):
    clean = False
    blocking = False
    seen = False
    formal_review_ids = set()
    current_summary = None
    active_review_ids = set()
    changes_requested_ids = set()

    for comment in issue_comments:
        if not isinstance(comment, dict):
            return False, False, False, "ISSUE_COMMENT_MALFORMED"
        body = comment.get("body", "")
        user = comment.get("user") or {}
        if _is_codex_login(user.get("login")):
            if isinstance(body, str) and (_CODEX_SUMMARY_MARKER in body or _CODEX_STATE_PREFIX in body):
                if (
                    user.get("login") != "chatgpt-codex-connector[bot]"
                    or user.get("type") != "Bot"
                ):
                    continue
                try:
                    summary = _codex_summary_state(body, head_sha)
                except (ValueError, RecursionError):
                    return False, False, False, "CODEX_SUMMARY_STATE_INVALID"
                if summary != "ABSENT":
                    if current_summary is not None:
                        return False, False, False, "CODEX_SUMMARY_STATE_AMBIGUOUS"
                    current_summary = summary
                continue
            if _mentions_head(body, head_sha):
                seen = True
                if "Didn't find any major issues" in body:
                    clean = True
        elif isinstance(body, str) and "@codex review" in body.lower():
            if not _mentions_head(body, head_sha):
                continue
            reactions = comment.get("reactions", [])
            if not isinstance(reactions, list):
                return False, False, False, "REACTION_EVIDENCE_MALFORMED"
            for reaction in reactions:
                reaction_user = reaction.get("user") or {}
                if _is_codex_login(reaction_user.get("login")):
                    seen = True

    for review in reviews:
        if not isinstance(review, dict):
            return False, False, False, "FORMAL_REVIEW_MALFORMED"
        review_id = review.get("id")
        if isinstance(review_id, int) and not isinstance(review_id, bool):
            formal_review_ids.add(review_id)
        user = review.get("user") or {}
        body = review.get("body", "")
        if not _is_codex_login(user.get("login")):
            continue
        on_head = review.get("commit_id") == head_sha or (
            _mentions_head(body, head_sha)
        )
        state = review.get("state")
        if isinstance(state, str):
            state = state.upper()
        if state == "DISMISSED":
            continue
        if on_head:
            seen = True
            review_id = review.get("id")
            if isinstance(review_id, int) and not isinstance(review_id, bool):
                active_review_ids.add(review_id)
        if on_head and (
            state == "APPROVED"
            or "Didn't find any major issues" in body
        ):
            clean = True
        elif on_head and state in {"CHANGES_REQUESTED", "REQUEST_CHANGES"}:
            review_id = review.get("id")
            if isinstance(review_id, int) and not isinstance(review_id, bool):
                changes_requested_ids.add(review_id)
            else:
                blocking = True

    associated_thread_review_ids = set()
    for thread in review_threads_graphql:
        if not isinstance(thread, dict):
            return False, False, False, "INLINE_THREAD_MALFORMED"
        comments = (thread.get("comments") or {}).get("nodes", [])
        if not isinstance(comments, list) or not comments:
            return False, False, False, "INLINE_THREAD_COMMENTS_MALFORMED"
        root_comment = comments[0]
        if not isinstance(root_comment, dict):
            return False, False, False, "INLINE_THREAD_COMMENT_MALFORMED"
        author = root_comment.get("author") or {}
        original_commit = root_comment.get("originalCommit") or {}
        if not (
            _is_codex_login(author.get("login"))
            and original_commit.get("oid") == head_sha
        ):
            continue
        review = root_comment.get("pullRequestReview") or {}
        review_id = review.get("databaseId") if isinstance(review, dict) else None
        if isinstance(review_id, int) and not isinstance(review_id, bool):
            associated_thread_review_ids.add(review_id)
            if review_id not in formal_review_ids:
                return False, False, False, "INLINE_THREAD_REVIEW_NOT_IN_FORMAL_REVIEWS"
            if review_id not in active_review_ids:
                continue
        seen = True
        resolved = thread.get("isResolved")
        if not isinstance(resolved, bool):
            return False, False, False, "INLINE_THREAD_RESOLUTION_MALFORMED"
        if not resolved:
            blocking = True

    if changes_requested_ids - associated_thread_review_ids:
        blocking = True
    if current_summary is not None:
        seen = True
        clean = current_summary == "CLEAN"
        blocking = blocking or current_summary == "BLOCKING"
    return clean, blocking, seen, None


def build_canonical_review_evidence(
    *,
    repo,
    pr_number,
    head_sha,
    reviews,
    issue_comments,
    review_threads_graphql,
    surfaces,
    provider_review_evidence=(),
    head_changed=False,
):
    errors = [item.error for item in surfaces if item.error]
    complete = (
        not head_changed
        and {item.surface for item in surfaces} == set(REQUIRED_GITHUB_SURFACES)
        and all(item.complete for item in surfaces)
    )
    clean, blocking, seen, parse_error = _codex_review_flags(
        head_sha, reviews, issue_comments, review_threads_graphql
    )
    codex_blocking = blocking
    if parse_error:
        errors.append(parse_error)
        complete = False
    if head_changed:
        errors.append("HEAD_CHANGED_DURING_COLLECTION")

    providers = []
    for item in provider_review_evidence:
        if not isinstance(item, ProviderReviewEvidence):
            errors.append("PROVIDER_REVIEW_EVIDENCE_NOT_CANONICAL")
            complete = False
            continue
        providers.append(item)
        if item.repo != repo or item.pr != pr_number or item.reviewed_head_sha != head_sha:
            errors.append("PROVIDER_REVIEW_IDENTITY_MISMATCH")
            complete = False
        elif not item.complete:
            errors.extend(item.errors or ("PROVIDER_REVIEW_INCOMPLETE",))
            complete = False
        elif item.verdict == "BLOCKING":
            blocking = True
            seen = True
        elif item.verdict == "CLEAN":
            clean = True
            seen = True

    if not complete:
        verdict = "UNCERTAIN"
    elif blocking:
        verdict = "BLOCKING"
    elif clean:
        verdict = "CLEAN"
    elif seen:
        verdict = "PENDING"
    else:
        verdict = "ABSENT"
    return CanonicalReviewEvidence(
        schema=CANONICAL_REVIEW_SCHEMA,
        repo=repo,
        pr=pr_number,
        observed_head_sha=head_sha,
        collection_complete=complete,
        verdict=verdict,
        surfaces=tuple(surfaces),
        provider_reviews=tuple(providers),
        codex_blocking=codex_blocking,
        errors=tuple(dict.fromkeys(errors)),
    )


def inspect_pr(owner, repo, pr_number, scope_policy=None, provider_review_evidence=()):
    """Inspects a GitHub PR for objective evidence and classifies its state."""
    if scope_policy is None:
        scope_policy = {}

    pr_data = get_pr_details(owner, repo, pr_number)

    head_sha = pr_data.get("head", {}).get("sha")
    base_branch = pr_data.get("base", {}).get("ref")
    is_draft = pr_data.get("draft")
    is_merged = pr_data.get("merged")
    state = pr_data.get("state")
    changed_files = pr_data.get("changed_files", 0)

    surface_errors = {}
    try:
        reviews = get_pr_reviews(owner, repo, pr_number)
        if not isinstance(reviews, list):
            raise TypeError("formal review evidence is not a list")
    except Exception as exc:
        reviews = []
        surface_errors["formal_reviews"] = exc
    try:
        review_comments = get_pr_review_comments(owner, repo, pr_number)
        if not isinstance(review_comments, list):
            raise TypeError("inline review comment evidence is not a list")
    except Exception as exc:
        review_comments = []
        surface_errors["inline_threads"] = exc
    try:
        issue_comments = get_pr_issue_comments(owner, repo, pr_number)
        if not isinstance(issue_comments, list):
            raise TypeError("issue comment evidence is not a list")
    except Exception as exc:
        issue_comments = []
        surface_errors["issue_comments"] = exc

    for comment in issue_comments:
        if not isinstance(comment, dict):
            surface_errors["issue_comments"] = TypeError("issue comment entry is not an object")
            continue
        body = comment.get("body")
        if not (
            isinstance(body, str)
            and "@codex review" in body.lower()
            and _mentions_head(body, head_sha)
        ):
            continue
        comment_id = comment.get("id")
        if (
            not isinstance(comment_id, int)
            or isinstance(comment_id, bool)
            or comment_id <= 0
        ):
            surface_errors["reactions"] = TypeError("REVIEW_REQUEST_COMMENT_ID_MALFORMED")
            continue
        try:
            reactions = get_issue_comment_reactions(owner, repo, comment_id)
            if not isinstance(reactions, list):
                raise TypeError("reaction evidence is not a list")
            comment["reactions"] = reactions
        except Exception as exc:
            comment["reactions"] = []
            surface_errors["reactions"] = exc

    files = get_pr_files(owner, repo, pr_number)

    diff_summary = []
    if isinstance(files, list):
        for f in files:
            filename = f.get("filename", "")
            status = f.get("status", "")
            changes = f.get("changes", 0)
            diff_summary.append(
                {
                    "filename": filename,
                    "status": status,
                    "additions": f.get("additions", 0),
                    "deletions": f.get("deletions", 0),
                    "changes": changes,
                }
            )

    scope_status = evaluate_scope(files, scope_policy)

    graphql_error = False
    try:
        review_threads_graphql = get_pr_review_threads_graphql(owner, repo, pr_number)
        if not isinstance(review_threads_graphql, list):
            raise TypeError("review thread evidence is not a list")
    except Exception as exc:
        review_threads_graphql = None
        graphql_error = True
        surface_errors["inline_threads"] = exc

    actions_ci_status = "UNAVAILABLE"
    actions_runs = None
    try:
        actions_runs = get_actions_runs(owner, repo, head_sha)
        actions_ci_status = evaluate_actions_ci(actions_runs, head_sha)
    except Exception:
        actions_runs = None
        actions_ci_status = "UNAVAILABLE"

    after_pr_data = get_pr_details(owner, repo, pr_number)
    after_head_sha = after_pr_data.get("head", {}).get("sha")
    surfaces = tuple(
        _surface_status(surface, surface_errors.get(surface))
        for surface in REQUIRED_GITHUB_SURFACES
    )
    canonical_review = build_canonical_review_evidence(
        repo=f"{owner}/{repo}",
        pr_number=pr_number,
        head_sha=head_sha,
        reviews=reviews,
        issue_comments=issue_comments,
        review_threads_graphql=review_threads_graphql or [],
        surfaces=surfaces,
        provider_review_evidence=provider_review_evidence,
        head_changed=after_head_sha != head_sha,
    )

    evidence = {
        "repo": f"{owner}/{repo}",
        "pr": pr_number,
        "head_sha": head_sha,
        "base_branch": base_branch,
        "base_sha": pr_data.get("base", {}).get("sha"),
        "head_after_collection": after_head_sha,
        "draft": is_draft,
        "merged": is_merged,
        "state": state,
        "changed_files": changed_files,
        "files": files,
        "diff_summary": diff_summary,
        "scope_status": scope_status,
        "reviews": reviews,
        "review_comments": review_comments,
        "issue_comments": issue_comments,
        "review_threads_graphql": review_threads_graphql,
        "graphql_error": graphql_error,
        "actions_runs": actions_runs,
        "actions_ci_status": actions_ci_status,
        "check_runs_error": actions_ci_status == "UNAVAILABLE",
        "check_runs": None,
        "canonical_review_evidence": canonical_review.to_dict(),
    }

    evidence["classification"] = classify_pr(evidence)
    return evidence


def classify_pr(evidence):
    if evidence.get("merged") or evidence.get("state") == "closed":
        return "CLOSED"

    if evidence.get("scope_status") != "SATISFIED":
        return "NEEDS_REVIEW"

    ci_status = evidence.get("actions_ci_status")
    if ci_status is None:
        ci_status = "UNAVAILABLE" if evidence.get("check_runs_error") else "PASS"

    if ci_status != "PASS":
        return "NEEDS_REVIEW"

    canonical = canonical_review_from_mapping(
        evidence.get("canonical_review_evidence"),
        repo=evidence.get("repo"),
        pr=evidence.get("pr"),
        head_sha=evidence.get("head_sha"),
    )
    if canonical is None or not canonical.collection_complete:
        return "NEEDS_REVIEW"
    if canonical.verdict == "CLEAN":
        return "REVIEW_READY"
    if canonical.verdict == "ABSENT" and evidence.get("state") == "open" and not evidence.get("merged"):
        return "IMPLEMENTATION_READY"

    return "NEEDS_REVIEW"
