"""Stored target credential for unattended private-CI phases (#362).

The owner runs ``scripts/Set-PrivateCiTargetCredential.ps1`` once. It gives the
target account a random password and stores it with Windows DPAPI for the broker
user. Phases 0, 4 and 5 read that store instead of opening a credential dialog,
and stop when it is missing or unusable. Nothing here handles the password.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable


TARGET_CREDENTIAL_STORE_PATH = (
    r"C:\Users\c-admin\.agent-controller\private-ci\ac-runner.credential.clixml"
)
TARGET_CREDENTIAL_CHECK_FILENAME = "Test-PrivateCiTargetCredential.ps1"
TARGET_CREDENTIAL_VALID = "TARGET_CREDENTIAL_VALID"


def stored_credential_lines(phase: str) -> list[str]:
    """Render the one credential load the operator-step AST gate accepts."""
    return [
        f"$BridgeTargetCredentialPath = '{TARGET_CREDENTIAL_STORE_PATH}'",
        f"if (-not (Test-Path -LiteralPath $BridgeTargetCredentialPath -PathType Leaf)) {{ throw '{phase} stored target credential is missing' }}",
        "$BridgeTargetCredential = Import-Clixml -LiteralPath $BridgeTargetCredentialPath",
        f"if ($BridgeTargetCredential -isnot [System.Management.Automation.PSCredential]) {{ throw '{phase} stored target credential is invalid' }}",
        f"if ($BridgeTargetCredential.UserName -ine $BridgeQualifiedTargetIdentity) {{ throw '{phase} target credential identity mismatch' }}",
    ]


def require_stored_target_credential(
    run: Callable[..., object], controller_root: Path, phase: str
) -> None:
    """Prove the store works before a one-time approval is consumed.

    The check starts one short whoami.exe as the target account. Only its
    fixed status and reason lines are repeated in the error.
    """
    script = controller_root / "scripts" / TARGET_CREDENTIAL_CHECK_FILENAME
    completed = run(
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
    )
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if completed.returncode == 0 and lines[:1] == [TARGET_CREDENTIAL_VALID]:
        return
    detail = " ".join(
        line
        for line in lines
        if line.startswith(("TARGET_CREDENTIAL_", "reason="))
    )
    raise RuntimeError(
        f"{phase} stored target credential unusable; approval not consumed: "
        + (detail or f"check exit {completed.returncode}")
    )
