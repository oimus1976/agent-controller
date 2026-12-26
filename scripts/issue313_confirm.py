"""Stage 3B. Connect one owner action to the existing #316 one-shot.

``plan`` and ``saved`` only read. ``run`` is reachable only through an elevated
process; the owner then types the password in the #316 credential dialog. The
arguments are not proof of consent and grant no authority.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_controller.private_ci_phase0_deferred import write_exclusive
from agent_controller.private_ci_pilot_identity import parse_pilot_identity_freeze_bytes
from scripts import collect_private_ci_phase0_with_target_hold as one_shot
from scripts import issue313_readonly as check

# 0, 2, 3 and 4 are the #316 exit codes and pass through unchanged.
EXIT_CHANGED = 10
EXIT_USED = 11
ALL_PASS = ["PASS"] * 7 + ["SKIP"]
READ_ERRORS = (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError)


def is_elevated():
    import ctypes

    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def uac_prompts():
    """True only if elevation always asks on the secure desktop."""
    import winreg

    path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        enabled, secure, consent = (
            winreg.QueryValueEx(key, name)[0]
            for name in ("EnableLUA", "PromptOnSecureDesktop", "ConsentPromptBehaviorAdmin")
        )
    # 0 elevates silently. python.exe is not a Windows binary, so 5 also asks.
    return enabled == 1 and secure == 1 and consent in (1, 2, 3, 4, 5)


def tree_matches(freeze):
    if str(check.ROOT).casefold() != freeze.controller_tree.casefold():
        return False
    head = check._run(check.GIT, "--no-optional-locks", "rev-parse", "--verify", "HEAD")
    changes = check._run(check.GIT, "--no-optional-locks", "status", "--porcelain",
                         "--untracked-files=all")
    if head.returncode or changes.returncode:
        raise ValueError("controller tree unavailable")
    return head.stdout.strip() == freeze.controller_main_sha and not changes.stdout


def _header(digest):
    return f"RUN313/1 {digest}\n"


def records(root, digest):
    """Contents of every attempt for this freeze, and the next free path."""
    found = []
    while True:
        path = root / f"issue313-run-{digest[:16]}-{len(found) + 1:02}.txt"
        try:
            check.checked_stat(path)
        except FileNotFoundError:
            return found, path
        found.append(path.read_text(encoding="ascii"))


def plan(*, elevated):
    """Return (status, details). Only READY may lead to a run."""
    root = Path(check.AUTHORITATIVE_EVIDENCE_ROOT)
    # An already elevated window would skip the UAC prompt.
    if is_elevated() is not elevated or not uac_prompts():
        return "UAC", {}
    raw = check.read_freeze(root)
    freeze = parse_pilot_identity_freeze_bytes(raw)
    if not tree_matches(freeze):
        return "TREE", {}
    digest = hashlib.sha256(raw).hexdigest()
    # Only a verified #316 BLOCKED (2) leaves nothing to resolve. A running,
    # interrupted, uncertain or successful attempt keeps this freeze closed.
    if any(text != _header(digest) + "RESULT 2\n" for text in records(root, digest)[0]):
        return "USED", {}
    return "READY", {
        "repository": freeze.repository,
        "pr": freeze.pull_request_number,
        "target": freeze.target_sha,
        "freeze": digest,
    }


def run(expected):
    """Elevated side: repeat every check, then call the one-shot exactly once."""
    root = Path(check.AUTHORITATIVE_EVIDENCE_ROOT)
    try:
        if list(check.inspect().values()) != ALL_PASS:
            return EXIT_CHANGED
        status, details = plan(elevated=True)
        if status == "USED":
            return EXIT_USED
        if status != "READY" or details["freeze"] != expected:
            return EXIT_CHANGED
        record = records(root, expected)[1]
        write_exclusive(record, _header(expected).encode("ascii"))
    except FileExistsError:
        return EXIT_USED
    except READ_ERRORS:
        return EXIT_CHANGED
    code = one_shot.run(expected, preflight_only=False)
    with record.open("ab") as target:
        target.write(f"RESULT {code}\n".encode("ascii"))
        target.flush()
        os.fsync(target.fileno())
    return code


def saved(expected):
    root = Path(check.AUTHORITATIVE_EVIDENCE_ROOT)
    found = records(root, expected)[0]
    return (bool(found) and found[-1] == _header(expected) + "RESULT 0\n"
            and not check.slot_free(root))


def main(args):
    if args == ["plan"]:
        try:
            status, details = plan(elevated=False)
        except READ_ERRORS:
            status, details = "UNKNOWN", {}
        print("PLAN313/1 " + json.dumps({"status": status, **details}))
        return 0
    if len(args) != 2 or not re.fullmatch("[0-9a-f]{64}", args[1]):
        return EXIT_CHANGED
    if args[0] == "run":
        return run(args[1])
    if args[0] == "saved":
        try:
            confirmed = saved(args[1])
        except READ_ERRORS:
            confirmed = False
        print("SAVED313/1 " + ("YES" if confirmed else "NO"))
        return 0
    return EXIT_CHANGED


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]) if sys.platform == "win32" else EXIT_CHANGED)
