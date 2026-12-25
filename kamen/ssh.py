"""SSH: Test Connection / folder browser logins, key login setup, the
password helper (SSH_ASKPASS), the SSH terminal and tunnels."""

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import (
    ENTRY,
    CONFIG_PATH,
    file_log,
)
from .winutil import (
    _calling_ssh_pid,
    _create_kill_job,
)

def _password_auth(transport, user, password, prompt):
    """Password auth that also handles keyboard-interactive (incl. 2FA):
    the saved password answers the first password prompt, anything else
    goes to `prompt` (or gets the password again if there's no prompt)."""
    import paramiko
    used = [False]
    def handler(title, instructions, prompts):
        answers = []
        for text, echo in prompts:
            if "password" in text.lower() and password and not used[0]:
                used[0] = True
                answers.append(password)
            elif prompt:
                ans = prompt("text" if echo else "secret", text)
                if ans is None:
                    raise paramiko.AuthenticationException("Cancelled.")
                answers.append(ans)
            else:
                answers.append(password or "")
        return answers
    try:
        remaining = transport.auth_password(user, password or "", fallback=False)
    except paramiko.BadAuthenticationType as e:
        if "keyboard-interactive" not in e.allowed_types:
            raise
        remaining = ["keyboard-interactive"]
    except paramiko.AuthenticationException:
        if not prompt:
            raise
        used[0] = True  # saved password was wrong: ask instead
        remaining = ["keyboard-interactive"]
    if not transport.is_authenticated():
        if "keyboard-interactive" not in (remaining or []):
            raise paramiko.AuthenticationException("Authentication failed.")
        transport.auth_interactive(user, handler)

class _AskHostKeyPolicy:
    """Unknown host key -> ask via `prompt`; if trusted, append it to known_hosts."""
    def __init__(self, prompt, known_hosts):
        self.prompt, self.known_hosts = prompt, known_hosts
    def missing_host_key(self, client, hostname, key):
        import base64, hashlib, paramiko
        fp = base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        text = (f"The authenticity of host '{hostname}' can't be established.\n"
                f"{key.get_name()} key fingerprint is SHA256:{fp}.\n"
                f"Are you sure you want to continue connecting (yes/no)?")
        if self.prompt("confirm", text) is None:
            raise paramiko.SSHException("Host key not trusted.")
        self.known_hosts.parent.mkdir(parents=True, exist_ok=True)
        with open(self.known_hosts, "a", encoding="utf-8") as f:
            f.write(f"{hostname} {key.get_name()} {key.get_base64()}\n")
        client.get_host_keys().add(hostname, key.get_name(), key)

