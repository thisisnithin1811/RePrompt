"""RePrompt Desktop: one hotkey to enhance prompts in ANY Windows app (Claude desktop, VS Code / Claude Code, ChatGPT app...).

  Ctrl+Alt+Enter    enhance the prompt in the focused text box and send it
  Ctrl+Alt+E        enhance only (review before sending)
  Ctrl+Alt+Z        undo (restore the original prompt)
  Ctrl+Alt+Shift+S  settings          Ctrl+Alt+Shift+Q  quit

Run:  pythonw desktop\\reprompt_desktop.py          (no console window)
      python  desktop\\reprompt_desktop.py --install-startup   (start with Windows)
      python  desktop\\reprompt_desktop.py --selftest          (opens a test window and runs the full loop)
"""
from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine  # noqa: E402
import winapi as w  # noqa: E402

HK_SEND, HK_ENHANCE, HK_UNDO, HK_SETTINGS, HK_QUIT = 1, 2, 3, 4, 5
HOTKEYS = {
    HK_SEND: (w.MOD_CONTROL | w.MOD_ALT, w.VK_RETURN, "Ctrl+Alt+Enter"),
    HK_ENHANCE: (w.MOD_CONTROL | w.MOD_ALT, 0x45, "Ctrl+Alt+E"),
    HK_UNDO: (w.MOD_CONTROL | w.MOD_ALT, 0x5A, "Ctrl+Alt+Z"),
    HK_SETTINGS: (w.MOD_CONTROL | w.MOD_ALT | w.MOD_SHIFT, 0x53, "Ctrl+Alt+Shift+S"),
    HK_QUIT: (w.MOD_CONTROL | w.MOD_ALT | w.MOD_SHIFT, 0x51, "Ctrl+Alt+Shift+Q"),
}
EDITORS = {"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "vscodium.exe"}
BG, FG, ACCENT = "#1d1b2e", "#f3f1ff", "#8b5cf6"
KIND_COLOR = {"ok": "#34d399", "warn": "#fbbf24", "error": "#f87171", "info": ACCENT}


class App:
    def __init__(self):
        self.cfg = engine.load_config()
        self.ui_q: queue.Queue = queue.Queue()
        self.busy = False
        self.undo: dict[int, str] = {}
        self.force_until = 0.0
        self.hk_thread_id = 0

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("RePrompt")
        ico = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "desktop" / "reprompt.ico"
        if ico.exists():
            self.root.iconbitmap(default=str(ico))  # applies to all windows (settings, self-test)
        self._build_overlay()
        self.settings_win = None
        self.root.after(50, self._drain_ui)

    # ---------------- overlay (never takes focus) ----------------
    def _build_overlay(self):
        o = self.overlay = tk.Toplevel(self.root)
        o.overrideredirect(True)
        o.attributes("-topmost", True)
        o.attributes("-alpha", 0.96)
        o.configure(bg=BG)
        self.bar = tk.Frame(o, bg=ACCENT, width=4)
        self.bar.pack(side="left", fill="y")
        self.label = tk.Label(o, text="", bg=BG, fg=FG, font=("Segoe UI", 10), padx=14, pady=9, justify="left", wraplength=420)
        self.label.pack(side="left")
        o.update_idletasks()
        self.overlay_hwnd = ctypes.windll.user32.GetParent(o.winfo_id())
        GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = -20, 0x08000000, 0x80, 0x8
        u = ctypes.windll.user32
        u.SetWindowLongW(self.overlay_hwnd, GWL_EXSTYLE, u.GetWindowLongW(self.overlay_hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        u.ShowWindow(self.overlay_hwnd, 0)
        self._hide_job = None

    def _show_toast(self, text, kind="info", ms=2500):
        self.label.config(text=text)
        self.bar.config(bg=KIND_COLOR.get(kind, ACCENT))
        self.overlay.update_idletasks()
        ww, hh = self.overlay.winfo_reqwidth(), self.overlay.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.overlay.geometry(f"{ww}x{hh}+{sw - ww - 24}+{sh - hh - 72}")
        ctypes.windll.user32.ShowWindow(self.overlay_hwnd, 4)  # SW_SHOWNOACTIVATE
        ctypes.windll.user32.SetWindowPos(self.overlay_hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # topmost, no move/size/activate
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        if ms:
            self._hide_job = self.root.after(ms, lambda: ctypes.windll.user32.ShowWindow(self.overlay_hwnd, 0))

    def toast(self, text, kind="info", ms=2500):
        self.ui_q.put(("toast", text, kind, ms))

    def _drain_ui(self):
        try:
            while True:
                item = self.ui_q.get_nowait()
                if item[0] == "toast":
                    self._show_toast(*item[1:])
                elif item[0] == "settings":
                    self.open_settings()
                elif item[0] == "quit":
                    self.quit()
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._drain_ui)

    # ---------------- hotkeys ----------------
    def start_hotkeys(self):
        ready = threading.Event()
        failed: list[str] = []

        def run():
            self.hk_thread_id = w.thread_id()
            for hid, (mods, vk, name) in HOTKEYS.items():
                if not w.register_hotkey(hid, mods, vk):
                    failed.append(name)
            ready.set()
            w.message_loop(self.on_hotkey)
            for hid in HOTKEYS:
                w.unregister_hotkey(hid)

        threading.Thread(target=run, daemon=True).start()
        ready.wait(3)
        return failed

    def on_hotkey(self, hid: int):  # runs on the hotkey thread
        if hid == HK_SETTINGS:
            return self.ui_q.put(("settings",))
        if hid == HK_QUIT:
            return self.ui_q.put(("quit",))
        hwnd = w.foreground()
        exe = w.process_name(hwnd)
        if exe in engine.BROWSERS and self.cfg.get("browser_passthrough", True):
            # Hand the keystroke to the browser extension: unregister, replay the key (modifiers are still held), re-register.
            mods, vk, _ = HOTKEYS[hid]
            w.unregister_hotkey(hid)
            w.tap(vk)
            time.sleep(0.06)
            w.register_hotkey(hid, mods, vk)
            return
        if hwnd == self.overlay_hwnd or (self.settings_win and exe in ("python.exe", "pythonw.exe")):
            return
        threading.Thread(target=self.job, args=(hid, hwnd, exe), daemon=True).start()

    # ---------------- the core loop: copy -> enhance -> paste -> send ----------------
    def job(self, hid: int, hwnd: int, exe: str):
        if self.busy:
            return
        self.busy = True
        saved_clip = None
        restore_clip = True
        try:
            w.wait_modifiers_released()
            if exe in engine.TERMINALS:
                self.toast("RePrompt can't read terminal input. Use the Claude panel in VS Code or the Claude app.", "warn", 4500)
                return
            saved_clip = w.get_clipboard_text()

            if hid == HK_UNDO:
                original = self.undo.pop(hwnd, None)
                if original is None:
                    return self.toast("Nothing to undo here", "warn")
                self._replace_text(hwnd, original)
                return self.toast("Original prompt restored", "info")

            text = self._copy_input(hwnd)
            if text is None or not text.strip():
                return self.toast("Click into the prompt box and type something first", "warn")
            if exe in EDITORS and (len(text) > 2500 or text.count("\n") > 60) and time.time() > self.force_until:
                self.force_until = time.time() + 5
                w.focus(hwnd) and w.tap(0x23)  # End: drop the select-all highlight
                return self.toast("That looks like a whole file, not a prompt.\nClick into the Claude prompt box first (or press the hotkey again within 5 s to force).", "warn", 5000)

            self.cfg = engine.load_config()
            app = engine.detect_app(exe, w.window_title(hwnd))
            self.toast(f"✦ Enhancing for {app['app']}…", "info", 0)
            res = engine.enhance(text, self.cfg, app)

            if res["source"] == "skip":
                if hid == HK_SEND and w.focus(hwnd):
                    w.tap(0x23)
                    w.tap(w.VK_RETURN)
                return self.toast("Short message: sent as-is" if hid == HK_SEND else "Short message: nothing to enhance", "info", 1500)

            if not w.focus(hwnd):
                w.set_clipboard_text(res["enhanced"])
                restore_clip = False
                return self.toast("You switched windows, so the enhanced prompt was copied to the clipboard instead", "warn", 4500)

            self._replace_text(hwnd, res["enhanced"])
            self.undo[hwnd] = text
            send = hid == HK_SEND and self.cfg.get("auto_send", True)
            if send:
                time.sleep(0.12)
                w.tap(w.VK_RETURN)

            if res["source"] == "local":
                msg = "Offline boost applied. Add an API key (Ctrl+Alt+Shift+S)." if res["error"] == "NO_KEY" else f"AI unavailable ({res['error'][:80]}); offline boost applied"
                self.toast(msg, "warn", 4500)
            elif res.get("switched_to"):
                self.toast(f"✨ Enhanced. The old model was retired, so RePrompt switched to {res['switched_to']}", "ok", 5000)
            else:
                self.toast(f"✨ Enhanced{' & sent' if send else ''} in {res['latency']:.1f}s · {app['app']} · Ctrl+Alt+Z to undo", "ok", 2600)
            if res["source"] == "ai":
                threading.Thread(target=engine.maybe_update_memory, args=(self.cfg,), daemon=True).start()
        except Exception as e:
            self.toast(f"RePrompt error: {e}", "error", 5000)
        finally:
            if restore_clip and saved_clip is not None:
                time.sleep(0.4)  # let the target app finish reading the paste
                w.set_clipboard_text(saved_clip)
            self.busy = False

    def _copy_input(self, hwnd: int) -> str | None:
        if not w.focus(hwnd):
            return None
        seq = w.clipboard_seq()
        w.chord(w.VK_CONTROL, w.VK_A)
        time.sleep(0.04)
        w.chord(w.VK_CONTROL, w.VK_C)
        end = time.time() + 0.8
        while time.time() < end and w.clipboard_seq() == seq:
            time.sleep(0.015)
        if w.clipboard_seq() == seq:
            return None  # nothing was selected/copied
        time.sleep(0.02)
        return w.get_clipboard_text()

    def _replace_text(self, hwnd: int, text: str):
        if not w.focus(hwnd):
            raise RuntimeError("target window lost focus")
        w.set_clipboard_text(text)
        w.chord(w.VK_CONTROL, w.VK_A)
        time.sleep(0.03)
        w.chord(w.VK_CONTROL, w.VK_V)
        time.sleep(0.12)

    # ---------------- settings window ----------------
    def open_settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.deiconify()
            self.settings_win.lift()
            self.settings_win.focus_force()
            return
        cfg = self.cfg = engine.load_config()
        win = self.settings_win = tk.Toplevel(self.root)
        win.title("RePrompt Desktop · Settings")
        win.geometry("560x640")
        win.attributes("-topmost", True)
        pad = {"padx": 12, "pady": 4, "sticky": "we"}
        frm = ttk.Frame(win, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="✦ RePrompt Desktop", font=("Segoe UI", 14, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=12)
        failed = getattr(self, "hotkeys_failed", [])
        running = (f"⚠ Hotkeys used by another app: {', '.join(failed)}" if failed else
                   "● Running in the background. You can close this window; RePrompt keeps working.")
        ttk.Label(frm, text=running, foreground="#b45309" if failed else "#059669", font=("Segoe UI", 9, "bold")).grid(row=1, column=0, columnspan=2, sticky="w", padx=12)
        ttk.Label(frm, text="Ctrl+Alt+Enter: enhance & send · Ctrl+Alt+E: enhance · Ctrl+Alt+Z: undo · Ctrl+Alt+Shift+Q: quit", foreground="#666").grid(row=99, column=0, columnspan=2, sticky="w", padx=12, pady=(4, 0))

        prov = tk.StringVar(value=cfg["provider"])
        key = tk.StringVar()
        model = tk.StringVar()
        ttk.Label(frm, text="Provider").grid(row=2, column=0, **pad)
        cb = ttk.Combobox(frm, textvariable=prov, values=list(engine.PROVIDER_DEFAULTS), state="readonly")
        cb.grid(row=2, column=1, **pad)
        ttk.Label(frm, text="API key").grid(row=3, column=0, **pad)
        ttk.Entry(frm, textvariable=key, show="•").grid(row=3, column=1, **pad)
        ttk.Label(frm, text="Model").grid(row=4, column=0, **pad)
        mcb = ttk.Combobox(frm, textvariable=model)
        mcb.grid(row=4, column=1, **pad)

        def load_provider(*_):
            p = cfg["providers"][prov.get()]
            key.set(p.get("api_key", ""))
            model.set(p.get("model") or engine.PROVIDER_DEFAULTS[prov.get()][0])
            mcb["values"] = []
        cb.bind("<<ComboboxSelected>>", load_provider)
        load_provider()

        mode = tk.StringVar(value=cfg["mode"])
        ttk.Label(frm, text="Level").grid(row=5, column=0, **pad)
        mf = ttk.Frame(frm)
        mf.grid(row=5, column=1, **pad)
        for m in ("light", "balanced", "detailed"):
            ttk.Radiobutton(mf, text=m.title(), value=m, variable=mode).pack(side="left", padx=(0, 10))
        auto = tk.BooleanVar(value=cfg["auto_send"])
        learn = tk.BooleanVar(value=cfg["learn_memory"])
        ttk.Checkbutton(frm, text="Ctrl+Alt+Enter also sends", variable=auto).grid(row=6, column=1, **pad)
        ttk.Checkbutton(frm, text="Learn from my prompts (local memory)", variable=learn).grid(row=7, column=1, **pad)
        boot = tk.BooleanVar(value=startup_enabled())
        ttk.Checkbutton(frm, text="Start with Windows", variable=boot,
                        command=lambda: status.config(text=install_startup(remove=not boot.get()))).grid(row=7, column=0, sticky="w", padx=12)

        ttk.Label(frm, text="About me").grid(row=8, column=0, **pad)
        about = tk.Text(frm, height=5, wrap="word", font=("Segoe UI", 9))
        about.insert("1.0", cfg["about_me"])
        about.grid(row=8, column=1, **pad)
        ttk.Label(frm, text="Learned\nmemory").grid(row=9, column=0, **pad)
        mem = tk.Text(frm, height=6, wrap="word", font=("Segoe UI", 9))
        mem.insert("1.0", cfg["memory"])
        mem.grid(row=9, column=1, **pad)

        status = ttk.Label(frm, text="", foreground="#555", wraplength=480)
        status.grid(row=11, column=0, columnspan=2, sticky="w", padx=12, pady=6)

        def collect():
            c = engine.load_config()
            c["provider"] = prov.get()
            c["providers"][prov.get()].update(api_key=key.get().strip(), model=model.get().strip())
            c.update(mode=mode.get(), auto_send=auto.get(), learn_memory=learn.get(),
                     about_me=about.get("1.0", "end").strip(), memory=mem.get("1.0", "end").strip())
            engine.save_config(c)
            self.cfg = c
            return c

        def bg(fn, done):
            def run():
                try:
                    r = fn()
                    win.after(0, lambda: done(r, None))
                except Exception as e:  # noqa: BLE001
                    win.after(0, lambda e=e: done(None, e))
            threading.Thread(target=run, daemon=True).start()

        def test():
            c = collect()
            status.config(text="Testing…")
            def done(r, e):
                status.config(text=f"✔ {r}" if r else f"✖ {e}")
                if r:
                    model.set(engine.load_config()["providers"][prov.get()]["model"])
                    fill_models()
            bg(lambda: engine.test_connection(c), done)

        def fill_models():
            c = collect()
            def done(models, e):
                if e:
                    status.config(text=f"Could not list models: {e}")
                    return
                rec = engine.pick_model(prov.get(), models)
                mcb["values"] = models
                if model.get() not in models and rec:
                    status.config(text=f"\"{model.get()}\" is not available for this key. Recommended: {rec} (selected)")
                    model.set(rec)
            bg(lambda: engine.make_llm(c).list_models(), done)

        bf = ttk.Frame(frm)
        bf.grid(row=10, column=1, sticky="w", padx=12, pady=8)
        ttk.Button(bf, text="Save", command=lambda: (collect(), status.config(text="Saved ✔"))).pack(side="left")
        ttk.Button(bf, text="Test connection", command=test).pack(side="left", padx=6)
        ttk.Button(bf, text="Load models", command=fill_models).pack(side="left")
        win.protocol("WM_DELETE_WINDOW", lambda: (collect(), win.destroy()))
        win.focus_force()

    def quit(self):
        if self.hk_thread_id:
            w.quit_loop(self.hk_thread_id)
        self.root.destroy()

    def run(self, selftest=False, background=False):
        failed = self.start_hotkeys()
        self.hotkeys_failed = failed
        if failed:
            self.toast(f"These hotkeys are used by another app: {', '.join(failed)}", "error", 8000)
        else:
            self.toast("✦ RePrompt Desktop is running\nCtrl+Alt+Enter: enhance & send · Ctrl+Alt+Shift+S: settings", "info", 4000)
        if not selftest:
            listen_for_show_requests(lambda: self.ui_q.put(("settings",)))
            # a normal launch always shows a window; a Windows-startup launch stays quiet unless setup is needed
            if not background or not engine.has_key(self.cfg):
                self.root.after(300, self.open_settings)
        if selftest:
            self.root.after(300, self._selftest)
        self.root.mainloop()

    # ---------------- self-test: a real end-to-end run on a test window ----------------
    def _selftest(self):
        t = tk.Toplevel(self.root)
        t.title("RePrompt self-test")
        t.geometry("640x380+120+120")
        box = tk.Text(t, wrap="word", font=("Segoe UI", 11))
        box.pack(fill="both", expand=True)
        box.insert("1.0", "write a python script to clean my csv data")
        # make the Tk box behave like real apps (Tk's own Ctrl+A moves the cursor instead of selecting all)
        box.bind("<Control-a>", lambda e: (box.tag_add("sel", "1.0", "end-1c"), "break")[1])
        t.lift()
        t.focus_force()
        box.focus_set()

        def drive():
            time.sleep(0.8)
            hwnd = w.foreground()
            self.job(HK_ENHANCE, hwnd, "selftest.exe")
            out = box.get("1.0", "end").strip()
            ok = out != "write a python script to clean my csv data" and len(out) > 60
            report = f"SELFTEST {'PASS' if ok else 'FAIL'}\n---\n{out[:800]}"
            if sys.stdout:
                print(report, flush=True)
            engine.APP_DIR.mkdir(parents=True, exist_ok=True)
            (engine.APP_DIR / "selftest.txt").write_text(report, encoding="utf-8")
            self.ui_q.put(("toast", f"Self-test {'passed ✔' if ok else 'FAILED'}: text box was {'enhanced' if ok else 'not changed'}", "ok" if ok else "error", 6000))
            time.sleep(2.5)
            self.ui_q.put(("quit",))
        threading.Thread(target=drive, daemon=True).start()


_SUFFIX = engine.os.environ.get("REPROMPT_INSTANCE", "")  # tests only: run beside a real instance
SHOW_EVENT = "Local\\RePromptDesktopShowSettings" + _SUFFIX


def single_instance() -> bool:
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\RePromptDesktopSingleton" + _SUFFIX)
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def listen_for_show_requests(on_show) -> None:
    """A second launch signals this event, and the running app shows its settings window."""
    k = ctypes.windll.kernel32
    k.CreateEventW.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ev = k.CreateEventW(None, False, False, SHOW_EVENT)  # auto-reset

    def wait():
        while k.WaitForSingleObject(ev, 0xFFFFFFFF) == 0:
            on_show()
    threading.Thread(target=wait, daemon=True).start()


def signal_running_instance() -> bool:
    k = ctypes.windll.kernel32
    k.OpenEventW.restype = ctypes.c_void_p
    k.SetEvent.argtypes = [ctypes.c_void_p]
    ev = k.OpenEventW(0x0002, False, SHOW_EVENT)  # EVENT_MODIFY_STATE
    if not ev:
        return False
    k.SetEvent(ev)
    k.CloseHandle(ctypes.c_void_p(ev))
    return True


STARTUP_FILE = Path(engine.os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/RePrompt Desktop.vbs"


def startup_enabled() -> bool:
    return STARTUP_FILE.exists()


def install_startup(remove=False):
    if remove:
        STARTUP_FILE.unlink(missing_ok=True)
        return "RePrompt Desktop will no longer start with Windows."
    if getattr(sys, "frozen", False):  # packaged RePrompt.exe
        cmd = f'"""{sys.executable}"" --background"'
    else:
        pyw = Path(sys.executable).with_name("pythonw.exe")
        cmd = f'"""{pyw}"" ""{Path(__file__).resolve()}"" --background"'
    STARTUP_FILE.parent.mkdir(parents=True, exist_ok=True)
    STARTUP_FILE.write_text(f'CreateObject("WScript.Shell").Run {cmd}, 0, False\n', encoding="utf-8")
    return f"RePrompt Desktop will start with Windows ({STARTUP_FILE})."


if __name__ == "__main__":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--install-startup" in sys.argv:
        print(install_startup())
    elif "--uninstall-startup" in sys.argv:
        print(install_startup(remove=True))
    elif not single_instance():
        # already running: bring its settings window to the front instead of exiting silently
        if not signal_running_instance() and sys.stdout:
            print("RePrompt Desktop is already running. Press Ctrl+Alt+Shift+S for settings.")
    else:
        App().run(selftest="--selftest" in sys.argv, background="--background" in sys.argv)
