"""Freeze recorder: sshfs logs every request it sends and every reply it gets
(kinds and times, no file names or contents). When a drive stops answering, a
report with the end of that log and the state of the connection on both sides
is saved, before a restart starts the log over."""

import ctypes
import msvcrt
import re
import subprocess
import threading
import time
from ctypes import wintypes as wt

from .config import APP_VERSION, CONFIG_PATH
from .winutil import cpu_ms

SSHFS_ARG = "-osshfs_debug"
REPORTS = CONFIG_PATH.parent / "freezes"
KEEP_REPORTS = 20
LOG_MAX = 20 * 2**20    # trim the request log above this size...
TAIL = 2 * 2**20        # ...to about this much

_REQUEST = re.compile(r"^\[(\d+)\] (\w+)", re.M)
_REPLY = re.compile(r"^\s+\[(\d+)\]\s+\w+\s+\d+bytes", re.M)

# Read-only. Bytes waiting in the queues tell which side stopped reading.
_SERVER_COMMAND = (
    "date; uptime; echo; echo 'ssh connections (Recv-Q Send-Q local peer):'; "
    "ss -tn state established 2>/dev/null | grep ':{port} '; echo; "
    "echo 'file services (sftp-server):'; "
    "ps -o pid,stat,etimes,time,wchan:20,args -u \"$(id -u)\" | grep '[s]ftp-server'")


def log_path(drive):
    return CONFIG_PATH.parent / f"sshfs-{drive[0].upper()}.log"


def is_request_line(line):
    """Part of the request log, not something to show while connecting."""
    return bool(re.match(r"\s*\[\d+\] |SSHFS version|executing <|Server version:|Extension:"
                         r"|remote_uid", line))


def tail(drive, size=TAIL):
    """The end of the drive's request log. The start of a trimmed log is
    empty (zero bytes)."""
    try:
        with open(log_path(drive), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - size))
            return f.read().replace(b"\0", b"").decode("utf-8", "replace")
    except OSError:
        return ""


def unanswered(text):
    """[(number, kind)] of the requests that never got a reply."""
    replies = set(_REPLY.findall(text))
    return [(int(n), kind) for n, kind in _REQUEST.findall(text) if n not in replies]


def trim(drive, last={}):
    """Free the older part of a big request log. sshfs keeps the file open and
    writes on at its own position, so the space is released in place."""
    path = log_path(drive)
    try:
        size = path.stat().st_size
        if size < last.get(drive, 0):
            last.pop(drive)  # connected again: a new log
        if size - last.get(drive, 0) < LOG_MAX:
            return
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        with open(path, "r+b") as f:
            h, n = wt.HANDLE(msvcrt.get_osfhandle(f.fileno())), wt.DWORD()
            span = (ctypes.c_longlong * 2)(0, size - TAIL)
            if (k32.DeviceIoControl(h, 0x900C4, None, 0, None, 0, ctypes.byref(n), None)  # sparse
                    and k32.DeviceIoControl(h, 0x980C8, span, 16, None, 0,                # zero data
                                            ctypes.byref(n), None)):
                last[drive] = size
    except OSError:
        pass


def _server_side(conn):
    """What the server says, over a new login. Not for "Ask each time"."""
    if conn.get("auth_type") == "ask":
        return "not checked: this connection asks for its login"
    result = {}
    def work():
        try:
            from .tasks import run_command
            result["text"] = run_command(
                conn, _SERVER_COMMAND.format(port=int(conn.get("port") or 22)), timeout=10)[1]
        except Exception as e:
            result["text"] = f"couldn't check: {e}"
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(20)
    return result.get("text", "no answer to a new login within 20 s")


def _connections(conn):
    """This PC's connections to the server's SSH port."""
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, timeout=10,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"couldn't check: {e}"
    port = f":{int(conn.get('port') or 22)}"
    return "\n".join(l.strip() for l in out.decode("ascii", "replace").splitlines()
                     if len(l.split()) == 5 and l.split()[2].endswith(port)) or "none"


def report(conn, state, pids):
    """Save a freeze report and return its path. Takes several seconds and
    never touches the drive itself, so it can't get stuck on it."""
    drive = conn["drive_letter"]
    when = time.localtime()
    text = tail(drive)
    before = {(n, k) for n, k in unanswered(text)}
    cpu = cpu_ms(pids)
    server = _server_side(conn)
    time.sleep(3)
    later = tail(drive)
    cpu2 = cpu_ms(pids)
    stuck = [x for x in unanswered(later) if x in before]
    last = max((int(n) for n, _ in _REQUEST.findall(later)), default=None)
    lines = [
        f"{drive} ({conn.get('name', '')}) was {state} at {time.strftime('%Y-%m-%d %H:%M:%S', when)}, "
        f"version {APP_VERSION}",
        "",
        f"Requests without a reply the whole time: "
        f"{', '.join(f'[{n:05}] {k}' for n, k in stuck[:40]) or 'none'}"
        + (f" and {len(stuck) - 40} more" if len(stuck) > 40 else ""),
        f"Last request sent: {last if last is not None else 'no request log for this drive'}",
        f"Request log still moving: {'yes' if later != text else 'no'}",
        f"sshfs PIDs {', '.join(map(str, pids)) or 'unknown'}, CPU used meanwhile: "
        + (f"{cpu2 - cpu:.0f} ms" if None not in (cpu, cpu2) else "unknown"),
        "", "== This PC's SSH connections", _connections(conn),
        "", "== Server", server.strip(),
        "", "== End of the request log", *later.splitlines()[-400:], ""]
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"{time.strftime('%Y-%m-%d_%H-%M-%S', when)}_{drive[0]}_{state}.txt"
    path.write_text("\n".join(lines), encoding="utf-8")
    for old in sorted(REPORTS.glob("*.txt"))[:-KEEP_REPORTS]:
        old.unlink(missing_ok=True)
    return path
