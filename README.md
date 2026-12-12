<p align="center"><img src="extension/icons/icon128.png" width="72" alt="RePrompt logo"></p>
<h1 align="center">RePrompt</h1>
<p align="center"><b>Write the prompt you have. Send the prompt you need.</b><br>
Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> and your rough prompt becomes a clear, well-specified one in about 1–2 seconds, right inside ChatGPT, Claude, Gemini, the Claude desktop app, and Claude Code in VS Code, on Windows and Linux.</p>

<p align="center">
<a href="https://github.com/thisisnithin1811/RePrompt/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/thisisnithin1811/RePrompt?label=download"></a>
<a href="https://github.com/thisisnithin1811/RePrompt/actions/workflows/test.yml"><img alt="Tests" src="https://github.com/thisisnithin1811/RePrompt/actions/workflows/test.yml/badge.svg"></a>
<a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>

| You type | RePrompt sends (illustrative) |
|---|---|
| `write a python script to clean my csv data` | Write a Python script that reads a CSV file, cleans the data, and writes the result to a new CSV file. It should use `pandas`; remove rows with missing values, trim whitespace, standardize dates to ISO 8601 and convert numeric columns; accept input and output paths as command-line arguments; and include brief comments and a usage example. Provide the complete, runnable script. |

---

## Download

| What | For | Download |
|---|---|---|
| **Browser extension** | ChatGPT, Claude.ai, Gemini, Perplexity, DeepSeek, Grok, Copilot… in Chrome, Edge or Brave | [RePrompt-Extension.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Extension.zip) |
| **PC app (.exe)** | Claude desktop app, Claude Code in VS Code, ChatGPT app, any Windows app | [RePrompt-Desktop-Windows.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Desktop-Windows.zip) |
| **PC app (Python)** | Same app, for PCs where Windows blocks the .exe | [RePrompt-Desktop-Python.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Desktop-Python.zip) |
| **Linux app** | Claude Code in VS Code, ChatGPT / Claude in the browser, any Linux app (X11 or Wayland) | [RePrompt-Linux.tar.gz](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Linux.tar.gz) |
| **Illustrated guide** | Step-by-step install guide (open in a browser) | [RePrompt-Guide.html](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Guide.html) |

