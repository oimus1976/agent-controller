# Project Status (index)

> **This file is an index, not an authority.** Do not infer PR, head, CI, review, or authorization state from it. Before acting, re-read those facts from GitHub and CI. For each workstream, the authority is its Issue: read the latest checkpoint comment there.

- **as_of:** 2027-01-01, reconciled against `main` at `6ac02bb`. This is an advisory freshness hint only.
- **Entry point for workers:** [`AGENTS.md`](AGENTS.md). **Rules:** [`docs/governance/rules.md`](docs/governance/rules.md).
- **Roadmap and priority authority:** [#336](https://github.com/oimus1976/agent-controller/issues/336) (adopted 2026-11-25) owns stage ordering and priority; individual workstream Issues/GitHub/CI own per-workstream specs, status, and operational authorization, and existing ADRs ([#12](https://github.com/oimus1976/agent-controller/issues/12), [#90](https://github.com/oimus1976/agent-controller/issues/90), [#179](https://github.com/oimus1976/agent-controller/issues/179), [#199](https://github.com/oimus1976/agent-controller/issues/199)) remain unchanged. The division of roles decided on 2026-12-31 is in [#367](https://github.com/oimus1976/agent-controller/issues/367).

## Goal

One written request should come back as a reviewed pull request that is ready to merge. An existing tool, currently [T3 Code](https://github.com/pingdotgg/t3code), runs the AI workers. Agent Controller owns the rules for workers and the verdict on a PR's exact head, and brings the human only the decisions that need human authority.

Shorthand: *automate the work, not the final authority* ([ADR #12](https://github.com/oimus1976/agent-controller/issues/12), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90)).

Product compass: [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md).

## Main line

- The owner chose the multi-agent setup in the [integration map](docs/integration-map/README.md) as the current line. Its first item, a minimal task ledger, has a recorded end-to-end run ([#378](https://github.com/oimus1976/agent-controller/issues/378)).
- The division of roles in [#367](https://github.com/oimus1976/agent-controller/issues/367) is on `main`: T3 Code runs the work, and this repository keeps the rules and the PR verdict.
- Roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336) orders what comes next. Confirm the item with the owner before starting it.

## Active workstreams

This table lists pointers only. Status comes from each authority Issue's latest checkpoint and from GitHub. Closed Issues are not listed.

| Workstream | Authority Issue | Related Issues / PRs | Checkpoints |
|---|---|---|---|
| Approval notification paths (map only) | [#380](https://github.com/oimus1976/agent-controller/issues/380) | [integration map](docs/integration-map/README.md) | comments on #380 |
| Minimal task ledger for the multi-agent setup (see the issue for scope and approvals) | [#378](https://github.com/oimus1976/agent-controller/issues/378) | [integration map](docs/integration-map/README.md) | comments on #378 |
| Private Windows CI autorun (running; change only when it breaks) | [#362](https://github.com/oimus1976/agent-controller/issues/362) | parent [#207](https://github.com/oimus1976/agent-controller/issues/207); [credential runbook](docs/operations/private-ci-target-credential.md), [autorun runbook](docs/operations/private-ci-autorun.md); unattended jobs only inside an owner-created standing permission ([rules §8](docs/governance/rules.md)) | comments on #362 |
| AI usage collection and Life Dashboard publication (on hold until the owner decides) | [#333](https://github.com/oimus1976/agent-controller/issues/333) | [#359](https://github.com/oimus1976/agent-controller/issues/359), [life-dashboard #235](https://github.com/oimus1976/life-dashboard/issues/235) | comments on #333 |

## Standing decisions

- Division of roles: T3 Code runs the work; Agent Controller owns the rules and the verdict, which must not depend on T3 Code ([#367](https://github.com/oimus1976/agent-controller/issues/367)).
- Ready and merge: workers may perform them only when every condition in [rules §2](docs/governance/rules.md) holds. PRs that change what workers may do, and every LEVEL 3 effect, stay human-final ([#352](https://github.com/oimus1976/agent-controller/issues/352), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90)).
- Development roadmap and priority authority: [#336](https://github.com/oimus1976/agent-controller/issues/336) (adopted 2026-11-25) defines stage ordering and evaluation criteria without modifying [ADR #90](https://github.com/oimus1976/agent-controller/issues/90) human-final rules, [ADR #199](https://github.com/oimus1976/agent-controller/issues/199) independent review, or per-workstream Issue authority.
- Personal-development priority: unless the owner explicitly changes the context, optimize for a single-owner project, with cost-effectiveness and time to a usable release as the primary decision criteria. Prefer minimum sufficient controls and concise human steps over speculative automation or organization-scale governance ([#279](https://github.com/oimus1976/agent-controller/issues/279), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90), [rules](docs/governance/rules.md)).
- ADRs: [#12](https://github.com/oimus1976/agent-controller/issues/12) provider-neutral / reuse-first; [#90](https://github.com/oimus1976/agent-controller/issues/90) human-final LEVEL 3 effects; [#179](https://github.com/oimus1976/agent-controller/issues/179) specification-driven; [#199](https://github.com/oimus1976/agent-controller/issues/199) independent review.
- Capacity policy: there is no fixed WIP cap; check provider capacity before starting new work ([rules §7](docs/governance/rules.md)).
- House baseline: [`oimus1976/ai-dev-starter`](https://github.com/oimus1976/ai-dev-starter) `BASELINE.md`.

## Backlog (open, not active)

These Issues are open but not being worked on. Priority ordering follows roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336) and owner decisions. The earlier queue in a [#55 comment](https://github.com/oimus1976/agent-controller/issues/55) dated 2026-09-04 is preserved as a historical record and is superseded where it conflicts with [#336](https://github.com/oimus1976/agent-controller/issues/336). Before selecting an item, confirm it with the owner.

- Agent efficiency and AI usage, to decide together with [#333](https://github.com/oimus1976/agent-controller/issues/333): [#55](https://github.com/oimus1976/agent-controller/issues/55), [#174](https://github.com/oimus1976/agent-controller/issues/174), [#176](https://github.com/oimus1976/agent-controller/issues/176), [#177](https://github.com/oimus1976/agent-controller/issues/177).
- Idea kept for later: [#296](https://github.com/oimus1976/agent-controller/issues/296).
- Repository upkeep: [#180](https://github.com/oimus1976/agent-controller/issues/180), [#246](https://github.com/oimus1976/agent-controller/issues/246), [#258](https://github.com/oimus1976/agent-controller/issues/258).

## Where to look

- Product direction: [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md).
- Semantic history: [`CHANGELOG.md`](CHANGELOG.md).
- Design and runbooks: [`docs/`](docs/), including [`verification-policy.md`](docs/verification-policy.md), [`threat-model.md`](docs/threat-model.md), and [`workstream-isolation.md`](docs/workstream-isolation.md).
- Validation: `python -m unittest discover -s tests` (Python 3.12). CI runs `.github/workflows/tests.yml` on pull requests.
