"""Temporary CI probe: reliability of wtype variants on a native GTK (zenity) entry."""
import os, subprocess, time
E = {**os.environ, "GDK_BACKEND": "wayland"}
def trial(steps):
    subprocess.run(["wl-copy", "SENTINEL"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    z = subprocess.Popen(["zenity", "--entry", "--entry-text", "orig text"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=E)
    time.sleep(2.0)
    for s in steps:
        subprocess.run(s, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5); time.sleep(0.25)
    clip = subprocess.run(["wl-paste", "-n"], stdout=subprocess.PIPE).stdout.decode()
    try: out = z.communicate(timeout=3)[0].decode().strip()
    except subprocess.TimeoutExpired: z.kill(); z.wait(); out = None
    return clip, out
import sys
sys.path.insert(0, "desktop")
import linuxapi as x
def copy_trial(cmds):
    subprocess.run(["wl-copy", "SENTINEL"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    z = subprocess.Popen(["zenity", "--entry", "--entry-text", "orig text"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=E)
    time.sleep(2.0)
    for c in cmds: subprocess.run(c, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    time.sleep(0.3)
    clip = subprocess.run(["wl-paste", "-n"], stdout=subprocess.PIPE).stdout.decode()
    subprocess.run(x._wtype(["Return"]))
    try: out = z.communicate(timeout=3)[0].decode().strip()
    except subprocess.TimeoutExpired: z.kill(); z.wait(); out = None
    return clip == "orig text", out is not None
for name, cmds in {"old: separate, no wait": [["wtype", "-M", "ctrl", "a", "-m", "ctrl"], ["wtype", "-M", "ctrl", "c", "-m", "ctrl"]],
                   "new: _wtype(ctrl+a, ctrl+c)": [x._wtype(["ctrl+a", "ctrl+c"])]}.items():
    r = [copy_trial(cmds) for _ in range(4)]
    print(f"{name:30} copy {sum(a for a, _ in r)}/4  enter {sum(b for _, b in r)}/4", flush=True)