class SSHProbe:
    """Short-lived SSH/SFTP session built from a connection dict.
    Raises RuntimeError with a human-readable message on failure."""

    def __init__(self, conn, password=None, timeout=10, prompt=None):
        """`prompt(kind, text)` -> answer or None; kind is "confirm", "secret"
        or "text". Called from this (worker) thread for 2FA questions and
        unknown host keys; without it those fail as before."""
        try:
            import paramiko
        except Exception as e:
            raise RuntimeError(f"Can't load the 'paramiko' SSH library ({e}) - "
                               f"run: pip install paramiko")
        self._paramiko = paramiko
        if conn.get("auth_type") == "key" and not conn.get("key_path"):
            raise RuntimeError("No private key file selected.")
        pw = None
        if conn.get("auth_type") != "key":
            pw = password if password is not None else conn.get("password", "")
        try:
            jump = parse_jump(conn.get("jump_host"), conn["user"])
        except ValueError:
            raise RuntimeError("Jump host can't be read - use user@host or user@host:port.")

        key_passphrase = conn.get("passphrase", "")
        def login(user, host, port, sock=None, label=""):
            """One SSH login with this connection's settings. The jump host
            (label "jump host ...") uses the same login as the server."""
            nonlocal key_passphrase
            client = paramiko.SSHClient()
            if conn.get("verify_host_key", False):
                kh = Path.home() / ".ssh" / "known_hosts"
                if kh.exists():
                    client.load_host_keys(str(kh))
                client.set_missing_host_key_policy(
                    _AskHostKeyPolicy(prompt, kh) if prompt else paramiko.RejectPolicy())
            else:
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            kw = dict(hostname=bare_host(host), port=int(port), username=user, sock=sock,
                      timeout=timeout, banner_timeout=timeout, auth_timeout=timeout,
                      allow_agent=False, look_for_keys=False)
            if conn.get("auth_type") == "key":
                kw["key_filename"] = conn["key_path"]
                # Check locally whether the key needs a passphrase before opening
                # an SSH connection. This also works for connections via a jump host.
                if not key_passphrase and prompt:
                    try:
                        paramiko.PKey.from_path(conn["key_path"])
                    except paramiko.PasswordRequiredException:
                        key_passphrase = prompt(
                            "secret", f"Passphrase for private key {conn['key_path']}:")
                        if key_passphrase is None:
                            raise RuntimeError("Private key passphrase entry cancelled.")
                    except (OSError, ValueError, paramiko.SSHException):
                        # Let SSHClient report an invalid or unsupported key.
                        pass
                if key_passphrase:
                    kw["passphrase"] = key_passphrase
            try:
                try:
                    client.connect(**kw)  # key auth here; password auth below
                except paramiko.SSHException as e:
                    if kw.get("key_filename") or "No authentication methods" not in str(e):
                        raise
                    _password_auth(client.get_transport(), user, pw, prompt)
                return client
            except paramiko.AuthenticationException:
                client.close()
                raise RuntimeError(f"Authentication failed{label} - check username and "
                                   f"password/key.")
            except paramiko.SSHException as e:
                client.close()
                msg = str(e)
                if "not found in known_hosts" in msg:
                    msg = ("Server's host key is not in your known_hosts file. Untick "
                           "'Verify SSH host key', or connect once with ssh to trust it.")
                raise RuntimeError(msg + label)
            except OSError as e:
                client.close()
                raise RuntimeError(f"Can't reach {host}:{port}{label} - {e.strerror or e}")

        self._jump = None
        sock = None
        port = int(conn.get("port", 22))
        if jump:
            ju, jh, jp = jump
            self._jump = login(ju, jh, jp, label=f" (jump host {jh})")
            try:
                sock = self._jump.get_transport().open_channel(
                    "direct-tcpip", (bare_host(conn["host"]), port), ("127.0.0.1", 0),
                    timeout=timeout)
            except Exception as e:
                self._jump.close()
                raise RuntimeError(f"The jump host {jh} can't reach {conn['host']}:{port} - {e}")
        try:
            client = login(conn["user"], conn["host"], port, sock)
            self.sftp = client.open_sftp()
        except Exception:
            if self._jump:
                self._jump.close()
            raise
        self.client = client
        self.home = self.sftp.normalize(".")

    def resolve(self, path):
        """Absolute path as sshfs sees it: relative paths are under $HOME."""
        path = (path or "").strip() or "."
        return self.sftp.normalize(path)

    def list_dirs(self, path):
        import stat as _stat
        out = []
        for a in self.sftp.listdir_attr(path):
            if a.filename.startswith("."):
                continue
            if a.st_mode is not None and _stat.S_ISDIR(a.st_mode):
                out.append(a.filename)
            elif a.st_mode is not None and _stat.S_ISLNK(a.st_mode):
                # Symlinks to directories count (sshfs runs with follow_symlinks)
                try:
                    full = path.rstrip("/") + "/" + a.filename
                    if _stat.S_ISDIR(self.sftp.stat(full).st_mode):
                        out.append(a.filename)
                except Exception:
                    pass
        return sorted(out, key=str.lower)

    def close(self):
        try: self.client.close()
        except Exception: pass
        if self._jump:
            try: self._jump.close()
            except Exception: pass

def bare_host(host):
    """Host without surrounding [brackets], which users may type for IPv6."""
    host = (host or "").strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    return host

