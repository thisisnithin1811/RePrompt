// RePrompt content script: hotkeys, floating button, reading/writing chat inputs, auto-send.
(() => {
  // When the extension is updated or reloaded, a copy already running in an open tab loses its connection
  // to the extension ("Extension context invalidated"). The background script then injects a fresh copy;
  // the old one must step aside instead of grabbing keys it can no longer act on.
  const alive = () => {
    try {
      return !!chrome.runtime?.id;
    } catch {
      return false;
    }
  };
  if (window.__repromptAlive?.()) return; // a working copy is already running in this page
  window.__repromptAlive = alive;
  document.dispatchEvent(new CustomEvent('reprompt:takeover')); // tells a stale copy (if any) to remove itself
  const RELOAD_MSG = 'RePrompt was updated. Reload this page (F5) to keep using it.';

  // ---------- Site adapters (selectors are tried in order; generic fallbacks always apply) ----------
  const ADAPTERS = [
    {
      host: /chatgpt\.com|chat\.openai\.com/,
      input: ['#prompt-textarea', 'div.ProseMirror[contenteditable="true"]', 'textarea'],
      send: ['button[data-testid="send-button"]', '#composer-submit-button', 'button[data-testid="composer-submit-button"]', 'button[aria-label*="Send" i]'],
      messages: '[data-message-author-role]',
      model: ['button[data-testid="model-switcher-dropdown-button"]'],
    },
    {
      host: /claude\.ai/,
      input: ['[data-testid="chat-input"]', 'div.ProseMirror[contenteditable="true"]', '[contenteditable="true"]'],
      send: ['button[aria-label="Send message"]', 'button[aria-label*="Send" i]', 'fieldset button[type="submit"]'],
      messages: '[data-testid="user-message"], .font-claude-response, .font-claude-message',
      model: ['[data-testid="model-selector-dropdown"]'],
    },
    {
      host: /gemini\.google\.com/,
      input: ['rich-textarea .ql-editor[contenteditable="true"]', '.ql-editor[contenteditable="true"]'],
      send: ['button.send-button', 'button[aria-label*="Send" i]'],
      messages: 'user-query, message-content',
      model: ['[data-test-id="bard-mode-menu-button"]', 'bard-mode-switcher button'],
    },
    {
      host: /perplexity\.ai/,
      input: ['#ask-input', 'div[contenteditable="true"][role="textbox"]', 'textarea'],
      send: ['button[aria-label="Submit"]', 'button[data-testid="submit-button"]'],
      messages: '[class*="prose"]',
      model: [],
    },
    {
      host: /chat\.deepseek\.com/,
      input: ['textarea#chat-input', 'textarea'],
      send: ['div[role="button"][aria-disabled="false"]:last-of-type'],
      messages: '.ds-markdown, [class*="fbb737a4"]',
      model: [],
      reasoningToggle: /deepthink|r1/i,
    },
  ];
  const GENERIC = { input: ['textarea', '[contenteditable="true"][role="textbox"]', '[contenteditable="true"]'], send: [], messages: null, model: [] };
  const adapter = ADAPTERS.find((a) => a.host.test(location.hostname)) || GENERIC;

  let settings = { enabled: true, showButton: true, autoSend: true, enterToEnhance: false, disabledSites: [] };
  const undo = new WeakMap(); // element -> original text
  let busy = false;
  let activeInput = null;

  chrome.storage.local.get(['enabled', 'showButton', 'autoSend', 'enterToEnhance', 'disabledSites']).then((s) => {
    settings = { ...settings, ...s };
    refreshButton();
  });
  chrome.storage.onChanged.addListener((changes) => {
    for (const [k, v] of Object.entries(changes)) if (k in settings) settings[k] = v.newValue;
    refreshButton();
  });
  // Key names as printed on the keyboard: Ctrl+Option on a Mac, Ctrl+Alt elsewhere.
  const MOD = /mac/i.test(navigator.userAgentData?.platform || navigator.platform || '') ? 'Ctrl+Option' : 'Ctrl+Alt';
  const siteEnabled = () => settings.enabled !== false && !(settings.disabledSites || []).includes(location.hostname);

  // ---------- DOM helpers ----------
  const visible = (el) => {
    if (!el || !el.isConnected) return false;
    const r = el.getBoundingClientRect();
    return r.width > 20 && r.height > 10 && getComputedStyle(el).visibility !== 'hidden';
  };
  const isEditable = (el) =>
    !!el && (el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && /^(text|search)$/i.test(el.type)) || el.isContentEditable);

  function editableRoot(el) {
    if (!el) return null;
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') return el;
    let cur = el;
    while (cur.parentElement && cur.parentElement.isContentEditable) cur = cur.parentElement;
    return cur.isContentEditable ? cur : null;
  }

  function findInput() {
    const focused = editableRoot(document.activeElement);
    if (focused && isEditable(focused) && visible(focused)) return focused;
    if (activeInput && activeInput.isConnected && visible(activeInput)) return activeInput;
    return mainInput();
  }

  // The site's main chat box (not, say, the box for editing an earlier message).
  function mainInput() {
    for (const sel of [...adapter.input, ...GENERIC.input]) {
      const els = [...document.querySelectorAll(sel)].filter(visible);
      if (els.length) return els.sort((a, b) => area(b) - area(a))[0];
    }
    return null;
  }
  const area = (el) => {
    const r = el.getBoundingClientRect();
    return r.width * r.height;
  };

  const getText = (el) => (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT' ? el.value : el.innerText).replace(/ /g, ' ');
  const norm = (s) => s.replace(/\s+/g, ' ').trim();

  async function setText(el, text) {
    el.focus();
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
      const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, text);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      el.setSelectionRange(text.length, text.length);
      return;
    }
    const ok = () => norm(getText(el)) === norm(text);
    // 1) Synthetic paste: handled natively by ProseMirror (ChatGPT, Claude), Lexical (Perplexity), Quill (Gemini).
    selectAll(el);
    const dt = new DataTransfer();
    dt.setData('text/plain', text);
    el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
    await tick(30);
    if (ok()) return;
    // 2) execCommand insertText (fires beforeinput/input that editors understand)
    selectAll(el);
    document.execCommand('insertText', false, text);
    await tick(30);
    if (ok()) return;
    // 3) Last resort: rebuild paragraphs manually
    el.innerHTML = '';
    for (const line of text.split('\n')) {
      const p = document.createElement('p');
      if (line) p.textContent = line;
      else p.appendChild(document.createElement('br'));
      el.appendChild(p);
    }
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
  }

  function selectAll(el) {
    const range = document.createRange();
    range.selectNodeContents(el);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }
  const tick = (ms) => new Promise((r) => setTimeout(r, ms));

  function findSendButton(input) {
    for (const sel of adapter.send) {
      const b = [...document.querySelectorAll(sel)].filter(visible).pop();
      if (b) return b;
    }
    // Generic: nearest visible button labelled send/submit, walking up from the input
    let scope = input;
    for (let i = 0; i < 6 && scope; i++, scope = scope.parentElement) {
      const b = [...scope.querySelectorAll('button, [role="button"]')].find(
        (x) => visible(x) && /send|submit|ask/i.test(`${x.getAttribute('aria-label') || ''} ${x.getAttribute('data-testid') || ''} ${x.title || ''}`),
      );
      if (b) return b;
    }
    return null;
  }

  async function submit(input) {
    for (let i = 0; i < 20; i++) {
      // wait for the site's state to register the new text (up to ~1s)
      const b = findSendButton(input);
      if (b && !b.disabled && b.getAttribute('aria-disabled') !== 'true') {
        b.click();
        return true;
      }
      await tick(50);
    }
    input.focus();
    const opts = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true };
    input.dispatchEvent(new KeyboardEvent('keydown', opts));
    input.dispatchEvent(new KeyboardEvent('keypress', opts));
    input.dispatchEvent(new KeyboardEvent('keyup', opts));
    return true;
  }

  function pageContext(input) {
    if (!adapter.messages) return '';
    try {
      const nodes = [...document.querySelectorAll(adapter.messages)].filter((n) => !n.contains(input));
      return nodes
        .slice(-4)
        .map((n) => n.innerText.trim())
        .filter(Boolean)
        .join('\n---\n')
        .slice(-1500);
    } catch {
      return '';
    }
  }

  function modelLabel() {
    let label = '';
    for (const sel of adapter.model) {
      const el = document.querySelector(sel);
      if (el) {
        label = el.innerText.trim().slice(0, 60);
        break;
      }
    }
    if (adapter.reasoningToggle) {
      const on = [...document.querySelectorAll('[role="button"], button')].find(
        (b) => adapter.reasoningToggle.test(b.innerText) && /active|selected|true/i.test(`${b.className} ${b.getAttribute('aria-pressed')}`),
      );
      if (on) label = `${label} R1 reasoning`.trim();
    }
    return label;
  }

  // ---------- Core action ----------
  async function run({ send }) {
    if (busy || !siteEnabled()) return;
    const input = findInput();
    if (!input) return toast('RePrompt: click into the chat box first', 'warn');
    const original = getText(input).trim();
    if (!original) return toast(`Type a prompt first, then press ${MOD}+Enter`, 'warn');

    busy = true;
    input.classList.add('reprompt-busy');
    btn.classList.add('busy');
    toast('Enhancing…', 'info', 0);
    try {
      const res = await chrome.runtime.sendMessage({
        type: 'enhance',
        payload: { prompt: original, host: location.hostname, modelLabel: modelLabel(), pageContext: pageContext(input) },
      });
      if (!res?.ok) throw new Error(res?.error || 'Extension error');
      const { enhanced, latencyMs, source, error, skipped, switchedTo } = res.data;
      // The person may have kept typing; don't clobber edits made during the request.
      if (norm(getText(input)) !== norm(original)) return toast('Prompt changed while enhancing; nothing replaced', 'warn');
      if (!skipped) {
        undo.set(input, original);
        await setText(input, enhanced);
      }
      if (skipped) toast('Short message: sent as-is', 'info');
      else if (source === 'local')
        toast(error === 'NO_KEY' ? 'Offline boost applied. Add a free API key in RePrompt settings for AI rewriting.' : `AI unavailable (${error}); offline boost applied`, 'warn', 4000);
      else if (switchedTo) toast(`✨ Enhanced. ${switchedTo.from} was retired by the provider, so RePrompt switched to ${switchedTo.to}`, 'ok', 5000);
      else toast(`✨ Enhanced in ${(latencyMs / 1000).toFixed(1)}s · ${MOD}+Z to undo`, 'ok');
      if (send) await submit(input);
    } catch (e) {
      if (!alive() || /context invalidated/i.test(e.message)) toast(RELOAD_MSG, 'warn', 6000);
      else toast(`RePrompt error: ${e.message}`, 'error', 5000);
    } finally {
      busy = false;
      input.classList.remove('reprompt-busy');
      btn.classList.remove('busy');
    }
  }

  async function revert() {
    const input = findInput();
    if (!input || !undo.has(input)) return toast('Nothing to undo', 'warn');
    await setText(input, undo.get(input));
    undo.delete(input);
    toast('Original prompt restored', 'info');
  }

  // ---------- Enter mode (optional setting): plain Enter in the chat box enhances and sends ----------
  // Shift+Enter still adds a new line. Synthetic Enters (including RePrompt's own send fallback),
  // IME composition, open suggestion menus and an empty box are left to the site.
  const menuOpen = () => [...document.querySelectorAll('[role="listbox"]')].some((l) => visible(l) && l.querySelector('[role="option"]'));
  function enterMode(e) {
    if (!settings.enterToEnhance || e.key !== 'Enter' || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return false;
    if (!e.isTrusted || e.isComposing || e.keyCode === 229) return false;
    const input = editableRoot(e.target);
    if (!input || input !== mainInput()) return false;
    if (busy) return true; // already enhancing: swallow, so the unenhanced prompt isn't sent too
    if (!getText(input).trim() || menuOpen()) return false;
    run({ send: true });
    return true;
  }

  // ---------- Hotkeys (layout independent via e.code) ----------
  const HOTKEY_CODES = { 13: 'Enter', 69: 'KeyE', 90: 'KeyZ' };
  function onKeyDown(e) {
    if (!alive()) {
      // stale copy: plain keys (Enter included) go to the site as usual; RePrompt's own shortcuts explain what to do
      btn.style.display = 'none';
      const code = e.code && e.code !== 'Unidentified' ? e.code : HOTKEY_CODES[e.keyCode];
      if (e.ctrlKey && e.altKey && ['Enter', 'NumpadEnter', 'KeyE', 'KeyZ'].includes(code)) {
        e.preventDefault();
        e.stopImmediatePropagation();
        toast(RELOAD_MSG, 'warn', 6000);
      }
      return;
    }
    if (siteEnabled() && enterMode(e)) {
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    if (!e.ctrlKey || !e.altKey || !siteEnabled()) return;
    // e.code is layout independent; keyCode is the fallback when a tool injects keys without a scan code (code === '')
    const code = e.code && e.code !== 'Unidentified' ? e.code : HOTKEY_CODES[e.keyCode];
    const action = { Enter: () => run({ send: settings.autoSend !== false }), NumpadEnter: () => run({ send: settings.autoSend !== false }),
      KeyE: () => run({ send: false }), KeyZ: revert }[code];
    if (!action) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    action();
  }
  window.addEventListener('keydown', onKeyDown, true);

  // ---------- Floating button ----------
  const btn = document.createElement('button');
  btn.className = 'reprompt-btn';
  btn.type = 'button';
  btn.title = `RePrompt: enhance prompt (${MOD}+E)\nShift+click or ${MOD}+Enter: enhance + send\n${MOD}+Z: undo`;
  btn.innerHTML = '<span class="reprompt-spark">✦</span><span class="reprompt-label">Enhance</span>';
  btn.addEventListener('mousedown', (e) => e.preventDefault()); // keep focus in the editor
  btn.addEventListener('click', (e) => run({ send: e.shiftKey }));
  document.documentElement.appendChild(btn);

  function placeButton() {
    if (!alive() || !activeInput || !activeInput.isConnected || !visible(activeInput) || !settings.showButton || !siteEnabled()) {
      btn.style.display = 'none';
      return;
    }
    const r = activeInput.getBoundingClientRect();
    btn.style.display = 'flex';
    const top = Math.max(4, r.top - 34);
    btn.style.top = `${top}px`;
    btn.style.left = `${Math.min(window.innerWidth - 110, r.right - 100)}px`;
    btn.classList.toggle('dim', !getText(activeInput).trim());
  }
  function refreshButton() {
    requestAnimationFrame(placeButton);
  }

  function onFocusIn(e) {
    const root = editableRoot(e.target);
    if (root && isEditable(root) && root !== btn) {
      activeInput = root;
      refreshButton();
    }
  }
  document.addEventListener('focusin', onFocusIn, true);
  document.addEventListener('input', refreshButton, true);
  window.addEventListener('resize', refreshButton);
  window.addEventListener('scroll', refreshButton, true);
  const timer = setInterval(() => {
    if (!activeInput || !activeInput.isConnected) activeInput = findInput();
    placeButton();
  }, 800);

  // ---------- Toast ----------
  const toastEl = document.createElement('div');
  toastEl.className = 'reprompt-toast';
  document.documentElement.appendChild(toastEl);
  let toastTimer;
  function toast(text, kind = 'info', ms = 2200) {
    toastEl.textContent = text;
    toastEl.dataset.kind = kind;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    if (ms) toastTimer = setTimeout(() => toastEl.classList.remove('show'), ms);
  }

  // A fresh copy was injected after an update: if this copy is the stale one, remove it completely.
  document.addEventListener('reprompt:takeover', function retire() {
    if (alive()) return;
    document.removeEventListener('reprompt:takeover', retire);
    window.removeEventListener('keydown', onKeyDown, true);
    document.removeEventListener('focusin', onFocusIn, true);
    document.removeEventListener('input', refreshButton, true);
    window.removeEventListener('resize', refreshButton);
    window.removeEventListener('scroll', refreshButton, true);
    clearInterval(timer);
    clearTimeout(toastTimer);
    btn.remove();
    toastEl.remove();
  });
})();
