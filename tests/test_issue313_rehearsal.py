"""Fixed synthetic profile through the actual #316 state machine."""
import contextlib
import io
import unittest
from unittest.mock import patch

from scripts import issue313_rehearsal as demo


class RehearsalManagerTests(unittest.TestCase):
    def setUp(self):
        self.profile = demo.SyntheticProfile()
        # Any accidental fallback to a native process is a test failure.
        native = patch("subprocess.Popen", side_effect=AssertionError("native call"))
        self.native = native.start()
        self.addCleanup(native.stop)
        self.addCleanup(self.native.assert_not_called)

    def run_case(self):
        return demo.rehearse(self.profile, preflight_only=False)

    def test_preflight_only_and_success_order(self):
        events = []
        p = self.profile
        observe, release, read = p.observe, p.send_release, p.read_setting

        def sample():
            events.append("held" if p.open else "idle")
            return observe()

        def collect():
            events.append("read")
            return read()

        def finish():
            events.append("release")
            release()

        p.observe, p.read_setting, p.send_release = sample, collect, finish
        self.assertEqual(demo.rehearse(p, preflight_only=True), "READY")
        self.assertEqual(events, ["idle"])
        self.assertFalse(p.released)
        events.clear()
        self.assertEqual(self.run_case(), "VERIFIED")
        self.assertEqual(events, ["idle", "held", "read", "release", "idle"])
        self.assertTrue(p.released)
        self.assertFalse(p.open)
        self.assertEqual(p.reads, 1)

    def test_unavailable_or_expired_and_busy_do_not_start(self):
        for change in (dict(password_expired=True), dict(password_expired=None),
                       dict(sessions=1), dict(mounted=True), dict(admin=True)):
            with self.subTest(change=change):
                p = demo.SyntheticProfile()
                state = {**p.observe(), **change}
                with patch.object(p, "observe", return_value=state), patch.object(p, "start") as start:
                    self.assertEqual(demo.rehearse(p, preflight_only=False), "BLOCKED")
                    start.assert_not_called()
                    self.assertEqual(p.reads, 0)

    def test_acquisition_without_mounted_hive_still_releases(self):
        p = self.profile
        with patch.object(p, "observe", return_value=p.observe()):
            self.assertEqual(self.run_case(), "FAILED_RESTORED")
        self.assertTrue(p.released)
        self.assertEqual(p.reads, 0)

    def test_collection_error_releases_once(self):
        p = self.profile
        with patch.object(p, "read_setting", side_effect=ValueError) as read, \
                patch.object(p, "send_release", wraps=p.send_release) as release:
            self.assertEqual(self.run_case(), "FAILED_RESTORED")
            read.assert_called_once()
            release.assert_called_once()
        self.assertFalse(p.open)

    def test_idle_without_exit_report_is_not_success(self):
        p = self.profile
        line = p.read_line
        p.read_line = lambda timeout: None if p.released else line(timeout)
        self.assertEqual(self.run_case(), "UNCERTAIN")
        self.assertEqual(p.reads, 1)
        self.assertFalse(p.open)

    def test_poststate_drift_overrides_collection_result(self):
        for failed in (True, False):
            p = demo.SyntheticProfile()
            observe = p.observe

            def changed():
                state = observe()
                if p.released:
                    state["hive_acl"] = "changed"
                return state

            p.observe = changed
            if failed:
                p.read_setting = lambda: "unexpected"
            self.assertEqual(demo.rehearse(p, preflight_only=False), "UNCERTAIN")

    def test_fixed_cli_refuses_extra_input_and_ambiguous_release(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            for args in ([], ["live"], ["rehearse", "other"]):
                self.assertEqual(demo.main(args), 2)
            with patch.object(demo.SyntheticProfile, "wait", side_effect=RuntimeError):
                self.assertEqual(demo.main(["rehearse"]), 0)
        self.assertEqual(output.getvalue(), "DEMO313/2 UNCERTAIN\n")
