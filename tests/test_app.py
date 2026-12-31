"""Quick checks run by GitHub Actions before a release is built, and by
`python -m unittest discover tests` locally. No network and no real mounts."""

import hashlib
import http.server
import json
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kamen import config, mounts, ssh, unfreeze, update, winutil  # noqa: E402


class Imports(unittest.TestCase):
    def test_ui_imports(self):
        from kamen import ui
        self.assertTrue(hasattr(ui, "App"))

    def test_version_matches_file(self):
        data = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
        self.assertEqual(config.APP_VERSION, data["version"])
        self.assertEqual(len(config._version_tuple(data["version"])), 3)

    def test_version_compare(self):
        self.assertGreater(config._version_tuple("1.10.0"), config._version_tuple("1.9.9"))
        self.assertGreater(config._version_tuple("v2.0.0"), config._version_tuple("1.9.9"))


class JumpHost(unittest.TestCase):
    def test_parse(self):
        p = ssh.parse_jump
        self.assertIsNone(p("", "me"))
        self.assertEqual(p("jump", "me"), ("me", "jump", 22))
        self.assertEqual(p("bob@jump:2222", "me"), ("bob", "jump", 2222))
        self.assertEqual(p("fe80::1%12", "me"), ("me", "fe80::1%12", 22))
        self.assertEqual(p("a@[2001:db8::5]:2200", "me"), ("a", "2001:db8::5", 2200))
        for bad in ("host:x", "host:70000", "two words", "[::1]x"):
            with self.assertRaises(ValueError):
                p(bad, "me")

    def test_hop_args(self):
        conn = {"user": "me", "jump_host": "bob@jump:2222", "auth_type": "key",
                "key_path": r"C:\keys\id", "verify_host_key": True}
        args = ssh.jump_hop_args(conn, "ssh")
        self.assertEqual(args[:3], ["ssh", "-p", "2222"])
        self.assertIn("C:/keys/id", args)
        self.assertNotIn("StrictHostKeyChecking=no", args)
        self.assertEqual(args[-3:], ["-W", "[%h]:%p", "bob@jump"])


class Tunnels(unittest.TestCase):
    conn = {"user": "me", "host": "server", "port": 22, "auth_type": "password"}

    def args(self, t, **conn):
        with mock.patch.object(ssh, "_find_ssh_client", return_value="ssh.exe"):
            return ssh._tunnel_ssh_args(dict(self.conn, **conn), t)

    def test_local(self):
        t = {"type": "local", "local_port": 8080, "remote_host": "::1", "remote_port": 80}
        self.assertIn("127.0.0.1:8080:[::1]:80", self.args(t))

    def test_socks(self):
        self.assertIn("127.0.0.1:1080", self.args({"type": "socks", "local_port": 1080}))

    def test_remote(self):
        t = {"type": "remote", "remote_port": 8081, "local_host": "127.0.0.1", "local_port": 3000}
        args = self.args(t)
        self.assertEqual(args[args.index("-R") + 1], "8081:127.0.0.1:3000")
        self.assertIn("Server port 8081", ssh.describe_tunnel(t))

    def test_through_jump_host(self):
        args = self.args({"type": "socks", "local_port": 1080}, jump_host="jump")
        self.assertTrue(any(a.startswith("ProxyCommand=") for a in args))
        self.assertEqual(args[-1], "me@server")


class MountOptions(unittest.TestCase):
    def test_defaults_keep_old_behaviour(self):
        self.assertTrue(mounts.mount_option({}, "follow_symlinks"))
        for key in ("compression", "hide_dot_files", "no_dir_cache", "rename_fix"):
            self.assertFalse(mounts.mount_option({}, key))

    def test_saved_choice_wins(self):
        conn = {"mount_options": {"follow_symlinks": False, "compression": True}}
        self.assertFalse(mounts.mount_option(conn, "follow_symlinks"))
        self.assertTrue(mounts.mount_option(conn, "compression"))


class ShareName(unittest.TestCase):
    def test_share_name(self):
        self.assertEqual(mounts._share_name("Web Server", "W:"), "Web Server")
        self.assertEqual(mounts._share_name('a/b:c*"d', "W:"), "abcd")
        self.assertEqual(mounts._share_name("  ...  ", "K:"), "K")


class PassphrasePrompt(unittest.TestCase):
    def test_prompt_names_key(self):
        from kamen.ui import _prompt_names_key
        short = "C:\\keys\\id_ed25519"
        self.assertTrue(_prompt_names_key("Enter passphrase for key 'C:/keys/id_ed25519': ", short))
        self.assertFalse(_prompt_names_key("Enter passphrase for key 'C:/keys/other': ", short))
        self.assertFalse(_prompt_names_key("Password: ", short))
        long_path = "C:/Users/someone/AppData/Local/" + "x" * 90 + "/id_ed25519"
        cut = long_path[:100]
        self.assertTrue(_prompt_names_key(f"Enter passphrase for key '{cut}': ", long_path))