def parse_jump(spec, default_user):
    """Jump host field "[user@]host[:port]" (an IPv6 address needs [brackets]
    when a port is given) -> (user, host, port), or None when empty.
    Raises ValueError if it can't be read."""
    spec = (spec or "").strip()
    if not spec:
        return None
    user, _, rest = spec.rpartition("@")
    port = "22"
    if rest.startswith("["):
        host, _, tail = rest[1:].partition("]")
        if tail.startswith(":"):
            port = tail[1:]
        elif tail:
            raise ValueError(spec)
    elif rest.count(":") == 1:
        host, port = rest.split(":")
    else:
        host = rest  # host name, IPv4, or IPv6 without a port
    port = int(port)
    if not host or any(ch.isspace() for ch in host) or not 0 < port < 65536:
        raise ValueError(spec)
    return user or default_user, host, port

def jump_hop_args(conn, ssh, skip_config=False):
    """ssh command for the jump hop: `ssh -W` to the real server through the
    jump host, with this connection's login settings. ssh fills in %h and %p.
    skip_config: don't read ~/.ssh/config (see mounts.ssh_config_problem)."""
    user, host, port = parse_jump(conn.get("jump_host"), conn["user"])
    args = [ssh, "-p", str(port)]
    if skip_config:
        args += ["-F", "/dev/null"]
    if not conn.get("verify_host_key", False):
        args += ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"]
    if conn.get("auth_type") == "key" and conn.get("key_path"):
        args += ["-i", conn["key_path"].replace("\\", "/"), "-o", "IdentitiesOnly=yes"]
    return args + ["-W", "[%h]:%p", f"{user}@{host}"]

def _jump_opts(conn, ssh):
    """Windows ssh options to reach the server through the jump host, if set."""
    if not conn.get("jump_host"):
        return []
    return ["-o", "ProxyCommand=" + subprocess.list2cmdline(jump_hop_args(conn, ssh))]

# SSHFS-Win's ssh has no shell to run a ProxyCommand with, so this app stands
# in as the shell: ssh runs "<SHELL> -c 'exec ssh ...'" and jump_shell_main
# starts that one ssh (and nothing else) with ssh's own stdin/stdout.
JUMP_ENV = "KAMEN_SSHFS_JUMP_SSH"

def jump_shell_main(command):
    import msvcrt, shlex
    ssh = os.environ.get(JUMP_ENV, "")
    try:
        words = shlex.split(command)
    except ValueError:
        return 127
    if words[:1] == ["exec"]:
        words = words[1:]
    if not words or words[0] != "ssh" or not os.path.isfile(ssh):
        return 127
    words[0] = ssh
    k32 = ctypes.windll.kernel32
    k32.GetStdHandle.restype = wt.HANDLE
    std = []
    for n in (-10, -11, -12):  # stdin, stdout, stderr: ssh's pipes
        h = k32.GetStdHandle(n)
        std.append(msvcrt.open_osfhandle(h, 0) if h and h != -1 else subprocess.DEVNULL)
    return subprocess.call(words, stdin=std[0], stdout=std[1], stderr=std[2],
                           creationflags=subprocess.CREATE_NO_WINDOW)

# Only connection IDs and the location of ssh.exe travel in the environment.
# The sudo password remains in the DPAPI-protected connections.json.
SUDO_ENV = "KAMEN_SSHFS_SUDO_ID"
SUDO_SSH_ENV = "KAMEN_SSHFS_SUDO_SSH"
SUDO_PROMPT = "__KAMEN_SUDO_PROMPT__"
SUDO_READY = "__KAMEN_SUDO_READY__"

def sudo_error_path(cid):
    return CONFIG_PATH.parent / f"sudo-error-{cid}.txt"

