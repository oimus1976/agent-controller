"""Repository-scoped, read-only GitHub pre/post-conditions for a private CI trial."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlencode

from agent_controller.private_ci_runner_readback import read_all_runner_items

TARGET_REPO = "oimus1976/multi-notification-agent"
PILOT_WORKFLOW = ".github/workflows/private-ci-windows-pilot.yml"
PILOT_LABEL = "private-ci-windows-pilot"
ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")
PAGE_SIZE = 100
MAX_PAGES = 20


@dataclass(frozen=True, slots=True)
class RemoteReadback:
    status: str
    exact_target: bool
    matching_registrations: int
    matching_runner_id: int | None
    active_run_count: int | None


def _paged(fetch, route: str, collection: str, **params) -> tuple[dict, ...]:
    found: dict[int, dict] = {}
    total = None
    for number in range(1, MAX_PAGES + 1):
        q = urlencode(dict(params, per_page=PAGE_SIZE, page=number))
        raw = fetch(route + "?" + q)
        if type(raw) is not dict or type(raw.get(collection)) is not list:
            raise ValueError("incomplete GitHub collection")
        count = raw.get("total_count")
        if type(count) is not int or count < 0 or (total is not None and total != count):
            raise ValueError("inconsistent GitHub collection size")
        total = count
        page = raw[collection]
        if len(page) > PAGE_SIZE:
            raise ValueError("oversized GitHub page")
        for item in page:
            if type(item) is not dict or type(item.get("id")) is not int or item["id"] <= 0 or item["id"] in found:
                raise ValueError("invalid or repeated GitHub item")
            found[item["id"]] = item
        if len(found) == total:
            return tuple(found.values())
        if len(found) > total or len(page) != PAGE_SIZE:
            raise ValueError("truncated GitHub collection")
    raise ValueError("GitHub pagination limit exceeded")


def observe_remote(fetch: Callable[[str], object], *, binding=None) -> RemoteReadback:
    """Read only. When no authoritative binding exists this cannot attest a pilot."""
    import re

    root = f"repos/{TARGET_REPO}"
    if binding is not None:
        if (binding.repository, binding.workflow_path, binding.runner_label) != (
            TARGET_REPO, PILOT_WORKFLOW, PILOT_LABEL
        ):
            raise ValueError("outside rehearsal scope")
        if (type(binding.pull_request_number) is not int or binding.pull_request_number <= 0
                or type(binding.runner_id) is not int or binding.runner_id <= 0
                or not re.fullmatch(r"[0-9a-f]{40}", binding.target_sha)
                or not re.fullmatch(r"[0-9a-f]{40}", binding.workflow_sha)
                or not re.fullmatch(r"ac-ci-[0-9a-f]{16}", binding.runner_name)):
            raise ValueError("invalid pinned pilot binding")

    def target_and_workflow() -> int | None:
        repo = fetch(root)
        if (repo.get("full_name") != TARGET_REPO or repo.get("visibility") != "private"
                or repo.get("private") is not True or repo.get("default_branch") != "main"
                or repo.get("archived") is not False):
            raise ValueError("repository boundary changed")
        workflows = _paged(fetch, root + "/actions/workflows", "workflows")
        if any(type(w.get("path")) is not str or type(w.get("state")) is not str
               for w in workflows):
            raise ValueError("workflow inventory shape invalid")
        pilot = [w for w in workflows if w["path"] == PILOT_WORKFLOW]
        if len(pilot) > 1:
            raise ValueError("ambiguous pilot workflow")
        if pilot and pilot[0]["state"] != "active":
            raise ValueError("pilot workflow is not active")
        ids = [w["id"] for w in pilot]
        if binding is None:
            return ids[0] if ids else None
        if not ids:
            raise ValueError("bound workflow absent or disabled")
        tip = fetch(root + "/branches/main")
        pr = fetch(root + f"/pulls/{binding.pull_request_number}")
        head, base = pr.get("head", {}), pr.get("base", {})
        if ((tip.get("commit") or {}).get("sha") != binding.workflow_sha
                or pr.get("number") != binding.pull_request_number
                or pr.get("state") != "open" or pr.get("draft") is not True
                or head.get("sha") != binding.target_sha or base.get("ref") != "main"
                or (head.get("repo") or {}).get("full_name") != TARGET_REPO
                or (base.get("repo") or {}).get("full_name") != TARGET_REPO):
            raise ValueError("bound PR or main changed")
        return ids[0]

    def active_runs(workflow_id: int) -> set[int]:
        active: set[int] = set()
        for status in ACTIVE:
            runs = _paged(fetch, f"{root}/actions/workflows/{workflow_id}/runs", "workflow_runs", status=status)
            for run in runs:
                if (run.get("status") != status or run.get("workflow_id") != workflow_id
                        or run.get("event") != "workflow_dispatch" or run["id"] in active):
                    raise ValueError("workflow activity changed during readback")
                active.add(run["id"])
        return active

    workflow = target_and_workflow()
    before = None if workflow is None else active_runs(workflow)
    def read_runner_page(page: int) -> object:
        raw = fetch(f"{root}/actions/runners?per_page=100&page={page}")
        # The runner inventory helper takes two independent sweeps but its
        # fingerprint does not include busy. Prove idle on the bound identity
        # on BOTH actual sweeps before trusting the pilot-workflow run count.
        # This is an observation, not a lease against newly scheduled jobs.
        if binding is not None and type(raw) is dict and type(raw.get("runners")) is list:
            for row in raw["runners"]:
                if (type(row) is dict
                        and (row.get("id") == binding.runner_id
                             or row.get("name") == binding.runner_name)
                        and row.get("busy") is not False):
                    raise ValueError("bound runner is busy or idle status is unproven")
        return raw

    items = read_all_runner_items(read_runner_page)
    matching = []
    for row in items:
        labels = {entry["name"] for entry in row["labels"]}
        if binding is None:
            if PILOT_LABEL in labels:
                matching.append(row)
            continue
        if row["id"] == binding.runner_id or row["name"] == binding.runner_name or PILOT_LABEL in labels:
            if (row["id"] != binding.runner_id or row["name"] != binding.runner_name
                    or PILOT_LABEL not in labels):
                raise ValueError("unexpected runner eligible for the pilot")
            matching.append(row)
    if workflow != target_and_workflow() or (workflow is not None and before != active_runs(workflow)):
        raise ValueError("workflow identity or runs changed during readback")
    exact = binding is not None
    return RemoteReadback(
        "BOUND_READBACK_ONLY" if exact else
        ("INVENTORY_ONLY_WORKFLOW_ABSENT" if workflow is None else "INVENTORY_ONLY"),
        exact, len(matching), matching[0]["id"] if exact and matching else None,
        None if before is None else len(before),
    )
