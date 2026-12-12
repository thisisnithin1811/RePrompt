"""Python mirror of extension/src/core.js.

It reads the *same* prompt files as the extension (extension/prompts/*), so the benchmark
measures exactly what users get. Keep the logic in sync with core.js (tests cover both).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# In the packaged RePrompt.exe (PyInstaller) the prompt files live in the unpacked bundle dir.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
PROMPTS_DIR = ROOT / "extension" / "prompts"
CONFIG = json.loads((PROMPTS_DIR / "config.json").read_text(encoding="utf-8"))
SYSTEM_TEMPLATE = (PROMPTS_DIR / "system.md").read_text(encoding="utf-8")
BLOCK_MIN_CHARS = 1200


def detect_intent(prompt: str, config: dict = CONFIG) -> dict:
    text = prompt.lower()
    best, best_score = None, 0
    for intent in config["intents"]:
        score = sum(len(re.findall(p, text, flags=re.I)) for p in intent["patterns"])
        if score > best_score:
            best, best_score = intent, score
    if best:
        return {"id": best["id"], "guide": best["guide"]}
    return {"id": "general", "guide": config["default_intent_guide"]}


def is_trivial(prompt: str, config: dict = CONFIG) -> bool:
    t = prompt.strip().lower()
    return not t or any(re.search(p, t, flags=re.I) for p in config["trivial_patterns"])


def protect_blocks(prompt: str):
    blocks: list[str] = []

    def fence(m):
        blocks.append(m.group(0))
        return "{{BLOCK_%d}}" % len(blocks)

    text = re.sub(r"```[\s\S]*?```", fence, prompt)
    paras = re.split(r"\n{2,}", text)
    out = []
    for para in paras:
        if len(para) > BLOCK_MIN_CHARS and not re.fullmatch(r"\{\{BLOCK_\d+\}\}", para.strip()):
            blocks.append(para)
            out.append("{{BLOCK_%d}}" % len(blocks))
        else:
            out.append(para)
    return "\n\n".join(out), blocks


def describe_blocks(blocks):
    lines = []
    for i, b in enumerate(blocks, 1):
        n = len(b.split("\n"))
        lang = re.match(r"^```(\w+)", b)
        kind = ("code" + (f" ({lang.group(1)})" if lang else "")) if b.startswith("```") else "pasted text"
        first = re.sub(r"^```\w*\n?", "", b).strip().split("\n")[0][:80]
        lines.append(f'{{{{BLOCK_{i}}}}} = {kind}, {n} lines, begins: "{first}"')
    return "\n".join(lines)


def restore_blocks(text: str, blocks) -> str:
    missing = []
    for i, b in enumerate(blocks, 1):
        tag = "{{BLOCK_%d}}" % i
        if tag in text:
            text = text.replace(tag, b)
        else:
            missing.append(b)
    if missing:
        text = text.strip() + "\n\n" + "\n\n".join(missing)
    return text


def truncate(s: str, n: int, keep_end=False) -> str:
    if not s or len(s) <= n:
        return s or ""
    return "…" + s[-n:] if keep_end else s[:n] + "…"


def build_context(about_me="", memory="", recent_prompts=(), page_context="", blocks_info="", target_name=""):
    parts = []
    if target_name:
        parts.append(f"Target assistant: {target_name}")
    if about_me.strip():
        parts.append(f"About the person (self-described):\n{about_me.strip()}")
    if memory.strip():
        parts.append(f"Learned profile of the person:\n{memory.strip()}")
    if recent_prompts:
        parts.append("Their recent prompts in this session (oldest first):\n" + "\n".join(f"- {truncate(p, 300)}" for p in recent_prompts))
    if page_context.strip():
        parts.append(f"Current conversation on screen (latest part, truncated):\n{truncate(page_context.strip(), 1500, True)}")
    if blocks_info:
        parts.append(f"Protected blocks (keep placeholders as-is):\n{blocks_info}")
    return "\n\n".join(parts) if parts else "(none)"


def detect_target(host: str = "", model_label: str = "") -> str:
    base = "generic"
    if re.search(r"claude\.ai", host): base = "claude"
    elif re.search(r"chatgpt\.com|openai\.com", host): base = "chatgpt"
    elif re.search(r"gemini\.google|aistudio\.google", host): base = "gemini"
    elif "perplexity" in host: base = "perplexity"
    thinking = re.search(r"\b(r1|reasoner|reasoning|think|thinking|extended thinking|o1|o3|o4|o4-mini|deep ?think)\b", model_label, re.I)
    return f"{base}+reasoning" if thinking else base


def target_guide(target: str, config: dict = CONFIG) -> str:
    base, _, flag = str(target).partition("+")
    guide = config["targets"].get(base, config["targets"]["generic"])
    return f"{guide}\n\n{config['reasoning_addendum']}" if flag == "reasoning" else guide


def build_messages(prompt: str, mode="balanced", target="generic", config: dict = CONFIG, **context):
    intent = detect_intent(prompt, config)
    text, blocks = protect_blocks(prompt)
    system = (
        SYSTEM_TEMPLATE.replace("{{TARGET_GUIDE}}", target_guide(target, config))
        .replace("{{INTENT_GUIDE}}", intent["guide"])
        .replace("{{MODE_GUIDE}}", config["modes"].get(mode, config["modes"]["balanced"]))
    )
    ctx = build_context(blocks_info=describe_blocks(blocks) if blocks else "", **context)
    user = config["user_template"].replace("{{CONTEXT}}", ctx).replace("{{PROMPT}}", text)
    return {"system": system, "user": user, "blocks": blocks, "intent": intent["id"]}


def clean_output(raw: str) -> str:
    t = (raw or "").strip()
    t = re.sub(r"^<think>[\s\S]*?</think>\s*", "", t, flags=re.I)
    t = re.sub(r"^(sure|okay|ok)[,!.]?\s*", "", t, flags=re.I)
    t = re.sub(
        r"^(here('|’)?s|here is|below is)\s+(the|your|an?)?\s*(rewritten|enhanced|improved|optimi[sz]ed|refined|revised)?\s*(version of the )?prompt\s*:?\s*\n+",
        "", t, flags=re.I,
    )
    t = re.sub(r"^(rewritten|enhanced|improved|optimi[sz]ed) prompt\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"^<<<\s*\n?", "", t)
    t = re.sub(r"\n?>>>\s*$", "", t)
    m = re.match(r"^```(?:markdown|md|text|txt)?\s*\n([\s\S]*?)\n```$", t, flags=re.I)
    if m:
        t = m.group(1)
    if re.fullmatch(r'"[\s\S]*"', t) and '"' not in t[1:-1]:
        t = t[1:-1]
    return t.strip()


def enhance(prompt: str, llm_call, mode="balanced", target="generic", **context) -> dict:
    """llm_call(system, user) -> str. Returns dict with enhanced prompt and intent."""
    if is_trivial(prompt):
        return {"enhanced": prompt, "intent": "trivial"}
    msgs = build_messages(prompt, mode=mode, target=target, **context)
    raw = llm_call(msgs["system"], msgs["user"])
    enhanced = restore_blocks(clean_output(raw), msgs["blocks"]) or prompt
    return {"enhanced": enhanced, "intent": msgs["intent"]}
