"""Version, paths, settings, saved connections, password encryption,
log file and Windows startup."""

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
from pathlib import Path

APP_NAME    = "Kamen SSHFS Manager"
ROOT  = Path(__file__).resolve().parent.parent   # folder with version.json
ENTRY = ROOT / "kamen_sshfs_manager.py"          # the script that starts the app

def _load_version():
    """Read version from version.json next to this script (or in CWD as fallback).
    Falls back to a baked-in default if the file is missing or unreadable."""
    here = Path(getattr(sys, "_MEIPASS", ROOT))
    for p in (here / "version.json", Path("version.json")):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f).get("version", "0.0.0")
        except Exception:
            continue
    return "1.1.0"

APP_VERSION = _load_version()

def https_context():
    """Trust Windows' certificates plus certifi's list. A new or old Windows has
    only a few root certificates stored and fetches the rest when its own
    programs need them, which Python never triggers, so GitHub fails there."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx

def _setup_https():
    """Make every urlopen/urlretrieve in the app use https_context()."""
    import urllib.request
    urllib.request.install_opener(urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=https_context())))

_setup_https()

def build_info():
    """Text for the version tooltip. A frozen build's exe file is written at the
    end of the PyInstaller run, so its timestamp is the build date/time (and it
    survives copying the exe)."""
    import datetime
    frozen = getattr(sys, "frozen", False)
    path = sys.executable if frozen else str(ENTRY)
    try:
        ts = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        # US format, e.g. 10/03/2026 2:31:47 PM
        when = f"{ts:%m/%d/%Y} {ts.hour % 12 or 12}:{ts:%M:%S %p}"
    except OSError:
        when = "unknown"
    if frozen:
        return f"Version {APP_VERSION}\nBuilt: {when}"
    return f"Version {APP_VERSION}\nRunning from source\nScript modified: {when}"

_APPDATA    = Path(os.environ.get("APPDATA", "."))

CONFIG_PATH = _APPDATA / "kamen-sshfs-manager" / "connections.json"

CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

# Colour palettes. ui.apply_theme() copies one into the ui module's globals, so
# widgets pick up the active theme when they're created.
THEMES = {
    "dark": {
        "BG": "#1E2128", "BG_CARD": "#272B34", "BG_INPUT": "#2E333E",
        "BG_HEAD": "#1A1D24", "FG": "#E8EAF0", "FG_MUTED": "#6B7280",
        "BORDER": "#3A3E4A",
        "ACCENT": "#4C9EEB", "ACCENT_H": "#3A7BC8",
        "SSH_BG": "#2563EB", "SSH_H": "#1D4ED8",
        "SUCCESS": "#22C55E", "SUCCESS_H": "#16A34A",
        "DANGER": "#EF4444", "DANGER_H": "#B91C1C",
        "WARNING": "#F59E0B", "WARNING_H": "#D97706",
        "EXIT_BG": "#7F2020", "EXIT_H": "#A03030",
        "TRAY_BG": "#1E5C2E", "TRAY_H": "#276B38",
        "BANNER_BG": "#3A2E12", "BANNER_FG": "#F59E0B",
        "LOG_BG": "#0D1117", "LOG_FG": "#A3E635",
    },
    "light": {
        "BG": "#F3F4F6", "BG_CARD": "#FFFFFF", "BG_INPUT": "#E5E7EB",
        "BG_HEAD": "#E2E5EA", "FG": "#1F2937", "FG_MUTED": "#6B7280",
        "BORDER": "#C9CED6",
        "ACCENT": "#2F80D8", "ACCENT_H": "#2366B0",
        "SSH_BG": "#1D4ED8", "SSH_H": "#1E40AF",
        "SUCCESS": "#16A34A", "SUCCESS_H": "#15803D",
        "DANGER": "#DC2626", "DANGER_H": "#B91C1C",
        "WARNING": "#B45309", "WARNING_H": "#92400E",
        "EXIT_BG": "#B91C1C", "EXIT_H": "#991B1B",
        "TRAY_BG": "#15803D", "TRAY_H": "#166534",
        "BANNER_BG": "#FEF3C7", "BANNER_FG": "#92400E",
        "LOG_BG": "#FFFFFF", "LOG_FG": "#166534",
    },
}

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

_crypt32 = ctypes.windll.crypt32

_kernel32 = ctypes.windll.kernel32

_DPAPI_TAG = "dpapi:"

def _blob_to_bytes(blob):
    data = ctypes.string_at(blob.pbData, blob.cbData)
    _kernel32.LocalFree(blob.pbData)
    return data

def _dpapi_encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    raw = plaintext.encode("utf-8")
    src = _DATA_BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)),
                                          ctypes.POINTER(ctypes.c_byte)))
    dst = _DATA_BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0,
                                     ctypes.byref(dst)):
        raise ctypes.WinError()
    import base64
    return _DPAPI_TAG + base64.b64encode(_blob_to_bytes(dst)).decode("ascii")

def _dpapi_decrypt(token: str) -> str:
    if not token:
        return ""
    if not token.startswith(_DPAPI_TAG):
        return token  # legacy plaintext; will be re-encrypted on next save
    import base64
    raw = base64.b64decode(token[len(_DPAPI_TAG):])
    src = _DATA_BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)),
                                          ctypes.POINTER(ctypes.c_byte)))
    dst = _DATA_BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0,
                                       ctypes.byref(dst)):
        raise ctypes.WinError()
    return _blob_to_bytes(dst).decode("utf-8")

SETTINGS_PATH = CONFIG_PATH.parent / "settings.json"

DEFAULT_SETTINGS = {"theme": "dark", "log_enabled": True, "start_minimized": True,
                    "auto_restart_hung": True, "check_updates": True, "record_freezes": True,
                    # Notifications (see notify.py): when, then how
                    "alert_offline": True, "alert_hung": True, "alert_back": True,
                    "alert_delay": 60, "alert_windows": True, "alert_sound": "default",
                    "alert_email": False, "alert_email_provider": "gmail",
                    "alert_smtp_host": "", "alert_smtp_port": 587,
                    "alert_smtp_security": "starttls", "alert_email_user": "",
                    "alert_email_password": "", "alert_email_from": "", "alert_email_to": "",
                    "alert_webhook": False, "alert_webhook_url": "",
                    "alert_telegram": False, "alert_telegram_token": "",
                    "alert_telegram_chat": ""}

# Kept encrypted in settings.json, like the connection passwords (a webhook
# URL usually holds a secret key too)
SECRET_SETTINGS = ("alert_email_password", "alert_telegram_token", "alert_webhook_url")

RELEASES_URL = "https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest"

RELEASES_API = "https://api.github.com/repos/DinamoXP/Kamen-SSHFS-Manager/releases/latest"

def _version_tuple(v):
    import re
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])

def latest_release():
    """The newest GitHub release as {"version", "url", "exe", "sums"} (the last
    two are download links, or None), or None if it can't be read."""
    import urllib.request
    req = urllib.request.Request(RELEASES_API, headers={
        "Accept": "application/vnd.github+json", "User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
        assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets", [])}
        return {"version": data["tag_name"].lstrip("v."),
                "url": data.get("html_url") or RELEASES_URL,
                "exe": assets.get("Kamen.SSHFS.Manager.exe"),
                "sums": assets.get("SHA256SUMS.txt")}
    except Exception:
        return None

HUNG_RESTART_SECS = 60
# A slow drive that moved data this recently is busy (a big copy waiting on
# the server's disk), not frozen.
BUSY_GRACE_SECS = 120
# How often to check whether an offline server is back.
SERVER_CHECK_SECS = 30

LOG_PATH = CONFIG_PATH.parent / "kamen.log"

_file_logger = None

def setup_file_log(enabled):
    """Rotating log file next to the config (1 MB x 3). Follows the
    "Enable debug log" setting."""
    global _file_logger
    import logging
    import logging.handlers
    lg = logging.getLogger("kamen")
    if enabled and not lg.handlers:
        h = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=1_000_000,
                                                 backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
        lg.propagate = False
    _file_logger = lg if enabled else None

def file_log(msg):
    if _file_logger:
        try:
            _file_logger.info(msg.rstrip("\n"))
        except Exception:
            pass

# "Start with Windows" lives in the registry, not settings.json, so it stays
# correct if the user turns it off in Task Manager -> Startup.
RUN_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Run"

RUN_NAME = "Kamen SSHFS Manager"

STARTUP_ARG = "--startup"
UPDATED_ARG = "--updated"         # started by an update: wait for the old copy to exit
RECONNECT_ARG = "--reconnect="    # ids of the connections to connect again after an update
KEEP_OLD_ARG = "--keep-old"       # after an update: the user chose to keep the old exe
REMOVE_OLD_ARG = "--remove-old="  # after an update: the old exe to delete

def _startup_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {STARTUP_ARG}'
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")  # no console window at login
    return f'"{pyw if pyw.exists() else py}" "{ENTRY}" {STARTUP_ARG}'

def get_start_with_windows():
    """The registered startup command, or None if not registered."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, RUN_NAME)[0]
    except OSError:
        return None

def set_start_with_windows(enabled):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, _startup_command())
        else:
            try: winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError: pass

def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    if s.get("theme") not in THEMES:
        s["theme"] = "dark"
    for key in SECRET_SETTINGS:
        try:
            s[key] = _dpapi_decrypt(s.get(key) or "")
        except Exception:
            s[key] = ""
    return s

def write_json(path, data, indent=2):
    """Write JSON to a temp file that then replaces `path`, so a crash, power
    cut or full disk never leaves a half-written file. Windows refuses the
    replace while another program has the file open (e.g. the password
    helper reading it), so it tries again for a moment."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise

def save_settings(settings):
    data = dict(settings)
    for key in SECRET_SETTINGS:
        try:
            data[key] = _dpapi_encrypt(data.get(key) or "")
        except Exception:
            data[key] = ""
    write_json(SETTINGS_PATH, data)

BROKEN_COPY = None  # set by load_connections(keep_bad=True), see there

def load_connections(keep_bad=False):
    """Saved connections, secrets decrypted. A file that can't be read gives
    an empty list. With keep_bad (the main window) a copy of such a file is
    kept first, as connections.broken-<time>.json, and BROKEN_COPY says
    where, so the next save can't wipe the connections for good."""
    global BROKEN_COPY
    if not CONFIG_PATH.exists():
        return []
    for attempt in range(5):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                conns = json.load(f)
            if not isinstance(conns, list):
                raise ValueError("not a list of connections")
            break
        except OSError:
            if attempt < 4:
                time.sleep(0.2)  # e.g. a virus scanner has it open right now
                continue
        except Exception:
            pass
        if keep_bad:
            import shutil
            copy = CONFIG_PATH.with_name(f"connections.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
            try:
                shutil.copy2(CONFIG_PATH, copy)
                BROKEN_COPY = copy
            except OSError:
                BROKEN_COPY = CONFIG_PATH
        return []
    conns = [c for c in conns if isinstance(c, dict)]
    for c in conns:
        for secret in ("password", "passphrase", "sudo_password"):
            try:
                c[secret] = _dpapi_decrypt(c.get(secret, ""))
            except Exception:
                c[secret] = ""
    return conns

def save_connections(conns):
    encrypted = []
    for c in conns:
        copy = dict(c)
        for secret in ("password", "passphrase", "sudo_password"):
            try:
                copy[secret] = _dpapi_encrypt(c.get(secret, ""))
            except Exception:
                copy[secret] = ""
        encrypted.append(copy)
    write_json(CONFIG_PATH, encrypted)

def new_connection():
    return {"id": str(int(time.time()*1000)), "name": "New Connection",
            "host": "", "port": 22, "user": "", "remote_path": "/",
            "drive_letter": "Z:", "auth_type": "password",
            "password": "", "passphrase": "", "sudo_password": "", "key_path": "", "extra_args": "",
            "auto_connect": True, "verify_host_key": False}

def parse_port(value):
    """A port from a form field or a file: a whole number from 1 to 65535,
    otherwise None."""
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return port if 0 < port < 65536 else None

# What each field of an imported connection must be; anything else is replaced
# by the default (or dropped), so a hand-edited file can't break the app
_IMPORT_TYPES = {"id": str, "name": str, "host": str, "user": str, "remote_path": str,
                 "group": str, "key_path": str, "extra_args": str, "jump_host": str,
                 "auth_type": str, "drive_letter": str, "auto_connect": bool,
                 "verify_host_key": bool, "read_only": bool, "notify": bool,
                 "mount_options": dict}

def _clean_tunnel(t):
    """An imported tunnel with its ports checked, or None if it can't be used."""
    if not isinstance(t, dict) or t.get("type") not in ("local", "socks", "remote"):
        return None
    t = dict(t, local_port=parse_port(t.get("local_port")))
    if t["type"] != "socks":
        t["remote_port"] = parse_port(t.get("remote_port"))
    if t["local_port"] is None or t.get("remote_port", 1) is None:
        return None
    name = t.get("name")
    t["name"] = name.strip() if isinstance(name, str) and name.strip() else "Tunnel"
    for key in ("remote_host", "local_host"):
        if key in t and not isinstance(t[key], str):
            del t[key]
    for key in ("auto_start", "auto_restart"):
        if key in t and not isinstance(t[key], bool):
            del t[key]
    return t

def clean_import(data, existing, letter_in_use):
    """Connections from an exported file, checked and ready to add to
    `existing`: no passwords, a new id where it clashes, a free drive letter
    where the letter is taken, tunnels that can't be read left out.
    Returns (connections, tunnels_left_out). Raises ValueError if the file
    holds no list of connections."""
    import copy
    import re
    import string
    items = data.get("connections") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("there is no list of connections in it")
    ids = {c["id"] for c in existing}
    letters = {c["drive_letter"] for c in existing}
    out, left_out = [], 0
    next_id = int(time.time() * 1000)
    for raw in items:
        if not isinstance(raw, dict):
            continue
        defaults = new_connection()
        c = dict(defaults, **copy.deepcopy(raw))
        for key, kind in _IMPORT_TYPES.items():
            if key in c and not isinstance(c[key], kind):
                if key in defaults:
                    c[key] = defaults[key]
                else:
                    del c[key]
        c["host"], c["user"] = c["host"].strip(), c["user"].strip()
        if not c["host"] or not c["user"]:
            continue
        c["name"] = c["name"].strip() or c["host"]
        c["group"] = " ".join(c.get("group", "").split())
        c["port"] = parse_port(c.get("port")) or 22
        if c["auth_type"] not in ("password", "key", "ask"):
            c["auth_type"] = "password"
        c["password"] = c["passphrase"] = c["sudo_password"] = ""
        if not c["id"] or c["id"] in ids:
            while str(next_id) in ids:
                next_id += 1
            c["id"] = str(next_id)
        letter = c["drive_letter"].strip().upper()
        letter += ":" if len(letter) == 1 else ""
        if not re.fullmatch(r"[D-Z]:", letter) or letter in letters:
            free = [f"{l}:" for l in reversed(string.ascii_uppercase[3:])
                    if f"{l}:" not in letters and not letter_in_use(f"{l}:")]
            letter = free[0] if free else (letter if re.fullmatch(r"[D-Z]:", letter) else "Z:")
        c["drive_letter"] = letter
        tunnels = []
        raw_tunnels = c.get("tunnels")
        for t in raw_tunnels if isinstance(raw_tunnels, list) else []:
            t = _clean_tunnel(t)
            if t is None:
                left_out += 1
                continue
            t["id"] = f"{c['id']}-{len(tunnels)}"
            tunnels.append(t)
        c["tunnels"] = tunnels
        ids.add(c["id"])
        letters.add(c["drive_letter"])
        out.append(c)
    return out, left_out
