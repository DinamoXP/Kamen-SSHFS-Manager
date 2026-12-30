"""Gets a drive moving again when Cygwin loses its "ready to send" signal.

sshfs passes data to ssh.exe over a local socket. When that socket is full,
sshfs waits for Cygwin to note that it can send again. Two sshfs threads use
the socket, and Cygwin can wipe that note right after writing it. Windows only
reports it once, so sshfs waits forever and the whole drive freezes, usually in
the middle of a copy.

Cygwin keeps these notes in memory shared by every program using the same
cygwin1.dll, so putting one back is enough. A note too many does no harm:
sshfs tries to send, and waits again if the socket really is full.
"""

import ctypes
import os
import struct
from ctypes import wintypes as wt

FD_WRITE = 2
STUCK_CHECKS = 3      # checks in a row without the signal before it's put back
TABLE_SIZE = 2048 * 24
SHARED = 0x10000000   # IMAGE_SCN_MEM_SHARED

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.LoadLibraryExW.restype = ctypes.c_void_p
_k32.LoadLibraryExW.argtypes = [wt.LPCWSTR, wt.HANDLE, wt.DWORD]
_k32.OpenProcess.restype = wt.HANDLE
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.GetCurrentProcess.restype = wt.HANDLE
_k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.c_void_p]
_k32.DuplicateHandle.argtypes = [wt.HANDLE, wt.HANDLE, wt.HANDLE, ctypes.POINTER(wt.HANDLE),
                                 wt.DWORD, wt.BOOL, wt.DWORD]
_k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_k32.ReleaseMutex.argtypes = [wt.HANDLE]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_ntdll = ctypes.WinDLL("ntdll")
_ntdll.NtQueryObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.ULONG,
                                 ctypes.c_void_p]


def _layout(header):
    """(preferred address, image size, address of the shared part) from the
    start of cygwin1.dll, or None if it isn't laid out as expected."""
    pe, = struct.unpack_from("<I", header, 0x3C)
    if header[pe:pe + 4] != b"PE\0\0":
        return None
    machine, count = struct.unpack_from("<HH", header, pe + 4)
    opt_size, = struct.unpack_from("<H", header, pe + 20)
    if machine != 0x8664:
        return None
    base, = struct.unpack_from("<Q", header, pe + 24 + 24)
    size, = struct.unpack_from("<I", header, pe + 24 + 56)
    found = []
    for i in range(count):
        s = pe + 24 + opt_size + 40 * i
        length, addr = struct.unpack_from("<II", header, s + 8)
        flags, = struct.unpack_from("<I", header, s + 36)
        if flags & SHARED and length >= 8 + TABLE_SIZE:
            found.append(addr)
    return (base, size, found[0]) if len(found) == 1 else None


def _dll_version(path):
    ver = ctypes.WinDLL("version")
    n = ver.GetFileVersionInfoSizeW(path, None)
    buf = ctypes.create_string_buffer(n or 1)
    p, ln = ctypes.c_void_p(), wt.UINT()
    if (not n or not ver.GetFileVersionInfoW(path, 0, n, buf)
            or not ver.VerQueryValueW(buf, "\\", ctypes.byref(p), ctypes.byref(ln))):
        return None
    ms, ls = struct.unpack_from("<II", ctypes.string_at(p, 16), 8)
    return ms >> 16, ms & 0xFFFF, ls >> 16


