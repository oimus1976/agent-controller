from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from agent_controller.private_ci_target_credential import (
    TARGET_CREDENTIAL_STORE_PATH,
    require_stored_target_credential,
)

ROOT = Path(__file__).resolve().parents[1]


class StoredTargetCredentialTests(unittest.TestCase):
    def check(self, returncode, stdout):
        calls = []

        def run(*command):
            calls.append(command)
            return SimpleNamespace(returncode=returncode, stdout=stdout)

        require_stored_target_credential(run, ROOT, "Phase 4")
        return calls

    def test_valid_store_passes_without_a_prompt(self):
        calls = self.check(0, "TARGET_CREDENTIAL_VALID\nidentity=x\n")
        self.assertEqual(len(calls), 1)
        self.assertIn("-NonInteractive", calls[0])

    def test_every_other_outcome_stops_with_a_fixed_reason_only(self):
        cases = (
            (3, "TARGET_CREDENTIAL_STORE_INVALID\nreason=missing\n", "reason=missing"),
            (1, "TARGET_CREDENTIAL_INVALID\nreason=win32_1326\nmessage=SENSITIVE\n", "reason=win32_1326"),
            (1, "TARGET_CREDENTIAL_VALID\n", "TARGET_CREDENTIAL_VALID"),
            (0, "", "check exit 0"),
            (0, "noise\nTARGET_CREDENTIAL_VALID\n", "TARGET_CREDENTIAL_VALID"),
        )
        for returncode, stdout, expected in cases:
            with self.subTest(stdout=stdout), self.assertRaises(RuntimeError) as caught:
                self.check(returncode, stdout)
            self.assertIn("approval not consumed", str(caught.exception))
            self.assertIn(expected, str(caught.exception))
            self.assertNotIn("SENSITIVE", str(caught.exception))

    def test_every_script_uses_the_same_store_and_none_prompts(self):
        for name in (
            "Set-PrivateCiTargetCredential.ps1",
            "Test-PrivateCiTargetCredential.ps1",
            "Issue316-TargetProfileHold.ps1",
            "Invoke-PrivateCiAstAttestation.ps1",
        ):
            text = (ROOT / "scripts" / name).read_text(encoding="ascii")
            with self.subTest(name):
                self.assertEqual(text.count(TARGET_CREDENTIAL_STORE_PATH), 1)
                self.assertNotIn("get-credential", text.lower())

    def test_target_probe_covers_the_store_root(self):
        text = (ROOT / "scripts" / "Invoke-PrivateCiPhase4TargetProbe.ps1").read_text(encoding="utf-8")
        root = str(TARGET_CREDENTIAL_STORE_PATH).rsplit("\\", 2)[0]
        self.assertIn(f"'{root}'", text)


if __name__ == "__main__":
    unittest.main()
