from hashlib import sha256
from pathlib import Path
import unittest
from scripts.issue_338_operator_check import FIXTURE_SHA

class FixturePinTest(unittest.TestCase):
    def test_checked_in_synthetic_fixture_matches_gate(self):
        p=Path(__file__).parent/'fixtures'/'issue338'/'fixture.md'
        raw=p.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),FIXTURE_SHA)
        self.assertNotEqual(sha256(raw+b'changed').hexdigest(),FIXTURE_SHA)