def _handle_type(h):
    buf = ctypes.create_string_buffer(1024)
    if _ntdll.NtQueryObject(h, 2, buf, 1024, None):
        return ""
    length, = struct.unpack_from("<H", buf, 0)
    text, = struct.unpack_from("<Q", buf, 8)
    return ctypes.wstring_at(text, length // 2) if text else ""


class SignalTable:
    """Cygwin's shared table of socket signals."""

    def __init__(self, dll):
        # The table's layout is only known for the Cygwin in SSHFS-Win.
        version = _dll_version(dll)
        if not version or version[0] != 3001:  # 3.1.x
            raise OSError(f"unknown Cygwin version {version}")
        with open(dll, "rb") as f:
            layout = _layout(f.read(4096))
        if not layout:
            raise OSError("unexpected cygwin1.dll layout")
        self.base, self.size, addr = layout
        module = _k32.LoadLibraryExW(dll, None, 1)  # mapped only, none of it runs
        if not module:
            raise ctypes.WinError(ctypes.get_last_error())
        self.local = module + addr
        self.remote = self.base + addr

    def sockets(self, pid):
        """The sockets a running sshfs uses."""
        proc = _k32.OpenProcess(0x10 | 0x40, False, int(pid))  # read memory, copy handles
        if not proc:
            return []
        try:
            found, buf = {}, ctypes.create_string_buffer(0x10000 + 16)
            for at in range(self.base, self.base + self.size, 0x10000):
                for size in (0x10010, 0x10000):
                    if _k32.ReadProcessMemory(proc, at, buf, size, None):
                        found.update(self._entries(buf.raw[:size]))
                        break
                else:
                    for page in range(at, at + 0x10000, 0x1000):
                        if _k32.ReadProcessMemory(proc, page, buf, 0x1000, None):
                            found.update(self._entries(buf.raw[:0x1000]))
            return [s for s in (self._open(proc, o, *h) for o, h in found.items()) if s]
        finally:
            _k32.CloseHandle(proc)

    def _entries(self, data):
        """{offset in the table: (mutex, event)} for each socket object in data:
        a pointer into the table followed by the socket's two handles."""
        out = {}
        first = self.remote + 8
        prefix = struct.pack("<Q", self.remote >> 24)[:5]  # all but the low 3 bytes
        i = data.find(prefix)
        while i != -1:
            at = i - 3
            if at >= 0 and at % 8 == 0 and at + 24 <= len(data):
                ptr, mutex, event = struct.unpack_from("<QQQ", data, at)
                off = ptr - first
                if (0 <= off < TABLE_SIZE and off % 24 == 0
                        and 0 < mutex < 0x100000 and 0 < event < 0x100000):
                    out[8 + off] = (mutex, event)
            i = data.find(prefix, i + 1)
        return out

    def _open(self, proc, offset, mutex, event):
        serial = ctypes.c_int32.from_address(self.local + offset)
        if not serial.value:
            return None
        copies = []
        for handle, access, kind in ((mutex, 0x100001, "Mutant"), (event, 0x100000, "Event")):
            h = wt.HANDLE()
            if _k32.DuplicateHandle(proc, handle, _k32.GetCurrentProcess(), ctypes.byref(h),
                                    access, False, 0):
                copies.append(h)
                if _handle_type(h) == kind:
                    continue
            for c in copies:
                _k32.CloseHandle(c)
            return None
        _k32.CloseHandle(copies[1])
        return Socket(serial, ctypes.c_int64.from_address(self.local + offset + 8), copies[0])


class Socket:
    def __init__(self, serial, signals, mutex):
        self._serial, self._signals, self._mutex = serial, signals, mutex
        self.serial = serial.value

    def alive(self):
        return self._serial.value == self.serial

    def ready(self):
        return bool(self._signals.value & FD_WRITE)

    def set_ready(self):
        """Put the signal back, under the lock Cygwin itself uses."""
        if _k32.WaitForSingleObject(self._mutex, 500) not in (0, 0x80):
            return False
        try:
            if self.alive():
                self._signals.value |= FD_WRITE
        finally:
            _k32.ReleaseMutex(self._mutex)
        return True

    def close(self):
        if self._mutex:
            _k32.CloseHandle(self._mutex)
            self._mutex = None


class Unfreezer:
    """Call check() about once a second with {drive: [sshfs PIDs]}."""

    def __init__(self, table):
        self._table = table
        self._sockets = {}   # (drive, pid) -> [Socket]
        self._missing = {}   # (drive, pid, serial) -> checks in a row without the signal

    def check(self, drives):
        """Returns the drives that were stuck and are sending again."""
        freed = []
        wanted = {(d, p) for d, pids in drives.items() for p in pids}
        for key in [k for k in self._sockets if k not in wanted]:
            self._drop(key)
        for key in wanted:
            socks = self._sockets.get(key)
            # sshfs opens a new socket when it reconnects by itself
            if not socks or not all(s.alive() for s in socks):
                self._drop(key)
                socks = self._sockets[key] = self._table.sockets(key[1])
            for s in socks:
                k = (*key, s.serial)
                missed = self._missing.get(k, 0)
                if s.ready():
                    # Still there a check after it was put back: it had been
                    # lost. A socket that really is full clears it again.
                    if missed >= STUCK_CHECKS and key[0] not in freed:
                        freed.append(key[0])
                    self._missing.pop(k, None)
                    continue
                self._missing[k] = missed + 1
                if missed + 1 >= STUCK_CHECKS:
                    s.set_ready()
        return freed

    def _drop(self, key):
        for s in self._sockets.pop(key, []):
            s.close()
        for k in [k for k in self._missing if k[:2] == key]:
            del self._missing[k]


def create(sshfs_exe):
    """An Unfreezer for the installed SSHFS-Win. Raises OSError if this
    version of it isn't known."""
    return Unfreezer(SignalTable(os.path.join(os.path.dirname(sshfs_exe), "cygwin1.dll")))
