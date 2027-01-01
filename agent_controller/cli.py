import argparse
import json
import sys

from .advance_pr import advance_pr_once
from .inspector import inspect_pr


def main():
    parser = argparse.ArgumentParser(description="Agent Controller: verdict on a PR's exact head (read-only)")
    parser.add_argument("command", choices=["inspect-pr", "advance-pr"])
    parser.add_argument("--repo", required=True, help="Target repository in OWNER/REPO format")
    parser.add_argument("--pr", type=int, required=True, help="Target pull request number")
    parser.add_argument("--allowed-paths", nargs="*", help="Allowed glob patterns for changed files")
    parser.add_argument("--denied-paths", nargs="*", help="Denied glob patterns for changed files")
    parser.add_argument("--allow-docs-only", action="store_true", help="Allow PRs that only change documentation/config")
    args = parser.parse_args()
    target = args.repo.split("/")
    if len(target) != 2 or not all(target):
        parser.error("--repo must be in OWNER/REPO format")
    owner, repo = target
    policy = {"allowed_paths": args.allowed_paths, "denied_paths": args.denied_paths,
              "allow_docs_only": args.allow_docs_only}
    try:
        if args.command == "advance-pr":
            print(json.dumps(advance_pr_once(owner=owner, repo=repo, pr_number=args.pr, scope_policy=policy), indent=2))
        else:
            result = inspect_pr(owner, repo, args.pr, scope_policy=policy)
            print(f"PR State: {result['classification']}")
            print(f"Head SHA: {result['head_sha']}")
            print(f"Base Branch: {result['base_branch']}")
            print(f"Draft: {result['draft']}")
            print(f"Merged: {result['merged']}")
    except Exception as e:
        print(f"Error running {args.command}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
