# Agent Controller North Star

**One written request should come back as a reviewed pull request that is ready to merge, with no human action in between. Different AI workers implement and review, results are checked against authoritative evidence, and only consequential decisions return to the human.**

This document restates the product direction. It does not replace the owning Issues/ADRs and does not grant new authority. The division of roles below is the owner decision of 2026-12-31, recorded in [#367](https://github.com/oimus1976/agent-controller/issues/367).

## Who does what

| Part | Owned by | Notes |
|---|---|---|
| Starting work, worktrees, waiting for CI and review, remediation rounds, notifications, the list of running work | An existing tool, currently [T3 Code](https://github.com/pingdotgg/t3code) | Runs the AI command-line tools with the owner's own subscriptions |
| Rules for workers | This repository | [`governance/rules.md`](governance/rules.md) |
| The verdict on a PR's exact head: CI and independent review | This repository | `inspect-pr` and the read-only [`advance-pr`](operations/advance-pr.md), owned by [#194](https://github.com/oimus1976/agent-controller/issues/194) |
| Local closeout after a merge | This repository | [`governance/post-merge-closeout.md`](governance/post-merge-closeout.md) |
| Windows CI for private repositories on the owner's machine | This repository | [Autorun](operations/private-ci-autorun.md) inside the owner's standing permission. Change it only when it breaks. |
| Release, deploy, credentials, paid usage, destructive and other LEVEL 3 effects | Human | [ADR #90](https://github.com/oimus1976/agent-controller/issues/90) |

The rules and the verdict must not depend on the tool that runs the work. If T3 Code becomes unsuitable, another tool or a person can take its place without changing them.

## End-to-end path

```text
Human request
    |
    v
Implementation by one AI worker          (T3 Code runs it)
    |
    v
Draft PR and deterministic CI            (GitHub)
    |
    v
Independent review of the exact head     (a different AI worker)
    |
    v
Remediation and fresh review, bounded    (T3 Code resumes the worker)
    |
    v
Verdict: CI passed and review CLEAN      (Agent Controller)
    |
    v
Ready / merge under rules §2; human-final effects by the human
```

## Where this stands

Four requests went through T3 Code on 2026-12-30 and 2026-12-31. All reached a Draft PR with no human action in between, in 6 to 29 minutes. One of them went through a remediation round, with one GitHub review per head before Ready. The [request template](operations/t3-code-request-template.md) comes from these runs.

Not shown yet:

- a second remediation round, a CI failure, or a run that stops partway;
- turning a short request into the full instruction. Each was written by hand.

Known limits:

- In the workflow tried so far, another worker, such as Claude, implements and Codex reviews on GitHub. Reviews from other providers do not count toward the verdict, because no connection reads them ([rules §4](governance/rules.md)).
- Nothing technical stops a worker from merging early. That depends on workers following the rules.
- T3 Code is beta software.

## Removed code

The staged private-CI pilot code, the Jules connection, the unused parts, and the code that requested reviews and fixes, waited, watched and notified are removed. The last `main` that contains them is tagged `archive/private-ci-pilot-2026-12-31` for the pilot and `archive/orchestration-2026-12-31` for the rest.

The collection of AI usage limits and its publication to Life Dashboard ([#333](https://github.com/oimus1976/agent-controller/issues/333)) is on hold until the owner decides whether it is still needed.

## Not a target

- Building another orchestrator, provider router, or approval mechanism here while an existing tool does the job.
- Starting paid usage without explicit human authorization.
- Automatic release, deployment, destructive cleanup, or other human-final effects.
- Merge or auto-merge code in the Controller. Workers merge under [rules §2](governance/rules.md).

## Decision priority

Agent Controller is a personal, single-owner development project unless the owner says otherwise. Optimize first for cost-effectiveness, time to a usable release, and the smallest reliable mechanism that addresses a concrete, likely, material failure mode.

This does not weaken secret protection, evidence integrity, consumed-authority rules, destructive-action boundaries, or human-final authority.

## Product compass

When choosing the next work, ask:

1. Does it bring **one request -> reviewed, mergeable PR** closer, or remove a human step from that path?
2. Does an existing tool already do it?
3. Is it real work for the owner, or only making one mechanism more elaborate?
4. Is the added control proportional to a realistic failure in personal development?

Owning records remain authoritative: ADR [#12](https://github.com/oimus1976/agent-controller/issues/12), [#90](https://github.com/oimus1976/agent-controller/issues/90), [#179](https://github.com/oimus1976/agent-controller/issues/179), [#199](https://github.com/oimus1976/agent-controller/issues/199), and Issues [#279](https://github.com/oimus1976/agent-controller/issues/279), [#336](https://github.com/oimus1976/agent-controller/issues/336), [#352](https://github.com/oimus1976/agent-controller/issues/352), [#367](https://github.com/oimus1976/agent-controller/issues/367).
