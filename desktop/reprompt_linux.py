#!/usr/bin/env python3
"""RePrompt for Linux: one hotkey to enhance the prompt in any app (VS Code / Claude Code, browsers, ...).

Linux desktops own global hotkeys, so RePrompt registers these keyboard shortcuts with your desktop
(GNOME / Ubuntu, Cinnamon, MATE, XFCE automatically; KDE, i3, Sway, Hyprland via one line of config):

  Ctrl+Alt+Enter    reprompt send       enhance the prompt in the focused text box and send it
  Ctrl+Alt+E        reprompt enhance    enhance only (review before sending)
  Ctrl+Alt+Z        reprompt undo       restore the original prompt
  Ctrl+Alt+Shift+S  reprompt settings   settings window

Other commands:  reprompt shortcuts [install|remove|show] · reprompt doctor · reprompt selftest · reprompt uninstall
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import queue
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import engine  # noqa: E402
import linuxapi as x  # noqa: E402

VERSION = "1.1.0"
STATE_PATH = engine.APP_DIR / "state.json"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "reprompt"
BIN_PATH = Path.home() / ".local/bin/reprompt"
DESKTOP_FILE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications/reprompt.desktop"
SETTINGS_TITLE = "RePrompt · Settings"
SETTINGS_PATTERN = "^RePrompt .* Settings$"  # xdotool regex; ASCII only (xdotool does not match the "·")
ORIGINAL = "write a python script to clean my csv data"  # self-test prompt


# ---------------- small state shared between hotkey presses (each press is a new process) ----------------
def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    engine.APP_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


class Lock:
    """Non-blocking file lock: a second press while one is running is ignored."""

    def __init__(self, name):
        import fcntl
        engine.APP_DIR.mkdir(parents=True, exist_ok=True)
        self.f = open(engine.APP_DIR / f"{name}.lock", "w")  # noqa: SIM115
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.ok = True
        except OSError:
            self.ok = False

    def release(self):
        self.f.close()


def app_key(win: dict) -> str:
    known = engine.CLAUDE_APPS | engine.CHATGPT_APPS | engine.EDITORS | engine.BROWSERS | engine.TERMINALS
    for n in (win.get("exe", ""), win.get("wmclass", "")):
        if n and n.lower() in known:
            return n.lower()
    return (win.get("exe") or win.get("wmclass") or "").lower()


# ---------------- the core loop: copy -> enhance -> paste -> send ----------------
def copy_input() -> str | None:
    """Select all + copy in the focused box. A sentinel tells 'copied' apart from 'nothing selected'."""
    sentinel = f"⁣reprompt-{time.time_ns()}"
    x.set_clipboard(sentinel)
    time.sleep(0.03)
    x.key("ctrl+a")
    time.sleep(0.05)
    x.key("ctrl+c")
    end = time.time() + 1.0
    while time.time() < end:
        got = x.get_clipboard()
        if got is not None and got != sentinel:
            return got
        time.sleep(0.03)
    return None


def replace_text(text: str) -> None:
    if not x.set_clipboard(text):
        raise RuntimeError("could not write to the clipboard")
    time.sleep(0.05)
    x.key("ctrl+a")
    time.sleep(0.04)
    x.key("ctrl+v")
    time.sleep(0.2)  # let the app read the paste (Electron apps paste asynchronously)


def job(action: str) -> int:
    lock = Lock("trigger")
    if not lock.ok:
        return 0  # already working on the previous press
    cfg = engine.load_config()
    saved_clip, restore_clip, res = None, True, None
    try:
        x.wait_keys_released()
        win = x.active_window()
        x.target_xwayland = bool(win.get("xwayland"))
        name = app_key(win)
        if name in engine.TERMINALS:
            x.notify("RePrompt can't edit terminal input\nUse the Claude panel in VS Code or the chat in your browser.", "warn", 4500)
            return 1
        if win.get("title", "").startswith(("RePrompt", "✦ RePrompt")) and "self-test" not in win.get("title", ""):
            return 0  # our own settings window
        saved_clip = x.get_clipboard()
        st = load_state()

        if action == "undo":
            u = st.get("undo")
            if not u or time.time() - u.get("ts", 0) > 3600 or (u.get("window") and win.get("id") and u["window"] != win["id"]):
                x.notify("Nothing to undo here", "warn")
                return 1
            replace_text(u["original"])
            st.pop("undo", None)
            save_state(st)
            x.notify("Original prompt restored")
            return 0

        text = copy_input()
        if text is None or not text.strip():
            x.notify("Click into the prompt box and type something first", "warn")
            return 1
        if name in engine.EDITORS and (len(text) > 2500 or text.count("\n") > 60) and time.time() > st.get("force_until", 0):
            st["force_until"] = time.time() + 5
            save_state(st)
            x.key("End")  # drop the select-all highlight
            x.notify("That looks like a whole file, not a prompt\nClick into the Claude prompt box first (or press the hotkey again within 5 s to force).", "warn", 5000)
            return 1

        app = engine.detect_app(name, win.get("title", ""))
        slow = threading.Timer(1.0, lambda: x.notify(f"✦ Enhancing for {app['app']}…", "info", 3000))
        slow.start()
        try:
            res = engine.enhance(text, cfg, app)
        finally:
            slow.cancel()

        if res["source"] == "skip":
            if action == "send" and x.focus(win):
                x.key("End")
                x.key("Return")
            x.notify("Short message: sent as-is" if action == "send" else "Short message: nothing to enhance", "info", 1500)
            return 0

        if not x.focus(win):
            x.set_clipboard(res["enhanced"])
            restore_clip = False
            x.notify("You switched windows\nThe enhanced prompt was copied to the clipboard instead.", "warn", 4500)
            return 1

        replace_text(res["enhanced"])
        st["undo"] = {"window": win.get("id", ""), "original": text, "ts": time.time()}
        save_state(st)
        send = action == "send" and cfg.get("auto_send", True)
        if send:
            time.sleep(0.1)
            x.key("Return")

        if res["source"] == "local":
            x.notify("Offline boost applied\nAdd an API key: run  reprompt settings" if res["error"] == "NO_KEY"
                     else f"AI unavailable, offline boost applied\n{res['error'][:120]}", "warn", 4500)
        elif res.get("switched_to"):
            x.notify(f"✨ Enhanced\nThe old model was retired, so RePrompt switched to {res['switched_to']}.", "ok", 5000)
        else:
            x.notify(f"✨ Enhanced{' & sent' if send else ''} in {res['latency']:.1f}s\n{app['app']} · Ctrl+Alt+Z to undo", "ok", 2600)
        return 0
    except Exception as e:  # noqa: BLE001
        x.notify(f"RePrompt error\n{e}", "error", 6000)
        return 2
    finally:
        if restore_clip and saved_clip is not None:
            time.sleep(0.4)  # the target app may still be reading the paste
            x.set_clipboard(saved_clip)
        lock.release()
        if res and res.get("source") == "ai":
            engine.maybe_update_memory(cfg)  # after the paste, so it never slows the hotkey down


# ---------------- desktop keyboard shortcuts ----------------
SHORTCUTS = [  # action, GTK accelerator, label
    ("send", "<Primary><Alt>Return", "Enhance & send"),
    ("enhance", "<Primary><Alt>e", "Enhance"),
    ("undo", "<Primary><Alt>z", "Undo"),
    ("settings", "<Primary><Alt><Shift>s", "Settings"),
]
KEYS = {"send": "Ctrl+Alt+Enter", "enhance": "Ctrl+Alt+E", "undo": "Ctrl+Alt+Z", "settings": "Ctrl+Alt+Shift+S"}
GNOME_MK = "org.gnome.settings-daemon.plugins.media-keys"
GNOME_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/reprompt-{}/"
CINNAMON = "org.cinnamon.desktop.keybindings"
CINNAMON_PATH = "/org/cinnamon/desktop/keybindings/custom-keybindings/reprompt-{}/"
MATE_PATH = "/org/mate/desktop/keybindings/reprompt-{}/"


def launcher() -> str:
    """The command the desktop runs for a shortcut."""
    if os.environ.get("REPROMPT_LAUNCHER"):
        return os.environ["REPROMPT_LAUNCHER"]
    if BIN_PATH.exists():
        return str(BIN_PATH)
    return f"{shlex.quote(shutil.which('python3') or sys.executable)} {shlex.quote(str(Path(__file__).resolve()))}"


def _gs(*args) -> str | None:
    return x._out(["gsettings", *args], timeout=4)


def _gs_list(schema, key) -> list:
    raw = (_gs("get", schema, key) or "[]").strip()
    if raw.startswith("@as "):
        raw = raw[4:]
    try:
        return list(ast.literal_eval(raw))
    except (ValueError, SyntaxError):
        return []


def _gs_set(schema, key, value) -> bool:
    return x._ok(["gsettings", "set", schema, key, value], timeout=4)


def _gv(s: str) -> str:  # GVariant string literal
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def shortcut_system() -> str:
    d = x.desktop()
    if "cinnamon" in d and x.have("gsettings"):
        return "cinnamon"
    if "mate" in d and x.have("gsettings"):
        return "mate"
    if "xfce" in d and x.have("xfconf-query"):
        return "xfce"
    if "kde" in d or "plasma" in d:
        return "kde"
    if any(k in d for k in ("gnome", "unity", "ubuntu", "pop", "budgie", "pantheon", "cosmic", "zorin")) or (
            x.have("gsettings") and _gs("list-keys", GNOME_MK) is not None and not any(k in d for k in ("sway", "hyprland", "i3"))):
        return "gnome" if x.have("gsettings") else "manual"
    return "manual"


def manual_instructions(cmd: str) -> str:
    return "\n".join([
        "Add these shortcuts in your desktop's keyboard settings (each runs a command):",
        *[f"  {KEYS[a]:20} {cmd} {a}" for a, _, _ in SHORTCUTS],
        "",
        "KDE Plasma: System Settings → Keyboard → Shortcuts → Add New → Command or Script.",
        f"i3:       bindsym Ctrl+Mod1+Return exec --no-startup-id {cmd} send",
        f"Sway:     bindsym Ctrl+Mod1+Return exec {cmd} send",
        f"Hyprland: bind = CTRL ALT, Return, exec, {cmd} send",
        "(and the same for e → enhance, z → undo, Shift+s → settings)",
    ])


def shortcuts(op: str = "install") -> tuple[bool, str]:
    """Install / remove / show the desktop shortcuts. Returns (done_automatically, message)."""
    system = shortcut_system()
    cmd = launcher()
    if op == "show" or system in ("manual", "kde"):
        installed = shortcuts_installed()
        head = f"Desktop: {x.desktop() or 'unknown'} · session: {x.session()} · shortcuts {'installed' if installed else 'not installed'}"
        if system in ("manual", "kde") and op != "show":
            return False, head + "\n\n" + manual_instructions(cmd)
        return installed, head + ("" if installed or system not in ("manual", "kde") else "\n\n" + manual_instructions(cmd))

    remove = op == "remove"
    if system == "gnome":
        paths = [GNOME_PATH.format(a) for a, _, _ in SHORTCUTS]
        current = [p for p in _gs_list(GNOME_MK, "custom-keybindings") if "/reprompt-" not in p]
        for (a, acc, label), path in zip(SHORTCUTS, paths):
            schema = f"{GNOME_MK}.custom-keybinding:{path}"
            if remove:
                for k in ("name", "command", "binding"):
                    _gs("reset", schema, k)
            elif not (_gs_set(schema, "name", _gv(f"RePrompt: {label}")) and _gs_set(schema, "command", _gv(f"{cmd} {a}"))
                      and _gs_set(schema, "binding", _gv(acc))):
                return False, "Could not save GNOME shortcuts with gsettings.\n\n" + manual_instructions(cmd)
        ok = _gs_set(GNOME_MK, "custom-keybindings", repr(current if remove else current + paths))
    elif system == "cinnamon":
        names = [f"reprompt-{a}" for a, _, _ in SHORTCUTS]
        current = [n for n in _gs_list(CINNAMON, "custom-list") if not n.startswith("reprompt-")]
        for (a, acc, label), n in zip(SHORTCUTS, names):
            schema = f"{CINNAMON}.custom-keybinding:{CINNAMON_PATH.format(a)}"
            if not remove:
                _gs_set(schema, "name", _gv(f"RePrompt: {label}"))
                _gs_set(schema, "command", _gv(f"{cmd} {a}"))
                _gs_set(schema, "binding", f"[{_gv(acc)}]")
        ok = _gs_set(CINNAMON, "custom-list", repr(current if remove else current + names))
    elif system == "mate":
        ok = True
        for a, acc, label in SHORTCUTS:
            schema = f"org.mate.control-center.keybinding:{MATE_PATH.format(a)}"
            for k, v in (("name", f"RePrompt: {label}"), ("action", f"{cmd} {a}"), ("binding", acc)):
                ok = (x._ok(["gsettings", "reset", schema, k]) if remove else _gs_set(schema, k, _gv(v))) and ok
    else:  # xfce
        ok = True
        for a, acc, _ in SHORTCUTS:
            prop = f"/commands/custom/{acc}"
            args = ["xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", prop]
            ok = x._ok(args + (["-r"] if remove else ["-n", "-t", "string", "-s", f"{cmd} {a}"])) and ok
    if not ok:
        return False, f"Could not change the {system} shortcuts.\n\n" + manual_instructions(cmd)
    if remove:
        return True, f"Removed the RePrompt keyboard shortcuts ({system})."
    return True, (f"Keyboard shortcuts installed ({system}): Ctrl+Alt+Enter enhance & send · Ctrl+Alt+E enhance · "
                  f"Ctrl+Alt+Z undo · Ctrl+Alt+Shift+S settings")


def shortcuts_installed() -> bool:
    system = shortcut_system()
    if system == "gnome":
        return any("/reprompt-" in p for p in _gs_list(GNOME_MK, "custom-keybindings"))
    if system == "cinnamon":
        return any(n.startswith("reprompt-") for n in _gs_list(CINNAMON, "custom-list"))
    if system == "mate":
        return bool((_gs("get", f"org.mate.control-center.keybinding:{MATE_PATH.format('send')}", "action") or "").strip("'\n"))
    if system == "xfce":
        return x._out(["xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", "/commands/custom/<Primary><Alt>Return"]) is not None
    return False


# ---------------- settings window ----------------
def settings() -> int:
    lock = Lock("settings")
    if not lock.ok:  # already open: bring it to the front
        x._ok(["xdotool", "search", "--name", SETTINGS_PATTERN, "windowactivate"])
        return 0
    import tkinter as tk
    from tkinter import ttk

    import settings_ui

    root = tk.Tk()
    root.withdraw()
    icon = HERE / "reprompt.png"
    if icon.exists():
        try:
            root.iconphoto(True, tk.PhotoImage(file=str(icon)))
        except tk.TclError:
            pass
    installed = shortcuts_installed()
    missing = x.missing_tools()

    def shortcut_row(frm, set_status):
        def do():
            ok, msg = shortcuts("install")
            set_status(("✔ " if ok else "") + msg)
        ttk.Button(frm, text="Set up shortcuts" if not installed else "Re-apply shortcuts", command=do).grid(row=7, column=0, sticky="w", padx=12)
        if missing:
            cmd = x.install_command(missing)
            set_status(f"Missing tools: {', '.join(missing)}." + (f"  Install with:  {cmd}" if cmd else ""))

    if missing:
        status, ok = f"⚠ Install {', '.join(missing)} so the hotkeys can work (see below).", False
    elif not installed and shortcut_system() in ("manual", "kde"):
        status, ok = "⚠ Add the keyboard shortcuts in your desktop settings: run  reprompt shortcuts show", False
    elif not installed:
        status, ok = "⚠ Keyboard shortcuts are not set up yet: click “Set up shortcuts”.", False
    else:
        status, ok = "● Ready. Your keyboard shortcuts work in any app; you can close this window.", True
    settings_ui.open_settings(
        root, title=SETTINGS_TITLE, font="TkDefaultFont", status=status, status_ok=ok,
        help_text="Ctrl+Alt+Enter: enhance & send · Ctrl+Alt+E: enhance · Ctrl+Alt+Z: undo · Ctrl+Alt+Shift+S: settings",
        platform_row=shortcut_row, on_close=root.destroy)
    root.mainloop()
    lock.release()
    return 0


# ---------------- doctor ----------------
def doctor() -> int:
    import platform
    cfg = engine.load_config()
    rows = [("RePrompt", VERSION), ("Python", platform.python_version()), ("Session", x.session()),
            ("Desktop", x.desktop() or "unknown"), ("Settings folder", str(engine.APP_DIR))]
    try:
        import tkinter  # noqa: F401
        rows.append(("Tkinter (settings window)", "ok"))
        tk_ok = True
    except ImportError:
        rows.append(("Tkinter (settings window)", "MISSING"))
        tk_ok = False
    backends = [n for n, _ in x.key_backends()]
    rows.append(("Key tools", ", ".join(backends) or "MISSING"))
    clip = [t for t in ("wl-copy", "xclip", "xsel") if x.have(t)]
    rows.append(("Clipboard tools", ", ".join(clip) or "MISSING"))
    rows.append(("Notifications", "notify-send" if x.have("notify-send") else "missing (optional)"))
    win = x.active_window()
    rows.append(("Focused-window detection", f"ok ({app_key(win) or '?'})" if win else "not available on this desktop"))
    rows.append(("API key", f"set ({cfg['provider']})" if engine.has_key(cfg) else "not set: run  reprompt settings"))
    rows.append(("Shortcuts", f"{'installed' if shortcuts_installed() else 'not installed'} ({shortcut_system()})"))
    for k, v in rows:
        print(f"  {k:26} {v}")
    missing = x.missing_tools() + ([] if tk_ok else ["tkinter"])
    if missing:
        cmd = x.install_command(missing)
        print(f"\nMissing: {', '.join(missing)}" + (f"\nInstall with:\n  {cmd}" if cmd else ""))
    if x.session() == "wayland" and "ydotool" in backends and not any(b == "wtype" for b in backends):
        print("\nWayland + ydotool: the ydotoold service must be running and allowed to use /dev/uinput (see the README).")
    if x.session() == "wayland" and not win:
        print("\nNote: this Wayland desktop does not tell apps which window is focused, so RePrompt cannot\n"
              "tell a terminal from a text box here. Don't press the hotkeys in a terminal.")
    return 1 if missing else 0


# ---------------- self-test: a real end-to-end run on a test window ----------------
def selftest() -> int:
    """Opens a text box, then runs the real hotkey commands against it: enhance, undo, send."""
    import tkinter as tk
    root = tk.Tk()
    root.title("RePrompt self-test")
    root.geometry("640x380+120+120")
    box = tk.Text(root, wrap="word", font=("TkDefaultFont", 11))
    box.pack(fill="both", expand=True)
    box.insert("1.0", ORIGINAL)
    sent: list[str] = []

    # make the Tk box behave like real chat inputs: Ctrl+A selects all, paste replaces the selection, Enter sends
    def select_all(_):
        box.tag_add("sel", "1.0", "end-1c")
        return "break"

    def paste(_):
        try:
            txt = box.clipboard_get(type="UTF8_STRING")
        except tk.TclError:
            try:
                txt = box.clipboard_get()
            except tk.TclError:
                return "break"
        try:
            box.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        box.insert("insert", txt)
        return "break"

    def enter(_):
        sent.append(box.get("1.0", "end-1c"))
        return "break"
    box.bind("<Control-a>", select_all)
    box.bind("<Control-v>", paste)
    box.bind("<Return>", enter)
    root.lift()
    root.focus_force()
    box.focus_set()

    q: queue.Queue = queue.Queue()
    result = {"ok": False}

    def read():
        root.after(0, lambda: q.put((box.get("1.0", "end-1c"), list(sent))))
        return q.get(timeout=10)

    def run(action):
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), action], timeout=90,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.stdout.decode("utf-8", "replace").strip()

    def drive():
        lines = []
        try:
            time.sleep(1.2)
            log1 = run("enhance")
            out1, _ = read()
            ok1 = out1 != ORIGINAL and len(out1) > len(ORIGINAL)
            lines.append(f"enhance: {'PASS' if ok1 else 'FAIL'}  ({log1.splitlines()[0] if log1 else ''})")
            run("undo")
            out2, _ = read()
            ok2 = ok1 and out2 == ORIGINAL
            lines.append(f"undo:    {'PASS' if ok2 else 'FAIL'}")
            run("send")
            out3, sent3 = read()
            ok3 = bool(sent3) and sent3[-1] == out3 and out3 != ORIGINAL
            lines.append(f"send:    {'PASS' if ok3 else 'FAIL'}")
            result["ok"] = ok1 and ok2 and ok3
            report = f"SELFTEST {'PASS' if result['ok'] else 'FAIL'}\n" + "\n".join(lines) + f"\n---\n{out1[:800]}"
        except Exception as e:  # noqa: BLE001
            report = f"SELFTEST FAIL\n{e}\n" + "\n".join(lines)
        print(report, flush=True)
        engine.APP_DIR.mkdir(parents=True, exist_ok=True)
        (engine.APP_DIR / "selftest.txt").write_text(report, encoding="utf-8")
        time.sleep(0.5)
        root.after(0, root.destroy)

    threading.Thread(target=drive, daemon=True).start()
    root.mainloop()
    return 0 if result["ok"] else 1


# ---------------- uninstall ----------------
def uninstall(purge=False) -> int:
    ok, msg = shortcuts("remove")
    print(msg if ok else "Remove the RePrompt shortcuts from your desktop's keyboard settings.")
    for p in (BIN_PATH, DESKTOP_FILE):
        if p.exists() or p.is_symlink():
            p.unlink()
            print(f"Removed {p}")
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
        print(f"Removed {DATA_DIR}")
    if purge and engine.APP_DIR.exists():
        shutil.rmtree(engine.APP_DIR)
        print(f"Removed your settings and history ({engine.APP_DIR})")
    elif engine.APP_DIR.exists():
        print(f"Kept your settings in {engine.APP_DIR} (use --purge to delete them)")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="reprompt", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="settings",
                    choices=["send", "enhance", "undo", "settings", "shortcuts", "doctor", "selftest", "uninstall", "version"])
    ap.add_argument("op", nargs="?", default="install", choices=["install", "remove", "show"], help="for: shortcuts")
    ap.add_argument("--purge", action="store_true", help="uninstall: also delete settings and history")
    a = ap.parse_args(argv)
    if a.command in ("send", "enhance", "undo"):
        return job(a.command)
    if a.command == "shortcuts":
        ok, msg = shortcuts(a.op)
        print(msg)
        return 0 if ok or a.op == "show" else 1
    if a.command == "doctor":
        return doctor()
    if a.command == "selftest":
        return selftest()
    if a.command == "uninstall":
        return uninstall(a.purge)
    if a.command == "version":
        print(f"RePrompt for Linux {VERSION}")
        return 0
    return settings()


if __name__ == "__main__":
    sys.exit(main())