class Tasks(unittest.TestCase):
    def test_next_run(self):
        import datetime
        from kamen import tasks
        base = datetime.datetime(2026, 1, 5, 10, 0).timestamp()  # a Monday, 10:00
        t = dict(tasks.new_task(), trigger="schedule", every="minutes", minutes=15)
        self.assertEqual(tasks.next_run(t, base) - base, 15 * 60)
        t.update(every="daily", time="03:00")
        self.assertEqual(datetime.datetime.fromtimestamp(tasks.next_run(t, base)),
                         datetime.datetime(2026, 1, 6, 3, 0))
        t.update(time="11:30")
        self.assertEqual(datetime.datetime.fromtimestamp(tasks.next_run(t, base)),
                         datetime.datetime(2026, 1, 5, 11, 30))
        t.update(every="weekly", day=0, time="09:00")  # Monday 09:00 already passed
        self.assertEqual(datetime.datetime.fromtimestamp(tasks.next_run(t, base)),
                         datetime.datetime(2026, 1, 12, 9, 0))
        t.update(time="bad")
        self.assertIsNone(tasks.next_run(t, base))

    def test_robocopy_args(self):
        from kamen import tasks
        self.assertIn("/XO", tasks.robocopy_args("a", "b", "update"))
        self.assertIn("/MIR", tasks.robocopy_args("a", "b", "mirror"))
        self.assertNotIn("/E", tasks.robocopy_args("a", "b", "mirror"))
        self.assertIn("/E", tasks.robocopy_args("a", "b", "copy"))

    def test_copy_and_program(self):
        import os
        from kamen import tasks
        with tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, "src"), os.path.join(d, "dst")
            os.makedirs(os.path.join(src, "sub"))
            with open(os.path.join(src, "sub", "f.txt"), "w") as f:
                f.write("hi")
            ok, out = tasks.run_copy(src, dst, "copy")
            self.assertTrue(ok, out)
            self.assertTrue(os.path.isfile(os.path.join(dst, "sub", "f.txt")))
            ok, out = tasks.run_copy(os.path.join(d, "missing"), dst, "copy")
            self.assertFalse(ok)
            ok, out = tasks.run_program("echo hello", d)
            self.assertTrue(ok)
            self.assertIn("hello", out)
            ok, out = tasks.run_program("exit 3", d)
            self.assertFalse(ok)


class InstallRequirements(unittest.TestCase):
    def test_falls_back_to_download(self):
        from unittest import mock
        calls = []
        with mock.patch.object(mounts, "find_winget", return_value="winget.exe"), \
             mock.patch.object(mounts, "winget_install",
                               side_effect=lambda n: calls.append("winget") or (False, "")), \
             mock.patch.object(mounts, "direct_install",
                               side_effect=lambda n: calls.append("direct") or (True, "")), \
             mock.patch.object(mounts, "missing_requirements",
                               return_value=[("WinFsp", "u")]):
            mounts.install_requirement("WinFsp")
        self.assertEqual(calls, ["winget", "direct"])

    def test_winget_enough(self):
        from unittest import mock
        calls = []
        with mock.patch.object(mounts, "find_winget", return_value="winget.exe"), \
             mock.patch.object(mounts, "winget_install",
                               side_effect=lambda n: calls.append("winget") or (True, "")), \
             mock.patch.object(mounts, "direct_install",
                               side_effect=lambda n: calls.append("direct") or (True, "")), \
             mock.patch.object(mounts, "missing_requirements", return_value=[]):
            mounts.install_requirement("WinFsp")
        self.assertEqual(calls, ["winget"])


class ForeignDrive(unittest.TestCase):
    def test_free_letter_is_not_foreign(self):
        free = next(f"{c}:" for c in "QRSTUVWXYZ" if not winutil.letter_present(f"{c}:"))
        self.assertIsNone(mounts.foreign_drive(free))

    def test_system_drive_is_foreign(self):
        self.assertIn("local disk", mounts.foreign_drive("C:"))


class Helpers(unittest.TestCase):
    def test_cpu_ms(self):
        import os
        first = winutil.cpu_ms([os.getpid()])
        self.assertIsInstance(first, float)
        # Windows counts CPU time in steps of about 16 ms: use some until it shows
        end = time.time() + 10
        while winutil.cpu_ms([os.getpid()]) == first and time.time() < end:
            sum(i * i for i in range(10000))
        self.assertGreater(winutil.cpu_ms([os.getpid()]), first)
        self.assertIsNone(winutil.cpu_ms([]))

    def test_human_size(self):
        self.assertEqual(winutil.human_size(512), "512 bytes")
        self.assertEqual(winutil.human_size(1536), "1.5 KB")


