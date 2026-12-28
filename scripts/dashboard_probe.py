"""One incident, two bounded read-only probes. No deployment or task mutation."""
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

HEAD = "1042844a96bc1e8d3a648fc2cf2a6d99e2e62bd3"
OLD = "4b5f706911cee77928b150a540334543dd18de206d4d8dafac6438587f9d892e"
FILES = {
    "index.html": "7cd77addb3cdd8051bbd037a74793157efb25cfdfe905eaed653ece53975acdd",
    "assets/index--YNKprKK.js": "9d1a3ecda78dc008d7088839dd4610ba4b05b445d56ec03a281905e18851dd80",
    "assets/index-CdX5gRRm.css": "f5678d1b8538052333f6c723941f01c988e8882081be5ce8af84271346b3cba9",
    "assets/life-dashboard-action-abstract.png": "2daa9de053fb8da16477512a56f1164e09ec7d0445aa8facbba0f202ac6b04e0",
    "assets/life-dashboard-ledger-mark.png": "9ab98c9ba5f7da086750344fe1ad243f6988cbdcfd02ec58e8dd3c86c9aebbea",
    "assets/life-dashboard-ledger-texture-Qy95LE5P.png": "472eb23a9e7afe2cf58d9ce08c0ef1f57eb07d635286944c144ef37875b15419",
    "assets/life-dashboard-ledger-texture.png": "472eb23a9e7afe2cf58d9ce08c0ef1f57eb07d635286944c144ef37875b15419",
    "fixtures/life-admin-encrypted-overview.sample.json": "5dc5c24b4e46e50d6eb20349abda9ddcf749dbc55637ba51b7f5a1c7fd72a4f0",
    "assets/index-oQ7UOomY.js": "2250b26b6067dbb3cb1370e2b3bee1bbc9f820b5c751aa7df9b53995b8afe8dd",
}
CANDIDATE = list(FILES)[:8]
SYSTEM = Path(r"C:\Windows\System32")


def require(condition):
    if not condition:
        raise ValueError("precondition")


def checked(path, digest):
    data = Path(path).read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest)
    return data


def run(args, data=b""):
    return subprocess.run(args, input=data, capture_output=True, timeout=45, check=False)


def local(*args):
    result = run(list(args))
    require(result.returncode == 0)
    return result.stdout


def identity(plan):
    require(socket.gethostname().casefold() == plan["host"].casefold())
    profile = Path(os.environ["LOCALAPPDATA"])
    require(profile == Path(plan["localappdata"]) and "sandbox" not in str(profile).lower())
    who = SYSTEM / "whoami.exe"
    user = local(who, "/user", "/fo", "csv", "/nh").decode("ascii", "replace")
    require(next(csv.reader([user]))[1] == plan["sid"])
    groups = local(who, "/groups", "/fo", "csv", "/nh")
    require(re.findall(rb"S-1-16-\d+", groups) == [b"S-1-16-8192"])
    xml = local(SYSTEM / "schtasks.exe", "/query", "/tn", plan["task"], "/xml")
    task = ET.fromstring(xml if b"\x00" in xml else xml[xml.index(b"<Task "):])
    principals = task.findall("./{*}Principals/{*}Principal")
    require(len(principals) == 1)
    require(principals[0].findtext("{*}LogonType") == "InteractiveToken")
    principal = principals[0].findtext("{*}UserId")
    if principal != plan["sid"]:
        # Resolve a local task account via the OS, never interpolate it into shell text.
        import ctypes
        from ctypes import wintypes
        sid = ctypes.create_string_buffer(256)
        domain = ctypes.create_unicode_buffer(256)
        size, length, use = wintypes.DWORD(256), wintypes.DWORD(256), wintypes.DWORD()
        require(principal and ctypes.windll.advapi32.LookupAccountNameW(
            None, principal, sid, ctypes.byref(size), domain, ctypes.byref(length), ctypes.byref(use)))
        text = wintypes.LPWSTR()
        require(ctypes.windll.advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)))
        try:
            require(text.value == plan["sid"])
        finally:
            ctypes.windll.kernel32.LocalFree(text)


def preflight(plan):
    identity(plan)
    state = Path(plan["state"])
    try:
        (state / "run.lock").lstat()
    except FileNotFoundError:
        pass
    else:
        raise ValueError("locked")
    checked(state / "publication-pending.json", plan["pending_sha256"])
    require(local(plan["git"], "-C", plan["repo"], "rev-parse", "HEAD").strip() == HEAD.encode())
    for name in CANDIDATE:
        checked(Path(plan["dist"]) / name, FILES[name])
    cfg = json.loads(checked(plan["config"], plan["config_sha256"]))
    require(Path(cfg["openssh_dir"]) == Path(plan["openssh"]))
    require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]*", cfg["sftp_target"]))
    require(re.fullmatch(r"(?:/[A-Za-z0-9][A-Za-z0-9._-]*)+/dashboard", cfg["sftp_dashboard_dir"]))
    checked(cfg["sftp_key"] + ".pub", plan["public_key_sha256"])
    known = plan["known_hosts"]
    checked(known, plan["known_hosts_sha256"])
    require(not re.search(r'[\r\n"%$]', known))
    rows = local(Path(plan["openssh"]) / "ssh-keygen.exe", "-F",
                 cfg["sftp_target"].split("@")[1], "-f", known).splitlines()
    keys = [r.split() for r in rows if r and not r.startswith(b"#")]
    pins = [base64.b64encode(hashlib.sha256(base64.b64decode(k[2], validate=True)).digest())
            for k in keys if k[1] == b"ssh-ed25519"]
    require(pins and all("SHA256:" + p.decode().rstrip("=") == cfg["sftp_host_fingerprint"] for p in pins))
    return cfg


