"""Unattended private Windows CI inside one standing owner permission (#362).

A scheduled task calls ``tick`` every few minutes. One tick starts at most one
job: it dispatches the pinned workflow for an open Draft PR head that has not
run yet, registers a one-job (JIT) runner for it, waits, and removes everything.
The permission file limits it to one repository, one workflow version, a daily
count and an expiry date. Only an administrator can write that file.

Anything uncertain after the first effect stops all later ticks until the owner
runs ``Set-PrivateCiAutorun.ps1`` again. Nothing is retried.

This file uses only the standard library, because the owner's setup copies it to
an administrator-only folder and the task runs that copy.
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ElementTree
import zipfile
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

PERMISSION_SCHEMA = "agent-controller.private-ci-standing-permission.v1"
RUNNER_LABEL = "private-ci-windows-pilot"
RUNNER_PREFIX = "ac-ci-"
MAX_DAILY_LIMIT = 10
MAX_DAYS = 90
ACTIVE_STATUSES = ("queued", "in_progress", "requested", "waiting", "pending")
PICKUP_TIMEOUT = 180
RUN_TIMEOUT = 20 * 60
CLEANUP_TIMEOUT = 120
READ_FAILURES_BEFORE_NOTICE = 6
API_VERSION = "2026-03-10"
GH = r"C:\Program Files\GitHub CLI\gh.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ReadFailure(Exception):
    """A read failed. Before the first effect this only skips the tick."""


class Stop(Exception):
    """The state is wrong or unknown. No later job may start."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".tmp")
    with pending.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=1)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(pending, path)


# --- Permission ------------------------------------------------------------


def load_permission(path: Path, *, host: str, now: datetime) -> dict:
    """Read the owner's permission. Raises Stop when it does not allow a job."""
    try:
        handle = os.open(path, os.O_RDWR)
    except PermissionError:
        pass  # Expected: only an elevated process may change it.
    except OSError as error:
        raise Stop("許可ファイルを読めません") from error
    else:
        os.close(handle)
        raise Stop("許可ファイルが管理者以外でも書き換えられる状態です")
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise Stop("許可ファイルを読めません") from error
    return check_permission(value, host=host, now=now)


def check_permission(value: object, *, host: str, now: datetime) -> dict:
    patterns = {
        "repository": r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+",
        "workflow_path": r"\.github/workflows/[A-Za-z0-9._-]+\.yml",
        "workflow_blob_sha": r"[0-9a-f]{40}",
        "target_name": r"[A-Za-z0-9_-]{1,20}",
        "target_sid": r"S-1-5-21(-[0-9]+){4}",
        "host": r"[A-Za-z0-9-]+",
        "created_at": r".+",
        "expires_at": r".+",
    }
    fields = {"schema", "daily_limit", *patterns}
    if type(value) is not dict or set(value) != fields or value["schema"] != PERMISSION_SCHEMA:
        raise Stop("許可ファイルの形式が違います")
    for name, pattern in patterns.items():
        if type(value[name]) is not str or not re.fullmatch(pattern, value[name]):
            raise Stop(f"許可ファイルの {name} が正しくありません")
    if value["host"].lower() != host.lower():
        raise Stop("許可が別の端末のものです")
    limit = value["daily_limit"]
    if type(limit) is not int or not 1 <= limit <= MAX_DAILY_LIMIT:
        raise Stop("許可の1日の上限が範囲外です")
    try:
        created = datetime.fromisoformat(value["created_at"])
        expires = datetime.fromisoformat(value["expires_at"])
        days = (expires - created).total_seconds() / 86400
        started, expired = now >= created, now >= expires
    except (TypeError, ValueError) as error:
        raise Stop("許可の期限を読めません") from error
    if not 0 < days <= MAX_DAYS or not started:
        raise Stop("許可の期限が範囲外です")
    if expired:
        raise Stop("許可の期限が切れました")
    return value


# --- GitHub ----------------------------------------------------------------