class Update(unittest.TestCase):
    """The parts of Update Now that decide what gets installed or deleted."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.exe = self.dir / "Kamen.SSHFS.Manager.exe"
        self.exe.write_bytes(b"old")
        patcher = mock.patch.object(sys, "executable", str(self.exe))
        patcher.start()
        self.addCleanup(patcher.stop)

    def serve(self, files):
        """Local web server with the given {name: bytes}; returns the base URL."""
        root = self.dir / "srv"
        root.mkdir()
        for name, data in files.items():
            (root / name).write_bytes(data)
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(root), **k)
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/"

    def info(self, exe_data, sums_hash):
        base = self.serve({update.EXE_ASSET: exe_data,
                           "SHA256SUMS.txt": f"{sums_hash}  {update.EXE_ASSET}\n".encode()})
        return {"exe": base + update.EXE_ASSET, "sums": base + "SHA256SUMS.txt"}

    def test_good_download_is_kept(self):
        data = b"new exe"
        new = update.download(self.info(data, hashlib.sha256(data).hexdigest()))
        self.assertEqual(new.read_bytes(), data)

    def test_bad_checksum_is_refused_and_removed(self):
        with self.assertRaises(RuntimeError):
            update.download(self.info(b"tampered", "0" * 64))
        self.assertFalse((self.dir / (self.exe.name + ".new")).exists())

    def test_backup_names_never_overwrite(self):
        self.assertEqual(update.old_path().name, "Kamen.SSHFS.Manager.exe.old")
        update.old_path().write_bytes(b"backup")
        self.assertEqual(update.old_path().name, "Kamen.SSHFS.Manager2.exe.old")

    def test_swap(self):
        new = self.dir / "new.exe"
        new.write_bytes(b"new")
        old = update.old_path()
        update.swap_in(new, old)
        self.assertEqual(self.exe.read_bytes(), b"new")
        self.assertEqual(old.read_bytes(), b"old")

    def cleanup(self, argv):
        old = update.old_path()
        old.write_bytes(b"old")
        with mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.object(sys, "argv", ["app"] + argv), \
             mock.patch.object(update.threading, "Thread") as thread:
            update.cleanup_old()
            for call in thread.call_args_list:  # run the worker right here
                call.kwargs["target"]()
        return old.exists()

    def test_cleanup_only_right_after_an_update(self):
        self.assertTrue(self.cleanup([]))
        self.assertTrue(self.cleanup(["--startup"]))
        self.assertTrue(self.cleanup(["--updated", "--keep-old"]))

    def test_cleanup_removes_only_its_own_old_copy(self):
        update.old_path().write_bytes(b"kept backup")
        target = self.dir / "Kamen.SSHFS.Manager2.exe.old"
        self.assertFalse(self.cleanup(["--updated", "--remove-old=" + str(target)]))
        self.assertTrue((self.dir / "Kamen.SSHFS.Manager.exe.old").exists())

    def test_cleanup_ignores_files_elsewhere(self):
        outside = Path(tempfile.mkdtemp()) / "x.old"
        outside.write_bytes(b"x")
        self.cleanup(["--updated", "--remove-old=" + str(outside)])
        self.assertTrue(outside.exists())

class Https(unittest.TestCase):
    def test_trusts_certifi_too(self):
        # A fresh Windows has few root certificates stored; certifi fills the gap
        import certifi, ssl, urllib.request
        ctx = config.https_context()
        self.assertGreater(ctx.cert_store_stats()["x509_ca"], 100)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        handlers = [h for h in urllib.request._opener.handlers
                    if isinstance(h, urllib.request.HTTPSHandler)]
        self.assertTrue(handlers)

class SshConfig(unittest.TestCase):
    """SSHFS-Win's own ssh (OpenSSH 8.4) stops at newer ~/.ssh/config settings."""
    SSH = r"C:\Program Files\SSHFS-Win\bin\ssh.exe"

    def check(self, text):
        with tempfile.TemporaryDirectory() as home:
            if text is not None:
                (Path(home) / ".ssh").mkdir()
                (Path(home) / ".ssh" / "config").write_text(text, encoding="utf-8")
            with mock.patch.dict("os.environ", {"USERPROFILE": home}):
                return mounts.ssh_config_problem(self.SSH, "user", "192.0.2.1", 22)

    def test_config_check(self):
        if not Path(self.SSH).is_file():
            self.skipTest("SSHFS-Win not installed")
        self.assertEqual(self.check(None), "")
        self.assertEqual(self.check("Host *\n    ServerAliveInterval 30\n"), "")
        # ObscureKeystrokeTiming came with OpenSSH 9.5
        self.assertIn("obscurekeystroketiming",
                      self.check("Host *\n    ObscureKeystrokeTiming no\n").lower())

    def test_jump_hop_skips_config(self):
        conn = dict(config.new_connection(), user="u", jump_host="jump.example.com")
        self.assertNotIn("-F", ssh.jump_hop_args(conn, "ssh"))
        args = ssh.jump_hop_args(conn, "ssh", skip_config=True)
        self.assertEqual(args[args.index("-F") + 1], "/dev/null")


