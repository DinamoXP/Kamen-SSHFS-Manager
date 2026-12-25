"""Settings > Notifications: when to notify and how."""

from . import ui as _ui

# These windows share the main module's helpers, widgets and theme colours.
# apply_theme() in ui.py updates this module's colours too (see _THEMED).
globals().update({k: v for k, v in vars(_ui).items() if not k.startswith("__")})
_ui._THEMED.append(__import__(__name__, fromlist=["_"]))

ICON_PLAY = "\ue768"


def alert_summary(s):
    """A few words for Settings: how notifications go out, or Off."""
    ways = (["Windows"] if s.get("alert_windows") else []) + notify.channels(s)
    on = s.get("alert_offline") or s.get("alert_hung")
    return "On: " + ", ".join(ways) if ways and on else "Off"


class NotificationsDialog(tk.Toplevel):
    """When to notify (server offline, drive not responding, working again)
    and how: a Windows notification with a sound, email, webhook, Telegram.
    Calls on_save(values) with the alert_* settings."""

    def __init__(self, parent, app, settings, on_save):
        super().__init__(parent)
        self.withdraw()
        self.parent, self.app, self.on_save = parent, app, on_save
        self.s = dict(settings)
        self.title("Notifications")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(parent)
        self.radio = dict(bg=BG, fg=FG, selectcolor=BG_INPUT, activebackground=BG,
                          activeforeground=FG, font=FONT)
        body = self.body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=(14, 0))

        self._section("Notify me when", top=0)
        self.v_offline = self._check(body, "A drive's server goes offline", "alert_offline")[0]
        self.v_hung = self._check(body, "A drive stops responding", "alert_hung")[0]
        self.v_back = self._check(body, "It works again (after one of these)", "alert_back")[0]
        row = tk.Frame(body, bg=BG)
        row.pack(anchor="w", padx=(18, 0), pady=(4, 0))
        mk_label(row, "Wait before notifying", fg=FG_MUTED, font=FONT_SMALL).pack(side="left")
        self.cb_delay = ttk.Combobox(row, state="readonly", width=12,
                                     values=[t for _, t in notify.DELAYS])
        self.cb_delay.current(next((i for i, (secs, _) in enumerate(notify.DELAYS)
                                    if secs == self.s.get("alert_delay")), 1))
        self.cb_delay.pack(side="left", padx=(8, 0))
        Tooltip(self.cb_delay, "Short drops, e.g. while the PC wakes up or the network\n"
                               "starts, then don't send anything.")

        self._section("Notify me by")
        self.v_windows, cb = self._check(body, "Windows notification", "alert_windows", self._refresh)
        self.f_windows = self._windows_part()
        self.channels = [(self.v_windows, cb, self.f_windows)]
        self.v_email, cb = self._check(body, "Email", "alert_email", self._refresh)
        self.channels.append((self.v_email, cb, self._email_part()))
        self.v_webhook, cb = self._check(body, "Webhook", "alert_webhook", self._refresh)
        self.channels.append((self.v_webhook, cb, self._webhook_part()))
        self.v_telegram, cb = self._check(body, "Telegram", "alert_telegram", self._refresh)
        self.channels.append((self.v_telegram, cb, self._telegram_part()))

        self.lbl_result = tk.Label(self, text="", bg=BG, fg=FG_MUTED, font=FONT_SMALL,
                                   anchor="w", justify="left", wraplength=440)
        self.lbl_result.pack(fill="x", padx=20, pady=(10, 0))
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=20, pady=(8, 16))
        self.btn_test = mk_btn(bar, "Send Test", self._test)
        self.btn_test.configure(disabledforeground=FG_MUTED)
        self.btn_test.pack(side="left")
        Tooltip(self.btn_test, "Send a test through every way that is ticked,\n"
                               "with what is filled in now (nothing is saved)")
        mk_btn(bar, "Save", self._save, bg=ACCENT).pack(side="right", padx=(6, 0))
        mk_btn(bar, "Cancel", self._close).pack(side="right")
        self.bind("<Escape>", lambda e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._refresh(move=False)
        self.minsize(480, 0)
        show_centered(self, parent)

    # Building blocks

    def _section(self, text, top=10):
        mk_label(self.body, text, font=FONT_BOLD).pack(anchor="w", pady=(top, 2))

    def _check(self, parent, text, key, command=None):
        var = tk.BooleanVar(value=bool(self.s.get(key)))
        cb = tk.Checkbutton(parent, text=text, variable=var, command=command, **self.radio)
        cb.pack(anchor="w", padx=(18, 0))
        return var, cb

    def _part(self):
        f = tk.Frame(self.body, bg=BG)
        f.columnconfigure(0, minsize=84)  # the labels line up from part to part
        f.columnconfigure(1, weight=1)
        return f

    def _row(self, f, r, label, widget):
        lab = mk_label(f, label, fg=FG_MUTED, font=FONT_SMALL)
        lab.grid(row=r, column=0, sticky="e", padx=(0, 8), pady=3)
        widget.grid(row=r, column=1, sticky="ew", pady=3)
        return lab

    def _entry(self, f, key, secret=False, width=34):
        e = mk_entry(f, show="●" if secret else None, width=width)
        e.insert(0, str(self.s.get(key) or ""))
        if secret:
            add_reveal(e)
        return e

    def _note(self, f, r, text):
        lab = tk.Label(f, text=text, bg=BG, fg=FG_MUTED, font=("Segoe UI", 8), anchor="w",
                       justify="left", wraplength=360)
        lab.grid(row=r, column=0, columnspan=2, sticky="w", pady=(0, 3))
        return lab

    def _link(self, parent, text, url):
        lab = mk_label(parent, text, fg=ACCENT, font=("Segoe UI", 8, "underline"), cursor="hand2")
        lab.bind("<Button-1>", lambda e: self.app._open_url(url))
        return lab

    # Windows notification

    def _windows_part(self):
        f = self._part()
        row = tk.Frame(f, bg=BG)
        self._row(f, 0, "Sound", row)
        self._sounds = [("Windows default", "default"), ("None", "none")] + notify.windows_sounds()
        cur = self.s.get("alert_sound") or "default"
        if cur not in [p for _, p in self._sounds]:
            self._sounds.append((Path(cur).stem, cur))  # a .wav file the user picked
        self._sounds.append(("Choose a .wav file...", None))
        self.cb_sound = ttk.Combobox(row, state="readonly", width=28,
                                     values=[n for n, _ in self._sounds])
        self._sound_i = next(i for i, (_, p) in enumerate(self._sounds) if p == cur)
        self.cb_sound.current(self._sound_i)
        self.cb_sound.bind("<<ComboboxSelected>>", lambda e: self._sound_picked())
        self.cb_sound.pack(side="left", fill="y")
        play = mk_icon_btn(row, ICON_PLAY, lambda: notify.play_sound(self._sounds[self._sound_i][1]),
                           "Play the sound")
        play.configure(pady=0)
        play.pack(side="left", fill="y", padx=(6, 0))
        return f

    def _sound_picked(self):
        i = self.cb_sound.current()
        if self._sounds[i][1] is None:  # Choose a .wav file...
            path = filedialog.askopenfilename(parent=self, title="Notification sound",
                                              filetypes=[("Sounds", "*.wav")])
            if not path:
                self.cb_sound.current(self._sound_i)
                return
            path = os.path.normpath(path)
            self._sounds.insert(i, (Path(path).stem, path))
            self.cb_sound.configure(values=[n for n, _ in self._sounds])
            self.cb_sound.current(i)
        self._sound_i = i
        notify.play_sound(self._sounds[i][1])

    # Email

    def _email_part(self):
        f = self.f_email = self._part()
        prow = tk.Frame(f, bg=BG)
        self.cb_provider = ttk.Combobox(prow, state="readonly", width=20,
                                        values=[p[1] for p in notify.EMAIL_PROVIDERS])
        self.cb_provider.current(next((i for i, p in enumerate(notify.EMAIL_PROVIDERS)
                                       if p[0] == self.s.get("alert_email_provider")), 0))
        self.cb_provider.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        self.cb_provider.pack(side="left")
        self.lnk_provider = self._link(prow, "Get an app password", "")
        self._row(f, 0, "Provider", prow)
        self.lbl_provider = self._note(f, 1, "")

        # Custom server only
        srow = tk.Frame(f, bg=BG)
        self.e_host = self._entry(srow, "alert_smtp_host", width=22)
        self.e_host.pack(side="left", fill="x", expand=True)
        mk_label(srow, "Port", fg=FG_MUTED, font=FONT_SMALL).pack(side="left", padx=(8, 4))
        self.e_port = self._entry(srow, "alert_smtp_port", width=5)
        self.e_port.pack(side="left")
        self.cb_security = ttk.Combobox(srow, state="readonly", width=9,
                                        values=[t for _, t in notify.SECURITY])
        self.cb_security.current(next((i for i, (k, _) in enumerate(notify.SECURITY)
                                       if k == self.s.get("alert_smtp_security")), 0))
        self.cb_security.pack(side="left", padx=(6, 0))
        self._custom = [(self._row(f, 2, "Server", srow), srow)]

        self.e_user = self._entry(f, "alert_email_user")
        self.lbl_user = self._row(f, 3, "Email address", self.e_user)
        pw = tk.Frame(f, bg=BG)
        self.e_password = self._entry(pw, "alert_email_password", secret=True)
        self.e_password.pack(fill="x")
        self.lbl_password = self._row(f, 4, "App password", pw)
        self.e_from = self._entry(f, "alert_email_from")
        self._custom.append((self._row(f, 5, "From", self.e_from), self.e_from))
        Tooltip(self.e_from, "The sender address. Empty: the username.")
        self.e_to = self._entry(f, "alert_email_to")
        self._row(f, 6, "Send to", self.e_to)
        Tooltip(self.e_to, "Empty: to yourself. Several addresses: separate them with commas.")
        return f

    def _provider(self):
        return notify.EMAIL_PROVIDERS[self.cb_provider.current()]

    # Webhook

    def _webhook_part(self):
        f = self._part()
        self.e_webhook = self._entry(f, "alert_webhook_url")
        self._row(f, 0, "URL", self.e_webhook)
        self._note(f, 1, "Gets a JSON POST. Its \"text\" and \"content\" fields are what "
                         "Slack, Discord and many others show; event, drive, name, host, "
                         "pc and time are there for scripts.")
        return f

    # Telegram

    def _telegram_part(self):
        f = self._part()
        self.e_token = self._entry(f, "alert_telegram_token", secret=True)
        self._row(f, 0, "Bot token", self.e_token)
        crow = tk.Frame(f, bg=BG)
        self.e_chat = self._entry(crow, "alert_telegram_chat", width=18)
        self.e_chat.pack(side="left", fill="x", expand=True)
        self.btn_find = mk_btn(crow, "Find my chat ID", self._find_chat)
        self.btn_find.configure(disabledforeground=FG_MUTED)
        self.btn_find.pack(side="left", padx=(6, 0))
        self._row(f, 1, "Chat ID", crow)
        note = tk.Frame(f, bg=BG)
        note.grid(row=2, column=0, columnspan=2, sticky="w")
        tk.Label(note, text="Make a bot with @BotFather in Telegram and paste its token. "
                 "Send your bot any message, then click Find my chat ID.", bg=BG,
                 fg=FG_MUTED, font=("Segoe UI", 8), anchor="w", justify="left",
                 wraplength=360).pack(anchor="w")
        self._link(note, "Open @BotFather", "https://t.me/BotFather").pack(anchor="w")
        return f

    def _find_chat(self):
        token = self.e_token.get().strip()
        if not token:
            return self._result("Paste the bot token first.", DANGER)
        self.btn_find.configure(state="disabled")
        self._result("Asking Telegram...", FG_MUTED)
        def work():
            try:
                chat, name = notify.telegram_find_chat(token)
                self._ui(self._chat_found, chat, name, None)
            except Exception as e:
                self._ui(self._chat_found, None, None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _chat_found(self, chat, name, error):
        self.btn_find.configure(state="normal")
        if error:
            return self._result("✗ " + error, DANGER)
        self.e_chat.delete(0, "end")
        self.e_chat.insert(0, chat)
        self._result(f"✓ Found the chat{' with ' + name if name else ''}. Click Send Test "
                     "to try it.", SUCCESS)

    # Showing and hiding

    def _refresh(self, move=True):
        for var, cb, frame in self.channels:
            if var.get():
                frame.pack(anchor="w", fill="x", padx=(42, 0), pady=(2, 6), after=cb)
            else:
                frame.pack_forget()
        key, _, _, _, _, hint, url = self._provider()
        custom = key == "custom"
        for lab, widget in self._custom:
            if custom:
                lab.grid(); widget.grid()
            else:
                lab.grid_remove(); widget.grid_remove()
        self.lbl_user.configure(text="Username" if custom else "Email address")
        self.lbl_password.configure(text="Password" if custom else "App password")
        self.lbl_provider.configure(text=hint)
        if url:
            self.lnk_provider.bind("<Button-1>", lambda e: self.app._open_url(url))
            self.lnk_provider.pack(side="left", padx=(10, 0))
        else:
            self.lnk_provider.pack_forget()
        if move:
            self._keep_on_screen()

    def _keep_on_screen(self):
        """Ticking a way adds its fields: move up if the bottom went off screen."""
        self.update_idletasks()
        h, y = self.winfo_reqheight(), self.winfo_y()
        bottom = self.winfo_screenheight() - 60
        if y + h > bottom:
            self.geometry(f"+{self.winfo_x()}+{max(0, bottom - h)}")

    # Values

    def _values(self):
        """The alert_* settings as filled in, or an error message."""
        key = self._provider()[0]
        v = {"alert_offline": self.v_offline.get(), "alert_hung": self.v_hung.get(),
             "alert_back": self.v_back.get(),
             "alert_delay": notify.DELAYS[self.cb_delay.current()][0],
             "alert_windows": self.v_windows.get(),
             "alert_sound": self._sounds[self._sound_i][1],
             "alert_email": self.v_email.get(), "alert_email_provider": key,
             "alert_smtp_host": self.e_host.get().strip(),
             "alert_smtp_port": parse_port(self.e_port.get()) or 587,
             "alert_smtp_security": notify.SECURITY[self.cb_security.current()][0],
             "alert_email_user": self.e_user.get().strip(),
             "alert_email_password": self.e_password.get(),
             "alert_email_from": self.e_from.get().strip(),
             "alert_email_to": self.e_to.get().strip(),
             "alert_webhook": self.v_webhook.get(),
             "alert_webhook_url": self.e_webhook.get().strip(),
             "alert_telegram": self.v_telegram.get(),
             "alert_telegram_token": self.e_token.get().strip(),
             "alert_telegram_chat": self.e_chat.get().strip()}
        error = None
        if v["alert_email"]:
            if key == "custom" and not v["alert_smtp_host"]:
                error = "Enter your mail server (SMTP)."
            elif key == "custom" and parse_port(self.e_port.get()) is None:
                error = "The mail server port must be a number from 1 to 65535."
            elif not v["alert_email_user"] and not (key == "custom"
                                                    and v["alert_smtp_security"] == "none"):
                error = "Enter your email address." if key != "custom" else "Enter the username."
            elif v["alert_email_user"] and not v["alert_email_password"]:
                error = "Enter the app password." if key != "custom" else "Enter the password."
            elif key == "custom" and not (v["alert_email_from"] or "@" in v["alert_email_user"]):
                error = "Enter the From address."
        if not error and v["alert_webhook"] and not v["alert_webhook_url"].lower().startswith(
                ("http://", "https://")):
            error = "The webhook URL must start with https:// (or http://)."
        if not error and v["alert_telegram"] and not v["alert_telegram_token"]:
            error = "Paste the bot token from @BotFather."
        if not error and v["alert_telegram"] and not v["alert_telegram_chat"]:
            error = "Enter the chat ID (Find my chat ID gets it)."
        return v, error

    def _result(self, text, color):
        if self.winfo_exists():
            self.lbl_result.configure(text=text, fg=color)

    def _ui(self, fn, *a):
        try:
            self.after(0, fn, *a)
        except (RuntimeError, tk.TclError):
            pass  # closed

    def _test(self):
        values, error = self._values()
        if error:
            return self._result(error, DANGER)
        s = dict(self.app._settings, **values)
        remote = notify.channels(s)
        if not s["alert_windows"] and not remote:
            return self._result("Tick at least one way to be notified.", DANGER)
        title, text = notify.describe("test", {}, s)
        lines = []
        if s["alert_windows"]:
            self.app._windows_alert(title, text, s["alert_sound"])
            lines.append("✓ Windows notification shown (unless Windows' Do not "
                         "disturb / Focus is on).")
        if not remote:
            return self._result("\n".join(lines), SUCCESS)
        self.btn_test.configure(state="disabled")
        self._result("\n".join(lines + [f"Sending by {', '.join(remote).lower()}..."]), FG_MUTED)
        def work():
            results = notify.send_remote(s, "test", title, text,
                                         {"name": "Test", "drive_letter": "", "host": ""})
            self._ui(self._test_done, lines, results)
        threading.Thread(target=work, daemon=True).start()

    def _test_done(self, lines, results):
        if not self.winfo_exists():
            return
        self.btn_test.configure(state="normal")
        lines = list(lines)
        for name, error in results:
            lines.append(f"✗ {name}: {error}" if error else f"✓ {name} sent.")
        ok = all(error is None for _, error in results)
        self._result("\n".join(lines), SUCCESS if ok else DANGER)

    def _save(self):
        values, error = self._values()
        if error:
            return self._result(error, DANGER)
        self._close()
        self.on_save(values)

    def _close(self):
        self.destroy()
        try:
            self.parent.grab_set()  # the Settings window is modal again
        except tk.TclError:
            pass
