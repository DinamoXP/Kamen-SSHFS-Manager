"""Notifications when a drive's server goes offline, a drive stops responding
or works again: email, webhook and Telegram, plus the sounds for Windows
notifications (the window shows those itself, see ui.App._windows_alert)."""

import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import APP_NAME, APP_VERSION, https_context

# key, name, SMTP server, port, security, what the user needs, where to get it
EMAIL_PROVIDERS = [
    ("gmail", "Gmail", "smtp.gmail.com", 587, "starttls",
     "Gmail needs an app password, not your normal one (2-Step Verification "
     "must be on).", "https://myaccount.google.com/apppasswords"),
    ("yahoo", "Yahoo Mail", "smtp.mail.yahoo.com", 465, "ssl",
     "Yahoo needs an app password: Account Security > Generate app password.",
     "https://login.yahoo.com/account/security"),
    ("icloud", "iCloud Mail", "smtp.mail.me.com", 587, "starttls",
     "iCloud needs an app-specific password: Sign-In and Security > "
     "App-Specific Passwords.", "https://account.apple.com"),
    ("zoho", "Zoho Mail", "smtp.zoho.com", 465, "ssl",
     "With two-factor sign-in on, Zoho needs an app password. For an EU "
     "account pick Custom with smtp.zoho.eu.", None),
    ("custom", "Custom server", "", 587, "starttls",
     "Your mail server's SMTP settings. Outlook and Hotmail can't be used: "
     "Microsoft no longer lets apps send mail with a password.", None),
]

SECURITY = [("starttls", "STARTTLS"), ("ssl", "SSL/TLS"), ("none", "None")]

DELAYS = [(0, "Right away"), (60, "1 minute"), (120, "2 minutes"), (300, "5 minutes"),
          (900, "15 minutes")]

RETRIES = 15        # email, webhook and Telegram try this many times...
RETRY_SECS = 60     # ...this far apart: the PC's own network may be what's down


def provider(key):
    return next((p for p in EMAIL_PROVIDERS if p[0] == key), EMAIL_PROVIDERS[-1])


class AlertTracker:
    """Decides when to notify, from each drive's state every poll round. A
    problem is reported once it has lasted the "wait before notifying" time,
    so short drops (the PC waking up, the network starting) stay quiet, and
    "back" goes out only for a problem that was reported."""

    BAD = {"offline": "offline", "waiting": "offline", "hung": "hung"}
    GOOD = ("mounted", "busy")
    # A reported drive that is unmounted for a while (it reconnects once its
    # server is back, or a hung one is restarted) still gets its "back" if it
    # is mounted again within this time.
    REMOUNT_SECS = 300

    def __init__(self):
        self._open = {}  # connection id -> {"kind", "since", "sent", "left"}

    def check(self, conn, state, now, settings):
        """update() for a connection, unless it's left out of notifications
        ("Send notifications for this drive" in Edit)."""
        if conn.get("notify", True):
            return self.update(conn["id"], state, now, settings)
        self.forget(conn["id"])
        return []

    def update(self, cid, state, now, settings):
        """Events due now for this connection: "offline", "hung" or "back"."""
        kind = self.BAD.get(state)
        rec = self._open.get(cid)
        if kind:
            if rec is None:
                rec = self._open[cid] = {"kind": kind, "since": now, "sent": set()}
            elif rec["kind"] != kind:
                rec.update(kind=kind, since=now)
            rec.pop("left", None)
            if (kind not in rec["sent"] and settings.get(f"alert_{kind}")
                    and now - rec["since"] >= settings.get("alert_delay", 60)):
                rec["sent"].add(kind)
                return [kind]
            return []
        if state in self.GOOD:
            self._open.pop(cid, None)
            return ["back"] if rec and rec["sent"] and settings.get("alert_back") else []
        if rec and rec["sent"] and now - rec.setdefault("left", now) < self.REMOUNT_SECS:
            return []  # being connected again: wait for it
        self._open.pop(cid, None)
        return []

    def forget(self, cid):
        """The user disconnected the drive: no "working again" for it later."""
        self._open.pop(cid, None)


def describe(event, conn, settings):
    """(title, text) of a notification."""
    name, drive = conn.get("name", ""), conn.get("drive_letter", "")
    who = f"{name} ({drive})"
    if event == "offline":
        return (f"Server offline: {who}",
                f"{conn.get('host', '')} can't be reached. The drive comes back by "
                f"itself when the server does.")
    if event == "hung":
        then = ("It restarts by itself if it stays like this." if settings.get("auto_restart_hung")
                else f"Open {APP_NAME} to restart it.")
        return (f"Drive not responding: {who}",
                f"The server is up, but the drive doesn't answer. {then}")
    if event == "back":
        return f"Drive working again: {who}", "It answers again."
    return "Test notification", f"This is a test from {APP_NAME}. Notifications work."


def channels(settings):
    """The remote channels that are on: names for the log and the test."""
    return [n for key, n in (("alert_email", "Email"), ("alert_webhook", "Webhook"),
                             ("alert_telegram", "Telegram")) if settings.get(key)]


def _footer():
    return f"{time.strftime('%Y-%m-%d %H:%M')} on {socket.gethostname()}"


def smtp_server(settings):
    """(server, port, security) for the chosen email provider."""
    key, _, host, port, security, _, _ = provider(settings.get("alert_email_provider"))
    if key == "custom":
        host = settings.get("alert_smtp_host", "").strip()
        port = int(settings.get("alert_smtp_port") or 587)
        security = settings.get("alert_smtp_security", "starttls")
    return host, port, security