class ServerReachable(unittest.TestCase):
    """Offline servers: the app waits for them instead of restarting drives."""

    def serve(self, greeting):
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        def run():
            try:
                c, _ = srv.accept()
            except OSError:
                return
            with c:
                if greeting:
                    c.sendall(greeting)
                c.settimeout(3)
                try:
                    c.recv(64)
                except OSError:
                    pass
        threading.Thread(target=run, daemon=True).start()
        return srv.getsockname()[1]

    def conn(self, port, **kw):
        return dict(config.new_connection(), host="127.0.0.1", port=port, user="u", **kw)

    def test_answering_server(self):
        port = self.serve(b"SSH-2.0-OpenSSH_9.6\r\n")
        self.assertTrue(mounts.server_reachable(self.conn(port)))

    def test_closed_port(self):
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self.assertFalse(mounts.server_reachable(self.conn(port), timeout=1))

    def test_silent_server(self):
        port = self.serve(None)  # accepts but never greets: sshd is stuck
        self.assertFalse(mounts.server_reachable(self.conn(port), timeout=1))

    def test_checks_jump_host(self):
        port = self.serve(b"SSH-2.0-OpenSSH_9.6\r\n")
        c = self.conn(1, jump_host=f"127.0.0.1:{port}")  # the server itself is behind it
        self.assertTrue(mounts.server_reachable(c))


class GroupsAndSearch(unittest.TestCase):
    CONNS = [{"id": "1", "name": "Web", "host": "10.0.0.1", "user": "www", "drive_letter": "W:"},
             {"id": "2", "name": "NAS", "host": "nas.lan", "user": "me", "drive_letter": "N:",
              "group": "Home"},
             {"id": "3", "name": "Shop", "host": "shop.example", "user": "deploy",
              "drive_letter": "S:", "group": "Clients"},
             {"id": "4", "name": "Pi", "host": "pi.lan", "user": "pi", "drive_letter": "P:",
              "group": "Home"},
             {"id": "5", "name": "Old", "host": "old.lan", "user": "root", "drive_letter": "O:"}]

    def test_ungrouped_first_then_groups_in_order(self):
        from kamen.ui import App
        fake = mock.Mock(_connections=self.CONNS)
        got = [(g, [c["id"] for c in cs]) for g, cs in App.grouped(fake)]
        self.assertEqual(got, [("", ["1", "5"]), ("Home", ["2", "4"]), ("Clients", ["3"])])

    def test_search_fields(self):
        from kamen.ui import _matches
        web, nas, shop = self.CONNS[:3]
        self.assertTrue(_matches(web, "WEB"))           # name, any case
        self.assertTrue(_matches(nas, "nas.lan"))       # host
        self.assertTrue(_matches(shop, "deploy"))       # user
        self.assertTrue(_matches(nas, "home"))          # group
        for q in ("s", "s:", "S:\\"):                   # drive letter
            self.assertTrue(_matches(shop, q), q)
        self.assertFalse(_matches(web, "n:"))
        self.assertFalse(_matches(nas, "shop"))


class SavedFiles(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "connections.json"
        patcher = mock.patch.object(config, "CONFIG_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        config.BROKEN_COPY = None
        self.addCleanup(setattr, config, "BROKEN_COPY", None)

    def test_write_json_replaces_the_file_in_one_go(self):
        config.write_json(self.path, [1])
        config.write_json(self.path, {"a": 2})
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"a": 2})
        self.assertEqual([p.name for p in self.dir.iterdir()], ["connections.json"])

    def test_connections_round_trip_with_secrets_encrypted(self):
        config.save_connections([{"id": "1", "password": "s3cret"}])
        self.assertNotIn("s3cret", self.path.read_text(encoding="utf-8"))
        self.assertEqual(config.load_connections()[0]["password"], "s3cret")

    def test_unreadable_file_is_kept_before_starting_empty(self):
        self.path.write_text('[{"id": "1", "na', encoding="utf-8")
        self.assertEqual(config.load_connections(), [])  # helpers: no copy
        self.assertIsNone(config.BROKEN_COPY)
        self.assertEqual(config.load_connections(keep_bad=True), [])
        copy = config.BROKEN_COPY
        self.assertTrue(copy and copy.name.startswith("connections.broken-"))
        self.assertEqual(copy.read_text(encoding="utf-8"), '[{"id": "1", "na')

    def test_not_a_list_counts_as_unreadable(self):
        self.path.write_text('{"id": "1"}', encoding="utf-8")
        self.assertEqual(config.load_connections(keep_bad=True), [])
        self.assertIsNotNone(config.BROKEN_COPY)