All files are also on the [Releases page](https://github.com/thisisnithin1811/RePrompt/releases/latest).

## Quick start (5 minutes)

### 1. Get a free API key
RePrompt calls a fast AI model with **your own key**; a ChatGPT or Claude subscription doesn't include one.
Go to **[console.groq.com/keys](https://console.groq.com/keys)**, sign in, and click **Create API Key**. The free tier is enough.
Gemini, OpenAI, Anthropic, OpenRouter, or a local Ollama model also work.

### 2. Install the browser extension
1. Download **RePrompt-Extension.zip** and unzip it to a folder you'll keep, for example `Documents\RePrompt-Extension`.
2. Open `chrome://extensions` (or `edge://extensions` / `brave://extensions`) and turn on **Developer mode**.
3. Click **Load unpacked** and select the unzipped `RePrompt-Extension` folder.
4. In the settings page that opens, choose **Groq**, paste your key, and click **Test connection**.
5. Open ChatGPT or Claude, type a prompt, and press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd>.

> The extension isn't on the Chrome Web Store yet, which is why it needs Developer mode. That's normal for extensions installed from GitHub.

### 3. Install the PC app (Windows)
**Option A: `.exe`.** Download **RePrompt-Desktop-Windows.zip**, unzip it, and run **RePrompt.exe**. If Windows says *“Windows protected your PC”*, click **More info → Run anyway**. The app isn't code-signed yet.

**Option B: Python.** Use this if Windows says *“Smart App Control blocked this app”*, which allows no “Run anyway”.
1. Install [Python 3.10+](https://www.python.org/downloads/) and tick “Add python.exe to PATH”.
2. Download **RePrompt-Desktop-Python.zip**. Right-click it → **Properties** → tick **Unblock** → OK, then unzip it.
3. Double-click `desktop\Start RePrompt.cmd`.

In both options the RePrompt window opens. Choose **groq**, paste your key, click **Test connection**, and tick **Start with Windows**. You can close the window; RePrompt keeps running in the background.

### 4. Install the Linux app
```bash
curl -LO https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Linux.tar.gz
tar -xzf RePrompt-Linux.tar.gz && cd RePrompt-Linux && ./install.sh
```
The installer asks before installing a few small tools (`xdotool` + `xclip` on X11; `wl-clipboard` + `wtype`/`ydotool` on Wayland). It then sets up the keyboard shortcuts and opens the settings window, where you paste your key and click **Test connection**.
- Shortcuts are set up automatically on **GNOME/Ubuntu, Cinnamon (Mint), MATE and XFCE**. On KDE, i3, Sway or Hyprland, run `reprompt shortcuts show` and add the lines it prints.
- **GNOME on Wayland** (Ubuntu's default) needs `ydotool` to type. The installer offers to set up its service; log out and back in once afterwards.
- `reprompt doctor` checks your setup, `reprompt selftest` runs a live test, and `reprompt uninstall` removes it.

## How to use it

| Keys | Action |
|---|---|
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> | Enhance the prompt and send it |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>E</kbd> | Enhance only, so you can review it first |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> | Undo: restore your original prompt |
| ✦ **Enhance** button | Browser: appears above the chat box (<kbd>Shift</kbd>+click also sends) |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd> / <kbd>Q</kbd> | PC app: settings / quit (Linux: settings only, nothing to quit) |

PC app tip: click into the **prompt box** first. In VS Code that's the Claude panel's input, not the code editor. RePrompt refuses to touch text that looks like a whole file.

## Why it works better than a generic “improve my prompt” button

- **It adapts to the target model.** Claude gets XML-structured prompts with explicit scope and the reason behind each constraint. ChatGPT gets Markdown sections with non-conflicting instructions and stated priorities. **Claude Code** in VS Code gets coding-agent instructions: goal, files, constraints, how to verify, and a plan before big changes. Reasoning/“Thinking” models get goal-focused prompts without step-by-step scaffolding.
- **It learns your context.** It uses your *About me*, a short profile it learns from your prompts (stored locally and editable), your recent prompts, and the conversation on screen. In VS Code it also uses the project and open file. So “set up auth for my app” is rewritten for *your* app.
- **It is intent-aware.** It detects coding, writing, analysis, learning, research, math, planning, brainstorming and image prompts, and applies the matching expert checklist.
- **It never alters your code or data.** Code blocks and long pasted text are set aside and put back exactly as they were.
- **It is fast and never blocks you.** A typical rewrite takes about 0.8 s on Groq. Short replies like “thanks” are sent unchanged. If the AI call fails, an offline rule-based boost is used. If a provider retires a model, RePrompt switches to the best available one automatically.
- **It is private.** There is no RePrompt server. Prompts go directly from your computer to the provider you chose, and only when you press the hotkey. Keys, memory and history stay on your machine (browser storage, `%APPDATA%\RePrompt` on Windows, `~/.config/reprompt` on Linux).

## Troubleshooting

| Problem | Fix |
|---|---|
| “Offline boost applied” | No key, or the provider was unreachable. Check it with **Test connection**. |
| “Model … does not exist” | The provider retired the model. Click **Test connection** and RePrompt switches automatically. |
| Nothing happens in the browser | Reload the chat page once after installing, and click into the chat box first. |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd> types special characters | Your keyboard uses it as AltGr. Use the ✦ button. |
| PC app “isn't opening” | It may already be running in the background. Opening it again brings its window to the front. |
| Linux: hotkey does nothing | Run `reprompt doctor`. It lists missing tools and shows whether the shortcuts are registered. |
| Linux browser: the extension's hotkey stopped working | The desktop shortcut takes Ctrl+Alt+Enter first. The Linux app then rewrites the prompt itself, with the Claude/ChatGPT style taken from the tab title. The extension's ✦ button still works. |
| PC app does nothing in a terminal | Terminals aren't supported. Use the Claude panel in VS Code or the Claude app. |

---

## For developers

No build step is needed: the extension is plain JavaScript (Manifest V3), and the PC app uses only the Python standard library.

```
extension/                 Chrome/Edge MV3 extension
  prompts/system.md        the rewriting instructions (single source of truth, shared by all parts)
  prompts/config.json      model styles, intent rules, levels, memory prompts
  src/core.js              intent detection, code-block protection, message building, output cleanup
  src/providers.js         Groq / OpenAI / Anthropic / Gemini / OpenRouter / Ollama + model auto-switch
  src/background.js        enhancement pipeline, memory learning, history
  src/content.js           hotkeys, ✦ button, site adapters, editor injection, auto-send, undo
desktop/                   PC apps (Windows and Linux)
  reprompt_desktop.py      global hotkeys, copy → enhance → paste loop, overlay, settings, --selftest
  engine.py                settings, app detection (Claude / VS Code / ChatGPT), enhancement, memory
  winapi.py                ctypes: clipboard, SendInput, RegisterHotKey, foreground app
  settings_ui.py           settings window (shared by Windows and Linux)
  reprompt_linux.py        Linux app: commands bound to desktop shortcuts, shortcut setup, doctor, selftest
  linuxapi.py              Linux: clipboard + keys (xdotool/xclip, wl-clipboard/wtype/ydotool), focused window
  linux/install.sh         Linux installer
research/                  A/B benchmark: same model with vs without RePrompt
tools/                     packaging, icons, JS↔Python parity check
```

```bash
cd extension && node --test tests/core.test.mjs && cd ..   # extension unit tests
python tools/check_parity.py                                # JS and Python build identical prompts
python -m unittest discover -s desktop/tests                # PC app tests
python desktop/reprompt_desktop.py --selftest               # live end-to-end test of the Windows app
python3 desktop/reprompt_linux.py selftest                 # live end-to-end test of the Linux app
```

To change how prompts are rewritten, edit `extension/prompts/system.md` or `config.json`, reload, and measure the effect with the benchmark.

If a chat site changes its HTML and stops working, update its selectors in the `ADAPTERS` list at the top of `extension/src/content.js`.

**Releasing:** bump `version` in `extension/manifest.json`, push, then publish a GitHub Release (e.g. `v1.0.1`). The [release workflow](.github/workflows/release.yml) runs the tests, builds `RePrompt.exe`, the zips and the Linux tarball on a clean Windows machine, and attaches them to the release.

## Research

[`research/`](research/README.md) measures whether the **same model** gives better answers with RePrompt. A judge from a different model family compares answers to the raw prompt and to the RePrompt prompt against the *original* request, in both orders. The report gives the win rate with a bootstrap CI, a sign test, per-category results, rubric scores, latency, and a blinded CSV for human evaluation. Related work: [Black-Box Prompt Optimization (Cheng et al., ACL 2024)](https://arxiv.org/abs/2311.04155).

## Roadmap

Chrome Web Store listing · code-signed `.exe` · macOS app · GNOME-Wayland typing without ydotool (RemoteDesktop portal) · streaming the rewrite into the box · side-by-side diff view · Claude Code CLI hook · configurable shortcuts.

## License

[MIT](LICENSE)