class GitHub:
    def __init__(self, repository: str, workflow_path: str) -> None:
        self.repository = repository
        self.workflow_path = workflow_path
        self.workflow_name = workflow_path.rsplit("/", 1)[1]

    def _api(self, method: str, path: str, body: object = None) -> object:
        command = [
            GH, "api", "--method", method, "-H", f"X-GitHub-Api-Version: {API_VERSION}",
            f"repos/{self.repository}{path}",
        ]
        if body is not None:
            command += ["--input", "-"]
        try:
            done = subprocess.run(
                command, input=None if body is None else json.dumps(body).encode(),
                stdin=subprocess.DEVNULL if body is None else None,
                capture_output=True, timeout=60, creationflags=NO_WINDOW,
            )
            if done.returncode != 0:
                raise ReadFailure(f"GitHub API {method} {path.split('?')[0]}")
            return json.loads(done.stdout) if done.stdout.strip() else None
        except (OSError, subprocess.TimeoutExpired, ValueError) as error:
            raise ReadFailure(f"GitHub API {method} {path.split('?')[0]}") from error

    def is_private(self) -> bool:
        return self._api("GET", "")["private"] is True

    def main_sha(self) -> str:
        return self._api("GET", "/commits/main")["sha"]

    def workflow_blob(self, ref: str) -> str:
        return self._api("GET", f"/contents/{self.workflow_path}?ref={ref}")["sha"]

    def pull_requests(self) -> list:
        return self._api("GET", "/pulls?state=open&base=main&sort=created&direction=asc&per_page=100")

    def runners(self) -> list:
        value = self._api("GET", "/actions/runners?per_page=100")
        if value["total_count"] != len(value["runners"]):
            raise ReadFailure("runner list incomplete")
        return value["runners"]

    def active_runs(self) -> int:
        return sum(
            self._api("GET", f"/actions/workflows/{self.workflow_name}/runs?status={status}&per_page=1")["total_count"]
            for status in ACTIVE_STATUSES
        )

    def runner_package(self) -> dict:
        for item in self._api("GET", "/actions/runners/downloads"):
            if item["os"] == "win" and item["architecture"] == "x64":
                return item
        raise ReadFailure("runner package not listed")

    def create_runner(self, name: str) -> tuple[int, str]:
        value = self._api("POST", "/actions/runners/generate-jitconfig", {
            "name": name, "runner_group_id": 1, "labels": [RUNNER_LABEL], "work_folder": "_work",
        })
        return value["runner"]["id"], value["encoded_jit_config"]

    def delete_runner(self, runner_id: int) -> None:
        self._api("DELETE", f"/actions/runners/{runner_id}")

    def dispatch(self, *, pr: int, head: str, main: str, runner: str) -> int:
        value = self._api("POST", f"/actions/workflows/{self.workflow_name}/dispatches", {
            "ref": "main",
            "inputs": {
                "pr_number": str(pr), "expected_sha": head,
                "expected_workflow_sha": main, "expected_runner_name": runner,
            },
        })
        if type(value["workflow_run_id"]) is not int:
            raise Stop("起動したジョブの番号が分かりません")
        return value["workflow_run_id"]

    def run(self, run_id: int) -> dict:
        return self._api("GET", f"/actions/runs/{run_id}")

    def jobs(self, run_id: int) -> list:
        return self._api("GET", f"/actions/runs/{run_id}/jobs")["jobs"]

    def cancel(self, run_id: int) -> None:
        self._api("POST", f"/actions/runs/{run_id}/cancel")


# --- This machine ----------------------------------------------------------


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
    ]


class _JobLimits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; only LimitFlags is set."""

    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
        ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _JobAccounting(ctypes.Structure):
    _fields_ = [
        ("Times", ctypes.c_int64 * 4), ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD), ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def read_credential(path: Path) -> tuple[str, str]:
    """Return (user, password) from the DPAPI store of #362 stage 1."""
    root = ElementTree.fromstring(path.read_bytes())
    values = {node.get("N"): node.text or "" for node in root.iter() if node.get("N")}
    secret = bytes.fromhex(values["Password"])
    source = _Blob(len(secret), ctypes.cast(ctypes.create_string_buffer(secret, len(secret)), ctypes.POINTER(ctypes.c_char)))
    result = _Blob()
    if not ctypes.WinDLL("crypt32", use_last_error=True).CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        password = ctypes.string_at(result.pbData, result.cbData).decode("utf-16-le")
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(result.pbData, ctypes.c_void_p))
    return values["UserName"], password