class Ports(unittest.TestCase):
    def test_parse_port(self):
        for good, want in (("22", 22), (" 2222 ", 2222), (65535, 65535), ("1", 1)):
            self.assertEqual(config.parse_port(good), want)
        for bad in ("22a", "", "0", "65536", "-1", "2.5", None, [22]):
            self.assertIsNone(config.parse_port(bad), bad)


class Import(unittest.TestCase):
    EXISTING = [{"id": "100", "drive_letter": "Z:"}]

    def clean(self, data, in_use=()):
        return config.clean_import(data, self.EXISTING, lambda letter: letter in in_use)

    def test_clashes_get_new_ids_and_letters_and_no_secrets(self):
        got, left_out = self.clean({"connections": [
            {"id": "100", "name": "A", "host": "a", "user": "u", "drive_letter": "Z:",
             "password": "pw", "passphrase": "pp", "sudo_password": "sp"},
            {"id": "200", "name": "B", "host": "b", "user": "u", "drive_letter": "Z:"}]},
            in_use=("Y:",))
        self.assertEqual(left_out, 0)
        self.assertNotIn(got[0]["id"], ("100", got[1]["id"]))
        self.assertEqual([c["drive_letter"] for c in got], ["X:", "W:"])
        self.assertEqual((got[0]["password"], got[0]["passphrase"], got[0]["sudo_password"]),
                         ("", "", ""))

    def test_bad_values_are_repaired_or_left_out(self):
        got, left_out = self.clean([
            "not a connection", {"host": "", "user": "u"}, {"host": "h"},
            {"id": 5, "host": " h ", "user": "u", "port": "22a", "drive_letter": "q",
             "auth_type": "magic", "auto_connect": "yes", "group": ["x"], "tunnels": [
                 {"type": "local", "local_port": 8080, "remote_port": 80, "name": "Web"},
                 {"type": "local", "local_port": "nope", "remote_port": 80},
                 {"type": "socks", "local_port": 1080},
                 {"type": "teleport", "local_port": 1},
                 "junk"]}])
        self.assertEqual(len(got), 1)
        c = got[0]
        self.assertEqual((c["host"], c["port"], c["drive_letter"], c["auth_type"]),
                         ("h", 22, "Q:", "password"))
        self.assertIsInstance(c["id"], str)
        self.assertIs(c["auto_connect"], True)  # back to the default
        self.assertEqual(c["group"], "")
        self.assertEqual([t["name"] for t in c["tunnels"]], ["Web", "Tunnel"])
        self.assertEqual([t["id"] for t in c["tunnels"]], [f"{c['id']}-0", f"{c['id']}-1"])
        self.assertEqual(left_out, 3)

    def test_not_a_connections_file(self):
        for data in ({"something": 1}, "text", 42):
            with self.assertRaises(ValueError):
                self.clean(data)


class TaskOutput(unittest.TestCase):
    def test_utf8_and_console_code_page(self):
        from kamen import tasks
        self.assertEqual(tasks.decode_output("café ✓".encode("utf-8")), "café ✓")
        oem = f"cp{__import__('ctypes').windll.kernel32.GetOEMCP()}"
        try:
            data = "café".encode(oem)
        except (LookupError, UnicodeEncodeError):
            self.skipTest(f"{oem} has no é")
        self.assertEqual(tasks.decode_output(data), "café")
        self.assertEqual(tasks.decode_output(b""), "")


class TunnelRestart(unittest.TestCase):
    def test_restart_waits_for_the_old_ssh(self):
        starts = []
        def fake_run(mgr, rec, conn, t, log):
            starts.append(rec)
            rec["state"] = "running"
            rec["stop"].wait(10)
            time.sleep(2)  # the old ssh takes a while to exit
            rec["state"] = "stopped"
        with mock.patch.object(ssh.TunnelManager, "_run", fake_run):
            mgr = ssh.TunnelManager(lambda cid, tid: None)
            conn, t = {"id": "c"}, {"id": "t"}
            mgr.start(conn, t, print)
            time.sleep(0.1)
            mgr.restart(conn, t, print)
            deadline = time.monotonic() + 8
            while len(starts) < 2 and time.monotonic() < deadline:
                time.sleep(0.05)
            self.addCleanup(mgr.stop_all)
        self.assertEqual(len(starts), 2)
        self.assertEqual(starts[0]["state"], "stopped")


