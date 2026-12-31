# Workstream isolation

Issue #120 introduced this rule after two independent lines of work in the same repository, #116/#117 and #118/#119, were confused with each other.

## Invariant

Repository proximity is not task authority.

The following facts do not establish that an artifact is the continuation of the current workstream:

- same repository;
- adjacent Issue or PR number;
- most recently updated or open PR;
- position in a global list or queue;
- matching provider;
- provider prose;
- branch-name similarity;
- temporal proximity.

A worker acts only on targets that its own workstream Issue names, or that have an explicit relationship to it. Stop at an unknown or unbound target instead of guessing.

## Repository-wide events

A `main` change can invalidate evidence in another workstream and require that workstream to re-observe or review again. It does not transfer ownership of the other workstream or make it the current one's next task.

Ready and merge follow [rules §2](governance/rules.md).
