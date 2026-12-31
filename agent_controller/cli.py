import argparse
import json
import math
import sys

from .attention_queue import AttentionCategory
from .advance_pr import advance_pr_once
from .advance_pr_follow import DEFAULT_MAX_ELAPSED, DEFAULT_MAX_POLLS, follow_pr
from .capacity_collect import DEFAULT_CODEX_TIMEOUT_SECONDS
from .inspector import inspect_pr
from .watcher import watch_pr_once, watch_pr_loop
from .executor import plan_action, execute_action
from .reconciler import reconcile_pr_once
from .multi_watch import run_attention_watch
from .review_request import (
    execute_codex_review_request,
    plan_codex_review_request,
)
from .remediation_request import (
    execute_codex_remediation_request,
    plan_codex_remediation_request,
)


def _require_single_pr_target(parser, args):
    if not args.repo or args.pr is None:
        parser.error(f"{args.command} requires --repo and --pr")
    owner_repo = args.repo.split('/')
    if len(owner_repo) != 2 or not all(owner_repo):
        parser.error("--repo must be in OWNER/REPO format")
    return owner_repo


def main():
    parser = argparse.ArgumentParser(description="Agent Controller: PR Inspector")
    parser.add_argument(
        "command",
        choices=[
            "inspect-pr",
            "advance-pr",
            "watch-pr",
            "act-pr",
            "reconcile-pr",
            "attention-queue",
            "request-codex-review",
            "request-codex-remediation",
        ],
        help="Command to run",
    )
    parser.add_argument("--repo", help="Target repository in OWNER/REPO format")
    parser.add_argument("--pr", type=int, help="Target pull request number")
    parser.add_argument("--allowed-paths", nargs='*', help="List of allowed glob patterns for files (e.g. 'src/*' '*.py')")
    parser.add_argument("--denied-paths", nargs='*', help="List of denied glob patterns for files")
    parser.add_argument("--allow-docs-only", action='store_true', help="Allow PRs that only change documentation/config")

    parser.add_argument("--once", action='store_true', help="Run a single deterministic observation or reconciliation cycle")
    parser.add_argument("--state-file", default=".pr_state.json", help="Path to local state/evidence file")
    parser.add_argument("--interval", type=int, default=60, help="Polling interval in seconds for loop mode")

    parser.add_argument("--follow", action="store_true", help="Bounded advance-pr polling")
    parser.add_argument("--expected-head", help="Exact lowercase SHA for advance-pr --follow")
    parser.add_argument("--max-polls", type=int, help=f"Maximum follow observations (default: {DEFAULT_MAX_POLLS})")
    parser.add_argument("--max-elapsed-seconds", type=float, help=f"Maximum follow duration (default: {DEFAULT_MAX_ELAPSED})")
    parser.add_argument("--result-file", help="Terminal JSON path for advance-pr --follow")
    parser.add_argument("--notify-mode", choices=("none", "bell", "windows-toast", "command"),
                        help="Optional terminal notification for advance-pr --follow")
    parser.add_argument("--notify-command", help="Local executable (or .py file) passed the terminal result path")

    parser.add_argument("--policy", help="Path to explicit local policy JSON file")
    parser.add_argument("--receipts-file", default=".action_receipts.json", help="Path to action receipts file (reconcile-pr)")
    parser.add_argument("--apply", action='store_true', help="Actually perform authorized GitHub writes")
    parser.add_argument("--codex-task-observation", help="Optional JSON file of operator-observed Codex task state (advance-pr)")
    parser.add_argument(
        "--codex-live-capacity",
        action='store_true',
        help="Collect live Codex rate-limit capacity via local codex app-server for executable advance-pr requests",
    )
    parser.add_argument(
        "--codex-command",
        help="Codex executable for --codex-live-capacity (default: --codex-bin or 'codex')",
    )
    parser.add_argument(
        "--codex-timeout",
        type=float,
        default=None,
        help="Timeout in seconds for --codex-live-capacity (default: 30)",
    )

    parser.add_argument("--targets-file", help="JSON target list for attention-queue")

    parser.add_argument(
        "--codex-bin",
        help="Codex executable for --codex-live-capacity (alias of --codex-command)",
    )

    args = parser.parse_args()

    follow_options = (args.expected_head, args.max_polls, args.max_elapsed_seconds,
                      args.result_file, args.notify_mode, args.notify_command)
    if args.follow and (args.command != "advance-pr" or args.once):
        parser.error("--follow is for advance-pr without --once")
    if not args.follow and any(option is not None for option in follow_options):
        parser.error("follow options require advance-pr --follow")
    if (args.notify_mode == "command") != bool(args.notify_command):
        parser.error("--notify-command is required in command mode and unsupported in other modes")

    if args.command == "attention-queue":
        if not args.targets_file:
            parser.error("attention-queue requires --targets-file")
        try:
            with open(args.targets_file, 'r', encoding='utf-8') as handle:
                targets = json.load(handle)
            queue = run_attention_watch(targets)
            print(json.dumps(queue, indent=2))
        except Exception as e:
            print(f"Error building attention queue: {e}", file=sys.stderr)
            sys.exit(1)
        return

    owner, repo = _require_single_pr_target(parser, args)

    policy = {
        'allowed_paths': args.allowed_paths,
        'denied_paths': args.denied_paths,
        'allow_docs_only': args.allow_docs_only
    }

    if args.command == "advance-pr":
        if not args.codex_live_capacity:
            if args.codex_command is not None or args.codex_timeout is not None:
                parser.error(
                    "--codex-command and --codex-timeout require --codex-live-capacity for advance-pr"
                )
            advance_kwargs = {"live_capacity": False}
        else:
            if (
                args.codex_command is not None
                and args.codex_bin is not None
                and args.codex_command != args.codex_bin
            ):
                parser.error("specify at most one of --codex-command and --codex-bin")
            codex_command = (
                args.codex_command
                if args.codex_command is not None
                else (args.codex_bin if args.codex_bin is not None else "codex")
            )
            if not codex_command.strip():
                parser.error("--codex-command must not be empty")
            codex_timeout = (
                DEFAULT_CODEX_TIMEOUT_SECONDS
                if args.codex_timeout is None
                else args.codex_timeout
            )
            if not math.isfinite(codex_timeout) or codex_timeout <= 0:
                parser.error("--codex-timeout must be a positive finite number")
            advance_kwargs = {
                "live_capacity": True,
                "codex_command": codex_command,
                "codex_timeout": codex_timeout,
            }
        try:
            task_observation = None
            if args.codex_task_observation:
                with open(args.codex_task_observation, encoding="utf-8-sig") as handle:
                    task_observation = json.load(handle)
                if not isinstance(task_observation, dict):
                    raise ValueError("Codex task observation must be an object")
            target = dict(owner=owner, repo=repo, pr_number=args.pr, policy_path=args.policy,
                          scope_policy=policy, apply=args.apply, task_observation=task_observation,
                          **advance_kwargs)
            if args.follow:
                result = follow_pr(
                    **target, expected_head=args.expected_head, interval=args.interval,
                    max_polls=DEFAULT_MAX_POLLS if args.max_polls is None else args.max_polls,
                    max_elapsed_seconds=(DEFAULT_MAX_ELAPSED if args.max_elapsed_seconds is None
                                         else args.max_elapsed_seconds),
                    result_file=args.result_file, notify_mode=args.notify_mode or "none",
                    notify_command=args.notify_command,
                )
            else:
                result = advance_pr_once(**target)
            print(json.dumps(result, indent=2))
        except Exception as e:
            print(f"Error advancing PR: {e}", file=sys.stderr)
            sys.exit(1)
    elif args.command == "inspect-pr":
        try:
            result = inspect_pr(owner, repo, args.pr, scope_policy=policy)
            print(f"PR State: {result['classification']}")
            print(f"Head SHA: {result['head_sha']}")
            print(f"Base Branch: {result['base_branch']}")
            print(f"Draft: {result['draft']}")
            print(f"Merged: {result['merged']}")
        except Exception as e:
            print(f"Error inspecting PR: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "watch-pr":
        try:
            if args.once:
                observation = watch_pr_once(owner, repo, args.pr, args.state_file, scope_policy=policy)
                print(json.dumps(observation, indent=2))
            else:
                print(f"Watching PR {owner}/{repo}#{args.pr} every {args.interval} seconds...", file=sys.stderr)
                watch_pr_loop(owner, repo, args.pr, args.state_file, args.interval, scope_policy=policy)
        except Exception as e:
            print(f"Error watching PR: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "act-pr":
        try:
            plan = plan_action(owner, repo, args.pr, "ENSURE_DRAFT", args.policy)
            print("PLAN:")
            print(json.dumps(plan, indent=2))
            result = execute_action(plan, owner, repo, args.pr, apply=args.apply)
            print("EXECUTION:")
            print(json.dumps(result, indent=2))
            if result.get("final_outcome") in ["BLOCKED", "FAILED"]:
                sys.exit(1)
        except Exception as e:
            print(f"Error acting on PR: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "request-codex-review":
        try:
            plan = plan_codex_review_request(
                owner=owner,
                repo=repo,
                pr_number=args.pr,
                policy_path=args.policy,
                scope_policy=policy,
            )
            print("PLAN:")
            print(json.dumps(plan, indent=2))
            result = execute_codex_review_request(
                plan=plan,
                owner=owner,
                repo=repo,
                pr_number=args.pr,
                policy_path=args.policy,
                apply=args.apply,
            )
            print("EXECUTION:")
            print(json.dumps(result, indent=2))
            if result.get("final_outcome") in ["BLOCKED", "FAILED"]:
                sys.exit(1)
        except Exception as e:
            print(f"Error requesting Codex review: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "request-codex-remediation":
        try:
            plan = plan_codex_remediation_request(
                owner=owner,
                repo=repo,
                pr_number=args.pr,
                policy_path=args.policy,
                scope_policy=policy,
            )
            print("PLAN:")
            print(json.dumps(plan, indent=2))
            result = execute_codex_remediation_request(
                plan=plan,
                owner=owner,
                repo=repo,
                pr_number=args.pr,
                policy_path=args.policy,
                apply=args.apply,
            )
            print("EXECUTION:")
            print(json.dumps(result, indent=2))
            if result.get("final_outcome") in ["BLOCKED", "FAILED"]:
                sys.exit(1)
        except Exception as e:
            print(f"Error requesting Codex remediation: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "reconcile-pr":
        try:
            if not args.once:
                print("Error: reconcile-pr currently requires --once flag", file=sys.stderr)
                sys.exit(1)
            result = reconcile_pr_once(
                owner, repo, args.pr,
                state_file=args.state_file,
                policy_file=args.policy,
                receipts_file=args.receipts_file,
                apply=args.apply
            )
            print(json.dumps(result, indent=2))
            plan = result.get("action_plan") or {}
            exec_res = result.get("execution_result") or {}
            if plan.get("decision") == "BLOCKED" or exec_res.get("final_outcome") in ["BLOCKED", "FAILED"]:
                sys.exit(1)
        except Exception as e:
            print(f"Error reconciling PR: {e}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