class Alerts(unittest.TestCase):
    ON = {"alert_offline": True, "alert_hung": True, "alert_back": True, "alert_delay": 60}

    def test_waits_then_reports_once_then_back(self):
        from kamen.notify import AlertTracker
        a = AlertTracker()
        self.assertEqual(a.update("1", "offline", 0, self.ON), [])     # just dropped
        self.assertEqual(a.update("1", "waiting", 59, self.ON), [])
        self.assertEqual(a.update("1", "offline", 60, self.ON), ["offline"])
        self.assertEqual(a.update("1", "offline", 500, self.ON), [])   # only once
        self.assertEqual(a.update("1", "mounted", 505, self.ON), ["back"])
        self.assertEqual(a.update("1", "mounted", 510, self.ON), [])

    def test_short_drop_stays_quiet(self):
        from kamen.notify import AlertTracker
        a = AlertTracker()
        a.update("1", "offline", 0, self.ON)
        self.assertEqual(a.update("1", "mounted", 30, self.ON), [])   # no "back" either

    def test_switched_off_and_user_disconnect(self):
        from kamen.notify import AlertTracker
        a = AlertTracker()
        quiet = dict(self.ON, alert_offline=False)
        a.update("1", "offline", 0, quiet)
        self.assertEqual(a.update("1", "offline", 100, quiet), [])
        self.assertEqual(a.update("1", "hung", 100, quiet), [])         # new problem...
        self.assertEqual(a.update("1", "hung", 160, quiet), ["hung"])   # ...after its own wait
        a.forget("1")                                                   # user disconnected
        self.assertEqual(a.update("1", "unmounted", 170, quiet), [])
        self.assertEqual(a.update("1", "mounted", 180, quiet), [])

    def test_drive_left_out(self):
        from kamen.notify import AlertTracker
        a = AlertTracker()
        old, off = {"id": "1"}, {"id": "2", "notify": False}  # saved before the option: on
        for conn, sent in ((old, ["offline"]), (off, [])):
            a.check(conn, "offline", 0, self.ON)
            self.assertEqual(a.check(conn, "offline", 60, self.ON), sent)
        # Switched off after "offline" went out: no "back" either.
        self.assertEqual(a.check(dict(old, notify=False), "offline", 70, self.ON), [])
        self.assertEqual(a.check(dict(old, notify=False), "mounted", 80, self.ON), [])

    def test_back_after_reconnect(self):
        # Server back: the drive is unmounted while it connects again, then mounted.
        from kamen.notify import AlertTracker
        a = AlertTracker()
        a.update("1", "waiting", 0, self.ON)
        self.assertEqual(a.update("1", "waiting", 60, self.ON), ["offline"])
        self.assertEqual(a.update("1", "unmounted", 300, self.ON), [])
        self.assertEqual(a.update("1", "unmounted", 320, self.ON), [])
        self.assertEqual(a.update("1", "mounted", 330, self.ON), ["back"])
        # Not mounted again in time: dropped without a word.
        a.update("2", "hung", 0, self.ON)
        self.assertEqual(a.update("2", "hung", 60, self.ON), ["hung"])
        a.update("2", "unmounted", 70, self.ON)
        self.assertEqual(a.update("2", "unmounted", 70 + a.REMOUNT_SECS, self.ON), [])
        self.assertEqual(a.update("2", "mounted", 400, self.ON), [])
        # Offline again while connecting: no second "offline", "back" once mounted.
        a.update("3", "offline", 0, self.ON)
        a.update("3", "offline", 60, self.ON)
        a.update("3", "unmounted", 100, self.ON)
        self.assertEqual(a.update("3", "waiting", 110, self.ON), [])
        self.assertEqual(a.update("3", "mounted", 900, self.ON), ["back"])

    def test_right_away(self):
        from kamen.notify import AlertTracker
        now = dict(self.ON, alert_delay=0, alert_back=False)
        a = AlertTracker()
        self.assertEqual(a.update("1", "hung", 0, now), ["hung"])
        self.assertEqual(a.update("1", "busy", 5, now), [])

    def test_texts(self):
        from kamen import notify
        conn = {"name": "NAS", "drive_letter": "N:", "host": "nas.lan"}
        title, text = notify.describe("offline", conn, {})
        self.assertIn("NAS (N:)", title)
        self.assertIn("nas.lan", text)
        self.assertIn("restarts by itself",
                      notify.describe("hung", conn, {"auto_restart_hung": True})[1])
        self.assertEqual(notify.channels({"alert_email": True, "alert_telegram": True}),
                         ["Email", "Telegram"])

    def test_secret_settings_are_encrypted(self):
        path = Path(tempfile.mkdtemp()) / "settings.json"
        with mock.patch.object(config, "SETTINGS_PATH", path):
            config.save_settings(dict(config.DEFAULT_SETTINGS, alert_telegram_token="123:abc",
                                      alert_webhook_url="https://hook/secret"))
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("123:abc", raw)
            self.assertNotIn("hook/secret", raw)
            s = config.load_settings()
        self.assertEqual((s["alert_telegram_token"], s["alert_webhook_url"]),
                         ("123:abc", "https://hook/secret"))
        self.assertTrue(s["alert_windows"])  # defaults for anything not saved


