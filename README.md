![Kamen SSHFS Manager: mount SSH folders as Windows drive letters](images/banner.png?v=4f9f17e4)

# Kamen SSHFS Manager

[![License](https://img.shields.io/badge/license-MIT-4c1)](LICENSE)
[![Release](https://img.shields.io/github/v/release/DinamoXP/Kamen-SSHFS-Manager?label=release&color=e05d44)](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/DinamoXP/Kamen-SSHFS-Manager/total?label=downloads&color=4c1)](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases)
[![Stars](https://img.shields.io/github/stars/DinamoXP/Kamen-SSHFS-Manager?label=stars&color=007ec6&style=flat)](https://github.com/DinamoXP/Kamen-SSHFS-Manager/stargazers)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4?logo=windows&logoColor=white)](#install)
[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-0070ba?logo=paypal&logoColor=white)](https://www.paypal.com/donate/?hosted_button_id=MQFRBZWV6TD6W)

A Windows app for working with your SSH servers: mount remote folders as drive
letters, open SSH tunnels to web panels and databases, browse through a SOCKS
proxy, and open a terminal in one click. Built on SSHFS-Win, with saved
connections, 2FA support and automatic reconnect.

**[Download the latest version](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest/download/Kamen.SSHFS.Manager.exe)** (Windows 10/11, 64-bit) and see
[Install](#install).

![Kamen SSHFS Manager main window with four drives: three mounted with their disk usage, one waiting for its offline server](images/main.jpg?v=9661cc62)

## Install

**With winget** (included in Windows 11 and current Windows 10), in a terminal:

```
winget install Kamen.SSHFS.Manager
```

This also installs WinFsp and SSHFS-Win. winget can be a version behind for a
few days after a release; the app then offers the newest one with **Update Now**.

**Or by hand:**

1. Download **[Kamen.SSHFS.Manager.exe](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest/download/Kamen.SSHFS.Manager.exe)** from the
   [latest release](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest).
2. Put it in a folder of your own, e.g. `Documents\Kamen SSHFS Manager`. Use
   a folder you can write to (not `Program Files`), so **Update Now** can
   replace it later.
3. Start it. The first time, Windows SmartScreen may say "Windows protected
   your PC" because the app isn't code-signed yet: click **More info**, then
   **Run anyway** (see [Code Signing](#code-signing)).
4. The app needs **WinFsp** and **SSHFS-Win**. If they're missing, it offers
   to install them: click **Install for me** and allow the Windows permission
   prompts (WinFsp is a driver). The app downloads and installs both by
   itself (with Windows' own installer winget, or straight from their
   official releases), so there's nothing else to download.

There's no installer for the app itself: the exe is the whole app. It starts
with Windows from then on (you can turn that off in Settings).

To install them yourself instead, WinFsp first:
- WinFsp: https://github.com/winfsp/winfsp/releases
- SSHFS-Win: https://github.com/winfsp/sshfs-win/releases

The **SSH** button uses Windows' built-in OpenSSH Client (Settings, Apps,
Optional features), which is installed by default on current Windows 10/11.

## Updating

**Version 1.7.4 or newer:** the app finds new versions by itself (at start and
once a day) and shows a banner. Click **Update Now**: it downloads the new
version, checks it and restarts. To look right away, use **Settings > Check
for Updates**. Details in [Updates](#updates).

**Older versions** can't update themselves, so update once by hand:

1. Exit the app (**Exit**, then **Yes** to disconnect).
2. Download **[Kamen.SSHFS.Manager.exe](https://github.com/DinamoXP/Kamen-SSHFS-Manager/releases/latest/download/Kamen.SSHFS.Manager.exe)** and replace your old exe
   with it: same folder, same file name, so **Start with Windows** still
   finds it. (Older downloads may be named `Kamen SSHFS Manager.exe`; keep
   whichever name you had, or turn Start with Windows off and on again in
   Settings after renaming.)
3. Start it. Your connections and settings are kept (they're stored in
   `%APPDATA%\kamen-sshfs-manager`, not next to the exe).

From then on, updates come through **Update Now**.

## Screenshots

| New connection | Settings |
|:---:|:---:|
| ![Connection details form with Test Connection and Browse](images/new_connection.jpg?v=933adffa) | ![Settings window with theme, startup, connections, drive, notification, update and logging options](images/settings.jpg?v=5cc23063) |

## Features

- Add, edit and delete SSH connections
- Connect and disconnect per connection, or all at once with **All Drives**
  (**Connect All** / **Disconnect All**, with a progress window)
- Hosts by name, IPv4 or IPv6 address (see [Host Addresses](#host-addresses))
- Three auth methods: Password, Private Key (with an optional saved
  passphrase), Ask Each Time
- **Use sudo** option to open a server's files as root
  (see [Use sudo](#use-sudo))
- Warns when another stick or device has taken a
  connection's drive letter, and offers a free one
- **Key login...** sets up a login key on the server for you, so no password
  is needed after that (see [Key Login](#key-login))
- Read/Write (default) or Read-only access per drive: a read-only drive's files
  can be opened and copied, not changed
- **Apply & Save** in the Edit window saves and reconnects the drive right
  away, so changes take effect without disconnecting by hand
- **Jump host** support: reach a server through another server
  (see [Jump Host](#jump-host))
- Interactive login (2FA codes) and a **Trust this server?** prompt for new host keys
- Passwords encrypted with Windows DPAPI (readable only by your Windows account);
  the eye icon in a password field shows what you typed
- **Test Connection** and a remote folder browser for picking the remote path
- Drive letter selector (D: - Z:), custom port, extra SSHFS arguments
- **SSH** button (the terminal icon): opens a terminal session in the connection's remote folder,
  using the saved password automatically
- **SSH tunnels**: reach web panels and databases on the server, or browse
  through it with a SOCKS proxy, or let the server reach this PC with a
  remote tunnel (see [SSH Tunnels](#ssh-tunnels))
- **Tasks**: to-dos, server commands, programs and folder copies, run by
  hand, on a schedule, when a drive connects or when the app starts
  (see [Tasks](#tasks))
- Connect automatically when the app starts (per connection, on by default
  for new connections)
- Start with Windows, minimized to the tray (on by default); drives set to
  connect automatically connect as soon as the network and the server are up
- Dark and light themes
- Debug log panel with Copy Log / Clear Log (can be turned off in Settings)
- Checks for WinFsp and SSHFS-Win on startup and downloads and installs
  them for you with one click (**Install for me**)
- Exit disconnects all drives in the background with a progress window
- Open a mounted drive in Explorer by clicking its drive tile (e.g. `I:\`)
- Disk usage at a glance: a connected drive's tile fills up like a tank and
  turns from green to red as the drive gets full, next to "71% used". Hover
  over it for used, free and total space and the ping time (a normal ICMP
  ping every 30 s; no ping is shown if the server blocks it)
- Tray menu: connect, disconnect, open drives and start tunnels without
  opening the window; the tray icon gets an orange dot if a drive hangs
- Right-click a card for more actions, including **Duplicate**,
  **Move to Group...** and **Move Up** / **Move Down** / **Move to Top** /
  **Move to Bottom** to change the order
- **Groups** (e.g. Home, Work, Clients) under headings you can fold, each with
  **Connect all** / **Disconnect all** (see [Groups and Search](#groups-and-search))
- **Search** box from 6 connections: find a connection by name, host, user,
  group or drive letter
- **All Drives** > **Sort by Name** / **Drive Letter** / **Status** to put the
  list in order once
- Export and import connections (passwords are never exported)
- Checks GitHub for a new release at start and once a day, and updates
  itself with **Update Now** (see [Updates](#updates); can be turned off)
- **Log File** button opens the folder with the log file
- Live status polling (every 5 s) that can't freeze the app, with
  **Restart** / **Kill** for a drive that stops responding
- Frees a copy that gets stuck halfway because of a bug in the library SSHFS-Win
  uses: the copy carries on by itself after a few seconds
- Tells a busy drive (a big copy) from a frozen one, so copies are never cut off
- When a server is offline the card says so, and the drive connects by itself
  when the server is back
- **Notifications** when a drive's server goes offline, a drive stops
  responding, or it works again: a Windows notification with the sound you
  pick, email (Gmail, Yahoo, iCloud, Zoho or your own mail server), a webhook
  (Slack, Discord, scripts) or Telegram (see [Notifications](#notifications))
- Automatic reconnect when the network drops; one copy of the app at a time
- The version is shown in the title bar and next to the app name; hover over
  it to see the build date and time

## Groups and Search

![Main window with connections in Home, Work and Clients groups, the Clients group folded, and the search box](images/groups.jpg?v=c39c99d1)

Give connections a **Group** in the Edit window (for example Home, Work or
Clients), or right-click a card and choose **Move to Group...**. Connections
with the same group are shown together under one heading; connections without
a group stay at the top.

- Click a heading to fold or unfold the group. The app remembers which groups
  are folded.
- The heading shows how many drives the group has, how many are connected and
  whether one needs attention (not responding or its server offline).
- **Connect all** / **Disconnect all** on the heading act on just that group.
  The **All Drives** menu has the same for each group, and the tray menu shows
  each group as a submenu.
- Right-click a heading to **Rename Group...**, **Ungroup** (the connections
  stay, without a group) or **Move Group Up** / **Move Group Down**. Renaming a
  group to the name of another one puts both together.
- **Move Up** / **Move Down** on a card move it within its group.

With 6 or more connections, a **Search** box shows in the header. Type part of
a name, host, user, group or drive letter (for example `z:`) to show only the
matching connections. **Ctrl+F** jumps to it and **Esc** clears it.

![Search box with "server" typed: only Web Server and Media Server are shown](images/search.jpg?v=0efc75eb)

**All Drives** > **Sort by Name**, **Sort by Drive Letter** or **Sort by
Status** (connected first) puts each group in order once; Move Up / Move Down
still fine-tune it afterwards.

## Running from Source

```
pip install -r requirements.txt
python kamen_sshfs_manager.py
```

Python 3.9+ required (release builds use 3.11). WinFsp and SSHFS-Win are
needed as above.

## Settings

Open with the **⚙ Settings** button. Defaults are shown in bold.

| Setting                 | Options                                             |
|-------------------------|-----------------------------------------------------|
| Appearance              | **Dark** / Light                                    |
| Start with Windows      | **On** / Off (enabled on first run of the exe)      |
| Start minimized to tray | **On** / Off (applies when Windows starts the app)  |
| Restart a drive that stops responding | **On** / Off (after 60 s of no answer while the server is up and no data has moved for 2 minutes; a drive busy with a big copy is never restarted, and a drive whose server is offline waits for it) |
| Enable debug log        | **On** / Off (also written to `kamen.log`)          |
| Notifications... (button) | When and how you're told about a drive with a problem: **Windows notification** with the Windows sound, after **1 minute**; email, webhook and Telegram are off until you set them up (see [Notifications](#notifications)) |
| Check for updates when the app starts | **On** / Off (at start and once a day; see [Updates](#updates)) |
| Check for Updates (button) | Asks GitHub right now, even with the setting above off |
| Connections             | **Export...** / **Import...** a `.json` file of your connections (no passwords) |

Imported connections get new ids, and if a drive letter is already used the
import picks a free one. Connections that used a saved password need it
typed in again (the import lists them).

## Notifications

**⚙ Settings** > **Notifications...** sets when the app tells you about a drive
and how.

![Notifications window with Windows notification, Email (Gmail), Webhook and Telegram ticked](images/notifications.jpg?v=6ce91922)

**Notify me when** (all on by default):

- **A drive's server goes offline**: the server can't be reached. The drive
  comes back by itself when the server does.
- **A drive stops responding**: the server is up, but the drive doesn't
  answer (see [Connection Behavior](#connection-behavior)).
- **It works again**: sent only after one of the two above was sent.

**Wait before notifying** (default **1 minute**; Right away, 1, 2, 5 or 15
minutes): a problem must last this long before anything is sent, so short drops,
like the PC waking up or the network starting, stay quiet. Disconnecting a
drive yourself never sends anything.

To leave one drive out, e.g. a PC that is often switched off, untick **Send
notifications for this drive** in its Edit window.

**Notify me by** (tick any number of them):

| Way | What you fill in |
|---|---|
| **Windows notification** (on by default) | **Sound**: Windows default, None, any sound from `C:\Windows\Media`, or a `.wav` file of your own. The play button plays it |
| **Email** | **Provider**: Gmail, Yahoo Mail, iCloud Mail, Zoho Mail or Custom server. For the first four, your email address and an **app password** (the **Get an app password** link opens the right page); your normal password doesn't work there. Custom server: SMTP server, port, security (STARTTLS, SSL/TLS or None), username, password and From address. **Send to**: empty sends it to yourself; separate several addresses with commas |
| **Webhook** | A URL that gets a JSON POST. Its `text` and `content` fields are what Slack, Discord and many others show; `event` (`offline`, `hung`, `back` or `test`), `title`, `message`, `drive`, `name`, `host`, `pc`, `time` and `app` are there for scripts |
| **Telegram** | Make a bot with [@BotFather](https://t.me/BotFather) and paste its **Bot token**. Send your bot any message, then click **Find my chat ID** |

Outlook.com and Hotmail can't send these emails: Microsoft no longer lets
apps sign in to send mail with a password. Use another provider, or a webhook
or Telegram.

**Send Test** sends a test through every way that is ticked, with what is
filled in right now, and shows ✓ or ✗ with the reason for each. Nothing is
saved until you click **Save**.

If an email, webhook or Telegram message can't be sent (often because the
PC's own network is what went down), the app tries again every minute for 15
minutes. Each notification is also written to the log as an `[ALERT]` line.

The email password, the bot token and the webhook URL are stored encrypted
(Windows DPAPI) in `settings.json`, like connection passwords.

## Updates

With **Check for updates when the app starts** on (the default), the app asks
GitHub for the newest release a few seconds after it starts and then once a
day while it runs. If GitHub can't be reached, it tries again after 10
minutes.

To check right away, click **Check for Updates** in Settings (this works
even with the daily check turned off).

When a newer version is out, a tray notification and a banner at the top of
the window say so. The banner has:

- **Update Now**: downloads the new exe from the GitHub release, checks it
  against the release's `SHA256SUMS.txt`, swaps it in and restarts the app.
  Connected drives **stay connected** (open files, copies and programs
  using them carry on); running tunnels are stopped and the ones set to
  start with the app start again. A download that doesn't match the
  checksum is never used. Before it starts, it asks what to do with the old
  version:
  - **Delete it** (default): it is removed after the restart.
  - **Keep it as a backup**: it is renamed to `Kamen.SSHFS.Manager.exe.old`
    in the app's folder (or `Kamen.SSHFS.Manager2.exe.old`, `3`, ... if a
    backup is already there; older backups are never touched). To use it
    again, rename it back to `.exe`.
- **Release Notes**: opens the release page in your browser.
- **Download** (instead of the two above): shown when the app can't update
  itself, e.g. when run from source or when a release has no checksum file.
  Opens the release page to download it by hand.
- **Dismiss**: hides the banner until the next version.

Update Now is only offered for the exe (not when running from source). If the
exe's folder can't be written to, download the new version from the release
page instead.

## Host Addresses

The **Host** field accepts a hostname, an IPv4 address, or an IPv6 address,
with or without square brackets:

| Example                          | Notes                                         |
|----------------------------------|-----------------------------------------------|
| `server.lan`                     | Hostname (IPv4 or IPv6, whichever it resolves to) |
| `192.168.1.10`                   | IPv4                                          |
| `2001:db8::5` or `[2001:db8::5]` | Global IPv6                                   |
| `fe80::1%12`                     | Link-local IPv6 - needs the `%` interface number |

The app adds the brackets sshfs needs for IPv6 automatically. Link-local
(`fe80::`) addresses only work on the local network and need the interface
number of your network adapter (shown by `ipconfig`, e.g. `%12`).

## Auth Methods

| Method        | Notes                                                        |
|---------------|--------------------------------------------------------------|
| Password      | Saved encrypted (DPAPI). Used for mounting and the SSH button. |
| Private Key   | Path to your `.pem` or OpenSSH key file. A key with a passphrase asks for it in a popup, or tick **Remember** next to Passphrase to save it encrypted (DPAPI) |
| Ask Each Time | A popup asks for the password on each connect; never saved   |

### Key Login

In the connection's Edit window, click **Key login...** to stop using a
password. The app:

1. Creates a new ed25519 key in `%APPDATA%\kamen-sshfs-manager\keys\`
   (using Windows' own `ssh-keygen`).
2. Logs in once with your password and adds the public key to
   `~/.ssh/authorized_keys` on the server.
3. Checks that a login with only the key works, then switches the connection
   to **Private Key** and offers to forget the saved password.

### Jump Host

For a server you can't reach directly (e.g. behind a gateway or bastion
server), fill in **Jump Host** in the Edit window: `jump.example.com`,
`user@jump.example.com` or `user@jump.example.com:2222` (an IPv6 address
with a port goes in brackets: `user@[2001:db8::5]:22`). The username defaults
to the connection's.

The drive, **Test Connection**, the folder browser, **Key login...**, the
**SSH** button and tunnels all go through the jump host. It uses the same
login as the server (the same key, or the saved password); if its password is
different, a popup asks for it. The card shows "via" and the jump host.

### Mount Options

**Options** in the Edit window (hover over each for a short explanation):

| Option | Default | What it does |
|---|---|---|
| Follow symlinks | On | Shows what symlinks on the server point to |
| Compress data | Off | Faster on slow connections |
| Hide dot files | Off | Files like `.bashrc` get Windows' hidden attribute |
| No folder cache | Off | Always shows the newest files (e.g. changed by others); folders open a little slower |
| Rename fix | Off | For older servers that refuse saving over an existing file by renaming |
| Use sudo | Off | Opens the server's files as root (see below) |

Anything else can still go in **Extra Args** (sshfs `-o` options).

### Use sudo

With **Use sudo** ticked, the server's SFTP program runs through `sudo`, so
the drive can read and change every file on the server, including system
files. Be careful: deleting or saving over the wrong file can break the
server.

- If sudo on the server asks for a password, enter it in **Sudo Password**
  (shown when Use sudo is ticked). It's saved encrypted (DPAPI), separately
  from the login password.
- If sudo works without a password (`sudo -n true` succeeds on the server),
  leave **Sudo Password** empty.
- A wrong sudo password, or a server that doesn't allow it, is reported in
  the debug log.
- Works together with **Read-only**.

### Read-only Mounts

Set **Access** to **Read-only** in the New or Edit Connection window
(**Read/Write** is the default).
Files can be opened and copied off the drive, but not changed, created or
deleted. The server's SFTP program is started in read-only mode, so this
needs OpenSSH's `sftp-server` in one of the usual places
(`/usr/lib/openssh/`, `/usr/libexec/openssh/`, `/usr/lib/ssh/`, `/usr/libexec/`,
`/usr/lib/`). If it isn't found, connecting fails with a hint in the debug log.

### Interactive login (2FA)

Servers that ask questions during login (keyboard-interactive, e.g. a
password followed by a 2FA / OTP code) are supported for mounting, the SSH
button, Test Connection and Browse:

- The saved password answers the first password prompt automatically.
- Any other question (2FA code, Duo passcode, key passphrase) opens an
  **SSH login** popup.
- If the saved password is wrong, it's tried once and then the popup asks.
- Mounting waits up to 2 minutes so there's time to type a code.

Under the hood ssh runs the app as its `SSH_ASKPASS` helper. ssh is only told
the connection's ID; the helper reads the encrypted password from the config
itself, so the password never appears in an environment variable or command
line.

### Host key verification

With **Verify SSH host key** ticked, a server whose key isn't in
`%USERPROFILE%\.ssh\known_hosts` triggers a **Trust this server?** popup
showing its key fingerprint. **Trust** saves the key and connects;
**Cancel** refuses the connection. A server whose key has *changed* is always
refused (no popup). The same server reached by a different address (e.g. its
IPv6 address instead of its IPv4 one) counts as a new host.

## Connection Behavior

**Connecting when the server can't be reached**

If a connect fails because the server doesn't answer at all, the card shows
**"server offline, reconnects when it's back"**. The app checks the server
every 30 s and connects the drive as soon as it answers. This works the same
at Windows login, when the app starts, and when you click **Connect**. Click
**Disconnect** on the card to stop waiting.

The check only opens the server's SSH port and reads its greeting. It doesn't
log in, so it never asks for a password. Connections set to
**Ask Each Time** don't wait, since connecting would ask you for a password
out of the blue.

If the server answers but the connect fails (wrong password, missing key), the
card shows the error. At Windows login the app tries 6 times, 10 s apart.

**When the connection drops while a drive is mounted**

sshfs sends a keep-alive every 15 s and treats the link as dead after 3 missed
replies (about 45 s). It then reconnects by itself, using the saved password or
asking in a popup, and the drive keeps its letter.

**When a drive stops responding**

If the sshfs process behind a drive stops answering (the drive is there, but
opening it hangs), the app notices within about 10 seconds:

- The card shows **"not responding"** next to the drive letter, with
  **Restart** (kill the mount and mount it again) and **Kill** buttons.
- A `[HUNG]` log line says which drive and which sshfs process, and a
  notification goes out the way you picked in [Notifications](#notifications).
- The rest of the app keeps working, and the app still opens normally while a
  drive is stuck.
- With **Restart a drive that stops responding** on (the default), the app
  restarts it by itself after 60 seconds.

Some freezes in the middle of a copy come from a bug in Cygwin, the library
SSHFS-Win runs on: it can lose the signal that tells sshfs to keep sending. The
app watches for this and puts the signal back, so the copy carries on without
disconnecting the drive. The log then says the drive was stuck and is moving
again.

Before calling a drive frozen, the app checks why it's slow:

| What the app sees | Card shows | What happens |
|---|---|---|
| The drive moved data in the last 2 minutes | **busy, waiting on the server** | Nothing. A big copy often waits while the server writes to its disk; it's never restarted |
| The server doesn't answer | **server offline, reconnects when it's back** | No restart (it can't help). sshfs reconnects by itself when the server is back |
| The server answers, but the drive has been silent and idle | **not responding** | Restart after 60 s, if the setting is on |

**When the drive letter is taken by something else**

If another stick or device uses a connection's drive letter, the card turns
red and says what uses it, so it's never mistaken for your server. A popup
offers to **use the next free letter**, to **wait** until the letter is free
again (then the drive connects by itself), or to **choose a letter** in Edit.
The app never disconnects or touches the other drive.

Only one copy of the app runs at a time. Opening it again brings the running
window to the front.

## SSH Tunnels

Click the **Tunnels** button (the link icon) on a connection's card to manage
its tunnels. While tunnels are running, the icon turns green and a red badge
shows how many. Right-click it to open a tunnel straight away, without opening
the Tunnels window: web panels are listed under **Open in browser** and
databases under **Copy address**, each showing whether it's running. A tunnel
that's off is started first.

In the Tunnels window, each tunnel shows whether it's **Running**,
**Stopped** or has an **Error** (with the reason on its own line), with
**Start** / **Stop**, **Edit** and delete buttons.

| Tunnels | + Add Tunnel |
|:---:|:---:|
| ![Tunnels window with a web panel, a database and a SOCKS proxy](images/tunnels.jpg?v=fc931af7) | ![New Tunnel dialog with the Portainer preset](images/new_tunnel.jpg?v=03c0165d) |

| Type | Use it for | How to use it |
|---|---|---|
| **Web panel / database** | A service on the server (or on a machine the server can reach) that isn't open to your network | Open `127.0.0.1:<local port>` on this PC. **Open** starts your browser; for databases, **Copy** copies the address for your database client. Clicking a running tunnel's name or address does the same |
| **SOCKS proxy** | Browsing through the server | Set your browser's proxy to **SOCKS5**, host `127.0.0.1`, the tunnel's local port |
| **Remote** | The opposite direction: let the server reach something on this PC (or your network), e.g. a web project you're working on | The server opens **Server port** on its own `127.0.0.1` and passes connections to **Target host** / **Target port** as seen from this PC. On the server, use `127.0.0.1:<server port>` |

Presets fill in common ports: Web panel (8080 -> 80), Portainer (9000),
MySQL / MariaDB (3306), PostgreSQL (5432) and SOCKS proxy (1080). In the
tunnel settings, **Target host** and **Target port** are where the tunnel
leads, as seen from the server: `127.0.0.1` means the server itself, or enter
another machine the server can reach (e.g. a NAS on the server's network).

- Logins work like mounting: saved password, 2FA popups and the
  **Trust this server?** prompt.
- **Start when the app starts** and **Restart if it drops** (on by default) are
  set per tunnel. A dropped tunnel retries after 10 s, then up to every 60 s.
  Wrong passwords, rejected host keys and busy ports are not retried.
- A local port that's already in use on this PC is reported straight away.
- Tunnels only listen on `127.0.0.1`, so other devices on your network can't
  use them.
- Tunnels stop when the app exits, including if it crashes.

## Tasks

Click **Tasks** in the header for a list of tasks, and **+ Add Task** to add one.

![Tasks window with a to-do, server commands, a folder copy and a program](images/tasks_list.jpg?v=23b2ef78)

| Type | What it does |
|---|---|
| **To-do** | A note or reminder with a checkbox, optionally for one server |
| **Server command** | Runs a command on a server over SSH (e.g. `sudo apt update`), with the same login as the drive |
| **Program on this PC** | Starts a program or script, e.g. `code W:\var\www` to open a project in VS Code |
| **Copy files** | Copies folders with Windows' robocopy: everything, only new and changed files, or a mirror (which also deletes files in To that aren't in From). A folder on one of your drives connects that drive first |

Each task (except to-dos) runs **only when you click Run**, **on a schedule**
(every N minutes, daily or weekly at a time), **when a drive connects** or
**when the app starts**. Schedules only run while the app is running.

Each task shows when it last ran and whether it worked; click that badge for
the full output. The header shows how many tasks failed, and the **All**,
**To-dos** and **Automations** tabs filter the list. Ticking off a to-do
doesn't move the list around; done to-dos go to the bottom the next time you
open it. A task that runs by itself and fails shows a tray notification.
Tasks are saved in `tasks.json` in the app's settings folder.

## Troubleshooting

| Log message                                    | Meaning / fix                                   |
|------------------------------------------------|-------------------------------------------------|
| `<path>: No such file or directory`            | Remote path doesn't exist - Edit → Test Connection → Browse… |
| `read: Connection reset by peer`               | ssh quit before mounting - run Test Connection for the real reason (password, host key, network) |
| An AI tool or editor says the drive's folder can't be reached, though Explorer opens it | Drives mounted before v1.9.1 lack the network-share registration some tools need: use **All Drives > Disconnect All**, then **Connect All** |
| `sshfs.exe not found`                          | Click **Install for me** in the banner (or install WinFsp, then SSHFS-Win, by hand) |
| `[HUNG] X: not responding since ...`           | The drive's sshfs stopped answering. Click **Restart** on its card, or **Kill** to remove the drive |
| Card says **server offline**                   | The server's SSH port doesn't answer: it's off, rebooting, or the network is down. The drive connects by itself when the server is back |
| Banner: WinFsp / SSHFS-Win not installed       | Click **Install for me** and allow the Windows permission prompts. If it can't install them (no internet, or permission refused), click **Try again** or **Open download pages** |

## Building the .exe

Official releases are built by GitHub Actions
([`.github/workflows/release.yml`](.github/workflows/release.yml)) on GitHub's
Windows servers and attached to a GitHub Release.
Pushing a tag that matches `version.json` (e.g. `v1.5.0`) starts a release
build. Each release includes `SHA256SUMS.txt` for verifying the download.

To build the same exe yourself:

```
pip install -r requirements.txt pyinstaller==6.17.0
python tools/make_version_info.py
pyinstaller --onefile --windowed --name "Kamen SSHFS Manager" --icon icon.ico --add-data "version.json;." --add-data "icon.ico;." --exclude-module numpy --version-file version_info.txt kamen_sshfs_manager.py
```

The exe is written to `dist\Kamen SSHFS Manager.exe`.

Run the tests with `python -m unittest discover -s tests`. GitHub runs them on
every push and before every release build; a release whose tests fail gets no
`SHA256SUMS.txt`, so the app's **Update Now** won't offer it.

`kamen_sshfs_manager.py` only starts the app; the code is in the `kamen/`
package (`config`, `winutil`, `ssh`, `mounts`, `tasks`, `update`, `ui`, and
the `ui_tasks` / `ui_tunnels` windows), which PyInstaller picks up on its own.

- `tools/make_version_info.py` writes `version_info.txt` from `version.json`,
  so the exe's Windows properties show the product name and version.
- `--add-data "version.json;."` bundles the version file, so the app shows the
  right version, and `--add-data "icon.ico;."` the icon used for the logo.
- `--exclude-module numpy` leaves out numpy, which Pillow pulls in but the app
  doesn't use (saves ~12 MB).

## Versioning

`version.json` holds the app version (`major.minor.patch`; minor and patch
each roll over after 9). It is bumped with every code change.

## Data Files

All in `%APPDATA%\kamen-sshfs-manager\`:

| File               | Contents                                          |
|--------------------|---------------------------------------------------|
| `connections.json` | Saved connections (passwords DPAPI-encrypted)     |
| `settings.json`    | Theme, logging, startup and notification preferences (email password, bot token and webhook URL DPAPI-encrypted) |
| `tasks.json`       | Tasks and the output of their last run            |
| `kamen.log`        | Log file (rotated at 1 MB, last 3 kept; never contains passwords) |
| `askpass.cmd`      | Helper used by the SSH button when run from source |
| `keys\`            | Login keys created by **Key login...**            |

"Start with Windows" is stored as a `Kamen SSHFS Manager` entry under
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## Uninstall

The app is a single exe with no installer. To remove it completely:

1. Open the app, choose **All Drives > Disconnect All**, then in **⚙ Settings** untick
   **Start with Windows** and click **Save**.
2. Exit the app and delete `Kamen SSHFS Manager.exe`.
3. Delete the folder `%APPDATA%\kamen-sshfs-manager` (saved connections and
   settings).

Host keys you chose to trust are kept in `%USERPROFILE%\.ssh\known_hosts`,
which is shared with other SSH tools; remove those lines only if you no longer
need them.

## Code Signing

Releases are not code-signed yet, so Windows SmartScreen may warn that the app
is unrecognized. Click **More info**, then **Run anyway**.

To check that a download is genuine:

- Release builds are produced only by the GitHub Actions workflow in this
  repository, from the tagged public source code.
- Each release includes `SHA256SUMS.txt`. Compare it with the hash of your
  download, e.g. in PowerShell:
  `Get-FileHash "Kamen.SSHFS.Manager.exe" -Algorithm SHA256`

## Privacy

The app collects no data and sends nothing about you or your connections
anywhere you didn't set up yourself. It connects to:

- the SSH servers you configure;
- GitHub, at start and once a day, to read the newest release version, while
  **Check for updates when the app starts** is on (the default). Nothing is
  sent except a normal web request. Turn it off in Settings to stop this.
- GitHub, to download the new exe, only when you click **Update Now**.
- winget or the official WinFsp and SSHFS-Win releases on GitHub, only when
  you click **Install for me**.
- the mail server, webhook or Telegram you set up in
  [Notifications](#notifications), only to send a notification or a test.
  These are off until you turn them on. A notification says which drive,
  server name and address, and the PC's name.

Download pages open in your browser only when you click a download button.

The full [Privacy Policy](PRIVACY.md) lists what is sent, what is stored on your
PC and how to delete it.

## Support

Kamen SSHFS Manager is free and open source. If it's useful to you, you can
support its development with a donation:

[Donate with PayPal](https://www.paypal.com/donate/?hosted_button_id=MQFRBZWV6TD6W)

## License

[MIT](LICENSE) © 2026 Irnes Karaduz
