"""Linux app tests.  python -m unittest discover -s desktop/tests -v
Unit tests run on any OS (external tools are faked). LiveX11Tests need a Linux X display with xdotool + xclip
(CI runs them under Xvfb) and do type into the focused window, so they are skipped elsewhere.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("REPROMPT_HOME", tempfile.mkdtemp(prefix="reprompt_test_"))
DESKTOP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DESKTOP))
import engine  # noqa: E402
import linuxapi as x  # noqa: E402
import reprompt_linux as rl  # noqa: E402


class KeyCommandTests(unittest.TestCase):
    def test_backends_build_one_command_per_sequence(self):
        self.assertEqual(x._xdotool(["ctrl+a", "ctrl+c"]), ["xdotool", "key", "--clearmodifiers", "--delay", "50", "ctrl+a", "ctrl+c"])
        self.assertEqual(x._wtype(["ctrl+a", "ctrl+v"]), ["wtype", "-s", "120", "-M", "ctrl", "a", "-m", "ctrl", "-s", "50", "-M", "ctrl", "v", "-m", "ctrl"])
        self.assertEqual(x._wtype(["Return"]), ["wtype", "-s", "120", "-k", "Return"])
        self.assertEqual(x._ydotool_new(["ctrl+c"]), ["ydotool", "key", "-d", "40", "29:1", "46:1", "46:0", "29:0"])
        self.assertEqual(x._ydotool_new(["End", "Return"]), ["ydotool", "key", "-d", "40", "107:1", "107:0", "28:1", "28:0"])
        self.assertEqual(x._ydotool_old(["ctrl+a"]), ["ydotool", "key", "--delay", "40", "ctrl+a"])

    def test_wayland_prefers_wtype_then_ydotool(self):
        env = {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(x, "have", lambda t: t in ("wtype", "ydotool")):
            self.assertEqual([n for n, _ in x.key_backends()], ["wtype", "ydotool", "ydotool-0.1"])
        with mock.patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, clear=True), \
                mock.patch.object(x, "have", lambda t: t == "xdotool"):
            self.assertEqual([n for n, _ in x.key_backends()], ["xdotool"])

    def test_xwayland_window_avoids_wtype(self):
        have = lambda t: t in ("wtype", "ydotool", "xdotool")  # noqa: E731
        env = {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0", "XDG_CURRENT_DESKTOP": "sway"}
        try:
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(x, "have", have):
                x.target_xwayland = True
                self.assertEqual([n for n, _ in x.key_backends()], ["xdotool", "ydotool", "ydotool-0.1", "wtype"])
                os.environ["XDG_CURRENT_DESKTOP"] = "ubuntu:GNOME"
                self.assertEqual([n for n, _ in x.key_backends()], ["ydotool", "ydotool-0.1", "xdotool", "wtype"])
                x.target_xwayland = False
                self.assertEqual([n for n, _ in x.key_backends()][0], "wtype")
        finally:
            x.target_xwayland = False

    def test_key_falls_back_and_remembers_working_backend(self):
        calls = []

        def fake_ok(args, **_):
            calls.append(args[0])
            return args[0] == "ydotool" and args[4] == "29:1"  # wtype fails (e.g. GNOME), ydotool 1.x works
        x._working.clear()
        env = {"XDG_SESSION_TYPE": "wayland"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(x, "have", lambda t: t in ("wtype", "ydotool")), \
                mock.patch.object(x, "_ok", fake_ok):
            x.key("ctrl+a")
            x.key("ctrl+c")
        self.assertEqual(calls, ["wtype", "ydotool", "ydotool"])
        x._working.clear()

    def test_missing_tools_and_install_command(self):
        with mock.patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11"}, clear=True), mock.patch.object(x, "have", lambda t: t == "apt-get"):
            need = x.missing_tools()
            self.assertEqual(need, ["xdotool", "xclip", "notify-send"])
            self.assertEqual(x.install_command(need + ["tkinter"]), "sudo apt-get install -y xdotool xclip libnotify-bin python3-tk")
        with mock.patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, clear=True), \
                mock.patch.object(x, "have", lambda t: t in ("dnf", "notify-send")):
            self.assertEqual(x.install_command(x.missing_tools()), "sudo dnf install -y wl-clipboard ydotool")


class DetectionTests(unittest.TestCase):
    def test_linux_apps(self):
        vs = engine.detect_app("code", "auth.py - my-saas - Visual Studio Code")
        self.assertEqual(vs["target"], "claude-code")
        self.assertIn("my-saas", vs["context"])
        self.assertEqual(engine.detect_app("firefox", "ChatGPT — Mozilla Firefox")["target"], "chatgpt")
        self.assertEqual(engine.detect_app("google-chrome", "Claude - Google Chrome")["target"], "claude")
        self.assertEqual(engine.detect_app("chromium", "Inbox - Chromium")["target"], "generic")
        self.assertIn("gnome-terminal-server", engine.TERMINALS)

    def test_app_key_uses_wm_class_when_exe_is_generic(self):
        self.assertEqual(rl.app_key({"exe": "electron", "wmclass": "claude"}), "claude")
        self.assertEqual(rl.app_key({"exe": "code", "wmclass": "code"}), "code")
        self.assertEqual(rl.app_key({"exe": "", "wmclass": "navigator"}), "navigator")
        self.assertEqual(rl.app_key({}), "")


class FakeGsettings:
    """In-memory stand-in for `gsettings get/set/reset/list-keys`."""

    def __init__(self, existing):
        self.store = {("org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"): existing}

    def out(self, args, timeout=2.0):
        if args[:2] == ["gsettings", "get"]:
            return self.store.get((args[2], args[3]), "''") + "\n"
        if args[:2] == ["gsettings", "reset"]:
            self.store.pop((args[2], args[3]), None)
            return ""
        if args[:2] == ["gsettings", "list-keys"]:
            return "custom-keybindings\n"
        return None

    def ok(self, args, timeout=2.0, data=None):
        if args[:2] == ["gsettings", "set"]:
            self.store[(args[2], args[3])] = args[4]
            return True
        return self.out(args) is not None


class GnomeShortcutTests(unittest.TestCase):
    def test_install_and_remove_keep_users_own_shortcuts(self):
        g = FakeGsettings("['/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/']")
        env = {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "REPROMPT_LAUNCHER": "/home/u/.local/bin/reprompt"}
        with mock.patch.dict(os.environ, env), mock.patch.object(x, "_out", g.out), mock.patch.object(x, "_ok", g.ok), \
                mock.patch.object(x, "have", lambda t: t == "gsettings"):
            self.assertEqual(rl.shortcut_system(), "gnome")
            ok, msg = rl.shortcuts("install")
            self.assertTrue(ok, msg)
            lst = rl._gs_list(rl.GNOME_MK, "custom-keybindings")
            self.assertEqual(len(lst), 5)
            self.assertTrue(lst[0].endswith("/custom0/"))
            send = f"{rl.GNOME_MK}.custom-keybinding:{rl.GNOME_PATH.format('send')}"
            self.assertEqual(g.store[(send, "command")], "'/home/u/.local/bin/reprompt send'")
            self.assertEqual(g.store[(send, "binding")], "'<Primary><Alt>Return'")
            self.assertTrue(rl.shortcuts_installed())
            rl.shortcuts("install")  # re-running does not duplicate entries
            self.assertEqual(len(rl._gs_list(rl.GNOME_MK, "custom-keybindings")), 5)
            ok, _ = rl.shortcuts("remove")
            self.assertTrue(ok)
            self.assertEqual(rl._gs_list(rl.GNOME_MK, "custom-keybindings"), ["/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom0/"])
            self.assertNotIn((send, "command"), g.store)

    def test_unknown_desktop_gets_manual_instructions(self):
        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "sway", "REPROMPT_LAUNCHER": "reprompt"}), \
                mock.patch.object(x, "have", lambda t: False):
            ok, msg = rl.shortcuts("install")
        self.assertFalse(ok)
        self.assertIn("bindsym Ctrl+Mod1+Return exec reprompt send", msg)
        self.assertIn("Ctrl+Alt+Enter", msg)


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DISPLAY") and x.have("xdotool") and x.have("xclip"),
                     "needs a Linux X11 display with xdotool and xclip (CI: xvfb-run)")
class LiveX11Tests(unittest.TestCase):
    def test_clipboard_roundtrip_unicode(self):
        text = "Héllo ✦ 世界\nline 2 — done"
        self.assertTrue(x.set_clipboard(text))
        self.assertEqual(x.get_clipboard(), text)

    def test_settings_window_opens(self):
        """`reprompt settings` builds its window and keeps running (no traceback)."""
        env = {**os.environ, "REPROMPT_HOME": tempfile.mkdtemp(prefix="reprompt_settings_")}
        proc = subprocess.Popen([sys.executable, str(DESKTOP / "reprompt_linux.py"), "settings"], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            out, _ = proc.communicate(timeout=4)
            self.fail(f"settings exited early ({proc.returncode}):\n{out.decode('utf-8', 'replace')}")
        except subprocess.TimeoutExpired:
            found = []
            for _ in range(20):  # the window maps shortly after start
                found = subprocess.run(["xdotool", "search", "--name", rl.SETTINGS_PATTERN], stdout=subprocess.PIPE).stdout.split()
                if found:
                    break
                time.sleep(0.25)
            names = subprocess.run(["bash", "-c", "for w in $(xdotool search --name .); do xdotool getwindowname $w; done"],
                                   stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
            self.assertTrue(found, f"settings window not found; windows on the display:\n{names}")
        finally:
            proc.kill()
            proc.wait()

    def test_selftest_end_to_end(self):
        """The real hotkey commands, as separate processes, against a real Tk text box: enhance, undo, send."""
        home = tempfile.mkdtemp(prefix="reprompt_selftest_")
        cfg = json.loads(json.dumps(engine.DEFAULTS))
        cfg["provider"] = "mock"
        cfg["providers"]["mock"] = {"api_key": "", "model": "x", "base_url": ""}
        cfg["learn_memory"] = False
        Path(home, "config.json").write_text(json.dumps(cfg), encoding="utf-8")
        env = {**os.environ, "REPROMPT_HOME": home, "REPROMPT_NO_NOTIFY": "1"}
        r = subprocess.run([sys.executable, str(DESKTOP / "reprompt_linux.py"), "selftest"], env=env, timeout=240,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode("utf-8", "replace")
        print(out)
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("SELFTEST PASS", out)
        hist = json.loads(Path(home, "history.json").read_text(encoding="utf-8"))
        self.assertEqual(hist[0]["original"], rl.ORIGINAL)
        self.assertEqual(hist[0]["source"], "ai")


if __name__ == "__main__":
    unittest.main()
