"""Live check on a native Wayland app: a GTK `zenity --entry` box. `reprompt send` must replace the text
(Ctrl+A, Ctrl+C, paste) and press Enter, which makes zenity print the final text. Run inside a Wayland
session that has zenity, wtype and wl-clipboard (CI: headless Sway)."""
import os
import subprocess
import sys
import time
from pathlib import Path

D = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(D))
import linuxapi as x  # noqa: E402

ORIG = "write a python script to clean my csv data"


def trial() -> bool:
    z = subprocess.Popen(["zenity", "--entry", "--title", "native-wayland-check", "--entry-text", ORIG],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={**os.environ, "GDK_BACKEND": "wayland"})
    time.sleep(2.5)
    print("focused window:", x.active_window())
    r = subprocess.run([sys.executable, str(D / "reprompt_linux.py"), "send"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=60, env={**os.environ, "REPROMPT_DEBUG": "1"})
    print("reprompt send:", r.stdout.decode("utf-8", "replace").strip())
    try:
        out = z.communicate(timeout=10)[0].decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired:
        z.kill()
        z.wait()
        out = "(zenity still open: Enter never arrived)"
    print("zenity returned:", out)
    return out != ORIG and ORIG in out


results = [trial() for _ in range(3)]
print(f"NATIVE WAYLAND {'PASS' if all(results) else 'FAIL'} ({sum(results)}/3)")
sys.exit(0 if all(results) else 1)
