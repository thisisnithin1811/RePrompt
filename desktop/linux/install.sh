#!/usr/bin/env bash
# RePrompt for Linux installer.   Usage:  ./install.sh  [--yes] [--no-deps] [--no-shortcuts]
#   --yes           install missing system packages without asking (uses sudo)
#   --no-deps       don't install system packages
#   --no-shortcuts  don't register the keyboard shortcuts with your desktop
# Installs for the current user only: ~/.local/share/reprompt, ~/.local/bin/reprompt, an app-menu entry,
# and the Ctrl+Alt+Enter / E / Z / Shift+S shortcuts. Uninstall any time with:  reprompt uninstall
set -euo pipefail

YES=0; DEPS=1; SHORTCUTS=1
for a in "$@"; do
  case "$a" in
    --yes|-y) YES=1 ;;
    --no-deps) DEPS=0 ;;
    --no-shortcuts) SHORTCUTS=0 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "Unknown option: $a"; exit 2 ;;
  esac
done

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "$SRC/desktop/reprompt_linux.py" ] || SRC="$(cd "$SRC/../.." && pwd)"   # also works from a git checkout (desktop/linux/)
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/reprompt/app"
BIN="$HOME/.local/bin"

say() { printf '\033[1;35m✦\033[0m %s\n' "$*"; }
ask() {  # ask "question" -> 0 for yes
  [ "$YES" = 1 ] && return 0
  [ -t 0 ] || return 1
  read -r -p "$1 [Y/n] " r; [ -z "$r" ] || [[ "$r" =~ ^[Yy] ]]
}

command -v python3 >/dev/null || { echo "Python 3 is required. Install it with your package manager (e.g. sudo apt install python3)."; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || { echo "Python 3.8 or newer is required."; exit 1; }

# ---- 1. system tools (xdotool/xclip on X11, wl-clipboard + wtype/ydotool on Wayland, Tk for the settings window)
if [ "$DEPS" = 1 ]; then
  MISSING_CMD="$(cd "$SRC/desktop" && python3 - <<'EOF'
import linuxapi as x
need = x.missing_tools()
try:
    import tkinter  # noqa: F401
except ImportError:
    need.append("tkinter")
print(x.install_command(need) or ("MANUAL " + " ".join(need)) if need else "")
EOF
)"
  if [[ "$MISSING_CMD" == MANUAL* ]]; then
    say "Please install these with your package manager: ${MISSING_CMD#MANUAL }"
  elif [ -n "$MISSING_CMD" ]; then
    say "RePrompt needs a few small system tools:"
    echo "    $MISSING_CMD"
    if ask "Install them now?"; then eval "$MISSING_CMD"; else say "Skipped. Run that command later, then:  reprompt doctor"; fi
  fi
fi

# ---- 2. copy the app
say "Installing to $DEST"
rm -rf "$DEST"
mkdir -p "$DEST/desktop" "$DEST/research" "$DEST/extension" "$BIN" "$DATA/applications"
cp "$SRC"/desktop/{engine.py,linuxapi.py,reprompt_linux.py,settings_ui.py,reprompt.png} "$DEST/desktop/"
cp "$SRC"/research/{reprompt_core.py,llm.py} "$DEST/research/"
cp -r "$SRC/extension/prompts" "$DEST/extension/"

cat > "$BIN/reprompt" <<EOF
#!/bin/sh
exec python3 "$DEST/desktop/reprompt_linux.py" "\$@"
EOF
chmod +x "$BIN/reprompt"

cat > "$DATA/applications/reprompt.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RePrompt
Comment=Enhance prompts for Claude, ChatGPT and Claude Code with Ctrl+Alt+Enter
Exec=$BIN/reprompt settings
Icon=$DEST/desktop/reprompt.png
Terminal=false
Categories=Utility;Development;
Keywords=prompt;AI;Claude;ChatGPT;LLM;
EOF
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" 2>/dev/null || true

# ---- 3. Wayland on GNOME: synthetic keys need ydotool's daemon (wtype isn't supported by GNOME)
if [ "${XDG_SESSION_TYPE:-}" = wayland ] && [[ "${XDG_CURRENT_DESKTOP:-}" =~ GNOME|Unity|ubuntu|Pop|Budgie ]] && command -v ydotool >/dev/null; then
  if ! systemctl --user is-active --quiet reprompt-ydotoold 2>/dev/null && ! pgrep -x ydotoold >/dev/null; then
    say "GNOME on Wayland: RePrompt types keys with ydotool, which needs its background service and access to /dev/uinput."
    echo "    This adds a udev rule (group 'input' may use /dev/uinput), adds you to the 'input' group,"
    echo "    and starts ydotoold as a user service. Members of 'input' can read keyboard input, so only do this on your own PC."
    if ask "Set this up now (uses sudo)?"; then
      echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/80-reprompt-uinput.rules >/dev/null
      sudo modprobe uinput 2>/dev/null || true
      sudo udevadm control --reload-rules && sudo udevadm trigger --name-match=uinput || true
      sudo usermod -aG input "$USER"
      mkdir -p "$HOME/.config/systemd/user"
      cat > "$HOME/.config/systemd/user/reprompt-ydotoold.service" <<EOF
[Unit]
Description=ydotool daemon for RePrompt
[Service]
ExecStart=$(command -v ydotoold)
Restart=on-failure
[Install]
WantedBy=default.target
EOF
      systemctl --user daemon-reload && systemctl --user enable reprompt-ydotoold >/dev/null 2>&1 || true
      say "Done. Log out and back in once (for the 'input' group), then the hotkeys can type."
    fi
  fi
fi

# ---- 4. keyboard shortcuts
if [ "$SHORTCUTS" = 1 ]; then
  REPROMPT_LAUNCHER="$BIN/reprompt" "$BIN/reprompt" shortcuts install || true
fi

echo
say "RePrompt is installed."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "    Note: $BIN is not on your PATH yet; open a new terminal or use $BIN/reprompt";; esac
echo "    Next: add your free API key in the settings window (opening now), then press Ctrl+Alt+Enter in any prompt box."
echo "    Check your setup:  reprompt doctor      Uninstall:  reprompt uninstall"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && [ -z "${REPROMPT_NO_GUI:-}" ]; then
  (nohup "$BIN/reprompt" settings >/dev/null 2>&1 &)
fi
