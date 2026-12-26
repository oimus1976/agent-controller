"""Stage 3A. Local observations only; never launch a hold or issue evidence."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from agent_controller.operator_step_gate import AUTHORITATIVE_EVIDENCE_ROOT
from agent_controller.private_ci_phase0_target_hold import (
    POWERSHELL_EXECUTABLE, read_target_profile_state, target_password_usable,
    target_state_idle,
)
from agent_controller.private_ci_pilot_identity import (
    PRIVATE_CI_BROKER_IDENTITY, PRIVATE_CI_HOST, PRIVATE_CI_TARGET_IDENTITY,
    parse_pilot_identity_freeze_bytes,
)

FIELDS = ("host", "account", "idle", "expiry", "runner", "slot", "binding", "live")
SLOT = "issue216-phase0-canonical.json"
FREEZE = "issue216-pilot-identity-freeze.json"
GIT = r"C:\Program Files\Git\cmd\git.exe"


def _run(*args):
    # PS7 module paths can break Get-Acl in the Windows PowerShell 5.1 child.
    # Do not forward tokens, Git overrides or other unrelated settings.
    keys = ("SystemRoot", "WINDIR", "COMPUTERNAME", "USERPROFILE", "TEMP", "TMP",
            "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA",
            "APPDATA", "ALLUSERSPROFILE", "ComSpec", "PATHEXT", "OS")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["PATH"] = r"C:\Windows\System32;C:\Windows\System32\WindowsPowerShell\v1.0"
    return subprocess.run(
        args, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=25,
    )


def _ps(expression):
    result = _run(POWERSHELL_EXECUTABLE, "-NoProfile", "-NonInteractive",
                  "-Command", "$ErrorActionPreference='Stop'; " + expression)
    if result.returncode or result.stderr:
        raise ValueError("observation unavailable")
    return json.loads(result.stdout)


def host_matches():
    if socket.gethostname().casefold() != PRIVATE_CI_HOST.casefold():
        return False
    identity = _ps("[Security.Principal.WindowsIdentity]::GetCurrent().Name | ConvertTo-Json")
    if not isinstance(identity, str) or not identity:
        raise ValueError("unknown identity")
    return identity.casefold() == PRIVATE_CI_BROKER_IDENTITY.casefold()


def runners_absent():
    count = _ps(
        "@(Get-CimInstance Win32_Process -Property Name -OperationTimeoutSec 5 "
        """-Filter "Name='Runner.Listener.exe' OR Name='Runner.Worker.exe'").Count | ConvertTo-Json"""
    )
    if type(count) is not int or count < 0:
        raise ValueError("unknown count")
    return count == 0


def checked_stat(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("redirected path")
    return info


def slot_free(root):
    # Never open existing Phase 0 results. Only a missing leaf in a verified
    # directory counts as free. An access error must not look like absence.
    try:
        checked_stat(root / SLOT)
    except FileNotFoundError:
        checked_stat(root)
        return True
    return False


def read_file(path):
    info = checked_stat(path)
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 65536:
        raise ValueError("unreadable file")
    with path.open("rb") as source:
        raw = source.read(65537)
    if len(raw) != info.st_size:
        raise ValueError("file changed")
    return raw


def read_freeze(root):
    return read_file(root / FREEZE)


def binding_status(root):
    try:
        raw = read_freeze(root)
    except FileNotFoundError:
        return "MISSING"
    freeze = parse_pilot_identity_freeze_bytes(raw)
    revision = _run(GIT, "--no-optional-locks", "rev-parse", "--verify", "refs/heads/main")
    sha = revision.stdout.strip()
    if revision.returncode or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("local main unavailable")
    return "PASS" if freeze.controller_main_sha == sha else "FAIL"


def observe(check, *args):
    try:
        value = check(*args)
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        return "UNKNOWN"
    if type(value) is not bool:
        return "UNKNOWN"
    return "PASS" if value else "FAIL"


def account_checks(rows):
    try:
        state = read_target_profile_state(_run, PRIVATE_CI_TARGET_IDENTITY)
    except (OSError, ValueError, subprocess.SubprocessError):
        rows["account"] = rows["idle"] = rows["expiry"] = "UNKNOWN"
        return
    rows["account"] = "PASS" if state["enabled"] and not state["admin"] else "FAIL"
    if rows["account"] == "PASS":
        rows["idle"] = observe(target_state_idle, state)
    rows["expiry"] = ("UNKNOWN" if state["password_expired"] is None
                      else observe(target_password_usable, state))


def inspect():
    rows = dict.fromkeys(FIELDS, "SKIP")
    rows["host"] = observe(host_matches)
    if rows["host"] != "PASS":
        return rows
    account_checks(rows)
    rows["runner"] = observe(runners_absent)
    root = Path(AUTHORITATIVE_EVIDENCE_ROOT)
    try:
        for item in (*reversed(root.parents), root):
            if not stat.S_ISDIR(checked_stat(item).st_mode):
                raise ValueError("invalid evidence root")
    except (OSError, ValueError):
        rows["slot"] = rows["binding"] = "UNKNOWN"
    else:
        rows["slot"] = observe(slot_free, root)
        try:
            rows["binding"] = binding_status(root)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            rows["binding"] = "UNKNOWN"
    # No authenticated plan, elevation, logon or proof of restoration in 3A.
    return rows


def encode(report):
    return "CHECK313/1 " + " ".join(report[key] for key in FIELDS)


if __name__ == "__main__":
    if len(sys.argv) != 1 or sys.platform != "win32":
        raise SystemExit(2)
    try:
        report = inspect()
    except Exception:
        # Never send a native exception or profile payload to the window.
        raise SystemExit(1) from None
    print(encode(report))
