"""Temporary CI probe for native Wayland (GTK zenity) + wtype."""
import os, subprocess, time
E = {**os.environ, "GDK_BACKEND": "wayland"}
def run(*a):
    r = subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
    return f"rc={r.returncode} {r.stdout.decode(errors='replace').strip()[:200]}"
def scenario(name, steps):
    z = subprocess.Popen(["zenity", "--entry", "--entry-text", "orig text"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=E)
    time.sleep(2.5)
    log = []
    for s in steps:
        if s[0] == "sleep": time.sleep(s[1]); continue
        if s[0] == "wlcopy":
            subprocess.run(["wl-copy", s[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); log.append("wl-copy"); continue
        log.append(f"{' '.join(s)} -> {run(*s)}")
        time.sleep(0.3)
    try: out = z.communicate(timeout=4)[0].decode().strip()
    except subprocess.TimeoutExpired: z.kill(); out = "(still open)"
    print(f"== {name}: zenity={out!r}\n   " + "\n   ".join(log), flush=True)
scenario("A type+Return", [["wtype", " more"], ["wtype", "-k", "Return"]])
scenario("B ctrl+a (text) then X", [["wtype", "-M", "ctrl", "a", "-m", "ctrl"], ["wtype", "X"], ["wtype", "-k", "Return"]])
scenario("C ctrl -k a then X", [["wtype", "-M", "ctrl", "-k", "a", "-m", "ctrl"], ["wtype", "X"], ["wtype", "-k", "Return"]])
scenario("D ctrl+a ctrl+c, wl-paste", [["wtype", "-M", "ctrl", "a", "-m", "ctrl"], ["wtype", "-M", "ctrl", "c", "-m", "ctrl"], ["sleep", 0.5], ["wl-paste", "-n"], ["wtype", "-k", "Return"]])
scenario("E wl-copy, ctrl+a, ctrl+v", [["wlcopy", "PASTED"], ["sleep", 0.3], ["wtype", "-M", "ctrl", "a", "-m", "ctrl"], ["wtype", "-M", "ctrl", "v", "-m", "ctrl"], ["sleep", 0.3], ["wtype", "-k", "Return"]])
scenario("F ctrl+a with pause, ctrl+c", [["wtype", "-M", "ctrl", "-s", "100", "a", "-s", "100", "-m", "ctrl"], ["wtype", "-M", "ctrl", "-s", "100", "c", "-s", "100", "-m", "ctrl"], ["sleep", 0.5], ["wl-paste", "-n"], ["wtype", "-k", "Return"]])