class AlertChannels(unittest.TestCase):
    CONN = {"name": "NAS", "drive_letter": "N:", "host": "nas.lan"}

    def test_webhook_posts_json(self):
        from kamen import notify
        got = {}
        class Hook(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got["type"] = self.headers["Content-Type"]
                got["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(204)
                self.end_headers()
            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), Hook)
        threading.Thread(target=srv.handle_request, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/hook"
        notify.send_webhook({"alert_webhook_url": url}, "offline", "T", "msg", self.CONN)
        srv.server_close()
        self.assertEqual(got["type"], "application/json")
        self.assertEqual((got["body"]["event"], got["body"]["drive"], got["body"]["text"]),
                         ("offline", "N:", "T\nmsg"))
        self.assertEqual(got["body"]["content"], got["body"]["text"])

    def test_webhook_errors(self):
        from kamen import notify
        with self.assertRaises(RuntimeError):
            notify.send_webhook({"alert_webhook_url": "ftp://x"}, "test", "T", "m", self.CONN)
        results = notify.send_remote({"alert_webhook": True, "alert_webhook_url": "http://127.0.0.1:9/"},
                                     "test", "T", "m", self.CONN)
        self.assertEqual(results[0][0], "Webhook")
        self.assertIn("can't be reached", results[0][1])

    def test_telegram(self):
        from kamen import notify
        import urllib.error
        calls = []
        def fake_post(url, data, headers):
            calls.append((url, data))
            return b'{"ok": true, "result": {}}'
        s = {"alert_telegram_token": "123:abc", "alert_telegram_chat": "42"}
        with mock.patch.object(notify, "_post", fake_post):
            notify.send_telegram(s, "T", "msg")
        self.assertEqual(calls[0][0], "https://api.telegram.org/bot123:abc/sendMessage")
        self.assertIn(b"chat_id=42", calls[0][1])
        def refused(url, data, headers):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        with mock.patch.object(notify, "_post", refused):
            with self.assertRaises(RuntimeError) as e:
                notify.send_telegram(s, "T", "msg")
        self.assertIn("token is wrong", str(e.exception))
        self.assertNotIn("123:abc", str(e.exception))   # never shows the token

    def test_telegram_find_chat(self):
        from kamen import notify
        updates = {"ok": True, "result": [
            {"message": {"chat": {"id": 1, "first_name": "Old"}}},
            {"message": {"chat": {"id": 777, "first_name": "Kamen"}}}]}
        with mock.patch.object(notify, "_post", lambda *a: json.dumps(updates).encode()):
            self.assertEqual(notify.telegram_find_chat("1:x"), ("777", "Kamen"))
        with mock.patch.object(notify, "_post", lambda *a: b'{"ok": true, "result": []}'):
            with self.assertRaises(RuntimeError):
                notify.telegram_find_chat("1:x")

    def test_email_providers_and_sending(self):
        from kamen import notify
        self.assertEqual(notify.smtp_server({"alert_email_provider": "gmail"}),
                         ("smtp.gmail.com", 587, "starttls"))
        self.assertEqual(notify.smtp_server({"alert_email_provider": "custom",
                                             "alert_smtp_host": "mail.me", "alert_smtp_port": 2525,
                                             "alert_smtp_security": "none"}),
                         ("mail.me", 2525, "none"))
        s = {"alert_email_provider": "gmail", "alert_email_user": "me@gmail.com",
             "alert_email_password": "app pw", "alert_email_to": "a@x.org; b@y.org"}
        with mock.patch("smtplib.SMTP") as smtp:
            server = smtp.return_value
            server.__enter__.return_value = server  # like smtplib: "with" gives the same object
            notify.send_email(s, "Server offline: NAS (N:)", "text")
        smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=20)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("me@gmail.com", "app pw")
        msg = server.send_message.call_args[0][0]
        self.assertEqual((msg["To"], msg["From"]), ("a@x.org, b@y.org", "me@gmail.com"))
        self.assertEqual(msg["Subject"], "Server offline: NAS (N:)")

    def test_email_wrong_password(self):
        from kamen import notify
        import smtplib
        s = {"alert_email_provider": "yahoo", "alert_email_user": "me@yahoo.com",
             "alert_email_password": "x"}
        with mock.patch("smtplib.SMTP_SSL") as smtp:
            smtp.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"no")
            with self.assertRaises(RuntimeError) as e:
                notify.send_email(s, "T", "m")
        self.assertIn("app password", str(e.exception))

    def test_summary(self):
        from kamen.ui import alert_summary  # ui first, as the app does
        self.assertEqual(alert_summary(config.DEFAULT_SETTINGS), "On: Windows")
        self.assertEqual(alert_summary(dict(config.DEFAULT_SETTINGS, alert_telegram=True)),
                         "On: Windows, Telegram")
        self.assertEqual(alert_summary(dict(config.DEFAULT_SETTINGS, alert_offline=False,
                                            alert_hung=False)), "Off")


