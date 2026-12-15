"""Read-only GitHub baseline: cannot confer approval or issue a live CI result."""
import json
import subprocess
import sys
from dataclasses import asdict

from agent_controller.private_ci_closeout_github_readback import observe_remote


def main():
    def get(endpoint):
        import os
        env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_HOST="github.com")
        p = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint],
            capture_output=True, text=True, check=True, timeout=20, env=env,
        )
        return json.loads(p.stdout)

    try:
        result = observe_remote(get)
    except (AttributeError, KeyError, OSError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError):
        print('{"status":"BLOCKED","exact_target":false}', file=sys.stderr)
        return 2
    print(json.dumps(asdict(result), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