def sudo_ssh_wrapper_main(ssh_args):
    """Authenticate sudo, then relay unmodified binary SFTP traffic.

    Cygwin SSHFS connects SSH using a socketpair. Its inherited standard
    handles may be Winsock sockets, not Windows file handles; Python's CRT
    os.read/os.write and subprocess stdout redirection cannot use those
    sockets reliably. Keep the SSH child's stdio on pipes and relay bytes
    separately using Winsock for socket handles.
    """
    import msvcrt
    import socket
    from .config import load_connections

    cid = os.environ.get(SUDO_ENV, "")
    conn = next((c for c in load_connections() if c.get("id") == cid), None)
    secret = conn.get("sudo_password", "") if conn else ""
    ssh = os.environ.get(SUDO_SSH_ENV, "")
    if not secret or not os.path.isfile(ssh):
        return 1

    k32 = ctypes.windll.kernel32
    k32.GetStdHandle.restype = wt.HANDLE

    def std_stream(which, flags):
        handle = k32.GetStdHandle(which)
        if not handle or handle == ctypes.c_void_p(-1).value:
            raise OSError("SSHFS did not provide standard streams")

        # Cygwin's socketpair reaches a native Windows child as a Winsock
        # handle. Test it before falling back to ordinary CRT file I/O.
        try:
            sock = socket.socket(fileno=handle)
        except OSError:
            sock = None
        if sock is not None:
            try:
                sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE)
            except OSError:
                sock.detach()
            else:
                sock.setblocking(True)
                return sock, True
        return msvcrt.open_osfhandle(handle, flags | os.O_BINARY), False

    def read_from(stream, is_socket):
        return stream.recv(32768) if is_socket else os.read(stream, 32768)

    def write_to(stream, is_socket, data):
        if is_socket:
            stream.sendall(data)
        else:
            offset = 0
            while offset < len(data):
                written = os.write(stream, data[offset:])
                if written <= 0:
                    raise BrokenPipeError("SSHFS stream closed")
                offset += written

    try:
        input_stream, input_socket = std_stream(-10, os.O_RDONLY)
        output_stream, output_socket = std_stream(-11, os.O_WRONLY)
    except OSError:
        return 1
    try:
        error_stream, error_socket = std_stream(-12, os.O_WRONLY)
    except OSError:
        error_stream, error_socket = None, False

    ready = threading.Event()
    early = []  # what sudo said before it let us in, for sudo_error_path()

    def emit(data):
        if data and not ready.is_set():
            early.append(data)
        try:
            if data and error_stream is not None:
                write_to(error_stream, error_socket, data)
        except OSError:
            pass

    def save_error():
        # SSHFS-Win doesn't pass our stderr on to the app, so leave the reason
        # in a file that connect() reads when the mount fails.
        text = b"".join(early).decode("utf-8", "replace").strip()
        if text:
            try:
                sudo_error_path(cid).write_text(text, encoding="utf-8")
            except OSError:
                pass

    # Never pass SSHFS's inherited socket as stdout to Popen: Windows
    # subprocess only supports regular inheritable handles there.
    try:
        child = subprocess.Popen(
            [ssh] + list(ssh_args),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as e:
        emit(f"[Kamen sudo] Cannot start SSH: {e}\n".encode())
        return 1

    def forward_output():
        try:
            while True:
                data = child.stdout.read(32768)
                if not data:
                    break
                write_to(output_stream, output_socket, data)
        except OSError:
            if child.poll() is None:
                try:
                    child.terminate()
                except OSError:
                    pass

    output_worker = threading.Thread(target=forward_output, daemon=True)
    output_worker.start()

    stderr_finished = threading.Event()
    sent = [False]
    password_bytes = secret.encode("utf-8") + b"\n"
    prompt_mark = SUDO_PROMPT.encode("ascii")
    ready_mark = SUDO_READY.encode("ascii")
    keep = max(len(prompt_mark), len(ready_mark)) - 1

    def write_ssh(data):
        offset = 0
        while offset < len(data):
            written = child.stdin.write(data[offset:])
            if not written:
                raise BrokenPipeError("SSH connection closed")
            offset += written

    def read_errors():
        pending = b""
        try:
            while True:
                chunk = os.read(child.stderr.fileno(), 4096)
                if not chunk:
                    break
                pending += chunk
                while pending:
                    markers = [(i, tag) for tag in (prompt_mark, ready_mark)
                               if (i := pending.find(tag)) >= 0]
                    if markers:
                        i, tag = min(markers, key=lambda item: item[0])
                        emit(pending[:i])
                        pending = pending[i + len(tag):]
                        if tag == ready_mark:
                            ready.set()
                        elif sent[0]:
                            emit(b"[Kamen sudo] Incorrect sudo password.\n")
                            child.terminate()
                            return
                        else:
                            sent[0] = True
                            try:
                                write_ssh(password_bytes)
                            except OSError:
                                return
                    else:
                        if len(pending) > keep:
                            emit(pending[:-keep])
                            pending = pending[-keep:]
                        break
            emit(pending)
        except OSError:
            pass
        finally:
            stderr_finished.set()

    worker = threading.Thread(target=read_errors, daemon=True)
    worker.start()

    # SFTP packets must not reach sudo's password prompt.
    while not ready.wait(0.1):
        if child.poll() is not None or stderr_finished.is_set():
            worker.join(timeout=0.5)
            save_error()
            return child.returncode or 1

    # Read SSHFS input independently so the wrapper can still exit when the
    # SSH child closes while SSHFS is waiting for a response.
    def forward_input():
        try:
            while True:
                data = read_from(input_stream, input_socket)
                if not data:
                    break
                write_ssh(data)
        except OSError:
            pass
        finally:
            try:
                child.stdin.close()
            except OSError:
                pass

    threading.Thread(target=forward_input, daemon=True).start()
    result = child.wait()
    output_worker.join(timeout=1)
    worker.join(timeout=1)
    return result

KEYS_DIR = CONFIG_PATH.parent / "keys"

def setup_key_login(conn, password, prompt=None):
    """Create an ed25519 key for this connection (once), add its public half to
    ~/.ssh/authorized_keys on the server, and check a key-only login works.
    Returns the private key path. Raises RuntimeError with a readable message."""
    import shlex
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    key = KEYS_DIR / f"{conn['id']}_ed25519"
    pub = key.with_suffix(".pub")
    if not (key.exists() and pub.exists()):
        keygen = None
        ssh = _find_ssh_client()
        if ssh:
            cand = Path(ssh).with_name("ssh-keygen.exe")
            keygen = str(cand) if cand.exists() else None
        if not keygen:
            raise RuntimeError("ssh-keygen wasn't found. Install Windows' OpenSSH Client "
                               "(Settings -> Apps -> Optional features).")
        import socket
        r = subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-f", str(key),
                            "-C", f"kamen-sshfs-manager@{socket.gethostname()}"],
                           capture_output=True, text=True, timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode != 0 or not pub.exists():
            raise RuntimeError(f"Couldn't create the key: {(r.stderr or r.stdout).strip()}")
    pubkey = pub.read_text(encoding="utf-8").strip()

    probe = SSHProbe(conn, password=password, prompt=prompt)
    try:
        cmd = ("umask 077; mkdir -p ~/.ssh && touch ~/.ssh/authorized_keys && "
               f"(grep -qxF {shlex.quote(pubkey)} ~/.ssh/authorized_keys || "
               f"printf '%s\\n' {shlex.quote(pubkey)} >> ~/.ssh/authorized_keys)")
        _, out, err = probe.client.exec_command(cmd, timeout=30)
        code = out.channel.recv_exit_status()
        if code != 0:
            raise RuntimeError("The server refused to save the key: "
                               + (err.read().decode(errors="replace").strip() or f"exit {code}"))
    finally:
        probe.close()

    test = dict(conn, auth_type="key", key_path=str(key), password="")
    try:
        SSHProbe(test, prompt=prompt).close()
    except RuntimeError as e:
        raise RuntimeError(f"The key was added, but logging in with it failed: {e}")
    return str(key)