class DriveLeftBehind(unittest.TestCase):
    def test_only_card_for_mount(self):
        from kamen.ui import App
        a = {"id": "1", "drive_letter": "Z:"}
        b = {"id": "2", "drive_letter": "Y:"}
        fake = mock.Mock(_connections=[a, b])
        fake._ours_mounted.return_value = True
        self.assertTrue(App._only_card_for_mount(fake, a))
        b["drive_letter"] = "Z:"  # shared letter: the other card may own the mount
        self.assertFalse(App._only_card_for_mount(fake, a))
        fake._ours_mounted.return_value = False
        b["drive_letter"] = "Y:"
        self.assertFalse(App._only_card_for_mount(fake, a))


class Unfreeze(unittest.TestCase):
    class Sock:
        def __init__(self, serial=7, full=False):
            self.serial, self.full, self.has, self.put_back = serial, full, True, 0
            self.up, self.closed = True, False

        def alive(self): return self.up
        def ready(self): return self.has
        def close(self): self.closed = True

        def set_ready(self):
            self.put_back += 1
            self.has = not self.full

    def setUp(self):
        self.sock = self.Sock()
        table = mock.Mock()
        table.sockets.side_effect = lambda pid: [self.sock]
        self.table, self.fixer = table, unfreeze.Unfreezer(table)

    def rounds(self, n):
        return [d for _ in range(n) for d in self.fixer.check({"L:": ["11"]})]

    def test_working_drive_left_alone(self):
        self.assertEqual(self.rounds(10), [])
        self.assertEqual((self.sock.put_back, self.table.sockets.call_count), (0, 1))

    def test_short_wait_left_alone(self):
        for _ in range(5):
            self.sock.has = False
            self.rounds(unfreeze.STUCK_CHECKS - 1)
            self.sock.has = True
            self.rounds(1)
        self.assertEqual(self.sock.put_back, 0)

    def test_lost_signal_put_back(self):
        self.sock.has = False
        self.assertEqual(self.rounds(10), ["L:"])
        self.assertEqual(self.sock.put_back, 1)

    def test_full_socket_not_reported(self):
        self.sock.has, self.sock.full = False, True
        self.assertEqual(self.rounds(10), [])

    def test_reconnect_and_unmount(self):
        self.rounds(1)
        old, self.sock = self.sock, self.Sock(8)
        old.up = False
        self.rounds(1)
        self.assertTrue(old.closed)
        self.assertFalse(self.sock.closed)
        self.fixer.check({})
        self.assertTrue(self.sock.closed)

    def test_socket_found_in_memory(self):
        t = unfreeze.SignalTable.__new__(unfreeze.SignalTable)
        t.remote = 0x180335000
        good = struct.pack("<QQQ", t.remote + 8 + 24 * 5, 0x2EC, 0x2F0)
        odd = struct.pack("<QQQ", t.remote + 8 + 24 * 5 + 4, 0x2EC, 0x2F0)
        no_handles = struct.pack("<QQQ", t.remote + 8 + 24 * 6, 0, 0)
        self.assertEqual(t._entries(bytes(64) + good + odd + no_handles),
                         {8 + 24 * 5: (0x2EC, 0x2F0)})

    def test_unknown_library_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "cygwin1.dll").write_bytes(b"MZ" + bytes(5000))
            with self.assertRaises(OSError):
                unfreeze.create(str(Path(d) / "sshfs.exe"))


    def test_app_uses_it(self):
        """The app's own loop: finds SSHFS-Win, checks its drives, logs a fix."""
        from kamen import ui
        app, logged = mock.Mock(), threading.Event()
        app._stop.wait.side_effect = [False, True]
        app._cards = {"a": mock.Mock(conn={"drive_letter": "L:"}),
                      "b": mock.Mock(conn={"drive_letter": "M:"})}
        app._foreign = {"M:": "a USB stick"}
        app.log.side_effect = lambda msg: logged.set()
        fixer = mock.Mock()
        fixer.check.return_value = ["L:"]
        with mock.patch.object(ui.unfreeze, "create", return_value=fixer), \
                mock.patch.object(mounts, "_find_sshfs", return_value="sshfs.exe"), \
                mock.patch.object(ui, "_find_sshfs", return_value="sshfs.exe"), \
                mock.patch.object(ui, "_find_sshfs_pids_for_drive", return_value=["11"]):
            ui.App._watch_stuck(app)
            self.assertTrue(logged.wait(5))
        fixer.check.assert_called_once_with({"L:": ["11"]})
        self.assertIn("L: was stuck", app.log.call_args[0][0])


class MountFormats(unittest.TestCase):
    def test_drives_connecting_together(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(mounts, "_FORMATS_PATH", Path(d) / "mounts.json"):
            drives = [f"{c}:" for c in "HIKLMNXY"]
            threads = [threading.Thread(target=mounts._save_format, args=(x, 2)) for x in drives]
            for t in threads: t.start()
            for t in threads: t.join()
            self.assertEqual(mounts._load_formats(), dict.fromkeys(drives, 2))


if __name__ == "__main__":
    unittest.main()
