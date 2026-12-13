"""Build the shareable release files into release/:  python tools/package.py
  RePrompt-Extension.zip         browser extension (Chrome/Edge/Brave: Load unpacked)
  RePrompt-Desktop-Windows.zip   RePrompt.exe (needs dist/RePrompt.exe from PyInstaller)
  RePrompt-Desktop-Python.zip    same app as Python source (works with Smart App Control on)
  RePrompt-Linux.tar.gz          Linux app (./install.sh)
  RePrompt-Source.zip            full project incl. research benchmark
Names carry no version so https://github.com/<owner>/RePrompt/releases/latest/download/<name> links stay valid.
"""
import json
import io
import re
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = json.loads((ROOT / "extension/manifest.json").read_text(encoding="utf-8"))["version"]
OUT = ROOT / "release"
SKIP_DIRS = {"node_modules", "__pycache__", "tests", ".git", "results", "release", "dist", "build"}
SECRET = re.compile(rb"(gsk_[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|AIza[0-9A-Za-z_-]{30,})")


def files(base: Path, skip_dirs=SKIP_DIRS, skip_names=()):
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base)
        if p.is_file() and not (set(rel.parts[:-1]) & skip_dirs) and p.name not in skip_names and p.suffix not in (".pyc", ".tmp"):
            yield p


def make_zip(name, entries):
    OUT.mkdir(exist_ok=True)
    path = OUT / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            data = src.read_bytes()
            if SECRET.search(data):
                raise SystemExit(f"Refusing to package {src}: it looks like it contains an API key")
            z.writestr(arc, data)
    print(f"  {path.name:42} {path.stat().st_size / 1024:8.0f} KB  ({len(entries)} files)")
    return path


def make_tar(name, entries, executable=()):
    OUT.mkdir(exist_ok=True)
    path = OUT / name
    with tarfile.open(path, "w:gz") as t:
        for src, arc in entries:
            data = src.read_bytes()
            if SECRET.search(data):
                raise SystemExit(f"Refusing to package {src}: it looks like it contains an API key")
            if src.suffix in (".sh", ".py", ".md", ".json", ".txt"):
                data = data.replace(b"\r\n", b"\n")  # Linux line endings, whatever the build machine uses
            info = tarfile.TarInfo(arc)
            info.size, info.mtime = len(data), int(time.time())
            info.mode = 0o755 if arc in executable else 0o644
            t.addfile(info, io.BytesIO(data))
    print(f"  {path.name:42} {path.stat().st_size / 1024:8.0f} KB  ({len(entries)} files)")
    return path


LICENSE = ROOT / "LICENSE"  # the license terms must travel with every copy
LINUX_APP = ("engine.py", "linuxapi.py", "reprompt_linux.py", "settings_ui.py", "reprompt.png")


def main():
    print(f"RePrompt {VERSION} -> {OUT}")
    ext = ROOT / "extension"
    make_zip("RePrompt-Extension.zip",
             [(p, f"RePrompt-Extension/{p.relative_to(ext).as_posix()}") for p in files(ext, skip_names={"package.json"})]
             + [(LICENSE, "RePrompt-Extension/LICENSE")])

    exe = ROOT / "dist/RePrompt.exe"
    guide = ROOT / "docs/RePrompt-Guide.html"
    if exe.exists():
        make_zip("RePrompt-Desktop-Windows.zip", [(exe, "RePrompt/RePrompt.exe"), (guide, "RePrompt/RePrompt-Guide.html"), (LICENSE, "RePrompt/LICENSE")])
    else:
        print("  (skipped exe zip: build dist/RePrompt.exe with PyInstaller first)")

    py = [(p, f"RePrompt-Desktop/{p.relative_to(ROOT).as_posix()}") for p in files(ROOT / "desktop")]
    py += [(ROOT / f"research/{n}", f"RePrompt-Desktop/research/{n}") for n in ("reprompt_core.py", "llm.py")]
    py += [(p, f"RePrompt-Desktop/{p.relative_to(ROOT).as_posix()}") for p in files(ROOT / "extension/prompts")]
    py += [(guide, "RePrompt-Desktop/RePrompt-Guide.html"), (LICENSE, "RePrompt-Desktop/LICENSE")]
    make_zip("RePrompt-Desktop-Python.zip", py)

    lx = [(ROOT / "desktop/linux/install.sh", "RePrompt-Linux/install.sh")]
    lx += [(ROOT / f"desktop/{n}", f"RePrompt-Linux/desktop/{n}") for n in LINUX_APP]
    lx += [(ROOT / f"research/{n}", f"RePrompt-Linux/research/{n}") for n in ("reprompt_core.py", "llm.py")]
    lx += [(p, f"RePrompt-Linux/{p.relative_to(ROOT).as_posix()}") for p in files(ROOT / "extension/prompts")]
    lx += [(ROOT / "desktop/linux/README.txt", "RePrompt-Linux/README.txt"), (LICENSE, "RePrompt-Linux/LICENSE")]
    make_tar("RePrompt-Linux.tar.gz", lx, executable={"RePrompt-Linux/install.sh", "RePrompt-Linux/desktop/reprompt_linux.py"})

    src = [(p, f"RePrompt/{p.relative_to(ROOT).as_posix()}") for p in files(ROOT, skip_dirs={"node_modules", "__pycache__", ".git", "results", "release", "dist", "build"})]
    make_zip("RePrompt-Source.zip", src)
    (OUT / "RePrompt-Guide.html").write_bytes(guide.read_bytes())


if __name__ == "__main__":
    main()
