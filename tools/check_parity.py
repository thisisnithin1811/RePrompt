"""Check that the extension (JS) and the desktop app / benchmark (Python) build identical prompts.
Run from the repo root:  python tools/check_parity.py"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import reprompt_core as rp  # noqa: E402

data = ROOT / "research/datasets/prompts.jsonl"
items = {json.loads(l)["id"]: json.loads(l) for l in data.read_text(encoding="utf-8").splitlines() if l.strip()}
failed = False
for target in ("claude", "chatgpt+reasoning", "claude-code", "generic"):
    out = subprocess.run(["node", str(ROOT / "tools/parity_check.mjs"), str(ROOT / "extension/prompts/config.json"),
                          str(ROOT / "extension/prompts/system.md"), str(data), target],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    bad = 0
    for line in out.splitlines():
        j = json.loads(line)
        it = items[j["id"]]
        m = rp.build_messages(it["prompt"], mode="balanced", target=target, about_me=it.get("profile", ""), target_name="claude")
        bad += (m["system"], m["user"], m["intent"]) != (j["system"], j["user"], j["intent"])
    print(f"{target:20} {len(items) - bad}/{len(items)} identical")
    failed |= bad > 0
sys.exit(1 if failed else 0)
