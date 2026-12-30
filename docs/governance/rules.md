# Standing rules for workers

These rules apply to every worker in this repository, whatever the provider. Each rule states what to do and links to the record that owns it. When a rule here and its owning Issue or ADR disagree, the owning record wins and this file should be corrected.

The house baseline this project follows is [`oimus1976/ai-dev-starter`](https://github.com/oimus1976/ai-dev-starter) (`BASELINE.md`). This repository predates full adoption of that baseline. Project-specific ADRs and Issues take precedence where they are stricter.

## 1. Evidence authority

- Treat agent, provider, and chat statements as claims until an authoritative source confirms them. That includes "done", "tests pass", "pushed", "reviewed", and "Ready".
- Authority is per fact. GitHub owns refs, PR state, heads, and diffs. GitHub Actions owns CI results. The canonical inspector owns review state (rule 4).
- Do not manufacture missing evidence from prose.
- Owners: [#1](https://github.com/oimus1976/agent-controller/issues/1), [ADR #12](https://github.com/oimus1976/agent-controller/issues/12), `ai-dev-starter` BASELINE §2–3.

## 2. Ready, merge, and human-final authority

A worker may mark a PR Ready and merge it when **all** of these hold:

1. The owner asked for the work in the PR's workstream. The owner has not put the PR on hold, and no pending live plan depends on `main` staying where it is.
2. Every CI check on the PR's current head has succeeded.
3. The canonical review (rule 4) of that same head is `CLEAN`, and the reviewer is not the implementing worker (rule 3).
4. The PR is outside the human-only list below.
5. For the merge itself: the final merge-readiness check in rule 4 passes, and the merge command names the verified head, for example `gh pr merge <PR> --match-head-commit <SHA>`.

If a condition fails or cannot be read, stop and ask the human. Never bypass branch protection, and do not arm auto-merge, because it lands whatever head is ready later. After each action, re-read the PR from GitHub and record the head and the evidence used on the PR.

These stay human-only:

- Ready and merge for a PR that changes what workers may do: agent rules (`AGENTS.md`, `docs/governance/`), CI and repository configuration (`.github/`), or code and tests that decide permission, credential, approval, or review state.
- Release, deploy, visibility changes, credential or secret administration, paid usage, destructive cleanup, owner-machine effects, and every other LEVEL 3 effect. The only exception is a local CI job inside a standing permission (rule 8).

Other writes:

- Workers may open Issues and PRs, comment, and post checkpoints in this repository for their own workstream. Rule 11 applies to all of them.
- Posting outside GitHub, such as chat, email, or social media, needs an owner request that names the destination and the content.

Applying this rule:

- For a human-only action, workers prepare the exact action, verify its preconditions, surface one concise decision, and re-read authoritative state afterwards.
- Older documents and messages that call every Ready and merge human-final are superseded by this rule. The Controller itself still has no Ready or merge capability.
- Owners: [ADR #90](https://github.com/oimus1976/agent-controller/issues/90), [#352](https://github.com/oimus1976/agent-controller/issues/352).

## 3. Independent implementation and review

Implementation and review must remain independent.

- The implementing session or agent must not be the sole reviewer of its own work.
- Independent review must bind to an exact commit/head and start from a fresh review context.
- Review findings may be remediated by the original implementer or another implementation agent, but remediation is not self-validating.
- After remediation changes the exact head, a fresh reviewer must review the new head. The agent or session that performed the remediation must not be the sole evidence that the fix is correct.
- For security-sensitive trust-boundary, credential, permission, destructive-effect, or fail-closed changes, add cross-model or cross-agent review when practical.
- Self-review, tests, linting, and remediation-thread confirmation are supplemental evidence, not substitutes for independent review.
- Record the review in the PR using [`review-record.md`](review-record.md), including the independence level L0–L3 (BASELINE §9). Self-review is L0.
- Owner: [ADR #199](https://github.com/oimus1976/agent-controller/issues/199). The bullets above are the operational projection originally staged on branch `adr-199-review-independence`.

## 4. Canonical review evidence

- A review state (clean, finding, pending, absent) may be claimed only from the complete evidence of the canonical inspector path, `inspect-pr`. GitHub evidence covers formal reviews, top-level PR comments, inline threads, and reactions. Provider review evidence, including Jules, must come from a Controller-bound review operation and preserve completeness, exact-head binding, provenance, and independence separately from the verdict.
- A read of one raw GitHub surface is advisory. Absence on one surface is not absence of a review.
- Owner-relayed provider prose is advisory and does not become authoritative merely because it is posted to GitHub. A missing, unreadable, malformed, truncated, or head-drifted required surface fails closed as uncertain.
- Owner: [#194](https://github.com/oimus1976/agent-controller/issues/194).


### Required final merge-readiness check (owner decision, 2026-10-14)

- **Before merging a PR, or telling the human that it can be merged**, re-read the **complete** GitHub review-thread inventory (all pages) and verify **every** thread has `is_resolved=true`. Include historical/old-head threads where `is_outdated=true`. List each unresolved thread/link and report `MERGE_BLOCKED_UNRESOLVED_THREADS` rather than merging or recommending merge.
- `mergeable=true`, green CI, a clean current-head review verdict, no new findings and `is_outdated=true` **do not substitute** for thread resolution. The repository's branch protection can enforce “All comments must be resolved” separately.
- Distinguish **finding fixed in exact-head code** from **review thread marked Resolved**. Never Resolve a genuine pending finding. A worker may resolve a thread only after confirming the fix in the exact head and replying in the thread with the fixing commit. If the finding was declined rather than fixed, leave the thread for the human. After any resolution, read the thread inventory again to confirm.
- Re-read the PR HEAD, exact-head checks, canonical review, full thread list and applicable branch protection just before merging or recommending merge; missing or incomplete required readback => no positive merge-readiness claim.
- Source: [#308 actual merge blocker and closeout](https://github.com/oimus1976/agent-controller/pull/308), [#307 closeout](https://github.com/oimus1976/agent-controller/issues/307), [ADR #90 owner direction](https://github.com/oimus1976/agent-controller/issues/90#issuecomment-6170130388).

## 5. Codex task results pending human application

- A GitHub Codex task can complete and commit in its task environment while the GitHub branch is still unchanged. Applying the result may need the human handoff `View Task → Update branch`, or its current equivalent.
- While a completed Codex task offers that handoff, treat it as "complete, pending human apply". Do not reimplement the change, and do not infer failure from an unchanged head or a task-side push failure.
- After the human applies it, re-read the exact head from GitHub and bind tests and review to that head.
- Consider a fallback implementation only after the handoff is shown to be absent, has failed explicitly, or cannot be reconciled with the remote state.
- #200 defines these states for Codex only. Other providers have no equivalent rule yet; extending it needs its own owner decision.
- Owner: [#200](https://github.com/oimus1976/agent-controller/issues/200).

## 6. Workstream isolation and scope

- New work gets its own Issue (workstream). Do not widen an active PR with unrelated work.
- Repository proximity, recency, adjacent numbers, branch-name similarity, and provider prose do not make an artifact part of your workstream. Unknown or unbound targets fail closed.
- Owner: [#120](https://github.com/oimus1976/agent-controller/issues/120), [`docs/workstream-isolation.md`](../workstream-isolation.md).

## 7. Capacity policy (replaces the fixed WIP cap)

- There is no fixed limit on concurrent Draft PRs.
- Before opening new implementation work, check the open PRs and the known remaining capacity of the providers the work will consume.
- When a provider is near its usage limit, prefer finishing or reviewing open work, or waiting, over starting new work that needs that provider.
- Do not treat unknown capacity as available, and never start paid usage without explicit human authorization.
- Owners: owner decision of 2026-09-25 recorded in [#256](https://github.com/oimus1976/agent-controller/issues/256); capacity semantics in [#168](https://github.com/oimus1976/agent-controller/issues/168) and [#55](https://github.com/oimus1976/agent-controller/issues/55).

## 8. Live, owner-machine, and operator-facing effects

- Any live or owner-machine effect needs a separate explicit human authorization for the exact plan. Examples include runner registration, workflow dispatch, archive apply, account or ACL changes, and target execution.
- Consumed, failed, or uncertain authority is never reused or retried automatically. Merging a code fix does not authorize a live retry.
- Operator-facing commands must pass the deterministic operator-step gate before they are presented as executable.
- **Exception: standing permission for local CI.** The owner may permit local CI in advance. The permission names one private repository, one pinned workflow version, one job at a time, a daily limit of at most 10 jobs, and an expiry of at most 90 days.
  - Inside that scope, [`private_ci_autorun.py`](../../scripts/private_ci_autorun.py) may register a one-job runner, dispatch the workflow, run the job, and clean up its own runner, processes, and job folder without a per-job approval.
  - It stops when the permission has expired, the request is outside the scope, or the state is unknown. It never retries a job.
  - Only the owner creates, changes, renews, or resumes a permission, through the elevated setup. Anyone may stop it.
  - The permission covers no other live or owner-machine effect. It never covers Ready, merge, release, public repositories, or paid usage.
  - Runbook: [`private-ci-autorun.md`](../operations/private-ci-autorun.md).
- Owners: [#216](https://github.com/oimus1976/agent-controller/issues/216), [#195](https://github.com/oimus1976/agent-controller/issues/195). [#362](https://github.com/oimus1976/agent-controller/issues/362) owns the standing permission.

## 9. Exact-head evidence and invalidation

- CI and review evidence apply only to the exact head they observed.
- A new head invalidates the prior evidence that the change affects. Rerun what the change invalidates, and do not carry old-head evidence forward.
- Owner: `ai-dev-starter` BASELINE §8.

## 10. Reuse-first and specification-driven work

- Before writing custom integration code, prefer official APIs/CLIs/SDKs, then established OSS, then thin wrappers ([ADR #12](https://github.com/oimus1976/agent-controller/issues/12)).
- Specification drives the work, and layered evidence establishes conformance ([ADR #179](https://github.com/oimus1976/agent-controller/issues/179)).
- Write stable acceptance items and verify each against evidence.
- Owners: [ADR #12](https://github.com/oimus1976/agent-controller/issues/12), [ADR #179](https://github.com/oimus1976/agent-controller/issues/179).

## 11. Public-repository evidence hygiene

- This repository is public. Never publish credentials, tokens, or private keys.
- In new durable evidence, use normalized placeholders (`<HOST>`, `<RUNNER>`, `<NONCE>`, `<WORKSPACE>`, …) for machine-specific identifiers unless the exact value is material.
- Owner: [`docs/PUBLIC_REPOSITORY_READINESS.md`](../PUBLIC_REPOSITORY_READINESS.md).

## 12. Post-merge local closeout

- After a merge, confirm the merge on GitHub and run [`post-merge-closeout.md`](post-merge-closeout.md).
- Keep remote topic branches unless a human decides otherwise ([`docs/post-merge-cleanup-candidates.md`](../post-merge-cleanup-candidates.md)).
- Owners: [#256](https://github.com/oimus1976/agent-controller/issues/256), which moved this rule from the previous root `AGENTS.md`; branch retention in [`post-merge-cleanup-candidates.md`](../post-merge-cleanup-candidates.md).

## 13. Handoff and status index

- At every meaningful handoff, post a checkpoint on the workstream Issue using [`checkpoint-template.md`](checkpoint-template.md).
- When the set of workstreams, the main line, or a standing policy changes, update [`PROJECT_STATUS.md`](../../PROJECT_STATUS.md) in the same PR.
- Record meaningful semantic changes in [`CHANGELOG.md`](../../CHANGELOG.md), following its recording policy.
- Owner: [#256](https://github.com/oimus1976/agent-controller/issues/256).

## 14. Personal-development economics

- Unless the owner explicitly changes the context, treat Agent Controller as personal, single-owner development.
- Optimize first for cost-effectiveness and time to a usable release. Prefer the smallest reliable mechanism that addresses a concrete, likely, material failure mode.
- Prefer an existing supported path or a concise human step when another Controller mechanism would cost more to build and maintain than the recurring burden or realistic loss it removes.
- Defer speculative automation, organization-scale governance, audit infrastructure, and defenses against threat models that do not match this personal-development context.
- A proposal for new ceremony or control code must state the recurring burden, realistic loss, or release blocker it removes and why that benefit exceeds implementation and maintenance cost.
- This decision priority does not relax human-final authority, credential and secret protection, destructive-action boundaries, consumed-authority rules, or evidence integrity. Those remain hard constraints.
- Owners: [#279](https://github.com/oimus1976/agent-controller/issues/279), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90).
