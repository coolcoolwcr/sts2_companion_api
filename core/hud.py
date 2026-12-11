"""Floating Cyber Companion HUD with F9 clickthrough, API Autopilot toggle, and API Log drawer."""
import ctypes
import queue
import sys
import time
import tkinter as tk
from tkinter import scrolledtext

from core import config, state

UI_FONT = "Microsoft YaHei UI" if sys.platform == "win32" else ("PingFang SC" if sys.platform == "darwin" else "Sans")
MONO_FONT = "Consolas" if sys.platform == "win32" else ("Menlo" if sys.platform == "darwin" else "Monospace")


class CompanionHUD:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.clickthrough = False
        self.api_log_win = None
        self.api_log_text = None
        self.api_stats_lbl = None
        self.settings_win = None
        self.personas = config.load_personas()

        self.root.title("STS2 Cyber Companion · API & MCP [🖱️ Clickable · F9]")
        for attr, val in (("-topmost", True), ("-alpha", 0.93)):
            try:
                self.root.attributes(attr, val)
            except tk.TclError:
                pass
        self.root.configure(bg="#0d1117")
        self.root.geometry("475x340+24+24")
        self.root.resizable(True, True)

        # Header bar
        top = tk.Frame(root, bg="#161b22", pady=6, padx=8)
        top.pack(fill=tk.X)
        tk.Label(
            top,
            text="⚡ STS2 Cyber Companion",
            fg="#58a6ff",
            bg="#161b22",
            font=(UI_FONT, 10, "bold"),
        ).pack(side=tk.LEFT)

        tk.Button(
            top,
            text="⚙",
            command=self.open_settings,
            bg="#161b22",
            fg="#8b949e",
            activebackground="#21262d",
            activeforeground="#e6edf3",
            relief=tk.FLAT,
            padx=5,
            cursor="hand2",
            font=(UI_FONT, 10),
        ).pack(side=tk.RIGHT, padx=(4, 0))

        self.status_lbl = tk.Label(
            top,
            text="● IDLE",
            fg="#8b949e",
            bg="#161b22",
            font=(UI_FONT, 9, "bold"),
        )
        self.status_lbl.pack(side=tk.RIGHT)

        # Banter & Event Log
        self.log = scrolledtext.ScrolledText(
            root,
            height=9,
            bg="#0d1117",
            fg="#e6edf3",
            insertbackground="#58a6ff",
            relief=tk.FLAT,
            font=(UI_FONT, 9),
            wrap=tk.WORD,
            padx=8,
            pady=5,
        )
        self.log.pack(fill=tk.BOTH, expand=True, padx=6, pady=(4, 2))
        self.log.tag_config("YOU", foreground="#3fb950", font=(UI_FONT, 9, "bold"))
        self.log.tag_config("SYS", foreground="#8b949e")
        for ch in self.personas.get("characters", []):
            cid = str(ch.get("id") or "COMPANION").upper()
            color = str(ch.get("color") or "#58a6ff")
            self.log.tag_config(cid, foreground=color, font=(UI_FONT, 9, "bold"))

        char_names = " / ".join(str(c.get("display_name") or c.get("id")) for c in self.personas.get("characters", []))
        self.append_log("SYS", f"Companion HUD ready! Personas: {char_names} · Press F9 for clickthrough.")

        # Direct Chat Input
        in_frame = tk.Frame(root, bg="#0d1117", padx=6, pady=2)
        in_frame.pack(fill=tk.X)
        self.entry = tk.Entry(
            in_frame,
            bg="#161b22",
            fg="#e6edf3",
            insertbackground="#58a6ff",
            relief=tk.FLAT,
            font=(UI_FONT, 9),
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 6))
        self.entry.bind("<Return>", lambda _e: self.send_chat())
        tk.Button(
            in_frame,
            text="发送",
            command=self.send_chat,
            bg="#238636",
            fg="white",
            relief=tk.FLAT,
            padx=10,
            pady=2,
            cursor="hand2",
            font=(UI_FONT, 9, "bold"),
        ).pack(side=tk.RIGHT)

        # Bottom Control Bar (Autopilot Toggle + API Log + TTS Toggle)
        btn_frame = tk.Frame(root, bg="#0d1117", padx=6, pady=6)
        btn_frame.pack(fill=tk.X)

        self.auto_btn = tk.Button(
            btn_frame,
            text="▶ 启动伴航 (API)",
            command=self.toggle_autopilot,
            bg="#1f6feb",
            fg="white",
            activebackground="#388bfd",
            activeforeground="white",
            relief=tk.FLAT,
            padx=10,
            pady=3,
            cursor="hand2",
            font=(UI_FONT, 9, "bold"),
        )
        self.auto_btn.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_frame,
            text="⚡ 催一下",
            command=self.trigger_nudge,
            bg="#9e6a03",
            fg="white",
            activebackground="#bb8009",
            activeforeground="white",
            relief=tk.FLAT,
            padx=8,
            pady=3,
            cursor="hand2",
            font=(UI_FONT, 9, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_frame,
            text="📊 API Log",
            command=self.open_api_log,
            bg="#21262d",
            fg="#c9d1d9",
            activebackground="#30363d",
            activeforeground="white",
            relief=tk.FLAT,
            padx=9,
            pady=3,
            cursor="hand2",
            font=(UI_FONT, 9),
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.tts_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            btn_frame,
            text="语音",
            variable=self.tts_var,
            bg="#0d1117",
            fg="#8b949e",
            selectcolor="#161b22",
            activebackground="#0d1117",
            activeforeground="#e6edf3",
            font=(UI_FONT, 8),
        ).pack(side=tk.RIGHT)

        self.map_follow_var = tk.BooleanVar(value=state.is_map_follow_enabled())
        tk.Checkbutton(
            btn_frame,
            text="地图秒跟",
            variable=self.map_follow_var,
            command=lambda: state.set_map_follow(self.map_follow_var.get()),
            bg="#0d1117",
            fg="#8b949e",
            selectcolor="#161b22",
            activebackground="#0d1117",
            activeforeground="#e6edf3",
            font=(UI_FONT, 8),
        ).pack(side=tk.RIGHT, padx=(0, 4))

        self.root.bind("<F9>", lambda _e: self.set_clickthrough(not self.clickthrough))
        self.poll_ui()

    def toggle_autopilot(self) -> None:
        new_val = not state.is_autopilot_enabled()
        state.set_autopilot(new_val)
        self.append_log(
            "SYS",
            "▶ API 自动伴航已开启（正在监听 STS2MCP :15526）"
            if new_val
            else "⏸ API 自动伴航已暂停（仍可通过外部 MCP/CLI 或输入框交互）",
        )

    def trigger_nudge(self) -> None:
        state.push_nudge()
        self.append_log("SYS", "⚡ 已发送高优先级催促信号（插队至队首，5s 内有效）")

    def set_clickthrough(self, enabled: bool) -> None:
        self.clickthrough = bool(enabled)
        if sys.platform != "win32":
            self.append_log("SYS", "Clickthrough toggle is Windows-only.")
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_NOACTIVATE = 0x08000000
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if self.clickthrough:
                style |= (WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
                self.root.attributes("-alpha", 0.78)
                self.root.title("STS2 Cyber Companion [👻 Clickthrough · F9]")
            else:
                style &= ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
                self.root.attributes("-alpha", 0.93)
                self.root.title("STS2 Cyber Companion · API & MCP [🖱️ Clickable · F9]")
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        except Exception as ex:
            self.append_log("SYS", f"Clickthrough error: {ex}")

    def append_log(self, speaker: str, text: str) -> None:
        self.log.configure(state=tk.NORMAL)
        sp = speaker.upper()
        if sp not in self.log.tag_names():
            self.log.tag_config(sp, foreground="#58a6ff", font=(UI_FONT, 9, "bold"))
        self.log.insert(tk.END, f"[{sp}] ", sp)
        self.log.insert(tk.END, f"{text}\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def send_chat(self) -> None:
        msg = self.entry.get().strip()
        if not msg:
            return
        self.entry.delete(0, tk.END)
        self.append_log("YOU", msg)
        state.push_chat(msg)

    def open_api_log(self) -> None:
        if self.api_log_win is not None and self.api_log_win.winfo_exists():
            self.api_log_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("STS2 Companion — API Log & Token Monitor")
        win.configure(bg="#0d1117")
        win.geometry("620x380")
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.api_log_win = win

        self.api_stats_lbl = tk.Label(
            win,
            text="Requests: 0 | Tokens: 0 | Errors: 0",
            fg="#58a6ff",
            bg="#161b22",
            anchor="w",
            padx=8,
            pady=5,
            font=(MONO_FONT, 9, "bold"),
        )
        self.api_stats_lbl.pack(fill=tk.X)

        txt = scrolledtext.ScrolledText(
            win,
            bg="#0d1117",
            fg="#c9d1d9",
            relief=tk.FLAT,
            font=(MONO_FONT, 9),
            wrap=tk.WORD,
            padx=8,
            pady=6,
            state=tk.DISABLED,
        )
        txt.pack(fill=tk.BOTH, expand=True)
        self.api_log_text = txt

        for entry in state.get_api_logs(80):
            self._append_api_log_line(entry)
        self._refresh_api_stats()

    def _append_api_log_line(self, entry: dict) -> None:
        if self.api_log_text is None or not self.api_log_text.winfo_exists():
            return
        line = (
            f"[{entry['ts']}] {entry['event'].upper()} | {entry.get('model') or '-'} | "
            f"{entry.get('latency_ms', 0)}ms | tok={entry.get('prompt_tokens', 0)}+{entry.get('completion_tokens', 0)} | "
            f"{entry.get('summary', '')}\n"
        )
        self.api_log_text.configure(state=tk.NORMAL)
        self.api_log_text.insert(tk.END, line)
        if entry.get("error"):
            self.api_log_text.insert(tk.END, f"    ERROR: {entry['error']}\n")
        self.api_log_text.see(tk.END)
        self.api_log_text.configure(state=tk.DISABLED)

    def _refresh_api_stats(self) -> None:
        if self.api_stats_lbl is None or not self.api_stats_lbl.winfo_exists():
            return
        snap = state.get_status_snapshot()
        tok = snap["tokens"]
        self.api_stats_lbl.config(
            text=(
                f"Status: {snap['status']} | Req: {tok['requests']} | "
                f"Tokens: {tok['total_tokens']} (in {tok['prompt_tokens']} / out {tok['completion_tokens']}) | "
                f"Err: {tok['errors']}"
            )
        )

    def open_settings(self) -> None:
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("Companion Settings (.env)")
        win.configure(bg="#0d1117")
        win.geometry("430x310")
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.settings_win = win

        fields = [
            ("LLM_PROVIDER (openai/gemini)", "LLM_PROVIDER", config.get_env("LLM_PROVIDER", "openai")),
            ("LLM_BASE_URL", "LLM_BASE_URL", config.get_env("LLM_BASE_URL", "")),
            ("LLM_MODEL", "LLM_MODEL", config.get_env("LLM_MODEL", "gpt-4o-mini")),
            ("LLM_API_KEY", "LLM_API_KEY", config.get_env("LLM_API_KEY", "")),
            ("STS2_MODE (mp/sp)", "STS2_MODE", config.get_env("STS2_MODE", "mp")),
            ("TTS_PROVIDER (edge/openai/http)", "TTS_PROVIDER", config.get_env("TTS_PROVIDER", "edge")),
        ]
        entries = {}
        for i, (label, key, val) in enumerate(fields):
            tk.Label(win, text=label, fg="#c9d1d9", bg="#0d1117", font=(UI_FONT, 8)).grid(
                row=i, column=0, sticky="w", padx=10, pady=6
            )
            e = tk.Entry(win, bg="#161b22", fg="#e6edf3", insertbackground="#58a6ff", relief=tk.FLAT, width=28, show="*" if "KEY" in key else "")
            e.insert(0, val)
            e.grid(row=i, column=1, sticky="ew", padx=10, pady=6)
            entries[key] = e

        def _save() -> None:
            updates = {k: e.get().strip() for k, e in entries.items()}
            config.save_env_updates(updates)
            self.append_log("SYS", "✅ 配置已保存到 .env（热生效）")
            win.destroy()

        tk.Button(
            win,
            text="保存配置",
            command=_save,
            bg="#238636",
            fg="white",
            relief=tk.FLAT,
            padx=14,
            pady=4,
            font=(UI_FONT, 9, "bold"),
        ).grid(row=len(fields), column=0, columnspan=2, pady=12)

    def poll_ui(self) -> None:
        snap = state.get_status_snapshot()
        st = snap["status"]
        if snap["autopilot_enabled"]:
            self.auto_btn.config(text="⏸ 暂停伴航", bg="#da3633", activebackground="#f85149")
            if st == "THINKING":
                self.status_lbl.config(text="● AI 思考中...", fg="#58a6ff")
            elif st == "ERROR":
                self.status_lbl.config(text="● API 异常", fg="#f85149")
            elif st == "WAITING":
                self.status_lbl.config(text="● 等待回合", fg="#d29922")
            else:
                self.status_lbl.config(text="● 伴航运行中", fg="#3fb950")
        else:
            self.auto_btn.config(text="▶ 启动伴航 (API)", bg="#1f6feb", activebackground="#388bfd")
            self.status_lbl.config(text="● 待命 (MCP/API)", fg="#8b949e")

        while True:
            try:
                ev = state.UI_EVENTS.get_nowait()
            except queue.Empty:
                break
            kind = ev[0]
            if kind == "msg":
                _, speaker, text, speak = ev
                self.append_log(speaker, text)
                if speaker not in ("YOU", "SYS") and speak and self.tts_var.get():
                    state.TTS_QUEUE.put((speaker, text, time.time()))
            elif kind == "api_log":
                self._append_api_log_line(ev[1])
                self._refresh_api_stats()
            elif kind == "status":
                self._refresh_api_stats()

        self.root.after(250, self.poll_ui)
