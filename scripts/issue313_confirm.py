"""Stage 3B. Connect one owner action to the existing #316 one-shot.

``plan`` and ``saved`` only read. ``run`` is reachable only through an elevated
process that the owner consents to; #316 then reads the stored credential (#362). The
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
    # Last, so that a stray file in the tree cannot shadow the standard library.
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from agent_controller.private_ci_phase0_deferred import write_exclusive
from agent_controller.private_ci_phase0_evidence import (
    phase0_freeze_mismatch_reason_codes, validate_phase0_evidence_bytes,
)
from agent_controller.private_ci_pilot_identity import parse_pilot_identity_freeze_bytes
from scripts import collect_private_ci_phase0_with_target_hold as one_shot
from scripts import issue313_readonly as check

# 0, 2, 3 and 4 are the #316 exit codes and pass through unchanged.
EXIT_UNCERTAIN = 1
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


def _importable_leftover(line):
    # Git ignores *.pyc, but Python imports one found outside __pycache__.
    return not line.startswith("!! ") or (
        line.rstrip('"').endswith(".pyc") and "__pycache__/" not in line)


def tree_matches(freeze):
    if str(check.ROOT).casefold() != freeze.controller_tree.casefold():
        return False
    head = check._run(check.GIT, "--no-optional-locks", "rev-parse", "--verify", "HEAD")
    changes = check._run(check.GIT, "--no-optional-locks", "status", "--porcelain",
                         "--untracked-files=all", "--ignored")
    if head.returncode or changes.returncode:
        raise ValueError("controller tree unavailable")
    return (head.stdout.strip() == freeze.controller_main_sha
            and not any(map(_importable_leftover, changes.stdout.splitlines())))


def _header(digest):
    return f"RUN313/1 {digest}\n"


def records(root, digest):
    """Contents of every attempt for this freeze, or None if one is missing."""
    prefix = f"issue313-run-{digest[:16]}-"
    names = sorted(path.name for path in root.iterdir() if path.name.startswith(prefix))
    if names != [f"{prefix}{number:02}.txt" for number in range(1, len(names) + 1)]:
        return None
    found = []
    for name in names:
        check.checked_stat(root / name)
        found.append((root / name).read_text(encoding="ascii"))
    return found


def next_record(root, digest):
    """Path for one new attempt, or None while any earlier one is unresolved.

    Only a verified #316 BLOCKED (2) leaves nothing to resolve. A running,
    interrupted, uncertain or successful attempt keeps this freeze closed. An
    unresolved attempt of another freeze also blocks: a new baseline would
    otherwise accept whatever state that attempt left behind.
    """
    own = f"issue313-run-{digest[:16]}-"
    for path in root.iterdir():
        if path.name.startswith("issue313-run-") and not path.name.startswith(own):
            check.checked_stat(path)
            if not path.read_text(encoding="ascii").endswith(("\nRESULT 0\n", "\nRESULT 2\n")):
                return None
    found = records(root, digest)
    if found is None or any(text != _header(digest) + "RESULT 2\n" for text in found):
        return None
    return root / f"{own}{len(found) + 1:02}.txt"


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
    if next_record(root, digest) is None:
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
        # First, so that a state left by an earlier attempt is reported as such.
        if next_record(root, expected) is None:
            return EXIT_USED
        if list(check.inspect().values()) != ALL_PASS:
            return EXIT_CHANGED
        status, details = plan(elevated=True)
        if status == "USED":
            return EXIT_USED
        if status != "READY" or details["freeze"] != expected:
            return EXIT_CHANGED
        # Judge the records again together with the name to claim, so that an
        # attempt that started after plan() either blocks here or wins the name.
        record = next_record(root, expected)
        if record is None:
            return EXIT_USED
        write_exclusive(record, _header(expected).encode("ascii"))
    except FileExistsError:
        return EXIT_USED
    except READ_ERRORS:
        return EXIT_CHANGED
    code = one_shot.run(expected, preflight_only=False)
    if code == one_shot.EXIT_BLOCKED:
        # #316 also returns this if it fails after saving, e.g. on a full disk.
        try:
            unsaved = check.slot_free(root)
        except READ_ERRORS:
            unsaved = False
        if not unsaved:
            code = EXIT_UNCERTAIN
    with record.open("ab") as target:
        target.write(f"RESULT {code}\n".encode("ascii"))
        target.flush()
        os.fsync(target.fileno())
    return code


def saved(expected):
    """True only if the result can be read back, is valid and is for this freeze."""
    root = Path(check.AUTHORITATIVE_EVIDENCE_ROOT)
    found = records(root, expected)
    if not found or found[-1] != _header(expected) + "RESULT 0\n":
        return False
    raw = check.read_freeze(root)
    if hashlib.sha256(raw).hexdigest() != expected:
        return False
    evidence = validate_phase0_evidence_bytes(check.read_file(root / check.SLOT))
    return not phase0_freeze_mismatch_reason_codes(
        evidence, parse_pilot_identity_freeze_bytes(raw))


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
