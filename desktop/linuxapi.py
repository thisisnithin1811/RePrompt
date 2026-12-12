"""Linux input layer for RePrompt: clipboard, synthetic keys, focused window, notifications.

X11:     xdotool (keys, focused window) + xclip or xsel (clipboard)
Wayland: wl-clipboard (clipboard) + wtype (Sway, Hyprland, KDE...) or ydotool (any compositor, incl. GNOME)
Only the standard library plus those small command-line tools; every call has a timeout.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import shutil
import subprocess
import time

DEVNULL = subprocess.DEVNULL


def session() -> str:
    t = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if t in ("x11", "wayland"):
        return t
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "unknown"


def desktop() -> str:
    return (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").lower()


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def _out(args, timeout=2.0) -> str | None:
    """Run a tool and return its stdout, or None if it is missing or failed."""
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def _ok(args, timeout=2.0, data: bytes | None = None) -> bool:
    try:
        # stdout/stderr go to /dev/null: xclip and wl-copy fork a child that keeps serving the clipboard,
        # and a captured pipe would make us wait for that child to exit.
        return subprocess.run(args, input=data, stdout=DEVNULL, stderr=DEVNULL, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------- clipboard ----------------
def _wayland_clip() -> bool:
    return session() == "wayland" and have("wl-paste") and have("wl-copy")


def get_clipboard() -> str | None:
    if _wayland_clip():
        return _out(["wl-paste", "--no-newline", "--type", "text"])
    if have("xclip"):
        return _out(["xclip", "-selection", "clipboard", "-o"])
    if have("xsel"):
        return _out(["xsel", "--clipboard", "--output"])
    raise RuntimeError("No clipboard tool found. Install xclip (X11) or wl-clipboard (Wayland).")


def set_clipboard(text: str) -> bool:
    data = text.encode("utf-8")
    if _wayland_clip():
        return _ok(["wl-copy", "--type", "text/plain;charset=utf-8"], data=data)
    if have("xclip"):
        return _ok(["xclip", "-selection", "clipboard", "-i"], data=data)
    if have("xsel"):
        return _ok(["xsel", "--clipboard", "--input"], data=data)
    raise RuntimeError("No clipboard tool found. Install xclip (X11) or wl-clipboard (Wayland).")


# ---------------- synthetic keys ----------------
# Keys RePrompt needs: chords ctrl+a / ctrl+c / ctrl+v and single keys Return / End.
# Each builder turns a whole sequence (e.g. ["ctrl+a", "ctrl+c"]) into ONE command.
YDO_CODES = {"ctrl": 29, "a": 30, "c": 46, "v": 47, "Return": 28, "End": 107}  # Linux input event codes


def _xdotool(seq: list) -> list:
    return ["xdotool", "key", "--clearmodifiers", "--delay", "50", *seq]


def _wtype(seq: list) -> list:
    # wtype creates a new virtual keyboard per run; apps drop keys sent before they have loaded its keymap,
    # so wait 120 ms first (measured on GTK: Enter arrived 0/3 times without the wait, 3/3 with it).
    cmd = ["wtype", "-s", "120"]
    for i, combo in enumerate(seq):
        if i:
            cmd += ["-s", "50"]
        if "+" in combo:
            mod, k = combo.split("+")
            cmd += ["-M", mod, k, "-m", mod]
        else:
            cmd += ["-k", combo]
    return cmd


def _ydotool_new(seq: list) -> list:  # ydotool 1.x: raw key codes, "code:1" press / "code:0" release
    cmd = ["ydotool", "key", "-d", "40"]
    for combo in seq:
        keys = [YDO_CODES[k] for k in combo.split("+")]
        cmd += [f"{k}:1" for k in keys] + [f"{k}:0" for k in reversed(keys)]
    return cmd


def _ydotool_old(seq: list) -> list:  # ydotool 0.1.x (Debian/Ubuntu package): key names
    return ["ydotool", "key", "--delay", "40", *seq]


# The focused window is an X11 app running under Wayland (XWayland): set by job() from active_window().
target_xwayland = False


def key_backends() -> list[tuple[str, object]]:
    """Ordered list of ways to type keys in this session."""
    b = []
    if session() == "wayland":
        wt = [("wtype", _wtype)] if have("wtype") else []  # fails cleanly on GNOME (no virtual-keyboard protocol)
        ydo = [("ydotool", _ydotool_new), ("ydotool-0.1", _ydotool_old)] if have("ydotool") else []
        xdo = [("xdotool", _xdotool)] if have("xdotool") and os.environ.get("DISPLAY") else []  # XWayland windows only
        if target_xwayland:
            # wtype's custom keymap is misread by XWayland apps (it types "1223" for "hello"), so it goes last.
            # GNOME may gate XWayland's synthetic input, so ydotool (kernel-level) comes first there.
            b = ydo + xdo + wt if "gnome" in desktop() else xdo + ydo + wt
        else:
            b = wt + ydo + xdo
    else:
        if have("xdotool"):
            b.append(("xdotool", _xdotool))
        if have("ydotool"):
            b += [("ydotool", _ydotool_new), ("ydotool-0.1", _ydotool_old)]
    return b


_working: list = []


def key(*seq: str) -> None:
    """Press keys / chords in order in the focused window, e.g. key("ctrl+a", "ctrl+c") or key("Return")."""
    backends = _working or key_backends()
    if not backends:
        raise RuntimeError("No key tool found. Install xdotool (X11), or wtype / ydotool (Wayland). Run: reprompt doctor")
    for name, build in backends:
        if _ok(build(list(seq))):
            if not _working:
                _working.append((name, build))
                if os.environ.get("REPROMPT_DEBUG"):
                    print(f"[keys via {name}]", flush=True)
            return
    raise RuntimeError("Could not type keys (" + ", ".join(n for n, _ in backends) + " failed). Run: reprompt doctor")


# ---------------- focused window ----------------
def _proc_name(pid) -> str:
    try:
        return os.path.basename(os.readlink(f"/proc/{int(pid)}/exe")).lower()
    except (OSError, ValueError, TypeError):
        pass
    try:
        with open(f"/proc/{int(pid)}/comm", encoding="utf-8") as f:
            return f.read().strip().lower()
    except (OSError, ValueError, TypeError):
        return ""


def _x11_window() -> dict:
    wid = (_out(["xdotool", "getactivewindow"]) or _out(["xdotool", "getwindowfocus", "-f"]) or "").strip()
    if not wid or wid == "0":
        return {}
    info = {"id": wid, "title": (_out(["xdotool", "getwindowname", wid]) or "").strip(), "exe": "", "wmclass": ""}
    pid = (_out(["xdotool", "getwindowpid", wid]) or "").strip()
    if pid:
        info["exe"] = _proc_name(pid)
    cls = _out(["xprop", "-id", wid, "WM_CLASS"]) or ""
    if "=" in cls:  # WM_CLASS(STRING) = "code", "Code"
        info["wmclass"] = cls.split("=", 1)[1].split(",")[0].strip().strip('"').lower()
    return info


def _wayland_window() -> dict:
    if have("hyprctl"):
        try:
            w = json.loads(_out(["hyprctl", "activewindow", "-j"]) or "{}")
            if w.get("address"):
                return {"id": w["address"], "title": w.get("title", ""), "exe": _proc_name(w.get("pid")),
                        "wmclass": (w.get("class") or "").lower(), "xwayland": bool(w.get("xwayland"))}
        except ValueError:
            pass
    if have("swaymsg") and os.environ.get("SWAYSOCK"):
        try:
            stack = [json.loads(_out(["swaymsg", "-t", "get_tree"]) or "{}")]
            while stack:
                n = stack.pop()
                if n.get("focused") and n.get("type") in ("con", "floating_con"):
                    cls = n.get("app_id") or (n.get("window_properties") or {}).get("class") or ""
                    return {"id": str(n.get("id")), "title": n.get("name") or "", "exe": _proc_name(n.get("pid")),
                            "wmclass": cls.lower(), "xwayland": n.get("shell") == "xwayland"}
                stack += n.get("nodes", []) + n.get("floating_nodes", [])
        except ValueError:
            pass
    if have("kdotool"):
        wid = (_out(["kdotool", "getactivewindow"]) or "").strip()
        if wid:
            return {"id": wid, "title": (_out(["kdotool", "getwindowname", wid]) or "").strip(), "exe": "",
                    "wmclass": (_out(["kdotool", "getwindowclassname", wid]) or "").strip().lower()}
    if have("xdotool") and os.environ.get("DISPLAY"):
        w = _x11_window()  # an XWayland app (e.g. VS Code) is focused; empty if a native Wayland app is
        return {**w, "xwayland": True} if w else {}
    return {}


def active_window() -> dict:
    """{id, title, exe, wmclass} of the focused window, or {} if this desktop does not reveal it."""
    try:
        return _wayland_window() if session() == "wayland" else (_x11_window() if have("xdotool") else {})
    except Exception:  # noqa: BLE001  never let detection break the hotkey
        return {}


def focus(win: dict) -> bool:
    """Make sure `win` is focused (X11 can re-activate it; elsewhere we can only check)."""
    if not win.get("id"):
        return True  # unknown window: nothing to compare against
    now = active_window()
    if now.get("id") == win["id"]:
        return True
    if session() == "x11" and have("xdotool"):
        _ok(["xdotool", "windowactivate", "--sync", win["id"]], timeout=1.5) or _ok(["xdotool", "windowfocus", "--sync", win["id"]], timeout=1.5)
        time.sleep(0.05)
        return active_window().get("id") == win["id"]
    return False


# ---------------- wait for the user to let go of the shortcut ----------------
def wait_keys_released(timeout=1.5) -> None:
    """Desktop shortcuts fire while Ctrl+Alt+Enter is still held; typing Ctrl+A then would become Ctrl+Alt+A."""
    if session() == "x11" and os.environ.get("DISPLAY"):
        try:
            x = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
            x.XOpenDisplay.restype = ctypes.c_void_p
            x.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            x.XCloseDisplay.argtypes = [ctypes.c_void_p]
            d = x.XOpenDisplay(None)
            if d:
                buf = ctypes.create_string_buffer(32)
                end = time.time() + timeout
                try:
                    while time.time() < end:
                        x.XQueryKeymap(d, buf)
                        if not any(buf.raw):
                            break
                        time.sleep(0.015)
                finally:
                    x.XCloseDisplay(d)
                time.sleep(0.03)
                return
        except OSError:
            pass
    time.sleep(0.35)  # Wayland cannot report the keyboard state to normal apps


# ---------------- notifications ----------------
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reprompt.png")


def notify(text: str, kind: str = "info", ms: int = 2500) -> None:
    """Desktop notification (fire-and-forget). Also printed for terminal users."""
    print(text, flush=True)
    if not have("notify-send") or os.environ.get("REPROMPT_NO_NOTIFY"):
        return
    title, _, body = text.partition("\n")
    args = ["notify-send", "-a", "RePrompt", "-t", str(ms), "-u", "critical" if kind == "error" else "normal",
            "-h", "string:x-canonical-private-synchronous:reprompt", "-h", "string:x-dunst-stack-tag:reprompt",
            "-h", "boolean:transient:true"]
    if os.path.exists(ICON):
        args += ["-i", ICON]
    try:
        subprocess.Popen(args + [title, body], stdout=DEVNULL, stderr=DEVNULL, start_new_session=True)
    except OSError:
        pass


# ---------------- environment report ----------------
def missing_tools() -> list[str]:
    """Commands RePrompt needs in this session but cannot find."""
    need = []
    if session() == "wayland":
        if not (have("wl-copy") and have("wl-paste")):
            need.append("wl-clipboard")
        if not (have("wtype") or have("ydotool")):
            need.append("ydotool" if "gnome" in desktop() else "wtype")
    else:
        if not have("xdotool"):
            need.append("xdotool")
        if not (have("xclip") or have("xsel")):
            need.append("xclip")
    if not have("notify-send"):
        need.append("notify-send")
    return need


PACKAGES = {  # tool -> package name per package manager
    "apt-get": {"notify-send": "libnotify-bin", "tkinter": "python3-tk"},
    "dnf": {"notify-send": "libnotify", "tkinter": "python3-tkinter"},
    "pacman": {"notify-send": "libnotify", "tkinter": "tk"},
    "zypper": {"notify-send": "libnotify-tools", "tkinter": "python3-tk"},
}


def install_command(tools: list[str]) -> str | None:
    for pm, names in PACKAGES.items():
        if have(pm):
            pkgs = " ".join(dict.fromkeys(names.get(t, t) for t in tools))
            return {"apt-get": "sudo apt-get install -y ", "dnf": "sudo dnf install -y ",
                    "pacman": "sudo pacman -S --needed ", "zypper": "sudo zypper install -y "}[pm] + pkgs
    return None
