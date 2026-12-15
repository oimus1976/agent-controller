import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agent_controller.private_ci_phase5_result import phase5_result_bytes
from tests.test_private_ci_phase6_contract import phase5_evidence


class Phase6PreviewCliTest(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = directory / "fictional-phase5.json"
        self.raw = phase5_result_bytes(phase5_evidence())
        self.file.write_bytes(self.raw)
        self.binding = phase5_evidence().binding
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def invoke(self, **changes):
        args = {
            "phase5-evidence": str(self.file),
            "evidence-sha256": self.digest,
            "repo": self.binding.repository,
            "pr": str(self.binding.pull_request_number),
            "head": self.binding.target_sha,
        } | changes
        command = [sys.executable, "-B", "-m", "scripts.preview_private_ci_phase6"]
        for key, value in args.items():
            command += ["--" + key, value]
        return subprocess.run(command, capture_output=True, text=True, timeout=20)

    def test_exact_input_produces_stable_read_only_preview(self):
        one = self.invoke()
        two = self.invoke()
        self.assertEqual((one.returncode, two.returncode), (0, 0))
        self.assertEqual(one.stdout, two.stdout)
        data = json.loads(one.stdout)
        self.assertEqual(data["status"], "PREVIEW_ONLY")
        self.assertFalse(data["authority_granted"])
        self.assertRegex(data["phase6_plan_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), self.raw)

    def test_rejects_stale_head_or_wrong_repository_or_wrong_pr(self):
        for changes in ({"head": "f" * 40}, {"repo": "other/other"}, {"pr": "44"}):
            with self.subTest(changes=changes):
                result = self.invoke(**changes)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertFalse(json.loads(result.stderr)["authority_granted"])

    def test_rejects_mutated_evidence_even_if_valid_json(self):
        self.file.write_bytes(self.raw + b" ")
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")

    def test_rejects_malformed_evidence_with_matching_digest(self):
        self.file.write_bytes(b"{}")
        result = self.invoke(**{"evidence-sha256": hashlib.sha256(b"{}").hexdigest()})
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