def _find_ssh_client():
    """Prefer Windows' built-in OpenSSH (native console support), then any
    ssh on PATH, then the Cygwin ssh bundled with SSHFS-Win."""
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    candidates = [os.path.join(sysroot, "System32", "OpenSSH", "ssh.exe")]
    import shutil
    on_path = shutil.which("ssh")
    if on_path:
        candidates.append(on_path)
    candidates.append(r"C:\Program Files\SSHFS-Win\bin\ssh.exe")
    self_exe = os.path.normcase(os.path.realpath(sys.executable))
    for c in candidates:
        if os.path.exists(c) and os.path.normcase(os.path.realpath(c)) != self_exe:
            return c
    return None

# SSH_ASKPASS support: ssh runs this app as its password/passphrase helper.
# ssh only learns the connection id (via env); the helper reads secrets from
# the DPAPI-encrypted config, so they are never placed in the environment
# or on a command line.
ASKPASS_ENV = "KAMEN_SSHFS_ASKPASS_ID"

def _askpass_program():
    """Program ssh should run as SSH_ASKPASS. SSH_ASKPASS takes a bare path
    (no arguments), so source runs go through a small .cmd wrapper."""
    if getattr(sys, "frozen", False):
        return sys.executable
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe":  # needs a console-subsystem python for stdout
        py = py.with_name("python.exe")
    wrapper = CONFIG_PATH.parent / "askpass.cmd"
    script = ENTRY
    wrapper.write_text(f'@"{py}" "{script}" %*\r\n', encoding="utf-8")
    return str(wrapper)

