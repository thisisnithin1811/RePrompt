"""Run: python -m unittest discover -s desktop/tests -v   (does not type into or focus any window)"""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ["REPROMPT_HOME"] = tempfile.mkdtemp(prefix="reprompt_test_")  # never touch the real settings
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine  # noqa: E402

SEEN = []
SEEN_UA = []


class FakeGroq(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        SEEN_UA.append(self.headers.get("User-Agent", ""))
        self._send(200, {"data": [{"id": "openai/gpt-oss-20b"}, {"id": "openai/gpt-oss-120b"}, {"id": "whisper-large-v3"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        SEEN_UA.append(self.headers.get("User-Agent", ""))
        if body["model"] == "llama-3.3-70b-versatile":
            return self._send(404, {"error": {"message": "The model `llama-3.3-70b-versatile` does not exist or you do not have access to it."}})
        sys_prompt = body["messages"][0]["content"]
        style = "claude-code" if "Claude Code" in sys_prompt else "other"
        self._send(200, {"choices": [{"message": {"content": f"[{style}] Enhanced: " + body["messages"][1]["content"].split("<<<\n")[-1].split("\n>>>")[0]}}]})


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakeGroq)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def cfg(self, model="openai/gpt-oss-120b"):
        c = engine.load_config()
        c["provider"] = "groq"
        c["providers"]["groq"] = {"api_key": "gsk_test", "model": model, "base_url": f"http://127.0.0.1:{self.srv.server_port}/openai/v1"}
        c["learn_memory"] = False
        engine.save_config(c)
        return c

    def test_detect_apps(self):
        self.assertEqual(engine.detect_app("claude.exe", "Claude")["target"], "claude")
        vs = engine.detect_app("Code.exe", "auth.py - my-saas - Visual Studio Code")
        self.assertEqual(vs["target"], "claude-code")
        self.assertIn("my-saas", vs["context"])
        self.assertIn("auth.py", vs["context"])
        self.assertEqual(engine.detect_app("chatgpt.exe", "ChatGPT")["target"], "chatgpt")
        self.assertEqual(engine.detect_app("notepad.exe", "x")["target"], "generic")

    def test_vscode_uses_claude_code_style_and_low_reasoning(self):
        SEEN.clear()
        r = engine.enhance("add login with google to my app", self.cfg(), engine.detect_app("code.exe", "app.tsx - shop - Visual Studio Code"))
        self.assertEqual(r["source"], "ai", r.get("error"))
        self.assertTrue(r["enhanced"].startswith("[claude-code] Enhanced:"))
        self.assertEqual(SEEN[-1]["reasoning_effort"], "low")
        self.assertIn("shop", SEEN[-1]["messages"][1]["content"])  # project name passed as context

    def test_retired_model_is_replaced_automatically(self):
        c = self.cfg(model="llama-3.3-70b-versatile")
        r = engine.enhance("explain transformers", c, engine.detect_app("claude.exe", "Claude"))
        self.assertEqual(r["source"], "ai", r.get("error"))
        self.assertEqual(r["switched_to"], "openai/gpt-oss-120b")
        self.assertEqual(engine.load_config()["providers"]["groq"]["model"], "openai/gpt-oss-120b")

    def test_offline_fallback_and_trivial(self):
        c = self.cfg()
        c["providers"]["groq"]["api_key"] = ""
        r = engine.enhance("write a python script to parse logs", c, engine.detect_app("claude.exe", ""))
        self.assertEqual((r["source"], r["error"]), ("local", "NO_KEY"))
        self.assertIn("runnable", r["enhanced"])
        self.assertEqual(engine.enhance("thanks", c, engine.detect_app("claude.exe", ""))["source"], "skip")

    def test_network_error_falls_back(self):
        c = self.cfg()
        c["providers"]["groq"]["base_url"] = "http://127.0.0.1:9/openai/v1"
        c["timeout_s"] = 2
        r = engine.enhance("compare postgres and mongodb", c, engine.detect_app("claude.exe", ""))
        self.assertEqual(r["source"], "local")

    def test_requests_do_not_use_python_default_user_agent(self):
        # Cloudflare in front of Groq answers "403 error code: 1010" to Python-urllib's default agent
        SEEN_UA.clear()
        c = self.cfg()
        engine.enhance("explain gradient descent", c, engine.detect_app("claude.exe", ""))
        engine.make_llm(c).list_models()
        self.assertTrue(SEEN_UA)
        self.assertTrue(all(ua.startswith("RePrompt/") for ua in SEEN_UA), SEEN_UA)

    def test_history_recorded(self):
        engine.enhance("what is a p value", self.cfg(), engine.detect_app("claude.exe", ""))
        self.assertEqual(engine.load_history()[-1]["original"], "what is a p value")


@unittest.skipUnless(sys.platform == "win32", "Windows only")
@unittest.skipIf(os.environ.get("CI"), "CI runners have no interactive desktop (clipboard/hotkeys)")
class WinApiTests(unittest.TestCase):
    def test_clipboard_roundtrip_unicode(self):
        import winapi as w
        saved = w.get_clipboard_text()
        try:
            text = "Héllo ✦ 世界\nline 2 — done"
            self.assertTrue(w.set_clipboard_text(text))
            self.assertEqual(w.get_clipboard_text(), text)
        finally:
            if saved is not None:
                w.set_clipboard_text(saved)

    def test_foreground_info_readable(self):
        import winapi as w
        hwnd = w.foreground()
        self.assertIsInstance(w.window_title(hwnd), str)
        self.assertIsInstance(w.process_name(hwnd), str)

    def test_hotkeys_can_register(self):
        import ctypes
        import winapi as w
        h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "Local\\RePromptDesktopSingleton")  # SYNCHRONIZE
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
            self.skipTest("RePrompt Desktop is running and (correctly) holds the hotkeys")
        results = {}

        def run():
            for hid, (mods, vk) in {91: (w.MOD_CONTROL | w.MOD_ALT, w.VK_RETURN), 92: (w.MOD_CONTROL | w.MOD_ALT, 0x45), 93: (w.MOD_CONTROL | w.MOD_ALT, 0x5A)}.items():
                results[hid] = w.register_hotkey(hid, mods, vk)
                w.unregister_hotkey(hid)
        t = threading.Thread(target=run)
        t.start()
        t.join()
        self.assertEqual(results, {91: True, 92: True, 93: True}, "a hotkey is already taken by another app")


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class EnterModeTests(unittest.TestCase):
    """The optional "Enter key enhances & sends": which Enter presses RePrompt takes over."""

    def setUp(self):
        import types
        import reprompt_desktop as rd
        self.rd, self.w = rd, rd.w
        self.started = []
        self.fake = types.SimpleNamespace(cfg={"enter_to_enhance": True}, busy=False, job=lambda *a: self.started.append(a))
        self.exe, self.down = "claude.exe", set()
        self._orig = (self.w.foreground, self.w.process_name, self.w.is_down, rd.threading.Thread)
        self.w.foreground, self.w.process_name, self.w.is_down = (lambda: 42), (lambda h: self.exe), (lambda vk: vk in self.down)

        class SyncThread:  # run the job inline so the test can see it
            def __init__(self, target, args, daemon):
                self.run = lambda: target(*args)

            def start(self):
                self.run()
        rd.threading.Thread = SyncThread

    def tearDown(self):
        self.w.foreground, self.w.process_name, self.w.is_down, self.rd.threading.Thread = self._orig

    def decide(self, injected=False):
        return self.rd.App.on_enter(self.fake, injected)

    def test_takes_over_plain_enter_in_claude_and_chatgpt_apps(self):
        self.assertTrue(self.decide())
        self.exe = "chatgpt.exe"
        self.assertTrue(self.decide())
        self.assertEqual([a[0] for a in self.started], [self.rd.HK_ENTER, self.rd.HK_ENTER])

    def test_leaves_other_enters_alone(self):
        for exe in ("code.exe", "chrome.exe", "notepad.exe", "windowsterminal.exe"):
            self.exe = exe
            self.assertFalse(self.decide(), exe)  # VS Code: Enter must still type a new line in the editor
        self.exe = "claude.exe"
        self.assertFalse(self.decide(injected=True))  # RePrompt's own Enter that sends the message
        self.down = {self.w.VK_SHIFT}
        self.assertFalse(self.decide())  # Shift+Enter = new line
        self.down = set()
        self.fake.cfg["enter_to_enhance"] = False
        self.assertFalse(self.decide())
        self.assertEqual(self.started, [])

    def test_swallows_enter_while_busy_without_starting_twice(self):
        self.fake.busy = True
        self.assertTrue(self.decide())
        self.assertEqual(self.started, [])

    def test_settings_window_saves_enter_option(self):
        self.assertIn("enter_to_enhance", engine.DEFAULTS)
        self.assertFalse(engine.DEFAULTS["enter_to_enhance"])  # opt-in


@unittest.skipUnless(sys.platform == "win32", "Windows only")
@unittest.skipIf(os.environ.get("CI"), "CI runners have no interactive desktop (keyboard hooks)")
class KeyboardHookTests(unittest.TestCase):
    def test_hook_sees_and_swallows_key_then_unhooks(self):
        import winapi as w
        VK_F24 = 0x87  # a key nothing uses, so a failing test can't type into another app
        calls, ready, state = [], threading.Event(), {}

        def run():
            state["tid"] = w.thread_id()
            state["h"] = w.install_enter_hook(lambda injected: calls.append(injected) or True, vk=VK_F24)
            ready.set()
            w.message_loop(lambda hid: None, lambda on: w.uninstall_hook(state["h"]))
        t = threading.Thread(target=run, daemon=True)
        t.start()
        ready.wait(3)
        self.assertTrue(state.get("h"), "SetWindowsHookExW failed")
        w.tap(VK_F24)
        deadline = __import__("time").time() + 2
        while not calls and __import__("time").time() < deadline:
            __import__("time").sleep(0.02)
        self.assertEqual(calls, [True])  # seen once (key-down), flagged as injected
        w.post_app_message(state["tid"], 0)  # unhook on the hook thread
        __import__("time").sleep(0.2)
        w.tap(VK_F24)
        __import__("time").sleep(0.3)
        self.assertEqual(calls, [True], "still hooked after uninstall")
        w.quit_loop(state["tid"])
        t.join(2)


if __name__ == "__main__":
    unittest.main()
