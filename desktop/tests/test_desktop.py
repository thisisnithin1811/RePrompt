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


if __name__ == "__main__":
    unittest.main()
