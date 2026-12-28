from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import ai_usage_auto_update as update


OLD = "2026-11-18T11:00:00.000Z"
NEW = datetime(2026, 11, 18, 12, tzinfo=timezone.utc)


def observation(provider, remaining, observed_at=OLD):
    return {
        "provider": provider, "capacity_pool": "weekly", "remaining_fraction": remaining,
        "reset_at": "2026-11-23T00:00:00.000Z", "availability": "AVAILABLE",
        "capacity_unit": "fraction", "observed_at": observed_at,
        "source": {"last_verified_at": observed_at},
    }


def document(*rows):
    return {"version": "1.0", "document_kind": "ai-usage-observations", "observations": list(rows)}


class SftpDiagnosticsTests(unittest.TestCase):
    config = dict(openssh_dir="PRIVATE", sftp_key="PRIVATE", sftp_target="PRIVATE",
                  sftp_dashboard_dir="/PRIVATE/dashboard")

    def test_host_key_preflight_never_exposes_command_or_path(self):
        config = dict(self.config, sftp_target="user@PRIVATE.invalid")
        for error, label in ((subprocess.TimeoutExpired(["PRIVATE", "-F", "PRIVATE.invalid"], 1), "timeout"),
                             (PermissionError("PRIVATE"), "local-io")):
            with patch.object(subprocess, "run", side_effect=error) as call:
                with self.assertRaises(update.SftpFailure) as exc:
                    update.verify_server(config, Path("."), [])
                self.assertEqual(str(exc.exception), f"Host key preflight: {label}")
                call.assert_called_once()

    def test_classifies_only_fixed_labels(self):
        for detail, label in (
            ("Could not resolve hostname", "dns"),
            ("Host key verification failed", "host-key"),
            ("Load key PRIVATE: Permission denied", "identity"),
            ("Permission denied (publickey)", "authentication"),
            ("Connection refused", "connect"),
            ("Connection timed out", "timeout"),
            ("remote open: Permission denied", "permission"),
            ("Connection reset by peer", "disconnect"),
            ("unrecognized message", "unknown"),
        ):
            result = subprocess.CompletedProcess([], 255, "PRIVATE", detail + " PRIVATE")
            with self.subTest(label=label), patch.object(subprocess, "run", return_value=result) as call:
                with self.assertLogs(update.LOG, "WARNING") as logs:
                    with self.assertRaises(update.SftpFailure) as exc:
                        update.sftp_commands(self.config, Path("."), ["rename PRIVATE PRIVATE"])
                self.assertEqual(str(exc.exception), f"SFTP failure: {label} (exit 255)")
                self.assertIn("request=rename", logs.output[0])
                self.assertNotIn("PRIVATE", str(logs.output))
                call.assert_called_once()

    def test_timeout_and_local_errors_are_sanitized_before_read_retries(self):
        for error, label in ((subprocess.TimeoutExpired(["PRIVATE"], 1), "timeout"),
                             (PermissionError("PRIVATE"), "local-io")):
            with patch.object(subprocess, "run", side_effect=error) as call:
                with self.assertLogs(update.LOG, "WARNING") as logs:
                    with self.assertRaisesRegex(RuntimeError, "Could not verify"):
                        update.sftp_read_digest(self.config, Path("."), "index.html")
                self.assertEqual(call.call_count, 3)
                self.assertEqual(len(logs.output), 3)
                for entry in logs.output:
                    self.assertIn("request=get", entry)
                    self.assertIn(label, entry)
                    self.assertNotIn("PRIVATE", entry)


class ObservationMergeTests(unittest.TestCase):
    def test_timestamp_only_does_not_publish(self):
        old = document(observation("codex", 0.25))
        self.assertIsNone(update.merge_observations(old, old, {"codex": NEW}))

    def test_new_usage_keeps_missing_providers_and_capture_time(self):
        claude = observation("claude-code", 0.66)
        antigravity = observation("antigravity", 0.9)
        old = document(claude, antigravity, observation("codex", 0.25))
        new = document(observation("codex", 0.1, "2026-11-18T14:00:00.000Z"))
        result = update.merge_observations(old, new, {"codex": NEW})
        rows = {row["provider"]: row for row in result["observations"]}
        self.assertEqual(rows["claude-code"], claude)
        self.assertEqual(rows["antigravity"], antigravity)
        self.assertEqual(rows["codex"]["remaining_fraction"], 0.1)
        self.assertEqual(rows["codex"]["observed_at"], "2026-11-18T12:00:00.000Z")
        self.assertEqual(rows["codex"]["source"]["last_verified_at"], rows["codex"]["observed_at"])

    def test_older_statusline_cannot_revert_published_data(self):
        old = document(observation("claude-code", 0.25, update.timestamp(NEW)))
        fresh = document(observation("claude-code", 0.9))
        old_capture = datetime(2026, 11, 18, 11, tzinfo=timezone.utc)
        self.assertIsNone(update.merge_observations(old, fresh, {"claude-code": old_capture}))


