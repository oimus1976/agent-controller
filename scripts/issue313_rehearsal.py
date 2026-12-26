"""Exercise #316's actual state machine with a fixed, memory-only profile.

No caller-supplied paths, commands, identities or authority. The fixture is
never a Phase 0 collector and its result is not a Phase 0 evidence record.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

if __name__ == "__main__":
    # The GUI starts this file with -I -S -B, without cwd or site packages.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_controller import private_ci_phase0_target_hold as manager


class SyntheticProfile:
    """Simulate the hold protocol; no process is launched by this factory."""

    def __init__(self):
        self.open = False
        self.released = False
        self.reads = 0
        self.frames = iter((
            manager.FRAME_AWAITING_CREDENTIAL,
            manager.FRAME_STARTING_TARGET,
            manager.FRAME_READY_PREFIX + "4242",
        ))

    def observe(self):
        return dict(
            sid="fixture-only", enabled=True, admin=False, loaded=self.open,
            mounted=self.open, sessions=int(self.open), password_expired=False,
            profile="demo-A", profile_status=0, account_description="fixture",
            profile_acl="fixture-profile", hive_acl="fixture-hive",
        )

    def start(self, _unused_command):
        # Never forward the manager's command to an operating system.
        return self

    def read_line(self, timeout):
        if self.released:
            return manager.FRAME_REPORT_PREFIX + json.dumps({
                "status": "TARGET_HOLD_RELEASED", "ready": True,
                "target_started": True, "release_confirmed": True,
                "exit_confirmed": True, "target_exit_code": 0,
                "target_pid": 4242, "stderr_empty": True,
            })
        frame = next(self.frames, None)
        if frame and frame.startswith(manager.FRAME_READY_PREFIX):
            self.open = True
        return frame

    def read_setting(self):
        if not self.open or self.reads:
            raise RuntimeError("fixture not held or already read")
        self.reads += 1
        return "standard"

    def send_release(self):
        self.released = True
        self.open = False

    def wait(self, timeout):
        return 0 if self.released else 1

    def kill(self):
        raise RuntimeError("no native process")


def rehearse(profile: SyntheticProfile, *, preflight_only: bool) -> str:
    hold = manager.TargetProfileHold(
        host="demo-A", hold_script=Path("fixture-only.invalid"),
        process_factory=profile.start, state_reader=profile.observe,
    )
    try:
        hold.preflight()
    except RuntimeError:
        return "BLOCKED"
    if preflight_only:
        return "READY"

    ok = False
    try:
        hold.acquire()
        ok = profile.read_setting() == "standard" and profile.reads == 1
    except Exception:
        # An acquisition error may follow a simulated start. Always release.
        ok = False
    finally:
        restored = hold.release_and_verify()
    if restored is not True:
        return "UNCERTAIN"
    return "VERIFIED" if ok else "FAILED_RESTORED"


def main(args: list[str]) -> int:
    if args not in (["preflight"], ["rehearse"]):
        return 2
    try:
        result = rehearse(SyntheticProfile(), preflight_only=args == ["preflight"])
    except Exception:
        result = "UNCERTAIN"
    print("DEMO313/2 " + result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
