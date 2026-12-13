"""RePrompt desktop engine: settings, app detection, enhancement, memory. No GUI or Win32 here (testable)."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))  # shared Python core: same prompts/logic as the extension

import reprompt_core as rp  # noqa: E402
from llm import LLM, PROVIDER_DEFAULTS, ModelGone, pick_model  # noqa: E402

if os.environ.get("REPROMPT_HOME"):
    APP_DIR = Path(os.environ["REPROMPT_HOME"])
elif sys.platform == "win32":
    APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "RePrompt"
else:  # Linux / other Unix: ~/.config/reprompt
    APP_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "reprompt"
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.json"
MAX_HISTORY = 40

DEFAULTS = {
    "provider": "groq",
    "providers": {pid: {"api_key": "", "model": d[0], "base_url": ""} for pid, d in PROVIDER_DEFAULTS.items()},
    "mode": "balanced",
    "auto_send": True,
    "enter_to_enhance": False,  # Windows: plain Enter in the Claude / ChatGPT desktop apps enhances & sends
    "about_me": "",
    "memory": "",
    "learn_memory": True,
    "memory_every": 4,
    "timeout_s": 8,
    "browser_passthrough": True,  # let the browser extension handle the hotkey inside browsers
}

# Process names: Windows (.exe) and Linux (executable name or WM_CLASS)
CLAUDE_APPS = {"claude.exe", "claude", "claude-desktop"}
CHATGPT_APPS = {"chatgpt.exe", "chatgpt"}
EDITORS = {"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "vscodium.exe",
           "code", "code-insiders", "code-oss", "codium", "vscodium", "cursor", "windsurf"}
BROWSERS = {"chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe", "vivaldi.exe", "arc.exe",
            "chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave", "brave-browser",
            "firefox", "firefox-esr", "firefox-bin", "navigator", "librewolf", "zen", "zen-bin", "floorp",
            "microsoft-edge", "microsoft-edge-stable", "msedge", "opera", "vivaldi", "vivaldi-bin", "epiphany"}
TERMINALS = {"windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "wezterm-gui.exe", "alacritty.exe", "mintty.exe",
             "gnome-terminal", "gnome-terminal-server", "kgx", "ptyxis", "konsole", "yakuake", "xterm", "uxterm", "alacritty",
             "kitty", "tilix", "terminator", "xfce4-terminal", "mate-terminal", "lxterminal", "qterminal", "wezterm",
             "wezterm-gui", "foot", "footclient", "urxvt", "rxvt", "st", "guake", "ghostty", "terminology", "tabby", "warp",
             "deepin-terminal", "cool-retro-term", "blackbox", "contour", "rio"}
_lock = threading.Lock()


# ---------------- settings ----------------
def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except ValueError:
            saved = {}
        for k, v in saved.items():
            if k == "providers":
                for pid, pv in v.items():
                    cfg["providers"].setdefault(pid, {}).update(pv)
            else:
                cfg[k] = v
    return cfg


def save_config(cfg: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def load_history() -> list:
    try:
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_history(h: list) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(json.dumps(h[-MAX_HISTORY:], indent=1, ensure_ascii=False), encoding="utf-8")


def has_key(cfg: dict) -> bool:
    p = cfg["providers"][cfg["provider"]]
    return cfg["provider"] in ("ollama", "mock") or bool(p.get("api_key"))


def make_llm(cfg: dict, model: str | None = None) -> LLM:
    pid = cfg["provider"]
    p = cfg["providers"][pid]
    return LLM(f"{pid}:{model or p['model']}", temperature=0.3, max_tokens=900, timeout=cfg["timeout_s"], fast=True,
               key=p.get("api_key", ""), base_url=p.get("base_url") or None)


# ---------------- app detection ----------------
def detect_app(exe: str, title: str) -> dict:
    """Map the foreground app to a rewrite style + human-readable context."""
    exe = exe.lower()
    if exe in CLAUDE_APPS:
        return {"app": "Claude desktop", "target": "claude", "context": ""}
    if exe in CHATGPT_APPS:
        return {"app": "ChatGPT desktop", "target": "chatgpt", "context": ""}
    if exe in EDITORS:
        # VS Code title: "file.py - ProjectName - Visual Studio Code"
        parts = [x.strip() for x in title.split(" - ")]
        project = parts[-2] if len(parts) >= 3 else (parts[0] if len(parts) == 2 else "")
        ctx = f"Working in VS Code on the project/folder \"{project}\"." if project else ""
        if len(parts) >= 3 and parts[0] and "." in parts[0]:
            ctx += f" The file open in the editor is {parts[0].lstrip('● ').strip()}."
        return {"app": "VS Code (Claude Code)", "target": "claude-code", "context": ctx.strip()}
    if exe in BROWSERS:  # tab title tells us the chat site, e.g. "Claude - Google Chrome", "ChatGPT — Mozilla Firefox"
        if "chatgpt" in title.lower():
            return {"app": "ChatGPT (browser)", "target": "chatgpt", "context": ""}
        if "claude" in title.lower():
            return {"app": "Claude (browser)", "target": "claude", "context": ""}
        return {"app": "browser", "target": "generic", "context": ""}
    if exe in TERMINALS:
        return {"app": "terminal", "target": "claude-code", "context": ""}
    return {"app": exe or "unknown app", "target": "generic", "context": ""}


# ---------------- enhancement ----------------
def enhance(prompt: str, cfg: dict, app: dict) -> dict:
    """Returns {enhanced, source: ai|local|skip, latency, error, switched_to, intent}."""
    t0 = time.perf_counter()
    if rp.is_trivial(prompt):
        return {"enhanced": prompt, "source": "skip", "latency": 0.0}
    history = load_history()
    recent = [h["original"] for h in history if h.get("app") == app["app"] and h["ts"] > time.time() - 7200][-3:]
    about = "\n".join(x for x in (cfg["about_me"].strip(), app.get("context", "")) if x)
    res = {"source": "ai", "error": None, "switched_to": None, "intent": rp.detect_intent(prompt)["id"]}

    if not has_key(cfg):
        res.update(enhanced=local_enhance(prompt, cfg), source="local", error="NO_KEY")
    else:
        def call(model=None):
            llm = make_llm(cfg, model)
            return rp.enhance(prompt, lambda s, u: llm.once(s, u, max_tokens=1400 if cfg["mode"] == "detailed" else 900),
                              mode=cfg["mode"], target=app["target"], target_name=app["app"], about_me=about,
                              memory=cfg["memory"], recent_prompts=recent)["enhanced"]
        try:
            try:
                res["enhanced"] = call()
            except ModelGone:
                res["switched_to"] = heal_model(cfg)
                if not res["switched_to"]:
                    raise
                res["enhanced"] = call(res["switched_to"])
        except Exception as e:  # never block the user: fall back to the offline boost
            res.update(enhanced=local_enhance(prompt, cfg), source="local", error=str(e)[:200])

    res["latency"] = round(time.perf_counter() - t0, 2)
    with _lock:
        history.append({"original": prompt, "enhanced": res["enhanced"], "app": app["app"], "target": app["target"],
                        "source": res["source"], "latency": res["latency"], "ts": time.time()})
        save_history(history)
    return res


def heal_model(cfg: dict) -> str | None:
    """Configured model was retired: pick the best available one and save it."""
    pid = cfg["provider"]
    current = cfg["providers"][pid]["model"]
    available = [m for m in make_llm(cfg).list_models() if m != current]
    new = pick_model(pid, available)
    if new:
        cfg["providers"][pid]["model"] = new
        save_config(cfg)
    return new


def local_enhance(prompt: str, cfg: dict) -> str:
    """Offline fallback; mirrors localEnhance() in extension/src/core.js."""
    extras = {
        "coding": "Provide complete, runnable code (not fragments), explain key decisions briefly, handle edge cases and errors, and include a short usage example or test.",
        "writing": "Make it specific and natural (no clichés or filler), suited to the intended audience and platform, with an appropriate tone and length.",
        "analysis": "Start with a clear conclusion or recommendation, then the supporting reasoning; use a table when comparing options, and note key assumptions and uncertainties.",
        "learning": "Start with the intuition, then the precise details, include a concrete example or analogy, and mention common misconceptions.",
        "research": "Distinguish established facts from uncertain claims, cite sources where possible, and do not invent references.",
        "math": "Show a worked solution step by step, mark the final answer clearly, and verify it.",
        "planning": "Give an actionable, ordered plan with concrete steps, priorities and milestones, tailored to realistic constraints.",
        "brainstorm": "Give diverse options (not variations of one idea), each with a one-line rationale, and highlight your top pick.",
        "image": "Describe subject, composition, setting, lighting, style/medium, color palette, mood and aspect ratio in concrete visual terms.",
    }
    intent = rp.detect_intent(prompt)["id"]
    lines = [prompt.strip(), ""]
    if cfg["about_me"].strip():
        lines.append(f"Context about me: {rp.truncate(cfg['about_me'].strip(), 300)}")
    lines.append(extras.get(intent, "Be specific and well-structured, and use the most useful format for the answer."))
    if cfg["mode"] != "light":
        lines.append("If anything important is ambiguous, state your assumptions briefly and proceed.")
    return "\n".join(lines)


def maybe_update_memory(cfg: dict) -> None:
    """Every N AI enhancements, distill recent prompts into the learned profile (run in a background thread)."""
    if not (cfg["learn_memory"] and has_key(cfg)):
        return
    history = load_history()
    since = cfg.get("_since_memory", 0) + 1
    cfg["_since_memory"] = since
    if since < cfg["memory_every"]:
        save_config(cfg)
        return
    cfg["_since_memory"] = 0
    save_config(cfg)
    recent = [h["original"] for h in history[-since:]]
    c = rp.CONFIG
    user = c["memory_user_template"].replace("{{MEMORY}}", cfg["memory"].strip() or "(empty)").replace(
        "{{PROMPTS}}", "\n".join(f"{i + 1}. {rp.truncate(p, 500)}" for i, p in enumerate(recent)))
    try:
        out = rp.clean_output(make_llm(cfg).once(c["memory_system"], user, max_tokens=400))
        if out:
            fresh = load_config()  # user may have edited settings meanwhile
            fresh["memory"] = out[:2000]
            save_config(fresh)
            cfg["memory"] = fresh["memory"]
    except Exception:
        pass


def test_connection(cfg: dict) -> str:
    t0 = time.perf_counter()
    try:
        make_llm(cfg).once("Reply with exactly: OK", "ping", max_tokens=20)
        return f"Connected · {int((time.perf_counter() - t0) * 1000)} ms · {cfg['providers'][cfg['provider']]['model']}"
    except ModelGone:
        new = heal_model(cfg)
        if new:
            make_llm(cfg).once("Reply with exactly: OK", "ping", max_tokens=20)
            return f"Old model was retired; switched to {new}. Connected."
        raise