def _saved_password_already_tried():
    """True the second time the same ssh process asks for a password, so a
    wrong saved password falls through to the popup instead of looping."""
    pid = _calling_ssh_pid()
    if not pid:
        return False
    marker = Path(os.environ.get("TEMP", ".")) / f"kamen-askpass-{pid}.used"
    try:
        if marker.exists() and time.time() - marker.stat().st_mtime < 600:
            return True
        marker.write_text("")
        for old in marker.parent.glob("kamen-askpass-*.used"):  # tidy up
            if time.time() - old.stat().st_mtime > 3600:
                old.unlink()
    except OSError:
        pass
    return False

def _conn_label(conn):
    if not conn:
        return ""
    return f"{conn.get('name', '')} - {conn.get('user', '')}@{bare_host(conn.get('host', ''))}"

def _write_stdout(text):
    data = (text + "\n").encode("utf-8")
    # Write to the raw stdout handle: a windowed (frozen) build has no sys.stdout.
    k32 = ctypes.windll.kernel32
    k32.GetStdHandle.restype = wt.HANDLE
    h = k32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
    written = wt.DWORD()
    ok = k32.WriteFile(h, data, len(data), ctypes.byref(written), None)
    return 0 if ok and written.value == len(data) else 1

def open_ssh_terminal(conn):
    """Open a console window with an interactive SSH session, starting in the
    connection's remote path. Raises RuntimeError if no ssh client exists."""
    ssh = _find_ssh_client()
    if not ssh:
        raise RuntimeError("No SSH client found. Install Windows' OpenSSH Client "
                           "(Settings → Apps → Optional features).")
    args = [ssh, "-p", str(conn.get("port", 22))]
    if not conn.get("verify_host_key", False):
        args += ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"]
    if conn.get("auth_type") == "key" and conn.get("key_path"):
        args += ["-i", conn["key_path"], "-o", "IdentitiesOnly=yes"]
    env = None
    if ((conn.get("auth_type") == "password" and conn.get("password"))
            or (conn.get("auth_type") == "key" and conn.get("passphrase"))):
        # Use SSH_ASKPASS for a saved password or private key passphrase.
        # Subsequent prompts become popups. Without a saved secret, the
        # terminal continues to prompt normally.
        env = os.environ.copy()
        env.update({"SSH_ASKPASS": _askpass_program(),
                    "SSH_ASKPASS_REQUIRE": "force",
                    ASKPASS_ENV: conn["id"]})
    args += _jump_opts(conn, ssh)
    args += ["-t", f"{conn['user']}@{bare_host(conn['host'])}"]

    # Start the shell in the mounted folder. Skip characters cmd.exe would
    # still interpret inside quotes (" and %), and fall back to $HOME.
    remote = conn.get("remote_path", "") or ""
    if remote and remote != "/" and not any(ch in remote for ch in '"%'):
        import shlex
        args.append(f"cd {shlex.quote(remote)} 2>/dev/null; exec $SHELL -l")

    # cmd /s /c "...": keep the window open (pause) only if ssh fails, so
    # errors like "Permission denied" stay readable instead of vanishing.
    title = "".join(ch for ch in f"SSH - {conn.get('name', 'SSH')}"
                    if ch.isalnum() or ch in " -_.@")
    cmdline = (f'cmd.exe /s /c "title {title} & {subprocess.list2cmdline(args)}'
               f' || pause"')
    subprocess.Popen(cmdline, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)

