"""Temporary CI probe: which part of the Wayland path fails (keys, X->Wayland clipboard, focus)?"""
import subprocess, sys, threading, time, tkinter as tk
sys.path.insert(0, "desktop")
import linuxapi as x

def sh(*a):
    r = subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
    return f"rc={r.returncode} {r.stdout.decode(errors='replace').strip()[:300]}"

root = tk.Tk(); root.title("probe"); root.geometry("400x200")
box = tk.Text(root); box.pack(fill="both", expand=True); box.focus_set()
box.bind("<Control-a>", lambda e: (box.tag_add("sel", "1.0", "end-1c"), "break")[1])
class L(list):
    def append(self, v):
        print(v, flush=True)
log = L()
def read(): q = []; root.after(0, lambda: q.append(box.get("1.0", "end-1c"))); time.sleep(0.3); return q[0] if q else "?"
def drive():
    time.sleep(1.5)
    log.append("active_window: %r" % x.active_window())
    log.append("wtype hello: " + sh("wtype", "hello"))
    time.sleep(0.3); log.append("box after wtype: %r" % read())
    log.append("xdotool type: " + sh("xdotool", "type", " world")); time.sleep(0.3); log.append("box after xdotool: %r" % read())
    log.append("ctrl+a: " + sh(*x._wtype("ctrl+a"))); log.append("ctrl+c: " + sh(*x._wtype("ctrl+c"))); time.sleep(0.4)
    log.append("wl-paste: " + sh("wl-paste", "--no-newline")); log.append("xclip -o: " + sh("xclip", "-selection", "clipboard", "-o"))
    log.append("wl-copy: %s" % x.set_clipboard("FROMWAYLAND")); time.sleep(0.3)
    log.append("xclip -o after wl-copy: " + sh("xclip", "-selection", "clipboard", "-o"))
    try: log.append("tk clipboard_get: %r" % root.clipboard_get())
    except Exception as e: log.append(f"tk clipboard_get error {e}")
    root.after(0, root.destroy)
threading.Thread(target=drive, daemon=True).start(); root.mainloop()
