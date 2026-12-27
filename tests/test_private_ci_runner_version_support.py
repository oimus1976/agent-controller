import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import scripts.run_private_ci_live_registration as registration
from agent_controller.private_ci_live_registration_runtime import (
    RUNNER_PACKAGE_FILENAME,
    RUNNER_PACKAGE_URL,
    RUNNER_VERSION,
    RUNNER_VERSION_MIN_REMAINING,
    require_runner_version_supported,
)


NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)
REPOSITORY = "oimus1976/example-private"


def schedule(**changes):
    return {
        "runner_version": RUNNER_VERSION,
        "registration_deprecates_at": None,
        "runtime_deprecates_at": None,
        **changes,
    }


class RunnerVersionSupportTests(unittest.TestCase):
    def check(self, payload):
        self.endpoints = []

        def read_json(endpoint):
            self.endpoints.append(endpoint)
            return payload

        require_runner_version_supported(read_json, REPOSITORY, now=NOW)

    def test_package_url_matches_the_pinned_version(self):
        self.assertEqual(
            RUNNER_PACKAGE_URL,
            "https://github.com/actions/runner/releases/download/"
            f"v{RUNNER_VERSION}/{RUNNER_PACKAGE_FILENAME}",
        )

    def test_no_scheduled_end_is_accepted_for_the_exact_version(self):
        self.check(schedule())
        self.assertEqual(
            self.endpoints,
            [f"repos/{REPOSITORY}/actions/runners/deprecations/{RUNNER_VERSION}"],
        )

    def test_end_must_be_later_than_the_margin(self):
        edge = NOW + RUNNER_VERSION_MIN_REMAINING
        for field in ("registration_deprecates_at", "runtime_deprecates_at"):
            with self.subTest(field=field):
                self.check(schedule(**{field: (edge + timedelta(seconds=1)).isoformat()}))
                for value in ("2026-12-25T15:32:22Z", edge.isoformat()):
                    with self.assertRaisesRegex(RuntimeError, "ended or ends too soon"):
                        self.check(schedule(**{field: value}))

    def test_unreadable_schedule_blocks(self):
        missing = schedule()
        del missing["runtime_deprecates_at"]
        for payload in (
            None,
            [],
            {},
            missing,
            schedule(runner_version="2.0.0"),
            schedule(runtime_deprecates_at="soon"),
            schedule(runtime_deprecates_at=0),
            schedule(runtime_deprecates_at="2027-12-25T15:32:22"),  # no time zone
        ):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(RuntimeError, "readback invalid"):
                    self.check(payload)


class RegistrationStopsOnUnsupportedRunnerTests(unittest.TestCase):
    """The expired version must stop both commands before they write or claim anything."""

    def run_blocked(self, command, **patches):
        evidence = SimpleNamespace(repository=REPOSITORY)
        reads = []

        def gh_json(endpoint):
            reads.append(endpoint)
            return schedule(runtime_deprecates_at="2026-12-25T15:32:22Z")

        common = {
            "_phase0_path": mock.Mock(),
            "validate_phase0_evidence_bytes": mock.Mock(return_value=evidence),
            "_require_repo_matches_phase0": mock.Mock(),
            "_require_frozen_target_still_exact": mock.Mock(),
            "_gh_json": gh_json,
            "_configure_authority": mock.Mock(),
            "_write_exclusive": mock.Mock(),
            "_acquire_apply_ownership": mock.Mock(),
        }
        with mock.patch.multiple(registration, **common, **patches):
            with self.assertRaisesRegex(RuntimeError, "ended or ends too soon"):
                command()
        for name in ("_configure_authority", "_write_exclusive", "_acquire_apply_ownership"):
            common[name].assert_not_called()
        self.assertEqual(len(reads), 1)

    def test_plan(self):
        self.run_blocked(registration.command_plan)

    def test_apply(self):
        raw = b"plan\n"
        digest = registration.hashlib.sha256(raw).hexdigest()
        self.run_blocked(
            lambda: registration.command_apply(digest),
            _plan_path=mock.Mock(return_value=mock.Mock(read_bytes=lambda: raw)),
            parse_plan_bytes=mock.Mock(),
            _require_human_approval=mock.Mock(return_value="d" * 64),
            validate_frozen_plan=mock.Mock(return_value=()),
            _require_exact_phase0_host=mock.Mock(),
        )


if __name__ == "__main__":
    unittest.main()
