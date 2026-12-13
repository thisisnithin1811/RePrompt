"""Settings window shared by the Windows and Linux apps (Tkinter)."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

import engine


def open_settings(root, *, status: str, status_ok: bool, help_text: str, font: str,
                  platform_row=None, on_saved=None, on_close=None, title="RePrompt Desktop · Settings", enter_option=False):
    """Build the settings window. platform_row(frame, set_status) adds the OS-specific control at row 7, column 0.
    enter_option shows the "Enter key enhances & sends" switch (Windows only)."""
    cfg = engine.load_config()
    win = tk.Toplevel(root)
    win.title(title)
    win.geometry("580x690" if enter_option else "580x660")
    win.attributes("-topmost", True)
    pad = {"padx": 12, "pady": 4, "sticky": "we"}
    frm = ttk.Frame(win, padding=10)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text="✦ RePrompt Desktop", font=(font, 14, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=12)
    ttk.Label(frm, text=status, foreground="#059669" if status_ok else "#b45309", font=(font, 9, "bold"),
              wraplength=540).grid(row=1, column=0, columnspan=2, sticky="w", padx=12)
    ttk.Label(frm, text=help_text, foreground="#666", wraplength=540).grid(row=99, column=0, columnspan=2, sticky="w", padx=12, pady=(4, 0))

    prov = tk.StringVar(value=cfg["provider"])
    key = tk.StringVar()
    model = tk.StringVar()
    ttk.Label(frm, text="Provider").grid(row=2, column=0, **pad)
    cb = ttk.Combobox(frm, textvariable=prov, values=[p for p in engine.PROVIDER_DEFAULTS if p != "mock"], state="readonly")
    cb.grid(row=2, column=1, **pad)
    ttk.Label(frm, text="API key").grid(row=3, column=0, **pad)
    ttk.Entry(frm, textvariable=key, show="•").grid(row=3, column=1, **pad)
    ttk.Label(frm, text="Model").grid(row=4, column=0, **pad)
    mcb = ttk.Combobox(frm, textvariable=model)
    mcb.grid(row=4, column=1, **pad)

    def load_provider(*_):
        p = cfg["providers"][prov.get()]
        key.set(p.get("api_key", ""))
        model.set(p.get("model") or engine.PROVIDER_DEFAULTS[prov.get()][0])
        mcb["values"] = []
    cb.bind("<<ComboboxSelected>>", load_provider)
    load_provider()

    mode = tk.StringVar(value=cfg["mode"])
    ttk.Label(frm, text="Level").grid(row=5, column=0, **pad)
    mf = ttk.Frame(frm)
    mf.grid(row=5, column=1, **pad)
    for m in ("light", "balanced", "detailed"):
        ttk.Radiobutton(mf, text=m.title(), value=m, variable=mode).pack(side="left", padx=(0, 10))
    auto = tk.BooleanVar(value=cfg["auto_send"])
    learn = tk.BooleanVar(value=cfg["learn_memory"])
    enter = tk.BooleanVar(value=bool(cfg.get("enter_to_enhance")))
    of = ttk.Frame(frm)
    of.grid(row=6, column=1, **pad)
    ttk.Checkbutton(of, text="Ctrl+Alt+Enter also sends", variable=auto).pack(anchor="w")
    if enter_option:
        ttk.Checkbutton(of, text="Enter key enhances & sends (Claude and ChatGPT desktop apps; Shift+Enter = new line)",
                        variable=enter).pack(anchor="w", pady=(4, 0))
    ttk.Checkbutton(frm, text="Learn from my prompts (local memory)", variable=learn).grid(row=7, column=1, **pad)

    ttk.Label(frm, text="About me").grid(row=8, column=0, **pad)
    about = tk.Text(frm, height=5, wrap="word", font=(font, 9))
    about.insert("1.0", cfg["about_me"])
    about.grid(row=8, column=1, **pad)
    ttk.Label(frm, text="Learned\nmemory").grid(row=9, column=0, **pad)
    mem = tk.Text(frm, height=6, wrap="word", font=(font, 9))
    mem.insert("1.0", cfg["memory"])
    mem.grid(row=9, column=1, **pad)

    status_lbl = ttk.Label(frm, text="", foreground="#555", wraplength=500)
    status_lbl.grid(row=11, column=0, columnspan=2, sticky="w", padx=12, pady=6)

    def set_status(text):
        status_lbl.config(text=text)

    if platform_row:
        platform_row(frm, set_status)

    def collect():
        c = engine.load_config()
        c["provider"] = prov.get()
        c["providers"][prov.get()].update(api_key=key.get().strip(), model=model.get().strip())
        c.update(mode=mode.get(), auto_send=auto.get(), learn_memory=learn.get(), enter_to_enhance=enter.get(),
                 about_me=about.get("1.0", "end").strip(), memory=mem.get("1.0", "end").strip())
        engine.save_config(c)
        if on_saved:
            on_saved(c)
        return c

    def bg(fn, done):
        def run():
            try:
                r = fn()
                win.after(0, lambda: done(r, None))
            except Exception as e:  # noqa: BLE001
                win.after(0, lambda e=e: done(None, e))
        threading.Thread(target=run, daemon=True).start()

    def test():
        c = collect()
        set_status("Testing…")

        def done(r, e):
            set_status(f"✔ {r}" if r else f"✖ {e}")
            if r:
                model.set(engine.load_config()["providers"][prov.get()]["model"])
                fill_models()
        bg(lambda: engine.test_connection(c), done)

    def fill_models():
        c = collect()

        def done(models, e):
            if e:
                set_status(f"Could not list models: {e}")
                return
            rec = engine.pick_model(prov.get(), models)
            mcb["values"] = models
            if model.get() not in models and rec:
                set_status(f"\"{model.get()}\" is not available for this key. Recommended: {rec} (selected)")
                model.set(rec)
        bg(lambda: engine.make_llm(c).list_models(), done)

    bf = ttk.Frame(frm)
    bf.grid(row=10, column=1, sticky="w", padx=12, pady=8)
    ttk.Button(bf, text="Save", command=lambda: (collect(), set_status("Saved ✔"))).pack(side="left")
    ttk.Button(bf, text="Test connection", command=test).pack(side="left", padx=6)
    ttk.Button(bf, text="Load models", command=fill_models).pack(side="left")

    def close():
        collect()
        win.destroy()
        if on_close:
            on_close()
    win.protocol("WM_DELETE_WINDOW", close)
    win.focus_force()
    return win
