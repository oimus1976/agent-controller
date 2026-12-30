# Project Status (index)

> **This file is an index, not an authority.** Do not infer PR, head, CI, review, or authorization state from it. Before acting, re-read those facts from GitHub and CI. For each workstream, the authority is its Issue: read the latest checkpoint comment there.

- **as_of:** 2026-11-30, reconciled against `main` at `559eb69`. This is an advisory freshness hint only; unrelated older rows still require fresh reads.
- **Entry point for workers:** [`AGENTS.md`](AGENTS.md). **Rules:** [`docs/governance/rules.md`](docs/governance/rules.md).
- **Roadmap and priority authority:** [#336](https://github.com/oimus1976/agent-controller/issues/336) (adopted 2026-11-25) owns stage ordering and priority; individual workstream Issues/GitHub/CI own per-workstream specs, status, and operational authorization, and existing ADRs ([#12](https://github.com/oimus1976/agent-controller/issues/12), [#90](https://github.com/oimus1976/agent-controller/issues/90), [#179](https://github.com/oimus1976/agent-controller/issues/179), [#199](https://github.com/oimus1976/agent-controller/issues/199)) remain unchanged.

## Goal

Agent Controller is a provider-neutral control plane. It lets heterogeneous, untrusted AI workers (Codex, Claude, Antigravity, Jules, …) do bounded work, and it verifies that work objectively from GitHub evidence. It keeps the work moving and brings the human only the decisions that need human authority.

Shorthand: *automate the work, not the final authority* ([ADR #12](https://github.com/oimus1976/agent-controller/issues/12), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90)).

Product compass: [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md) restates the end-to-end product direction and distinguishes current building blocks from designed/future composition.

## Main line

- **[#340](https://github.com/oimus1976/agent-controller/issues/340)** — Stage 4 priority under [#336](https://github.com/oimus1976/agent-controller/issues/336): bounded Draft PR follow, exact-head stops, and terminal notification. [Runbook](docs/operations/advance-pr.md). Ready/merge follow [rules §2](docs/governance/rules.md).

- **[#335](https://github.com/oimus1976/agent-controller/issues/335)** — Stage 2 foundation under roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336) (closed `completed`): connect live Codex capacity observations to `advance-pr`, building on merged Stage 1 ([#215](https://github.com/oimus1976/agent-controller/issues/215) / PR [#329](https://github.com/oimus1976/agent-controller/pull/329), [#331](https://github.com/oimus1976/agent-controller/issues/331) / PR [#332](https://github.com/oimus1976/agent-controller/pull/332)); AC-7 verified in real usage on PR [#339](https://github.com/oimus1976/agent-controller/pull/339).
- **[#215](https://github.com/oimus1976/agent-controller/issues/215)** — on-demand Draft PR review/remediation advancement, per [owner direction](https://github.com/oimus1976/agent-controller/issues/215#issuecomment-6925020137).
  - Reuse canonical inspection and existing requests; [operator entry point](docs/operations/advance-pr.md). Ready/merge follow [rules §2](docs/governance/rules.md).
  - #216 is closed (`not_planned`), #327 closed (`completed`); #229 Phase 6/7 harness is deferred. Do not restart live pilot work from this index.

## Recent verified closeout and merge procedure (2026-10-14)

- [#307](https://github.com/oimus1976/agent-controller/issues/307) closed by human-merged [PR #308](https://github.com/oimus1976/agent-controller/pull/308) at `ef867228f6fa36922327592e32e0565216a2fc55`. The read-only checkpoint-resume classifier is merged; live checkpoint ingestion, authenticated approval source, and automatic execution are **not** part of that PR.
- Standing final merge-readiness rule: **all inline review threads, including old/outdated threads, must be explicitly Resolved**. Re-read full thread collection and confirm `is_resolved=true` for every thread; code-fixed ≠ thread-resolved; `mergeable=true`/CI PASS/review CLEAN alone are insufficient. See [rules §4](docs/governance/rules.md), [ADR #90 direction](https://github.com/oimus1976/agent-controller/issues/90#issuecomment-6170130388). Since [#352](https://github.com/oimus1976/agent-controller/issues/352), workers may resolve verified-fixed threads and merge under rules §2.

## Active workstreams

AI Usage refresh automation is tracked in [#333](https://github.com/oimus1976/agent-controller/issues/333) and [life-dashboard #235](https://github.com/oimus1976/life-dashboard/issues/235). This workstream prepares and verifies a local preview. The existing manual production boundary remains in force until a scoped automation decision is recorded.

This table lists pointers only. Status comes from each authority Issue's latest checkpoint and from GitHub.

| Workstream | Authority Issue | Related Issues / PRs | Checkpoints |
|---|---|---|---|
| Dashboard read-only diagnostic | [#359](https://github.com/oimus1976/agent-controller/issues/359) | #333, #350, #358 | Owner review required. No deployment authority. |
| Issue intake → local Codex CLI one-shot PoC (Stage 6 early pilot) | [#338](https://github.com/oimus1976/agent-controller/issues/338) | merged [#339](https://github.com/oimus1976/agent-controller/pull/339), [#345](https://github.com/oimus1976/agent-controller/pull/345) fixed input delivery and result validation; [roadmap #336](https://github.com/oimus1976/agent-controller/issues/336#issuecomment-7587840252); [runbook](docs/operations/issue-338-dispatch-poc.md); independent of #335/#333/#340 | [12/10 checkpoint](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7587832744) records the first pilot's output failure; the [2026-12-10 Windows rerun](https://github.com/oimus1976/agent-controller/issues/338#issuecomment-7588381699) passed after #345 on `2f5f02c`. Codex started once, 29.9 s after issue creation. Direct checks verified the synthetic summary, one reply and task removal, with no human intervention after filing. Private intake, scheduled task, and one-shot live run remain subject to consolidated human exact-plan approval |
| Bounded PR follow and stop notification (Stage 4) | [#340](https://github.com/oimus1976/agent-controller/issues/340) | [PR #341](https://github.com/oimus1976/agent-controller/pull/341) (merged), roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336), [#215](https://github.com/oimus1976/agent-controller/issues/215), [#200](https://github.com/oimus1976/agent-controller/issues/200) | comments on #340; real-usage effect measurement tracked separately from merged code |
| Live Codex capacity opt-in for `advance-pr` (Stage 2, closed `completed`) | [#335](https://github.com/oimus1976/agent-controller/issues/335) | [PR #337](https://github.com/oimus1976/agent-controller/pull/337) (merged), roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336), [#215](https://github.com/oimus1976/agent-controller/issues/215), [#331](https://github.com/oimus1976/agent-controller/issues/331); [runbook](docs/operations/advance-pr.md) | comments on #335; AC-7 verified (0 manual capacity transcriptions) on PR [#339](https://github.com/oimus1976/agent-controller/pull/339) |
| Exact human-final #305 execution handoff (implementation/non-live tests only) | [#310](https://github.com/oimus1976/agent-controller/issues/310) | parent [#305](https://github.com/oimus1976/agent-controller/issues/305); Draft [#311](https://github.com/oimus1976/agent-controller/pull/311); [handoff design](docs/operations/issue-310-exact-handoff.md) | comments on #310; [scoped observation design approval](https://github.com/oimus1976/agent-controller/issues/310#issuecomment-6339925221); native metadata feasibility/binding and new B remain human gates; original A unused, old B expired |
| Draft PR one-step review/remediation (main line) | [#215](https://github.com/oimus1976/agent-controller/issues/215) | [#194](https://github.com/oimus1976/agent-controller/issues/194), [#200](https://github.com/oimus1976/agent-controller/issues/200); [runbook](docs/operations/advance-pr.md) | comments on #215 |
| One-off target-context profile-load probe (design/non-live tests/Draft review only) | [#305](https://github.com/oimus1976/agent-controller/issues/305) | parents [#216](https://github.com/oimus1976/agent-controller/issues/216), [#297](https://github.com/oimus1976/agent-controller/issues/297); general [#195](https://github.com/oimus1976/agent-controller/issues/195) unchanged | latest owner direction / checkpoints on #305; no target execution or live authority |
| Bounded Phase 0 target execution-policy gate (implementation/tests/review only) | [#303](https://github.com/oimus1976/agent-controller/issues/303) | parents [#216](https://github.com/oimus1976/agent-controller/issues/216), [#297](https://github.com/oimus1976/agent-controller/issues/297); completed retirement [#302](https://github.com/oimus1976/agent-controller/issues/302) | comments on #303; no fresh pilot/freeze/registration/credential acquisition/dispatch performed |
| Archive planner canonical linked-worktree support | [#300](https://github.com/oimus1976/agent-controller/issues/300) | parent [#216](https://github.com/oimus1976/agent-controller/issues/216), scope [#297](https://github.com/oimus1976/agent-controller/issues/297) | comments on #300 |
| Phase 5 broker GitHub auth blocker | [#298](https://github.com/oimus1976/agent-controller/issues/298) | parent [#216](https://github.com/oimus1976/agent-controller/issues/216), scope [#297](https://github.com/oimus1976/agent-controller/issues/297) | comments on #298 |
| Phase 5 readiness and pre-dispatch cleanup | [#277](https://github.com/oimus1976/agent-controller/issues/277) | parent [#216](https://github.com/oimus1976/agent-controller/issues/216) | comments on #277 |
| One-shot Phase 0 with target-profile hold (unblocks #216 Phase 0) | [#316](https://github.com/oimus1976/agent-controller/issues/316) | PR [#317](https://github.com/oimus1976/agent-controller/pull/317), supersedes the standalone [#305](https://github.com/oimus1976/agent-controller/issues/305) diagnostic on the main line | comments on #316 |
| #316 one-shot diagnosability (expired-password preflight, start native error code) | [#318](https://github.com/oimus1976/agent-controller/issues/318) | parents [#316](https://github.com/oimus1976/agent-controller/issues/316), [#216](https://github.com/oimus1976/agent-controller/issues/216); merge moves `main` and invalidates a waiting pilot freeze | comments on #318 |
| Phase 3 `config.cmd` launch fix (`NoDefaultCurrentDirectoryInExePath`) | [#320](https://github.com/oimus1976/agent-controller/issues/320) | parent [#216](https://github.com/oimus1976/agent-controller/issues/216); PR pending | comments on #320 |
| Archive quiescence: trust the Session Manager (`smss.exe`) under the #263 SMB gate | [#322](https://github.com/oimus1976/agent-controller/issues/322) | parent [#216](https://github.com/oimus1976/agent-controller/issues/216); PR [#323](https://github.com/oimus1976/agent-controller/pull/323); narrower than [#294](https://github.com/oimus1976/agent-controller/issues/294); merge does not authorize an archive apply | comments on #322 |
| Conditional worker Ready and merge | [#352](https://github.com/oimus1976/agent-controller/issues/352) | [ADR #90](https://github.com/oimus1976/agent-controller/issues/90), roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336) Stage 5 | comments on #352 |
| Private Windows CI without password entry (Stage 3) | [#362](https://github.com/oimus1976/agent-controller/issues/362) | parent [#207](https://github.com/oimus1976/agent-controller/issues/207), pilot [#229](https://github.com/oimus1976/agent-controller/issues/229); [credential runbook](docs/operations/private-ci-target-credential.md), [autorun runbook](docs/operations/private-ci-autorun.md); unattended jobs only inside an owner-created standing permission ([rules §8](docs/governance/rules.md)) | comments on #362 |
| Test-suite audit follow-up | [#246](https://github.com/oimus1976/agent-controller/issues/246) | [#254](https://github.com/oimus1976/agent-controller/issues/254) / PR [#255](https://github.com/oimus1976/agent-controller/pull/255) | comments on #246 |
| Canonical review evidence enforcement | [#194](https://github.com/oimus1976/agent-controller/issues/194) | PR pending | comments on #194 |
| Worker entry point and handoff | [#256](https://github.com/oimus1976/agent-controller/issues/256) | PR [#257](https://github.com/oimus1976/agent-controller/pull/257) | comments on #256 |

## Standing decisions

- Ready and merge: workers may perform them only when every condition in [rules §2](docs/governance/rules.md) holds. PRs that change what workers may do, and every LEVEL 3 effect, stay human-final ([#352](https://github.com/oimus1976/agent-controller/issues/352), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90)).
- Development roadmap and priority authority: [#336](https://github.com/oimus1976/agent-controller/issues/336) (adopted 2026-11-25) defines stage ordering and evaluation criteria without modifying [ADR #90](https://github.com/oimus1976/agent-controller/issues/90) human-final rules, [ADR #199](https://github.com/oimus1976/agent-controller/issues/199) independent review, or per-workstream Issue authority.
- Personal-development priority: unless the owner explicitly changes the context, optimize for a single-owner project, with cost-effectiveness and time to a usable release as the primary decision criteria. Prefer minimum sufficient controls and concise human steps over speculative automation or organization-scale governance ([#279](https://github.com/oimus1976/agent-controller/issues/279), [ADR #90](https://github.com/oimus1976/agent-controller/issues/90), [rules](docs/governance/rules.md)).
- ADRs: [#12](https://github.com/oimus1976/agent-controller/issues/12) provider-neutral / reuse-first; [#90](https://github.com/oimus1976/agent-controller/issues/90) human-final LEVEL 3 effects; [#179](https://github.com/oimus1976/agent-controller/issues/179) specification-driven; [#199](https://github.com/oimus1976/agent-controller/issues/199) independent review.
- Capacity policy: there is no fixed WIP cap; check provider capacity before starting new work ([rules §7](docs/governance/rules.md)).
- House baseline: [`oimus1976/ai-dev-starter`](https://github.com/oimus1976/ai-dev-starter) `BASELINE.md`.

## Backlog (open, not active)

These Issues are open but not being worked on. Priority ordering follows roadmap [#336](https://github.com/oimus1976/agent-controller/issues/336) and owner decisions. The earlier queue in a [#55 comment](https://github.com/oimus1976/agent-controller/issues/55) dated 2026-09-04 is preserved as a historical record and is superseded where it conflicts with [#336](https://github.com/oimus1976/agent-controller/issues/336). Before selecting an item, confirm it with the owner.

- Enforcement: [#200](https://github.com/oimus1976/agent-controller/issues/200) Codex task apply states.
- Orchestration: [#173](https://github.com/oimus1976/agent-controller/issues/173) verified-head / single-writer, [#178](https://github.com/oimus1976/agent-controller/issues/178) canonical TaskSpec.
- Efficiency / capacity: [#55](https://github.com/oimus1976/agent-controller/issues/55) (umbrella), [#174](https://github.com/oimus1976/agent-controller/issues/174), [#176](https://github.com/oimus1976/agent-controller/issues/176), [#177](https://github.com/oimus1976/agent-controller/issues/177), [#182](https://github.com/oimus1976/agent-controller/issues/182).
- Providers: [#159](https://github.com/oimus1976/agent-controller/issues/159), [#170](https://github.com/oimus1976/agent-controller/issues/170) Jules; [#183](https://github.com/oimus1976/agent-controller/issues/183) Antigravity review-only adapter.
- Policy consumption: [#180](https://github.com/oimus1976/agent-controller/issues/180) ai-dev-starter branch-cleanup policy.

## Where to look

- Product direction: [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md).
- Semantic history: [`CHANGELOG.md`](CHANGELOG.md).
- Design and runbooks: [`docs/`](docs/), including [`verification-policy.md`](docs/verification-policy.md), [`threat-model.md`](docs/threat-model.md), and [`workstream-isolation.md`](docs/workstream-isolation.md).
- Validation: `python -m unittest discover -s tests` (Python 3.12). CI runs `.github/workflows/tests.yml` on pull requests.
