import contextlib
import io
import json
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

from scripts import dashboard_probe as d
from scripts import dashboard_operator as gate


def listing(revision=1):
    return CompletedProcess([], 0, b"Remote working directory: /site/dashboard\n"
                            b"-rw-r--r-- 1 user group 900 Jan 1 00:00 index.html\n",
                            f'debug2: Server supports extension "posix-rename@openssh.com" revision {revision}\n'.encode())


def hashes():
    return ("\n".join([d.OLD, *list(d.FILES.values())[1:]]) + "\n").encode()


class Diagnostic(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cfg = dict(sftp_target="publisher@example.invalid", sftp_dashboard_dir="/site/dashboard",
                        sftp_key="secret")
        self.plan = dict(known_hosts="hosts", openssh="bin")

    def exercise(self, responses):
        stdout = io.StringIO()
        with patch.object(d, "preflight", return_value=self.cfg), patch.object(
                d, "run", side_effect=responses) as run, contextlib.redirect_stdout(stdout):
            code = d.diagnose(self.root, self.plan)
        text = stdout.getvalue()
        self.assertNotIn("secret", text)
        self.assertEqual(json.loads(text), json.loads((self.root / "dashboard-result.json").read_bytes()))
        return code, json.loads(text), run.call_args_list

    def test_exact_read_only_requests(self):
        code, report, calls = self.exercise([listing(), CompletedProcess([], 0, hashes())])
        self.assertEqual(code, 0)
        self.assertEqual(report["candidateMatches"], 7)
        self.assertEqual(report["referenceMatches"], 3)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[1], b'cd "/site/dashboard"\npwd\nls -l index.html\nbye\n')
        self.assertEqual(calls[1].args[0][-1].split(),
                         ["sha256", "-q"] + ["/site/dashboard/" + k for k in d.FILES])
        for call in calls:
            self.assertIn("-oStrictHostKeyChecking=yes", call.args[0])
            self.assertIn("-oIdentityAgent=none", call.args[0])

    def test_wrong_revision_stops_before_ssh(self):
        code, _, calls = self.exercise([listing(10)])
        self.assertEqual((code, len(calls)), (1, 1))

    def test_exception_redacted(self):
        code, report, calls = self.exercise([OSError("secret")])
        self.assertEqual((code, report["stage"], len(calls)), (1, "SFTP_LIST", 1))

    def test_failed_exit_even_with_valid_hashes(self):
        code, report, _ = self.exercise([listing(), CompletedProcess([], 255, hashes())])
        self.assertEqual((code, report["candidateMatches"]), (1, 0))

    def test_malformed_output(self):
        for raw in (b"", hashes().upper(), hashes() + b"\n", hashes()[:-3], b"\xff"):
            with self.assertRaises(ValueError):
                d.compare(raw)

    def test_drift(self):
        changed = hashes().replace(d.OLD.encode(), b"0" * 64)
        self.assertEqual(self.exercise([listing(), CompletedProcess([], 0, changed)])[0], 1)

    def test_existing_result_blocks(self):
        (self.root / "dashboard-result.json").write_bytes(b"old")
        with patch.object(d, "probe") as probe, self.assertRaises(FileExistsError):
            d.diagnose(self.root, {})
        probe.assert_not_called()

    def test_low_integrity(self):
        plan = dict(host="host", localappdata="profile", sid="S-1-5-21")
        with patch.object(d.socket, "gethostname", return_value="host"), patch.dict(
                d.os.environ, LOCALAPPDATA="profile"), patch.object(
                d, "local", side_effect=[b"user,S-1-5-21", b"S-1-16-4096"]), self.assertRaises(ValueError):
            d.identity(plan)

    def test_gate(self):
        source = Path(d.__file__).read_bytes()
        gate.validate_source(source)
        with self.assertRaises(ValueError):
            gate.validate_source(source + b"\nprint(0)")
        with self.assertRaises(ValueError):
            gate.validate_plan(b"{}")

    def test_identity_requires_exact_task_principal(self):
        plan = dict(host="host", localappdata="profile", sid="S-1-5-21", task="task")
        xml = (b'<Task xmlns="urn:test"><Principals><Principal><UserId>S-1-5-21</UserId>'
               b'<LogonType>InteractiveToken</LogonType></Principal></Principals></Task>')
        with patch.object(d.socket, "gethostname", return_value="host"), patch.dict(
                d.os.environ, LOCALAPPDATA="profile"), patch.object(
                d, "local", side_effect=[b"user,S-1-5-21", b"S-1-16-8192", xml]):
            d.identity(plan)

    def test_preflight_checks_key_and_lock(self):
        plan = dict(state=str(self.root), pending_sha256="pending", git="git", repo="repo",
                    dist="dist", config="cfg", config_sha256="config", openssh="bin",
                    known_hosts="hosts", known_hosts_sha256="known", public_key_sha256="public")
        cfg = dict(self.cfg, openssh_dir="bin", sftp_host_fingerprint="SHA256:bad")
        with patch.object(d, "identity"), patch.object(d, "checked", return_value=json.dumps(cfg)), \
                patch.object(d, "local", side_effect=[d.HEAD.encode(), b"host ssh-ed25519 YQ=="]) as calls:
            with self.assertRaises(ValueError):
                d.preflight(plan)
            self.assertEqual(calls.call_count, 2)
            (self.root / "run.lock").touch()
            with self.assertRaises(ValueError):
                d.preflight(plan)
            self.assertEqual(calls.call_count, 2)

    def test_connection_category(self):
        code, report, calls = self.exercise([CompletedProcess([], 255, b"", b"Offering public key: secret")])
        self.assertEqual((code, report["connection"], len(calls)), (1, "KEY_OFFERED", 1))

    def test_operator_entry_offline(self):
        import hashlib
        from types import SimpleNamespace

        source = Path(d.__file__).read_bytes()
        plan = dict.fromkeys(gate.FIELDS, str(self.root))
        raw = json.dumps(plan).encode()
        (self.root / "dashboard-plan-v2.json").write_bytes(raw)
        flags = SimpleNamespace(isolated=True, no_site=True, dont_write_bytecode=True, optimize=0)

        # Exercise the entry gate with a local synthetic payload. Never launch a child.
        payload = b"def diagnose(folder, plan):\n    return 42\n"
        fake = SimpleNamespace(platform="win32", argv=["entry"], flags=flags, dont_write_bytecode=True)
        (self.root / "dashboard_probe.py").write_bytes(payload)
        with patch.object(gate, "sys", fake), patch.object(Path, "cwd", return_value=self.root), \
                patch.object(gate, "__file__", str(self.root / "entry.py")), \
                patch.object(gate, "PLAN", hashlib.sha256(raw).hexdigest()), \
                patch.object(gate, "SOURCE", hashlib.sha256(payload).hexdigest()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 42)
            fake.argv.append("extra")
            self.assertEqual(gate.main(), 1)
            fake.argv.pop()
            (self.root / "dashboard_probe.py").write_bytes(source)
            self.assertEqual(gate.main(), 1)
