RePrompt for Linux
==================

Press Ctrl+Alt+Enter in any prompt box (Claude Code in VS Code, ChatGPT or Claude in the browser, ...)
and your rough prompt is rewritten into a clear, well-specified one in about a second, then sent.

INSTALL (about 2 minutes)
  1. Get a free API key at https://console.groq.com/keys  (Create API Key)
  2. In a terminal, in this folder:

       ./install.sh

     It installs a few small tools if they're missing (it asks first), sets up the keyboard
     shortcuts for your desktop, and opens the settings window.
  3. In settings choose "groq", paste your key, click "Test connection".

USE
  Ctrl+Alt+Enter     enhance the prompt and send it
  Ctrl+Alt+E         enhance only (review it first)
  Ctrl+Alt+Z         undo: restore your original prompt
  Ctrl+Alt+Shift+S   settings

  Click into the prompt box first. In VS Code that's the Claude panel's input, not the code editor.
  "Enter mode" (plain Enter enhances & sends) is a browser-extension feature on Linux: a desktop
  shortcut on plain Enter would take over Enter in every app.
  Terminals aren't supported (RePrompt would have to press Ctrl+C there).

DESKTOPS
  Shortcuts are set up automatically on GNOME / Ubuntu, Cinnamon (Mint), MATE and XFCE.
  KDE Plasma, i3, Sway, Hyprland: run  reprompt shortcuts show  and add the lines it prints.

  X11: needs xdotool + xclip (installed by install.sh).
  Wayland: needs wl-clipboard + wtype (Sway, Hyprland, KDE) or ydotool (GNOME). On GNOME Wayland,
  install.sh offers to set up ydotool's service; log out and in once afterwards.
  On GNOME Wayland RePrompt can't see which app is focused, so never press the hotkeys in a terminal there.

COMMANDS
  reprompt doctor      check that everything is in place (and what to install if not)
  reprompt selftest    open a test window and run enhance / undo / send on it
  reprompt shortcuts   install | remove | show
  reprompt uninstall   remove the app (add --purge to delete settings and history too)

Settings, learned memory and history are stored in ~/.config/reprompt. There is no RePrompt server:
your prompt goes straight from your PC to the AI provider you chose, only when you press the hotkey.

LICENSE
  Free for personal and non-commercial use under the PolyForm Noncommercial License 1.0.0 (see LICENSE).
  Commercial use needs a license from the author: https://github.com/thisisnithin1811
