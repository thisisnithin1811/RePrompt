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
V = {
  "R1 -k Return": [["wtype", "-k", "Return"]],
  "R2 -s150 -k Return": [["wtype", "-s", "150", "-k", "Return"]],
  "R3 -P/-p Return": [["wtype", "-P", "Return", "-s", "80", "-p", "Return"]],
  "R4 -s150 -P/-p Return": [["wtype", "-s", "150", "-P", "Return", "-s", "80", "-p", "Return"]],
}
for name, steps in V.items():
    res = [trial(steps)[1] is not None for _ in range(3)]
    print(f"{name:26} enter worked {sum(res)}/3", flush=True)
C = {
  "C1 separate ctrl+a, ctrl+c": [["wtype", "-M", "ctrl", "a", "-m", "ctrl"], ["wtype", "-M", "ctrl", "c", "-m", "ctrl"]],
  "C2 -s150 one call a c": [["wtype", "-s", "150", "-M", "ctrl", "a", "c", "-m", "ctrl"]],
}
for name, steps in C.items():
    res = [trial(steps + [["wtype", "-s", "150", "-P", "Return", "-s", "80", "-p", "Return"]])[0] == "orig text" for _ in range(3)]
    print(f"{name:26} copy worked {sum(res)}/3", flush=True)