class ContainedProcess:
    """A process of another account whose whole process tree ends with us.

    The process starts suspended and joins a kill-on-close job object before it
    runs, so its children cannot outlive this object or this Python process.
    """

    def __init__(self, user: str, password: str, command: str, cwd: Path) -> None:
        kernel = self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        for name, arguments in {
            "SetInformationJobObject": [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD],
            "QueryInformationJobObject": [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p],
            "AssignProcessToJobObject": [wintypes.HANDLE, wintypes.HANDLE],
            "TerminateJobObject": [wintypes.HANDLE, wintypes.UINT],
            "TerminateProcess": [wintypes.HANDLE, wintypes.UINT],
            "ResumeThread": [wintypes.HANDLE],
            "WaitForSingleObject": [wintypes.HANDLE, wintypes.DWORD],
            "GetExitCodeProcess": [wintypes.HANDLE, ctypes.c_void_p],
            "CloseHandle": [wintypes.HANDLE],
        }.items():
            getattr(kernel, name).argtypes = arguments
        logon = ctypes.WinDLL("advapi32", use_last_error=True).CreateProcessWithLogonW
        logon.argtypes = [
            wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR,
            wintypes.LPWSTR, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
            ctypes.c_void_p, ctypes.c_void_p,
        ]
        self._job = kernel.CreateJobObjectW(None, None)
        if not self._job:
            raise ctypes.WinError(ctypes.get_last_error())
        self._process = None
        try:
            limits = _JobLimits(LimitFlags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            self._check(kernel.SetInformationJobObject(self._job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
            domain, _, name = user.rpartition("\\")
            startup = _StartupInfo(cb=ctypes.sizeof(_StartupInfo), dwFlags=1)  # hidden window
            info = _ProcessInformation()
            # LOGON_WITH_PROFILE; CREATE_SUSPENDED | CREATE_NO_WINDOW. No environment block:
            # the child gets its own profile's environment, not the broker's.
            self._check(logon(
                name, domain or ".", password, 1, None, ctypes.create_unicode_buffer(command),
                0x08000004, None, str(cwd), ctypes.byref(startup), ctypes.byref(info),
            ))
            self._process = info.hProcess
            try:
                self._check(kernel.AssignProcessToJobObject(self._job, info.hProcess))
                if kernel.ResumeThread(info.hThread) == 0xFFFFFFFF:
                    raise ctypes.WinError(ctypes.get_last_error())
            except BaseException:
                kernel.TerminateProcess(info.hProcess, 1)
                raise
            finally:
                kernel.CloseHandle(info.hThread)
        except BaseException:
            self._close_handles()
            raise

    @staticmethod
    def _check(result: int) -> None:
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())

    def running(self) -> bool:
        return self._kernel.WaitForSingleObject(self._process, 0) == 0x102  # WAIT_TIMEOUT

    def active_processes(self) -> int:
        value = _JobAccounting()
        self._check(self._kernel.QueryInformationJobObject(self._job, 1, ctypes.byref(value), ctypes.sizeof(value), None))
        return value.ActiveProcesses

    def exit_code(self, timeout: float) -> int | None:
        if self._kernel.WaitForSingleObject(self._process, int(timeout * 1000)) != 0:
            return None
        value = wintypes.DWORD()
        self._check(self._kernel.GetExitCodeProcess(self._process, ctypes.byref(value)))
        return value.value

    def end(self) -> None:
        """Kill the whole tree and prove that nothing of it still runs."""
        try:
            self._kernel.TerminateJobObject(self._job, 1)
            deadline = time.monotonic() + 30
            while self.active_processes():
                if time.monotonic() > deadline:
                    raise Stop("ランナーのプロセスを終了できません")
                time.sleep(0.2)
        finally:
            self._close_handles()

    def _close_handles(self) -> None:
        for handle in (self._process, self._job):
            if handle:
                self._kernel.CloseHandle(handle)
        self._process = self._job = None


class _ProcessInfo(ctypes.Structure):
    _fields_ = [
        ("SessionId", wintypes.DWORD), ("ProcessId", wintypes.DWORD),
        ("ProcessName", wintypes.LPWSTR), ("UserSid", ctypes.c_void_p),
    ]


def end_own_processes(timeout: float = 30) -> bool:
    """End every other process of the current account; True when none is left.

    Runs as the target account. A job can start processes outside its job object
    (for example through WMI), and the broker cannot see who owns those.
    """
    sessions = ctypes.WinDLL("wtsapi32", use_last_error=True)
    sessions.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    equal = ctypes.WinDLL("advapi32").EqualSid
    equal.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    deadline = time.monotonic() + timeout
    while True:
        items, count = ctypes.POINTER(_ProcessInfo)(), wintypes.DWORD()
        if not sessions.WTSEnumerateProcessesW(None, 0, 1, ctypes.byref(items), ctypes.byref(count)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            owners = {items[i].ProcessId: items[i].UserSid for i in range(count.value)}
            own = owners[os.getpid()]
            others = [pid for pid, sid in owners.items() if sid and pid != os.getpid() and equal(sid, own)]
        finally:
            sessions.WTSFreeMemory(items)
        if not others:
            return True
        if time.monotonic() > deadline:
            return False
        for pid in others:
            handle = kernel.OpenProcess(1, False, pid)  # PROCESS_TERMINATE
            if handle:
                kernel.TerminateProcess(handle, 1)
                kernel.CloseHandle(handle)
        time.sleep(0.5)


def remove_tree(folder: Path) -> None:
    def writable(function, path, error):
        # Git marks its object files read-only.
        os.chmod(path, stat.S_IWRITE)
        function(path)

    if folder.exists():
        # rmtree removes links and junctions themselves and never follows them.
        # The prefix lifts the 260-character limit that build outputs exceed.
        shutil.rmtree(f"\\\\?\\{folder}", onexc=writable)


class Machine:
    program = Path(__file__).resolve()

    def __init__(self, permission: dict, state: Path, credential: Path) -> None:
        self.permission = permission
        self.packages = state / "packages"
        self.credential = credential

    def account_in_use(self) -> bool:
        import winreg

        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_USERS, self.permission["target_sid"]))
        except FileNotFoundError:
            return False
        except OSError:
            return True
        return True

    def fetch_package(self, item: dict) -> Path:
        """Return GitHub's current runner package, checked against its SHA-256."""
        url, digest = item["download_url"], item["sha256_checksum"]
        if not re.fullmatch(r"https://github\.com/actions/runner/releases/download/v[0-9.]+/actions-runner-win-x64-[0-9.]+\.zip", url):
            raise Stop("ランナーの入手先が公式の場所ではありません")
        if not re.fullmatch(r"[0-9a-f]{64}", digest or ""):
            raise Stop("ランナーの検証用の値がありません")
        path = self.packages / f"{digest}.zip"
        if not path.exists():
            self.packages.mkdir(parents=True, exist_ok=True)
            pending = path.with_suffix(".tmp")
            try:
                with urllib.request.urlopen(url, timeout=120) as response, pending.open("wb") as output:
                    shutil.copyfileobj(response, output)
            except OSError as error:
                raise ReadFailure("runner package download") from error
            os.replace(pending, path)
            for old in self.packages.glob("*.zip"):
                if old != path:
                    old.unlink()
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                path.unlink()
                raise Stop("ランナーのファイルが公式の値と一致しません")
        return path

    def prepare(self, job_dir: Path, package: Path) -> None:
        job_dir.mkdir()
        # Before extraction, so that every extracted file inherits it.
        subprocess.run(
            ["icacls.exe", str(job_dir), "/grant", f"*{self.permission['target_sid']}:(OI)(CI)(M)"],
            check=True, capture_output=True, timeout=60, creationflags=NO_WINDOW,
        )
        with zipfile.ZipFile(package) as archive:
            archive.extractall(job_dir)

    def start_runner(self, job_dir: Path, jit_config: str) -> ContainedProcess:
        # The launch call limits a command line to 1024 characters, and other
        # programs can read command lines. The runner accepts it as a variable.
        (job_dir / "jit").write_text(jit_config, encoding="ascii")
        script = (
            f"$f='{job_dir}\\jit'; $env:ACTIONS_RUNNER_INPUT_JITCONFIG=[IO.File]::ReadAllText($f); "
            f"[IO.File]::Delete($f); & '{job_dir}\\run.cmd' *> '{job_dir}\\console.log'"
        )
        return self._launch(f'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "{script}"', job_dir)

    def _launch(self, command: str, cwd: Path) -> ContainedProcess:
        user, password = read_credential(self.credential)
        if user.rpartition("\\")[2].lower() != self.permission["target_name"].lower():
            raise Stop("保存した資格情報が別のアカウントのものです")
        return ContainedProcess(user, password, command, cwd)

    def _run_as_target(self, arguments: str, timeout: float) -> int | None:
        # pythonw has no console, so no console host of the account appears.
        python = Path(sys.executable).with_name("pythonw.exe")
        process = self._launch(f'"{python}" -I -B "{self.program}" {arguments}', self.program.parent)
        try:
            return process.exit_code(timeout)
        finally:
            process.end()

    def end_account_processes(self) -> None:
        if self._run_as_target("end-own-processes", 60) != 0:
            raise Stop("専用アカウントのプロセスを全て終了できません")

    def save_logs(self, job_dir: Path) -> None:
        """Keep the runner's own logs of an uncertain job; clean-up deletes the rest."""
        target = self.packages.parent / "logs" / job_dir.name
        with contextlib.suppress(OSError):
            target.mkdir(parents=True)
            for path in (job_dir / "console.log", *(job_dir / "_diag").glob("*.log")):
                shutil.copyfile(path, target / path.name)

    def remove_as_target(self, job_dir: Path) -> None:
        """Let the target account delete what it may have closed for the broker.

        ``remove`` runs afterwards and fails on anything that is still there, so
        only a hanging process matters here.
        """
        if job_dir.exists() and self._run_as_target(f'remove-folder "{job_dir}"', CLEANUP_TIMEOUT) is None:
            raise Stop("作業フォルダーを時間内に消せません")

    def remove(self, job_dir: Path) -> None:
        remove_tree(job_dir)

    @contextlib.contextmanager
    def awake(self):
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: no idle sleep while a job runs.
        set_state = ctypes.WinDLL("kernel32").SetThreadExecutionState
        set_state.argtypes = [wintypes.DWORD]
        set_state(0x80000001)
        try:
            yield
        finally:
            set_state(0x80000000)


_TOAST = """
$ErrorActionPreference = 'Stop'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime]
$xml = [Windows.Data.Xml.Dom.XmlDocument]::new()
$xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text>Agent Controller</text><text/></binding></visual></toast>')
$xml.GetElementsByTagName('text').Item(1).InnerText = $env:AGENT_CONTROLLER_TOAST_TEXT
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Microsoft.Windows.PowerShell').Show($toast)
"""


def toast(text: str) -> None:
    # A notice that cannot be shown must not change the outcome.
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _TOAST],
            env=dict(os.environ, AGENT_CONTROLLER_TOAST_TEXT=text), timeout=30,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
        )