class PublicationTests(unittest.TestCase):
    def test_build_output_cannot_include_auth_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "assets").mkdir()
            (root / "fixtures").mkdir()
            (root / "index.html").touch()
            (root / "assets" / ".htpasswd").touch()
            with self.assertRaisesRegex(RuntimeError, "unsupported name"):
                update.files_for_upload(root)

    remote = "/home/test/www/dashboard"
    relative = ["assets/test.js", "assets/shared.png", "index.html"]
    old_index = b"<html>old</html>"

    def setUp(self):
        scratch = self.enterContext(tempfile.TemporaryDirectory())
        self.dist = Path(scratch)
        self.config = {"sftp_dashboard_dir": self.remote}
        (self.dist / "assets").mkdir()
        (self.dist / "assets/test.js").write_bytes(b"new-js-complete")
        (self.dist / "assets/shared.png").write_bytes(b"stable-image")
        (self.dist / "index.html").write_bytes(b"<html>new</html>")
        self.files = {"index.html": self.old_index, "assets/shared.png": b"stable-image"}
        self.auth = {".htaccess": ("-rw-r--r--", "104"), ".htpasswd": ("-rw-r--r--", "64")}
        self.dirs = {"assets": "drwxr-xr-x", "fixtures": "drwxr-xr-x"}
        self.writes = []
        self.reads = []
        self.fault = None
        self.atomic = True
        self.drop_reads = 0
        self.original = self.root_metadata()
        self.enterContext(patch.object(update, "sftp_commands", side_effect=self.sftp))
        self.enterContext(patch.object(update, "http_preflight"))
        self.enterContext(patch.object(update, "http_check", side_effect=[(401, True), (200, False)]))

    def root_metadata(self):
        return {
            **self.auth,
            **{name: (mode, str(len(self.files))) for name, mode in self.dirs.items()},
            **{name: ("-rw-r--r--", str(len(data))) for name, data in self.files.items() if "/" not in name},
        }

    def sftp(self, config, cwd, commands, *, require_atomic_rename=False):
        if require_atomic_rename and not self.atomic:
            raise RuntimeError("Server does not advertise atomic SFTP replacement")
        out = [f"Remote working directory: {self.remote}"]
        for command in commands:
            if command.startswith("ls -la "):
                folder = command[7:]
                if folder == ".":
                    values = self.root_metadata()
                else:
                    values = {
                        name.removeprefix(folder): ("-rw-r--r--", str(len(data)))
                        for name, data in self.files.items() if name.startswith(folder)
                    }
                out.extend(f"{mode} 1 owner group {size} Nov 18 12:00 {name}"
                           for name, (mode, size) in values.items())
                continue
            verb, source, target = re.fullmatch(r'(put|get|rename) "([^"]+)" "([^"]+)"', command).groups()
            if verb == "get":
                self.reads.append(source)
                if self.drop_reads:
                    self.drop_reads -= 1
                    raise subprocess.TimeoutExpired("fake read", 1)
                if source not in self.files:
                    raise RuntimeError("No file")
                (cwd / target).write_bytes(self.files[source])
                continue
            self.writes.append((verb, source, target))
            if verb == "put":
                data = (cwd / source).read_bytes()
                if self.fault == "partial" and source == "assets/test.js":
                    self.files[target] = data[:4]
                    raise RuntimeError("Interrupted stage")
                self.files[target] = data
                if self.fault == "mode" and source == "assets/test.js":
                    self.dirs["assets"] = "drwx------"
                if self.fault == "corrupt" and source == "index.html":
                    self.files[target] = b"X" * len(data)
            else:
                self.files[target] = self.files.pop(source)
                if self.fault == "lost-rename":
                    raise RuntimeError("Lost acknowledgement")
        return "\n".join(out)

    def publish(self):
        update.publish_files(self.config, self.dist, self.relative, self.original)

    def test_atomic_publish_uses_only_staged_writes_and_index_last(self):
        self.publish()
        self.assertEqual(self.files["index.html"], b"<html>new</html>")
        self.assertEqual(self.files["assets/shared.png"], b"stable-image")
        self.assertEqual(self.files["assets/test.js"], b"new-js-complete")
        self.assertEqual([(verb, dst) for verb, _, dst in self.writes if verb == "rename"],
                         [("rename", "assets/test.js"), ("rename", "index.html")])
        self.assertFalse(any(verb == "put" and src == dst for verb, src, dst in self.writes))
        self.assertFalse(any(src == "assets/shared.png" for _, src, _ in self.writes))

    def test_interrupted_asset_stage_preserves_old_index_and_asset(self):
        self.fault = "partial"
        with self.assertRaisesRegex(RuntimeError, "Remote content differs"):
            self.publish()
        self.assertEqual(self.files["index.html"], self.old_index)
        self.assertEqual(self.files["assets/shared.png"], b"stable-image")
        self.assertNotIn("assets/test.js", self.files)
        self.assertEqual(len(self.writes), 1)

    def test_conflicting_live_asset_stops_before_first_write(self):
        self.files["assets/shared.png"] = b"prior-page-image"
        self.original = self.root_metadata()
        with self.assertRaisesRegex(RuntimeError, "manual reconciliation"):
            self.publish()
        self.assertEqual(self.files["assets/shared.png"], b"prior-page-image")
        self.assertEqual(self.files["index.html"], self.old_index)
        self.assertEqual(self.writes, [])

    def test_permission_change_stops_before_index_rename(self):
        self.fault = "mode"
        with self.assertRaisesRegex(RuntimeError, "directory mode changed"):
            self.publish()
        self.assertFalse(any(verb == "rename" and dst == "index.html"
                             for verb, _, dst in self.writes))
        self.assertEqual(self.files["index.html"], self.old_index)

    def test_equal_size_corrupt_index_never_renamed(self):
        self.fault = "corrupt"
        with self.assertRaisesRegex(RuntimeError, "Remote content differs"):
            self.publish()
        self.assertEqual(self.files["index.html"], self.old_index)
        self.assertFalse(any(verb == "rename" and dst == "index.html"
                             for verb, _, dst in self.writes))

    def test_lost_rename_reply_is_read_back_without_duplicate_write(self):
        self.fault = "lost-rename"
        self.drop_reads = 2
        self.publish()
        self.assertEqual(self.reads.count("index.html"), 5)
        self.assertEqual(len(self.writes), 4)
        self.assertEqual(self.files["index.html"], b"<html>new</html>")

    def test_unsupported_atomic_rename_never_writes(self):
        self.atomic = False
        with self.assertRaisesRegex(RuntimeError, "atomic SFTP"):
            self.publish()
        self.assertEqual(self.writes, [])