TUNNEL_PRESETS = [
    # name, type, local port, remote port
    ("Web panel", "local", 8080, 80),
    ("Portainer", "local", 9000, 9000),
    ("MySQL / MariaDB", "local", 3306, 3306),
    ("PostgreSQL", "local", 5432, 5432),
    ("SOCKS proxy", "socks", 1080, None),
]

DB_PORTS = {3306, 5432, 1433, 1521, 6379, 27017}

def describe_tunnel(t):
    if t["type"] == "socks":
        return f"SOCKS proxy on 127.0.0.1:{t['local_port']}"
    if t["type"] == "remote":
        return (f"Server port {t['remote_port']} -> {t.get('local_host') or '127.0.0.1'}"
                f":{t['local_port']} on this PC")
    return (f"127.0.0.1:{t['local_port']} -> {t.get('remote_host') or '127.0.0.1'}"
            f":{t['remote_port']} on the server")

def port_free(port):
    import socket
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", int(port)))
        return True
    except OSError:
        return False
    finally:
        sock.close()

def _tunnel_ssh_args(conn, t):
    ssh = _find_ssh_client()
    if not ssh:
        raise RuntimeError("No SSH client found. Install Windows' OpenSSH Client "
                           "(Settings -> Apps -> Optional features).")
    args = [ssh, "-N", "-p", str(conn.get("port", 22)),
            "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-o", "LogLevel=VERBOSE"]  # login and forwarding details go to the log file
    if not conn.get("verify_host_key", False):
        args += ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"]
    if conn.get("auth_type") == "key" and conn.get("key_path"):
        args += ["-i", conn["key_path"], "-o", "IdentitiesOnly=yes"]
    if t["type"] == "socks":
        args += ["-D", f"127.0.0.1:{t['local_port']}"]
    elif t["type"] == "remote":
        # The server listens on its own 127.0.0.1 and sends connections to this PC
        lh = t.get("local_host") or "127.0.0.1"
        if ":" in lh:
            lh = f"[{lh}]"
        args += ["-R", f"{t['remote_port']}:{lh}:{t['local_port']}"]
    else:
        rh = t.get("remote_host") or "127.0.0.1"
        if ":" in rh:
            rh = f"[{rh}]"
        args += ["-L", f"127.0.0.1:{t['local_port']}:{rh}:{t['remote_port']}"]
    args += _jump_opts(conn, ssh)
    args.append(f"{conn['user']}@{bare_host(conn['host'])}")
    return args