# --- One tick --------------------------------------------------------------


class Autorun:
    def __init__(self, permission: dict, state: Path, jobs_root: Path, github, machine,
                 *, notify=toast, now=_now, sleep=time.sleep, clock=time.monotonic) -> None:
        self.permission = permission
        self.records = state / "records"
        self.jobs_root = jobs_root
        self.github = github
        self.machine = machine
        self.notify = notify
        self.now = now
        self.sleep = sleep
        self.clock = clock

    def _records(self) -> list[dict]:
        try:
            return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.records.glob("*.json"))]
        except (OSError, ValueError) as error:
            raise Stop("実行の記録を読めません") from error

    def _save(self, record: dict) -> None:
        _write_json(self.records / f"{record['runner_name']}.json", record)

    def tick(self) -> str:
        """Start at most one job. ReadFailure here means that nothing was changed."""
        records = self._records()
        if any(record["status"] not in ("finished", "recovered") for record in records):
            raise Stop("前回の実行が途中で終わっています")
        github, permission = self.github, self.permission
        if not github.is_private():
            raise Stop("対象のリポジトリが非公開ではありません")
        main = github.main_sha()
        if github.workflow_blob(main) != permission["workflow_blob_sha"]:
            raise Stop("許可した後にワークフローが変わりました")
        done = {(record["pr"], record["head"]) for record in records}
        waiting = [pr for pr in github.pull_requests() if self._eligible(pr) and (pr["number"], pr["head"]["sha"]) not in done]
        if not waiting:
            return "NOTHING_TO_RUN"
        today = self.now().astimezone().date()
        if sum(datetime.fromisoformat(r["started_at"]).astimezone().date() == today for r in records) >= permission["daily_limit"]:
            return "DAILY_LIMIT_REACHED"
        if github.active_runs():
            return "WORKFLOW_BUSY"
        if github.runners():
            raise Stop("知らないランナーが登録されています")
        if any(self.jobs_root.iterdir()):
            raise Stop("前回の作業フォルダーが残っています")
        if self.machine.account_in_use():
            raise Stop("専用アカウントが使用中です")
        package = self.machine.fetch_package(github.runner_package())
        return self._run(waiting[0], main, package)

    def _eligible(self, pr: dict) -> bool:
        repository = self.permission["repository"]
        return (
            pr["draft"] is True  # The workflow accepts Draft PRs only.
            and pr["base"]["ref"] == "main"
            and (pr["head"]["repo"] or {}).get("full_name") == repository
            and pr["base"]["repo"]["full_name"] == repository
        )

    def _run(self, pr: dict, main: str, package: Path) -> str:
        name = RUNNER_PREFIX + secrets.token_hex(8)
        record = {
            "status": "started", "runner_name": name, "pr": pr["number"], "head": pr["head"]["sha"],
            "workflow_sha": main, "started_at": self.now().isoformat(), "run_id": None, "conclusion": None,
        }
        # Written before the first effect: an interrupted job is never repeated.
        self._save(record)
        problems = []
        try:
            with self.machine.awake():
                self._execute(record, package)
        except Exception as error:
            problems.append(error)
            self.machine.save_logs(self.job_dir(record))
        try:
            self.clean_up(record)
        except Exception as error:
            problems.append(error)
        record["finished_at"] = self.now().isoformat()
        if problems:
            record["status"] = "uncertain"
            record["problems"] = [f"{type(error).__name__}: {error}" for error in problems]
            self._save(record)
            raise Stop(f"PR {record['pr']} の実行を確認できません: {problems[0]}") from problems[0]
        record["status"] = "finished"
        self._save(record)
        if record["conclusion"] != "success":
            self.notify(f"PR {record['pr']} のローカルCIは成功しませんでした（{record['conclusion']}）")
        return "JOB_FINISHED"

    def _execute(self, record: dict, package: Path) -> None:
        github, name = self.github, record["runner_name"]
        job_dir = self.job_dir(record)
        self.machine.prepare(job_dir, package)
        # The download and the reads above take time; the permission may have ended.
        check_permission(self.permission, host=self.permission["host"], now=self.now())
        record["run_id"] = run_id = github.dispatch(
            pr=record["pr"], head=record["head"], main=record["workflow_sha"], runner=name)
        self._save(record)
        # The run waits until a runner exists. Registering one only after this check
        # means that no other workflow version can start, even if main just moved.
        run = self._wait(lambda: github.run(run_id), CLEANUP_TIMEOUT, "ジョブの状態を読めません")
        if (run["head_sha"], run["event"], run["run_attempt"]) != (record["workflow_sha"], "workflow_dispatch", 1):
            raise Stop("起動された版が許可した版と違います")
        if run["status"] == "completed":
            raise Stop("ジョブがランナーなしで終わりました")
        _, jit_config = github.create_runner(name)
        process = self.machine.start_runner(job_dir, jit_config)
        try:
            def picked_up():
                if github.run(run_id)["status"] in ("in_progress", "completed"):
                    return True
                if not process.running():
                    raise Stop("ランナーが起動直後に終了しました")
                return False

            self._wait(picked_up, PICKUP_TIMEOUT, "ランナーがジョブを受け取れません")
            run = self._wait(lambda: self._completed(run_id), RUN_TIMEOUT, "ジョブが時間内に終わりません", interval=10)
            jobs = self._wait(lambda: github.jobs(run_id), CLEANUP_TIMEOUT, "ジョブの結果を読めません")
            if len(jobs) != 1 or jobs[0]["runner_name"] != name:
                raise Stop("ジョブが別のランナーで動きました")
            record["conclusion"] = run["conclusion"]
        finally:
            process.end()

    def _completed(self, run_id: int):
        run = self.github.run(run_id)
        return run if run["status"] == "completed" else None

    def job_dir(self, record: dict) -> Path:
        return self.jobs_root / record["runner_name"].removeprefix(RUNNER_PREFIX)

    def _wait(self, probe, timeout: float, message: str, *, interval: float = 3):
        """Poll until the probe is truthy. A failed read only uses up time."""
        deadline = self.clock() + timeout
        while True:
            with contextlib.suppress(ReadFailure):
                value = probe()
                if value:
                    return value
            if self.clock() >= deadline:
                raise Stop(message)
            self.sleep(interval)

    def clean_up(self, record: dict) -> None:
        """Remove what this job created and prove that nothing is left.

        Both halves always run: an unreadable GitHub must not leave processes
        behind here, and a problem here must not leave a registration there.
        """
        errors = []
        for part in (self._clean_up_machine, self._clean_up_github):
            try:
                part(record)
            except Exception as error:
                errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise Stop(" / ".join(str(error) for error in errors))

    def _clean_up_machine(self, record: dict) -> None:
        self.machine.end_account_processes()
        self.machine.remove_as_target(self.job_dir(record))
        self._wait(lambda: not self.machine.account_in_use(), CLEANUP_TIMEOUT, "専用アカウントのプロセスが残っています")
        self.machine.remove(self.job_dir(record))

    def _clean_up_github(self, record: dict) -> None:
        github, name, run_id = self.github, record["runner_name"], record["run_id"]
        if run_id is not None:
            if self._wait(lambda: github.run(run_id), CLEANUP_TIMEOUT, "ジョブの状態を読めません")["status"] != "completed":
                with contextlib.suppress(ReadFailure):
                    github.cancel(run_id)
                self._wait(lambda: self._completed(run_id), CLEANUP_TIMEOUT, "ジョブを取り消せません")

        def unregistered():
            for runner in github.runners():
                if runner["name"] == name:
                    github.delete_runner(runner["id"])
                    return False
            return True

        self._wait(unregistered, CLEANUP_TIMEOUT, "ランナーの登録を解除できません")
        if run_id is None and self._wait(lambda: [github.active_runs()], CLEANUP_TIMEOUT, "ジョブの状態を読めません")[0]:
            raise Stop("起動したか分からないジョブが残っています")

    def recover(self) -> None:
        """Owner-run setup only: clean up unfinished jobs, then allow new ones."""
        for record in self._records():
            if record["status"] not in ("finished", "recovered"):
                self.clean_up(record)
                record["status"] = "recovered"
                self._save(record)
        if self.github.runners() or self.github.active_runs():
            raise Stop("GitHubにランナーかジョブが残っています")
        if self.machine.account_in_use():
            raise Stop("専用アカウントが使用中です")
        if any(self.jobs_root.iterdir()):
            raise Stop("作業フォルダーが残っています")


