<p align="center"><img src="extension/icons/icon128.png" width="72" alt="RePrompt logo"></p>
<h1 align="center">RePrompt</h1>
<p align="center"><b>Write the prompt you have. Send the prompt you need.</b><br>
Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> (or turn on <b>Enter mode</b> and just press <kbd>Enter</kbd>) and your rough prompt becomes a clear, well-specified one in about 1–2 seconds, right inside ChatGPT, Claude, Gemini, the Claude desktop app and Claude Code in VS Code. Works on <b>Windows, macOS and Linux</b>.</p>

<p align="center">
<a href="https://github.com/thisisnithin1811/RePrompt/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/thisisnithin1811/RePrompt?label=download"></a>
<a href="https://github.com/thisisnithin1811/RePrompt/actions/workflows/test.yml"><img alt="Tests" src="https://github.com/thisisnithin1811/RePrompt/actions/workflows/test.yml/badge.svg"></a>
<a href="LICENSE"><img alt="License: PolyForm Noncommercial 1.0.0" src="https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue"></a>
</p>

| You type | RePrompt sends (illustrative) |
|---|---|
| `write a python script to clean my csv data` | Write a Python script that reads a CSV file, cleans the data, and writes the result to a new CSV file. It should use `pandas`; remove rows with missing values, trim whitespace, standardize dates to ISO 8601 and convert numeric columns; accept input and output paths as command-line arguments; and include brief comments and a usage example. Provide the complete, runnable script. |

---