def email_recipients(settings):
    to = settings.get("alert_email_to", "").replace(";", ",")
    return [a.strip() for a in to.split(",") if a.strip()] or [settings.get("alert_email_user", "").strip()]


def send_email(settings, title, text):
    import smtplib
    from email.message import EmailMessage
    host, port, security = smtp_server(settings)
    user = settings.get("alert_email_user", "").strip()
    password = settings.get("alert_email_password", "")
    if not host:
        raise RuntimeError("Enter the SMTP server.")
    if not user and security != "none":
        raise RuntimeError("Enter your email address.")
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = settings.get("alert_email_from", "").strip() or user
    msg["To"] = ", ".join(email_recipients(settings))
    msg.set_content(f"{text}\n\n{_footer()}\n{APP_NAME}")
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, context=https_context(), timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
        with server:
            if security == "starttls":
                server.starttls(context=https_context())
            if user and password:
                server.login(user, password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise RuntimeError("The mail server refused the login. Gmail, Yahoo and iCloud "
                           "need an app password, not your normal password.")
    except (smtplib.SMTPException, OSError) as e:
        raise RuntimeError(f"{host}:{port}: {e}")


def _post(url, data, headers):
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers=dict(headers, **{"User-Agent": f"{APP_NAME}/{APP_VERSION}"}))
    with urllib.request.urlopen(req, timeout=15, context=https_context()) as r:
        return r.read()


def send_webhook(settings, event, title, text, conn):
    """POST JSON. "text" and "content" are what Slack, Discord and many
    others show; the other fields are for scripts."""
    url = settings.get("alert_webhook_url", "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise RuntimeError("The webhook URL must start with https:// (or http://).")
    line = f"{title}\n{text}"
    body = {"text": line, "content": line, "event": event, "title": title, "message": text,
            "drive": conn.get("drive_letter", ""), "name": conn.get("name", ""),
            "host": conn.get("host", ""), "pc": socket.gethostname(),
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "app": APP_NAME}
    try:
        _post(url, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"The webhook answered {e.code} {e.reason}.")
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"The webhook can't be reached: {getattr(e, 'reason', e)}")


def _telegram(token, method, fields=None):
    """Call the Telegram Bot API. Errors never show the token."""
    token = token.strip()
    if not token or "/" in token:
        raise RuntimeError("Enter the bot token from @BotFather.")
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        data = _post(url, urllib.parse.urlencode(fields or {}).encode(),
                     {"Content-Type": "application/x-www-form-urlencoded"})
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("description", "")
        except Exception:
            why = e.reason
        if e.code in (401, 404):
            raise RuntimeError("Telegram says the bot token is wrong.")
        if "chat not found" in str(why).lower():
            raise RuntimeError("Telegram can't find that chat. Send your bot a message "
                               "first, then click Find my chat ID.")
        raise RuntimeError(f"Telegram: {why}")
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Telegram can't be reached: {getattr(e, 'reason', e)}")
    return json.loads(data).get("result")


def send_telegram(settings, title, text):
    chat = settings.get("alert_telegram_chat", "").strip()
    if not chat:
        raise RuntimeError("Enter the chat ID (Find my chat ID gets it).")
    _telegram(settings.get("alert_telegram_token", ""), "sendMessage",
              {"chat_id": chat, "text": f"{title}\n{text}\n\n{_footer()}"})


def telegram_find_chat(token):
    """(chat id, name) of the newest chat that messaged the bot."""
    for update in reversed(_telegram(token, "getUpdates") or []):
        msg = update.get("message") or update.get("channel_post") or {}
        chat = msg.get("chat")
        if chat:
            name = (chat.get("title") or " ".join(
                filter(None, (chat.get("first_name"), chat.get("last_name"))))
                or chat.get("username") or "")
            return str(chat["id"]), name
    raise RuntimeError("No messages yet. Open your bot in Telegram, send it any "
                       "message, then click Find my chat ID again.")


def send_remote(settings, event, title, text, conn, only=None):
    """Send through email, webhook and Telegram (those that are on, or just
    the names in `only`). Returns [(channel, error or None)]."""
    senders = {"Email": lambda: send_email(settings, title, text),
               "Webhook": lambda: send_webhook(settings, event, title, text, conn),
               "Telegram": lambda: send_telegram(settings, title, text)}
    results = []
    for name in (only if only is not None else channels(settings)):
        try:
            senders[name]()
            results.append((name, None))
        except Exception as e:
            results.append((name, str(e) or type(e).__name__))
    return results


def windows_sounds():
    """[(name, path)] of the sounds in Windows' Media folder."""
    media = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Media"
    try:
        return sorted(((p.stem, str(p)) for p in media.glob("*.wav")), key=lambda s: s[0].lower())
    except OSError:
        return []


def play_sound(choice):
    """Play a notification sound: "default" (Windows' own notification sound),
    "none", or the path of a .wav file. Never waits for it to finish."""
    try:
        import winsound
        if choice == "default":
            winsound.PlaySound("Notification.Default", winsound.SND_ALIAS | winsound.SND_ASYNC)
        elif choice and choice != "none":
            winsound.PlaySound(choice, winsound.SND_FILENAME | winsound.SND_ASYNC
                               | winsound.SND_NODEFAULT)
    except (ImportError, RuntimeError, OSError):
        pass