class TunnelManager:
    """Runs one background ssh.exe per tunnel and reports state changes
    through on_change(cid, tid), called from worker threads."""

    ACTIVE = ("starting", "running", "retrying")
    FATAL = ("Permission denied", "Host key verification failed", "already in use",
             "Could not request local forwarding", "Too many authentication failures",
             "remote port forwarding failed",
             "No SSH client")
    NOISE = ("Authenticated to", "Local connections to", "Connection to port",
             "channel ", "Warning: Permanently added", "Transferred:",
             "Bytes per second", "debug")

    def __init__(self, on_change):
        self.on_change = on_change
        self._recs = {}
        self._lock = threading.Lock()
        self._job = _create_kill_job()

    def state(self, tid):
        rec = self._recs.get(tid)
        return (rec["state"], rec["msg"]) if rec else ("stopped", "")

    def is_active(self, tid):
        return self.state(tid)[0] in self.ACTIVE

    def running_count(self, cid):
        return sum(1 for r in self._recs.values()
                   if r["cid"] == cid and r["state"] == "running")

    def active_count(self):
        return sum(1 for r in self._recs.values() if r["state"] in self.ACTIVE)

    def start(self, conn, t, log):
        with self._lock:
            if self.is_active(t["id"]):
                return
            rec = {"cid": conn["id"], "tid": t["id"], "state": "starting", "msg": "",
                   "proc": None, "stop": threading.Event()}
            rec["thread"] = threading.Thread(target=self._run, daemon=True,
                                             args=(rec, dict(conn), dict(t), log))
            self._recs[t["id"]] = rec
        rec["thread"].start()

    def restart(self, conn, t, log):
        """Stop a tunnel and start it with new settings once its old ssh has
        really exited (until then it still counts as running)."""
        old = self._recs.get(t["id"])
        self.stop(t["id"])
        def later():
            if old:
                old["thread"].join(30)
            self.start(conn, t, log)
        threading.Thread(target=later, daemon=True).start()

    def stop(self, tid):
        rec = self._recs.get(tid)
        if not rec:
            return
        rec["stop"].set()
        proc = rec["proc"]
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def stop_conn(self, cid):
        for tid, rec in list(self._recs.items()):
            if rec["cid"] == cid:
                self.stop(tid)

    def stop_all(self):
        for tid in list(self._recs):
            self.stop(tid)

    def forget(self, tid):
        self.stop(tid)
        self._recs.pop(tid, None)

    def _set(self, rec, state, msg=""):
        rec["state"], rec["msg"] = state, msg
        try:
            self.on_change(rec["cid"], rec["tid"])
        except Exception:
            pass

    def _run(self, rec, conn, t, log):
        label = f"{t['name']} ({describe_tunnel(t)})"
        delay = 10
        while not rec["stop"].is_set():
            self._set(rec, "starting")
            remote = t["type"] == "remote"
            if not remote and not port_free(t["local_port"]):
                msg = f"Port {t['local_port']} is already in use on this PC."
                log(f"[TUNNEL] {label}: {msg}\n")
                self._set(rec, "error", msg)
                return
            try:
                args = _tunnel_ssh_args(conn, t)
            except RuntimeError as e:
                self._set(rec, "error", str(e))
                return
            env = os.environ.copy()
            env.update({"SSH_ASKPASS": _askpass_program(), "SSH_ASKPASS_REQUIRE": "force",
                        ASKPASS_ENV: conn["id"]})
            try:
                proc = subprocess.Popen(args, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                        env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            except OSError as e:
                self._set(rec, "error", str(e))
                return
            rec["proc"] = proc
            if rec["stop"].is_set():  # stop() came while ssh was being started
                proc.terminate()
            if self._job:
                ctypes.windll.kernel32.AssignProcessToJobObject(
                    wt.HANDLE(self._job), wt.HANDLE(int(proc._handle)))
            log(f"[TUNNEL] Starting {label}...\n")

            def watch_port(proc=proc):
                # Running = ssh is listening on the local port. Windows' ssh
                # doesn't reliably print a "forwarding ready" line.
                while proc.poll() is None and not rec["stop"].is_set():
                    if not port_free(t["local_port"]):
                        log(f"[TUNNEL] {label} is running.\n")
                        self._set(rec, "running")
                        return
                    time.sleep(0.25)
            def settle(proc=proc):
                # A remote tunnel listens on the server, so there's no local port
                # to watch. With ExitOnForwardFailure ssh quits at once if the
                # server refuses the port; still running after login = working.
                time.sleep(2)
                if proc.poll() is None and not rec["stop"].is_set() and rec["state"] == "starting":
                    log(f"[TUNNEL] {label} is running.\n")
                    self._set(rec, "running")
            if not remote:
                threading.Thread(target=watch_port, daemon=True).start()

            last = ""
            for raw in proc.stderr:
                line = raw.decode(errors="replace").strip()
                if not line:
                    continue
                file_log(f"[TUNNEL] {t['name']}: {line}")
                if remote and line.startswith("Authenticated to"):
                    threading.Thread(target=settle, daemon=True).start()
                if not line.startswith(self.NOISE):
                    last = line
            if rec["state"] == "running":
                delay = 10  # it worked, so the next drop starts the backoff again
            proc.wait()
            rec["proc"] = None
            if rec["stop"].is_set():
                break
            reason = last or f"ssh exited (code {proc.returncode})"
            log(f"[TUNNEL] {label} stopped: {reason}\n")
            fatal = any(f in reason for f in self.FATAL)
            if fatal or not t.get("auto_restart", True) or conn.get("auth_type") == "ask":
                self._set(rec, "error", reason)
                return
            self._set(rec, "retrying", f"{reason} Retrying in {delay} s.")
            if rec["stop"].wait(delay):
                break
            delay = min(delay * 2, 60)
        self._set(rec, "stopped")