**Contents:** [Which download do I need?](#which-download-do-i-need) · [Quick start](#quick-start) · [Windows](#windows-app) · [macOS](#macos) · [Linux](#linux-app) · [How to use it](#how-to-use-it) · [Enter mode](#enter-mode-just-press-enter) · [Settings explained](#settings-explained) · [Privacy](#privacy) · [Troubleshooting](#troubleshooting) · [FAQ](#faq) · [License](#license)

## What it does, in one minute

You type a quick, rough prompt the way you normally would. Instead of pressing <kbd>Enter</kbd>, you press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd>. RePrompt then:

1. reads what you typed in the chat box,
2. asks a fast AI model (with **your own** API key) to rewrite it into a clear, complete prompt for the app you're in,
3. puts the improved prompt back in the box, and sends it.

All of that takes about a second. If you don't like the result, <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> brings your original back.

## Which download do I need?

RePrompt comes in two parts. The **browser extension** works in chat websites. The **desktop app** works in desktop programs such as the Claude app and VS Code. Install the one(s) that match where you type your prompts.

| Where you type prompts | Windows | macOS | Linux |
|---|---|---|---|
| ChatGPT, Claude.ai, Gemini, Perplexity, DeepSeek, Grok, Copilot… **in the browser** | ✅ Browser extension | ✅ Browser extension | ✅ Browser extension |
| **Claude Code in VS Code** (also Cursor, Windsurf) | ✅ Windows app | ❌ not yet ([use the browser](#macos)) | ✅ Linux app |
| **Claude desktop app** | ✅ Windows app | ❌ not yet | – (no official Linux app) |
| **ChatGPT desktop app** | ✅ Windows app | ❌ not yet | – (no official Linux app) |

The browser extension works in **Chrome, Edge, Brave** and other Chromium browsers (Arc, Opera, Vivaldi). Firefox and Safari aren't supported yet.

## Download

| What | For | Download |
|---|---|---|
| **Browser extension** | All chat websites, on Windows, macOS and Linux | [RePrompt-Extension.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Extension.zip) |
| **Windows app (.exe)** | Claude desktop app, Claude Code in VS Code, ChatGPT app, any Windows app | [RePrompt-Desktop-Windows.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Desktop-Windows.zip) |
| **Windows app (Python)** | The same app, for PCs where Windows blocks the .exe | [RePrompt-Desktop-Python.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Desktop-Python.zip) |
| **Linux app** | Claude Code in VS Code, ChatGPT / Claude in the browser, any Linux app (X11 or Wayland) | [RePrompt-Linux.tar.gz](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Linux.tar.gz) |
| **Illustrated guide** | A step-by-step install guide to open in your browser | [RePrompt-Guide.html](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Guide.html) |

All files are also on the [Releases page](https://github.com/thisisnithin1811/RePrompt/releases/latest).

## Quick start

### Step 1: Get a free API key (2 minutes)

RePrompt uses a fast AI model with **your own API key**. A ChatGPT Plus or Claude Pro subscription does **not** include an API key, so you need to create one. The free tiers below are enough for everyday use.

1. Go to **[console.groq.com/keys](https://console.groq.com/keys)** and sign in (a Google account works).
2. Click **Create API Key** and copy the key. It starts with `gsk_`.
3. Keep it handy: you'll paste it into RePrompt's settings in the next step.

<details><summary>Other providers you can use instead</summary>

| Provider | Cost | Where to get a key | Notes |
|---|---|---|---|
| **Groq** (recommended) | Free tier | [console.groq.com/keys](https://console.groq.com/keys) | Fastest: a rewrite takes about 0.5–1.5 s |
| Google Gemini | Free tier | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | |
| OpenAI | Paid | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | |
| Anthropic | Paid | [console.anthropic.com/settings/keys](https://console.anthropic.com/settings/keys) | |
| OpenRouter | Pay as you go | [openrouter.ai/keys](https://openrouter.ai/keys) | Access to many models with one key |
| Ollama | Free, runs on your PC | [ollama.com/download](https://ollama.com/download) | No key needed; fully offline, but slower |

</details>

Without a key RePrompt still works, but it can only add basic structure (the "offline boost"), not a real AI rewrite.

### Step 2: Install the browser extension (Windows, macOS and Linux)

1. Download **[RePrompt-Extension.zip](https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Extension.zip)** and unzip it into a folder you'll **keep**. Chrome loads the extension from this folder, so don't delete or move it later.
   - Windows: right-click the zip → **Extract All**, for example into `Documents\RePrompt-Extension`.
   - macOS: double-click the zip in Finder, then move the `RePrompt-Extension` folder into **Documents**.
   - Linux: `unzip RePrompt-Extension.zip -d ~/RePrompt`
2. Open the extensions page: type `chrome://extensions` in the address bar (`edge://extensions` in Edge, `brave://extensions` in Brave) and press Enter.
3. Turn on **Developer mode** (top-right in Chrome and Brave; on the left in Edge).
4. Click **Load unpacked** and select the unzipped **RePrompt-Extension** folder (the folder that contains `manifest.json`).
5. RePrompt's settings page opens. Choose **Groq**, paste your key, and click **Test connection**. You should see a green "Connected".
6. Open ChatGPT or Claude (reload the tab if it was already open), type a prompt, and press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd>. On a Mac that's <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Return</kbd>.

> **Why Developer mode?** RePrompt isn't on the Chrome Web Store yet, so it's installed from the folder. This is the normal way to install extensions from GitHub.

**Optional, but recommended:** pin the extension (puzzle-piece icon → pin ✦ RePrompt). Its popup lets you switch Enter mode on or off, change the enhancement level, or disable RePrompt on a site.

### Step 3: Install the desktop app (optional)

You only need this if you write prompts **outside the browser**, for example in the Claude desktop app or in Claude Code in VS Code. Jump to your system: [Windows](#windows-app) · [macOS](#macos) · [Linux](#linux-app).

## Windows app

**Option A: `.exe` (simplest).**
1. Download **RePrompt-Desktop-Windows.zip**, right-click it → **Extract All**, and open the folder.
2. Double-click **RePrompt.exe**. If Windows says *"Windows protected your PC"*, click **More info → Run anyway**. The app isn't code-signed yet, which is why Windows warns.
3. The RePrompt window opens. Choose **groq**, paste your key and click **Test connection**.
4. Tick **Start with Windows** so it's always ready.
5. Close the window. RePrompt keeps running in the background. Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd> (or open RePrompt.exe again) to bring the settings back.

**Option B: Python.** Use this if Windows says *"Smart App Control blocked this app"*. Smart App Control blocks all unsigned apps and offers no "Run anyway".
1. Install [Python 3.10 or newer](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** during setup.
2. Download **RePrompt-Desktop-Python.zip**. Right-click it → **Properties** → tick **Unblock** → **OK**. Then extract it.
3. Double-click `desktop\Start RePrompt.cmd`, then follow steps 3–5 of Option A.

**Using it in VS Code (Claude Code):** click into the **Claude panel's prompt box** first, not the code editor. If the code editor has focus, RePrompt sees a whole file instead of a prompt and does nothing, so it never touches your code.

**Browsers:** while the Windows app runs, <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> inside Chrome, Edge or Brave is passed to the browser extension, so the two never clash.

## macOS

**What works on a Mac today:** the **browser extension**, for ChatGPT, Claude.ai, Gemini and all other supported chat sites in Chrome, Edge, Brave or Arc. Install it as in [Step 2](#step-2-install-the-browser-extension-windows-macos-and-linux).

| On Windows / Linux | On a Mac |
|---|---|
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Return</kbd> |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>E</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>E</kbd> |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Z</kbd> |

It's the **Control** key (⌃), not Command (⌘). The extension shows Mac key names on a Mac. [Enter mode](#enter-mode-just-press-enter) also works on a Mac, so you can simply press <kbd>Return</kbd>.

**What doesn't work on a Mac yet:** there is no native Mac desktop app, so RePrompt can't run inside the Claude or ChatGPT **desktop apps** or the VS Code Claude panel on a Mac. Until it exists:
- Use **[claude.ai](https://claude.ai)** or **[chatgpt.com](https://chatgpt.com)** in the browser. It's the same Claude and ChatGPT, and the extension works there.
- For Claude Code, write your request in claude.ai first, enhance it with RePrompt, then paste it into Claude Code.

A native Mac app is on the [roadmap](#roadmap).

## Linux app

```bash
curl -LO https://github.com/thisisnithin1811/RePrompt/releases/latest/download/RePrompt-Linux.tar.gz
tar -xzf RePrompt-Linux.tar.gz && cd RePrompt-Linux && ./install.sh
```

The installer:
1. asks before installing a few small system tools: `xdotool` + `xclip` on X11, or `wl-clipboard` + `wtype` / `ydotool` on Wayland, plus Tk for the settings window;
2. installs RePrompt for your user only (`~/.local/share/reprompt`, a `reprompt` command in `~/.local/bin`, and an app-menu entry);
3. registers the keyboard shortcuts with your desktop;
4. opens the settings window. Choose **groq**, paste your key and click **Test connection**.

| Your desktop | Keyboard shortcuts |
|---|---|
| GNOME / Ubuntu, Pop!\_OS, Cinnamon (Mint), MATE, XFCE | Set up automatically |
| KDE Plasma, i3, Sway, Hyprland | Run `reprompt shortcuts show` and add the lines it prints (KDE: System Settings → Keyboard → Shortcuts → Add New → Command) |

- **GNOME on Wayland** (Ubuntu's default session) needs `ydotool` to type. The installer offers to set up its service; log out and back in once afterwards.
- On GNOME Wayland RePrompt can't see which app is focused, so don't press the shortcuts in a terminal there.

| Command | What it does |
|---|---|
| `reprompt settings` | Open the settings window (or press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd>) |
| `reprompt doctor` | Check the setup and print what's missing |
| `reprompt selftest` | Open a test window and run enhance, undo and send in it |
| `reprompt shortcuts install` / `remove` / `show` | Manage the keyboard shortcuts |
| `reprompt uninstall` | Remove the app (add `--purge` to also delete your settings and history) |

## How to use it

| Windows / Linux | Mac (browser) | What happens |
|---|---|---|
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Return</kbd> | Enhance the prompt, then send it |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>E</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>E</kbd> | Enhance only, so you can read or edit it before sending |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> | <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Z</kbd> | Undo: bring back your original prompt |
| <kbd>Enter</kbd> | <kbd>Return</kbd> | Enhance and send, **only if [Enter mode](#enter-mode-just-press-enter) is on** |
| ✦ **Enhance** button | ✦ **Enhance** button | In the browser, above the chat box. <kbd>Shift</kbd>+click also sends |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd> | – | Desktop app: open settings |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd> | – | Windows app: quit |

Good to know:
- **Short replies** like "thanks", "ok" or "yes" are sent unchanged; there's nothing to improve.
- **Your code and pasted text are never changed.** Code blocks and long pasted text are set aside and put back exactly as they were.
- **If the AI call fails** (no internet, wrong key), you still get the offline boost, and nothing is lost.

## Enter mode: just press Enter

Turn on **Enter mode** and you don't need a shortcut at all: pressing <kbd>Enter</kbd> in the chat box rewrites your prompt first, then sends it.

**How to turn it on**
- **Browser extension:** click the ✦ RePrompt icon in the toolbar and switch on **Enter key enhances & sends**. The same switch is in the settings page under *Behaviour*. It takes effect immediately, with no reload.
- **Windows app:** open settings (<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd>), tick **Enter key enhances & sends**, and click **Save**.

**How it behaves**
- <kbd>Shift</kbd>+<kbd>Enter</kbd> still adds a new line, as usual.
- Pressing <kbd>Enter</kbd> on an empty box, or while a suggestion menu (for example @-mentions or / commands) is open, works as normal.
- Pressing <kbd>Enter</kbd> again while RePrompt is still working doesn't send your unenhanced prompt as well.
- To send one message **without** enhancing it, click the site's own send button, or switch Enter mode off in the popup.

**Where it works**

| | Enter mode |
|---|---|
| Browser extension (all chat sites, Windows / macOS / Linux) | ✅ The main chat box only (not boxes for editing earlier messages) |
| Windows app: Claude desktop app, ChatGPT desktop app | ✅ |
| Windows app: VS Code / Claude Code | ❌ Use <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd>. From outside VS Code, RePrompt can't tell the Claude panel from the code editor, and Enter in the code editor must keep adding new lines. |
| Linux app | ❌ Linux desktops can only bind a key for every app at once, and taking over Enter everywhere would break typing. Use <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Enter</kbd> (Enter mode in the browser extension works on Linux). |

Enter mode is **off by default**.

## Settings explained

| Setting | What it does |
|---|---|
| **Provider / API key / Model** | Which AI rewrites your prompts. *Test connection* checks the key; *Load models* lists the models your key can use. If a provider retires a model, RePrompt switches to a current one automatically. |
| **Enhancement level** | **Light:** small fixes, close to your original length. **Balanced** (default): adds the context, constraints and output format that clearly help. **Detailed:** a fully specified prompt with role, requirements, edge cases and quality criteria. |
| **Ctrl+Alt+Enter also sends** | Off: the shortcut only rewrites, and you press Enter yourself. |
| **Enter key enhances & sends** | [Enter mode](#enter-mode-just-press-enter). |
| **Show ✦ Enhance button** (browser) | Shows or hides the floating button above the chat box. |
| **Use on-screen conversation as context** (browser) | Lets the rewrite take the last few messages into account, so "make it shorter" is understood. |
| **About me** | A line or two about you, for example *"PhD student in NLP; I use PyTorch; I like concise answers with code."* Every rewrite is tailored to it. |
| **Learn from my prompts / Learned memory** | RePrompt keeps a short profile of your recurring topics and preferences, built from your prompts. It's stored on your computer, and you can read, edit or clear it at any time. |
| **Disabled sites** (browser) | Sites where RePrompt should do nothing. The popup's *Disable on this site* does the same for the current site. |
| **Playground** (browser settings page) | Try a prompt and compare before and after for Claude, ChatGPT, Gemini and more, without sending anything. |

## Why it works better than a generic "improve my prompt" button

- **It adapts to the target model.** Claude gets XML-structured prompts with explicit scope and the reason behind each constraint. ChatGPT gets Markdown sections with non-conflicting instructions and stated priorities. **Claude Code** in VS Code gets coding-agent instructions: goal, files, constraints, how to verify, and a plan before big changes. Reasoning ("Thinking") models get goal-focused prompts without step-by-step scaffolding.
- **It learns your context.** It uses your *About me*, the learned profile, your recent prompts, and the conversation on screen. In VS Code it also uses the project and the open file. So "set up auth for my app" is rewritten for *your* app.
- **It is intent-aware.** It detects coding, writing, analysis, learning, research, math, planning, brainstorming and image prompts, and applies the matching expert checklist.
- **It is fast and never blocks you.** A typical rewrite takes about 0.8 s on Groq. If the AI call fails, the offline boost is used instead.

## Privacy

- **There is no RePrompt server.** Your prompt goes directly from your computer to the AI provider you chose, with your key, and only when you press the shortcut, press Enter in Enter mode, or click ✦.
- **Everything stays on your computer:** your key, *About me*, learned memory and your last 40 prompts. They're kept in the browser's extension storage, in `%APPDATA%\RePrompt` (Windows app) or in `~/.config/reprompt` (Linux app). *Clear memory & history* in settings deletes them.
- The browser extension only runs on the AI chat sites listed in its [manifest](extension/manifest.json).
- The Windows app reads the prompt box by selecting and copying its text, then restores your clipboard afterwards. In Enter mode it watches only the Enter key, and only acts on it in the Claude and ChatGPT desktop apps.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Offline boost applied" | No key is set, or the provider was unreachable. Open settings and click **Test connection**. |
| "Model … does not exist" | The provider retired the model. Click **Test connection** and RePrompt switches to a current model automatically. |
| Nothing happens in the browser | Reload the chat page once after installing or updating the extension, and click into the chat box before pressing the keys. |
| "RePrompt error: Extension context invalidated" | RePrompt was updated while the chat tab was open. Press **F5** to reload the tab. From v1.2.1 on, updates reload RePrompt into open chat tabs automatically. |
| Enter mode does nothing | Make sure the switch is on in the ✦ popup, and that you're in the site's **main** chat box. In the Windows app, Enter mode works only in the Claude and ChatGPT desktop apps. |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd> types special characters | Your keyboard layout uses it as AltGr. Use the ✦ button or Enter mode instead. |
| Mac: <kbd>Control</kbd>+<kbd>Option</kbd> keys do nothing | Use **Control** (⌃), not Command (⌘). If VoiceOver is on, it uses Control+Option itself; use the ✦ button or Enter mode instead. |
| Windows: "Windows protected your PC" | Click **More info → Run anyway**. If there's no "Run anyway" (Smart App Control), use the Python version. |
| Windows: the app "isn't opening" | It's probably already running in the background. Opening it again brings its window to the front. |
| Windows: "hotkeys are used by another app" | Another program already uses the same shortcut. Close that program, or use the browser extension. |
| Linux: the shortcut does nothing | Run `reprompt doctor`. It lists missing tools and shows whether the shortcuts are registered. |
| Linux browser: the extension's shortcut stopped working | The desktop shortcut takes Ctrl+Alt+Enter first. The Linux app then rewrites the prompt itself, choosing the Claude or ChatGPT style from the tab title. The ✦ button and Enter mode still use the extension. |
| The desktop app does nothing in a terminal | Terminals aren't supported. Use the Claude panel in VS Code or the Claude desktop app. |

## FAQ

**Is it free?** RePrompt is free for personal and other non-commercial use (see [License](#license)). With Groq's or Gemini's free tier, the AI calls are free too.

**Does it work with my ChatGPT Plus / Claude Pro subscription?** It works *alongside* it. The chat itself still uses your subscription; RePrompt only needs a separate (free) API key for the quick rewrite.

**Does it slow me down?** A rewrite takes about a second on Groq. Short replies are sent instantly and unchanged.

**Firefox or Safari?** Not yet. The extension runs on Chrome, Edge, Brave and other Chromium browsers.

**Can I see what it changed?** Use <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>E</kbd> (enhance only) to read the result before sending, <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Z</kbd> to undo, or the Playground on the settings page. The settings page also lists your recent enhancements.

**Can I use it at work?** Using RePrompt for your company's work is commercial use, which needs a commercial license. See [License](#license).

---

## For developers

No build step is needed: the extension is plain JavaScript (Manifest V3), and the desktop apps use only the Python standard library.

```
extension/                 Chrome/Edge MV3 extension
  prompts/system.md        the rewriting instructions (single source of truth, shared by all parts)
  prompts/config.json      model styles, intent rules, levels, memory prompts
  src/core.js              intent detection, code-block protection, message building, output cleanup
  src/providers.js         Groq / OpenAI / Anthropic / Gemini / OpenRouter / Ollama + model auto-switch
  src/background.js        enhancement pipeline, memory learning, history
  src/content.js           hotkeys, Enter mode, ✦ button, site adapters, editor injection, auto-send, undo
desktop/                   desktop apps (Windows and Linux)
  reprompt_desktop.py      Windows: global hotkeys, Enter mode, copy → enhance → paste loop, overlay, --selftest
  engine.py                settings, app detection (Claude / VS Code / ChatGPT), enhancement, memory
  winapi.py                ctypes: clipboard, SendInput, RegisterHotKey, keyboard hook, foreground app
  settings_ui.py           settings window (shared by Windows and Linux)
  reprompt_linux.py        Linux: commands bound to desktop shortcuts, shortcut setup, doctor, selftest
  linuxapi.py              Linux: clipboard + keys (xdotool/xclip, wl-clipboard/wtype/ydotool), focused window
  linux/install.sh         Linux installer
research/                  A/B benchmark: same model with vs without RePrompt
tools/                     packaging, icons, JS↔Python parity check
```

```bash
cd extension && node --test tests/core.test.mjs && cd ..   # extension unit tests
node extension/tests/enter_mode.e2e.mjs                     # extension in headless Chrome: Enter mode + hotkeys
python tools/check_parity.py                                # JS and Python build identical prompts
python -m unittest discover -s desktop/tests                # desktop app tests
python desktop/reprompt_desktop.py --selftest               # live end-to-end test of the Windows app
python3 desktop/reprompt_linux.py selftest                  # live end-to-end test of the Linux app
```

To change how prompts are rewritten, edit `extension/prompts/system.md` or `config.json`, reload, and measure the effect with the benchmark.

If a chat site changes its HTML and stops working, update its selectors in the `ADAPTERS` list at the top of `extension/src/content.js`.

**Releasing:** bump `version` in `extension/manifest.json`, push, then publish a GitHub Release (for example `v1.2.0`). The [release workflow](.github/workflows/release.yml) runs the tests, builds `RePrompt.exe`, the zips and the Linux tarball on a clean Windows machine, and attaches them to the release.

**Contributing:** contributions are welcome. By opening a pull request you agree that your contribution may be distributed under this project's license and under any commercial license the author offers.

## Research

[`research/`](research/README.md) measures whether the **same model** gives better answers with RePrompt. A judge from a different model family compares answers to the raw prompt and to the RePrompt prompt against the *original* request, in both orders. The report gives the win rate with a bootstrap CI, a sign test, per-category results, rubric scores, latency, and a blinded CSV for human evaluation. Related work: [Black-Box Prompt Optimization (Cheng et al., ACL 2024)](https://arxiv.org/abs/2311.04155).

## Roadmap

Native macOS app (Claude desktop, VS Code) · Chrome Web Store listing · code-signed `.exe` · Firefox version · GNOME-Wayland typing without ydotool (RemoteDesktop portal) · streaming the rewrite into the box · side-by-side diff view · Claude Code CLI hook · configurable shortcuts.

## License

Copyright © 2026 Vadla Nithin Narasimha. RePrompt is **source-available** under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**.

In plain words (the [LICENSE](LICENSE) file is what legally applies):

| ✅ You may | ❌ You may not, without a commercial license from the author |
|---|---|
| Install and use RePrompt for personal, hobby, study or research purposes | Sell RePrompt, or a modified version of it |
| Use it at a school, university, charity, public research organization or government institution | Include it, or code taken from it, in a paid product, app, extension, service or marketplace listing |
| Read the code, change it for yourself, and share it non-commercially, as long as you include the license and the `Required Notice` line | Use it for work done for a company |
| | Remove the copyright notice or the license |

**Commercial license:** to use RePrompt commercially (in a company, a product or a paid service), contact the author through [github.com/thisisnithin1811](https://github.com/thisisnithin1811).

**Name and logo:** the license covers the code only. It gives no right to use the RePrompt name or logo for another product.

**Earlier versions:** code published before version **1.2.0** (including the v1.0.0 release) was under the MIT License, and copies obtained under MIT keep those terms. Version **1.2.0** and everything after it is under PolyForm Noncommercial 1.0.0.

RePrompt is an independent project. It is not affiliated with, endorsed by or sponsored by OpenAI, Anthropic, Google, Microsoft or any other company named here. ChatGPT, Claude, Gemini and the other product names are trademarks of their owners, used only to describe what RePrompt works with.
