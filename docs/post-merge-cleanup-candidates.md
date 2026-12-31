# Post-merge cleanup candidates

After a merge, remote topic branches and local worktrees stay unless a human decides otherwise (Issue #135). No code in this repository deletes them.

Before proposing a remote topic branch for deletion, confirm from GitHub that:

- its exact PR is merged, and the branch still points to that PR's head;
- it is not the default branch or a protected branch;
- no open PR uses it, and no active workstream owns it.

Before proposing a local worktree for removal, run `python scripts/verify_local_closeout.py --expected-pr-head <FULL_PR_HEAD_SHA>` from that worktree and require a PASS. GitHub evidence alone never shows that a local worktree is safe to remove.

A proposal is advice, not authority to delete. The deletion itself needs a separately scoped human authorization.
