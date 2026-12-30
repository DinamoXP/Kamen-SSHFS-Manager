# Privacy Policy

**Kamen SSHFS Manager** - last updated 2026-12-29

Kamen SSHFS Manager is a free, open source Windows app. In this policy, "you"
is the person using the app and "we" is the Kamen project that makes it.

## In Short

- We collect no data. The app has no account, no ads, no analytics, no
  telemetry and no crash reporting, and we run no servers that it talks to.
- Your connections, settings and logs stay on your PC.
- The app sends data only to the servers and services you set up in it, and to
  GitHub or Microsoft for updates and for installing the two components it needs.

## What the App Connects To

| Connects to | When | What is sent |
|---|---|---|
| **The SSH servers you add**, and a jump host if you set one | When you use the connection: drives, tunnels, tasks, Test Connection, Key login. Connections set to connect automatically do so when the app starts | Your username and login for that server, and the files, commands and tunnel traffic you send through it, over an encrypted SSH connection. While a drive is in use, the app also checks that the server answers (a ping, and opening its SSH port) |
| **GitHub** | At start and once a day, while **Check for updates when the app starts** is on (the default), and when you click **Check for Updates** | A normal web request with the app's name and version. GitHub sees your IP address, as any website does |
| **GitHub** | When you click **Update Now** | The same, to download the new version |
| **Microsoft's winget**, or **GitHub** if winget isn't available or fails | When you click **Install for me** | A request for the WinFsp or SSHFS-Win installer |
| **Your email provider or mail server** | Only if you turn on email notifications | Your login for that account, the sender and recipient addresses, and the notification |
| **The webhook address you enter** (for example Slack or Discord) | Only if you turn on webhook notifications | The notification |
| **Telegram** | Only if you turn on Telegram notifications, or click **Find my chat ID** | Your bot's token, the chat ID and the notification. **Find my chat ID** reads the latest messages sent to your bot to find the chat |

A notification contains the connection's name and drive letter, what happened,
the time and your PC's name. It can also contain the server's address: always
in a webhook, and in "server offline" messages. It never contains passwords or
files. Email, webhook and Telegram notifications are off until you turn them
on, and **Send Test** sends a test message to the ones you ticked.

Links and download pages open in your browser, only when you click them. The
websites you visit there have their own privacy policies.

## Passwords and Keys

- Saved passwords, key passphrases, sudo passwords, the email password, the
  Telegram bot token and the webhook address are encrypted with Windows' own
  data protection (DPAPI), tied to your Windows account.
- They are used only to log in to the server or service they belong to. We
  never receive them, and the app doesn't write them to its log.
- With **Ask Each Time**, the password isn't saved.
- **Key login...** creates a login key on your PC, in the `keys` folder below.
  The private key never leaves your PC, but it has no passphrase, so protect
  your Windows account. The public key, labelled with the app's and your PC's
  name, is added to your server.
- SSH connections are encrypted. Turn on **Verify SSH host key** in a
  connection to make sure you reach the right server; it is off by default.
- Two choices send data without encryption: a mail server with security set to
  **None**, and a webhook address that starts with `http://`.

## What Is Stored on Your PC

Everything is in `%APPDATA%\kamen-sshfs-manager`:

| File | Contents | Kept |
|---|---|---|
| `connections.json` | Your connections: names, addresses, usernames, folders, options and tunnels, with passwords encrypted | Until you delete the connection |
| `settings.json` | App and notification settings, with secrets encrypted | Until you change them or delete the file |
| `tasks.json` | Your tasks and the output of their last run | Until you delete the task |
| `keys` folder | Login keys made by **Key login...** | Until you delete them |
| `kamen.log` | What the app did, including server names, addresses and usernames | Up to 4 files of 1 MB each; the oldest is replaced |
| `sshfs-*.log` | Messages from each drive's connection and, with **Record drive freezes** on, the kinds and times of its requests. No file names or contents | Replaced each time the drive connects |
| `freezes` folder | Reports about drives that stopped answering: the end of that request log, your PC's SSH connections (IP addresses) and the server's status, which the app reads over a new login | The last 20 |
| `mounts.json`, `askpass.cmd` | Working files | Replaced as needed |

Only if you use the matching feature, the app also keeps:

- a "Start with Windows" entry in the Windows registry;
- the host keys of servers you chose to trust, in `%USERPROFILE%\.ssh\known_hosts`;
- the files you export yourself. An exported connections file has no passwords,
  but it does have your server addresses and usernames.

## Services Run by Others

We don't choose or pay any company to process your data. When you use one of
the services below, it handles the data under its own policy, which also says
how long it keeps it:

- GitHub: [GitHub General Privacy Statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement)
- winget (Microsoft): [Microsoft Privacy Statement](https://www.microsoft.com/privacy/privacystatement)
- Telegram: [Telegram Privacy Policy](https://telegram.org/privacy)
- your email provider, webhook service and SSH servers: ask whoever runs them.

## Your Choices

- **Updates:** untick **Check for updates when the app starts** in Settings.
- **Notifications:** turn each kind on or off in **Settings > Notifications...**.
- **Log and freeze reports:** untick **Enable debug log** and **Record drive
  freezes** in Settings. Reports are never sent anywhere.
- **Passwords:** choose **Ask Each Time** for a connection, or log in with a key.

## Deleting Your Data

We hold no data about you, so there is nothing for us to delete. To remove
what is on your PC:

1. In the app, disconnect your drives and untick **Start with Windows**.
2. Close the app and delete the folder `%APPDATA%\kamen-sshfs-manager`.
3. Delete the app itself, and any connections file you exported.

If you used **Key login...**, also remove its line from
`~/.ssh/authorized_keys` on the server. Messages that were already sent stay
with your email, webhook or Telegram service until you delete them there.

## Changes and Questions

If the app starts handling data differently, this page is updated along with
the new version. Its history is public in this repository.

Questions: [open an issue](https://github.com/DinamoXP/Kamen-SSHFS-Manager/issues).
Issues are public, so please leave out passwords, addresses and other private
details.
