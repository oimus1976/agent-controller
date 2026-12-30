"""Issue 359. Fixed, isolated Python entry point. Never accepts shell text."""
import ast
import hashlib
import json
from pathlib import Path
import sys

SOURCE = "58d8a12e2a0bad22e3990a2e6c1d569e9f48e56966bf04452c7fa31825726c6c"
PLAN = "b92df0183ae63b19803545b0056181e96cf44891386cb815a3f1777ba00cf593"
FIELDS = set(("host task sid localappdata config config_sha256 state pending_sha256 repo dist "
              "known_hosts known_hosts_sha256 public_key_sha256 openssh git").split())


def validate_source(raw):
    if type(raw) is not bytes or hashlib.sha256(raw).hexdigest() != SOURCE:
        raise ValueError("source")
    return compile(ast.parse(raw, filename="dashboard_probe.py"), "dashboard_probe.py", "exec")


def validate_plan(raw):
    if type(raw) is not bytes or hashlib.sha256(raw).hexdigest() != PLAN:
        raise ValueError("plan")
    plan = json.loads(raw)
    if set(plan) != FIELDS or not all(type(v) is str and v for v in plan.values()):
        raise ValueError("fields")
    for key in ("config", "state", "repo", "dist", "known_hosts", "openssh", "git", "localappdata"):
        if not Path(plan[key]).is_absolute() or Path(plan[key]).drive.startswith("\\"):
            raise ValueError("path")
    return plan


def main():
    try:
        if (sys.platform != "win32" or len(sys.argv) != 1 or not sys.flags.isolated
                or not sys.flags.no_site or not sys.dont_write_bytecode or sys.flags.optimize):
            raise ValueError("runtime")
        folder = Path.cwd()
        plan = validate_plan((folder / "dashboard-plan-v2.json").read_bytes())
        code = validate_source(Path(__file__).with_name("dashboard_probe.py").read_bytes())
        # Execute the exact validated buffer. No second source read or import via cwd.
        namespace = {"__name__": "dashboard_probe"}
        exec(code, namespace)
        return namespace["diagnose"](folder, plan)
    except Exception:
        print('{"status":"STOP","stage":"ENTRY_OR_EVIDENCE"}')
        return 1


if __name__ == "__main__":
    sys.exit(main())