# --- Commands --------------------------------------------------------------


@contextlib.contextmanager
def single_instance(state: Path):
    import msvcrt

    state.mkdir(parents=True, exist_ok=True)
    with (state / "lock").open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def stop(state: Path, reason: str, notify=toast) -> None:
    _write_json(state / "stop.json", {"reason": reason, "at": _now().isoformat()})
    notify(f"ローカルCIの自動運転を止めました: {reason}")


def guarded_tick(state: Path, build, notify=toast) -> str:
    """Run one tick. Every unexpected outcome leaves the stop file behind."""
    failures = state / "read-failures.json"
    if (state / "stop.json").exists():
        return "STOPPED"
    try:
        result = build().tick()
    except ReadFailure as error:
        count = json.loads(failures.read_text(encoding="utf-8")) + 1 if failures.exists() else 1
        _write_json(failures, count)
        if count == READ_FAILURES_BEFORE_NOTICE:
            notify("GitHubを読めないため、ローカルCIを始められません")
        return f"READ_FAILED: {error}"
    except Stop as error:
        stop(state, str(error), notify)
        return f"STOPPED: {error}"
    except Exception as error:
        stop(state, f"想定外のエラー（{type(error).__name__}）", notify)
        return f"STOPPED: {type(error).__name__}: {error}"
    failures.unlink(missing_ok=True)
    return result