def options(plan, cfg):
    return [
        "-F", "none", "-v", "-oBatchMode=yes", "-oPreferredAuthentications=publickey",
        "-oIdentitiesOnly=yes", "-oIdentityAgent=none", "-oStrictHostKeyChecking=yes",
        "-oUpdateHostKeys=no", "-oHostKeyAlgorithms=ssh-ed25519", "-oGlobalKnownHostsFile=none",
        '-oUserKnownHostsFile="' + plan["known_hosts"].replace("\\", "/") + '"',
        "-oConnectTimeout=10", "-oConnectionAttempts=1", "-oClearAllForwardings=yes",
        "-oForwardAgent=no", "-oRequestTTY=no", "-i", cfg["sftp_key"],
    ]


def compare(raw):
    lines = raw.decode("ascii").splitlines()
    require(len(lines) == 9 and all(re.fullmatch("[a-f0-9]{64}", x) for x in lines))
    matches = [a == b for a, b in zip(lines, FILES.values())]
    return dict(candidateMatches=sum(matches[:8]), referenceMatches=sum(matches[i] for i in (1, 2, 4)),
                indexMatch=matches[0], oldIndexMatch=lines[0] == OLD, oldJsMatch=matches[8])


def connection_stage(result):
    if result.returncode == 0:
        return "AUTHENTICATED"
    log = (result.stderr or b"").lower()
    for token, stage in (
        (b"authenticated to ", "AUTHENTICATED"),
        (b"server accepts key:", "KEY_ACCEPTED"),
        (b"offering public key:", "KEY_OFFERED"),
        (b"server host key:", "HOST_KEY"),
        (b"remote protocol version", "SSH_BANNER"),
        (b"connection established", "TCP_ESTABLISHED"),
        (b"could not resolve hostname", "DNS_FAILED"),
        (b"connect to host ", "TCP_OR_NETWORK_FAILED"),
    ):
        if token in log:
            return stage
    return "UNCLASSIFIED"


def probe(plan, report):
    cfg = preflight(plan)
    root, target = cfg["sftp_dashboard_dir"], cfg["sftp_target"]
    ssh = Path(plan["openssh"])
    opts = options(plan, cfg)
    report.update(stage="SFTP_LIST", sftpAttempts=1)
    listing = run([ssh / "sftp.exe", "-v", *opts, "-b", "-", target],
                  f'cd "{root}"\npwd\nls -l index.html\nbye\n'.encode())
    report.update(connection=connection_stage(listing))
    report["exit"] = listing.returncode
    require(listing.returncode == 0)
    require(f"Remote working directory: {root}".encode() in listing.stdout.splitlines())
    require(re.search(rb"(?m)^-[rwx-]{9}\s+.*\sindex\.html\r?$", listing.stdout))
    report.update(stage="CAPABILITY", atomic=False)
    require(re.search(rb'(?m)^debug\d: Server supports extension "posix-rename@openssh\.com" revision 1\r?$',
                      listing.stderr))
    report.update(atomic=True, stage="RECHECK")
    require(preflight(plan) == cfg)
    report.update(stage="SSH_HASH", sshAttempts=1)
    command = "sha256 -q " + " ".join(root + "/" + name for name in FILES)
    hashes = run([ssh / "ssh.exe", *opts, target, command])
    report.update(connection=connection_stage(hashes))
    report["exit"] = hashes.returncode
    require(hashes.returncode == 0)
    report.update(compare(hashes.stdout))
    report.update(stage="CONTENT")
    require(report["oldJsMatch"] and report["oldIndexMatch"] and report["candidateMatches"] == 7)
    report.update(stage="OLD_INDEX_CONFIRMED")


def now():
    return datetime.now(timezone.utc).isoformat()


def diagnose(folder, plan):
    report = dict(start=now(), stage="LOCAL_PREFLIGHT", sftpAttempts=0, sshAttempts=0,
                  remoteWrite=0, fileTransfer=0, candidateMatches=0, referenceMatches=0, indexMatch=None)
    path = folder / "dashboard-result.json"
    with path.open("xb") as out:
        try:
            probe(plan, report)
        except Exception:
            report["status"] = "STOP"
        else:
            report["status"] = "OBSERVED"
        report["end"] = now()
        data = json.dumps(report, sort_keys=True).encode()
        out.write(data)
    require(path.read_bytes() == data)
    print(data.decode())
    return 0 if report["status"] == "OBSERVED" else 1