class PublicationRecoveryMarkerTests(unittest.TestCase):
    def test_interrupted_publish_preserves_marker_and_releases_lock(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        checkout = root / "dashboard"
        state = root / "state"
        path = checkout / update.OBS
        path.parent.mkdir(parents=True)
        old = document(observation("codex", 0.25))
        fresh = document(observation("codex", 0.1))
        path.write_text(json.dumps(old), encoding="utf-8")
        config = {
            "dashboard_dir": str(checkout), "state_dir": str(state),
            "pnpm_command": ["fake-pnpm"], "collector_dir": str(root),
        }

        def git(directory, *args):
            if args == ("status", "--porcelain"):
                return "" if committed else "M " + update.OBS
            if args in (("rev-parse", "HEAD^"),):
                return "old"
            if args == ("rev-parse", "HEAD"):
                return "new" if committed else "old"
            if args == ("commit", "--only", "-m", "data: refresh AI usage observations", "--", update.OBS):
                committed.append(True)
                return ""
            if args[0] == "diff-tree":
                return update.OBS
            if args[0] == "ls-remote":
                return "new\trefs/heads/main"
            return ""

        committed = []
        with patch.object(update, "git", side_effect=git), \
                patch.object(update, "current_main", return_value="old"), \
                patch.object(update, "collect", return_value=(fresh, {"codex": NEW})), \
                patch.object(update, "run", return_value=subprocess.CompletedProcess([], 0, "10.4.1", "")), \
                patch.object(update, "files_for_upload", return_value=["assets/test.js", "index.html"]), \
                patch.object(update, "http_preflight"), patch.object(update, "verify_server", return_value={}), \
                patch.object(update, "publish_files", side_effect=RuntimeError("fake disconnection")) as publish:
            with self.assertRaisesRegex(RuntimeError, "fake disconnection"):
                update.perform(config, apply=True)
            with self.assertRaisesRegex(RuntimeError, "Prior publication is unresolved"):
                update.perform(config, apply=True)
        publish.assert_called_once()
        marker = json.loads((state / "publication-pending.json").read_text(encoding="utf-8"))
        self.assertEqual(marker, {"commit": "new", "stage": "production_upload"})
        self.assertFalse((state / "run.lock").exists())


if __name__ == "__main__":
    unittest.main()