def _elevated() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Unattended private Windows CI (#362)")
    parser.add_argument("command", choices=("tick", "stop", "status", "recover", "end-own-processes", "remove-folder"))
    parser.add_argument("folder", nargs="?", type=Path)
    options = parser.parse_args(argv)
    command = options.command
    if (command == "remove-folder") != (options.folder is not None):
        parser.error("only remove-folder takes a folder")
    if os.name != "nt":
        parser.error("Windows is required")

    if command == "end-own-processes":
        return 0 if end_own_processes() else 1
    if command == "remove-folder":
        remove_tree(options.folder)
        return 0
    if command == "recover" and not _elevated():
        print("RECOVER_FAILED: 再開は、本人が初期設定から行います")
        return 1

    install = Path(__file__).resolve().parent
    private = Path.home() / ".agent-controller" / "private-ci"
    state = private / "autorun"
    host = os.environ["COMPUTERNAME"]

    def build(permission: dict) -> Autorun:
        return Autorun(
            permission, state, install / "jobs",
            GitHub(permission["repository"], permission["workflow_path"]),
            Machine(permission, state, private / f"{permission['target_name']}.credential.clixml"),
        )

    if command == "stop":
        stop(state, "本人の操作で停止", notify=lambda text: None)
        print("AUTORUN_STOPPED")
        return 0
    if command == "status":
        stopped = state / "stop.json"
        print("STOPPED " + stopped.read_text(encoding="utf-8") if stopped.exists() else "NOT_STOPPED")
        for path in sorted((state / "records").glob("*.json"), key=os.path.getmtime)[-5:]:
            print(path.read_text(encoding="utf-8"))
        return 0
    with single_instance(state) as free:
        if not free:
            print("ALREADY_RUNNING")
            return 1 if command == "recover" else 0
        if command == "recover":
            try:
                value = json.loads((install / "permission.json").read_text(encoding="utf-8-sig"))
                build(check_permission(value, host=host, now=_now())).recover()
            except (Stop, ReadFailure, OSError, ValueError) as error:
                print(f"RECOVER_FAILED: {error}")
                return 1
            (state / "read-failures.json").unlink(missing_ok=True)
            (state / "stop.json").unlink(missing_ok=True)
            print("AUTORUN_READY")
            return 0
        result = guarded_tick(
            state, lambda: build(load_permission(install / "permission.json", host=host, now=_now())))
    print(result)
    return 1 if result.startswith("STOPPED:") else 0


if __name__ == "__main__":
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
