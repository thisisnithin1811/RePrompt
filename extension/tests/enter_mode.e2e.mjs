// End-to-end test of the content script in a real browser (Enter mode + Ctrl+Alt+Enter).
// Starts headless Chrome, loads a fake chat page, injects a chrome.* stub and the real src/content.js,
// and presses real (trusted) keys through the DevTools protocol. No packages needed (Node 22+).
// Run: cd extension && node tests/enter_mode.e2e.mjs      (CHROME=/path/to/chrome to override)
import { spawn } from 'node:child_process';
import { readFileSync, mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const EXT = join(dirname(fileURLToPath(import.meta.url)), '..');
const CHROME = process.env.CHROME || [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
].find(existsSync);
if (!CHROME) {
  console.log('SKIP: Chrome not found (set CHROME=/path/to/chrome)');
  process.exit(0);
}
const content = readFileSync(join(EXT, 'src/content.js'), 'utf8');
const css = readFileSync(join(EXT, 'src/content.css'), 'utf8');

const PAGE = `<!doctype html><html><body style="padding:80px">
<div><textarea id="box" style="width:500px;height:80px"></textarea>
<button id="send" aria-label="Send message" style="width:60px;height:30px">Send</button></div>
<script>
  window.log = [];
  const box = document.getElementById('box');
  // the site's own behaviour: Enter sends, Shift+Enter adds a new line
  box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.altKey) { e.preventDefault(); log.push('site-enter:' + box.value); box.value=''; } });
  document.getElementById('send').onclick = () => { log.push('button:' + box.value); box.value=''; };
</script></body></html>`;

const STUB = `
  window.__store = { enterToEnhance: false };
  window.__calls = [];
  const listeners = [];
  window.chrome = {
    storage: { local: { get: async () => ({ ...window.__store }) }, onChanged: { addListener: (f) => listeners.push(f) } },
    runtime: { id: 'test-extension', sendMessage: async (m) => { __calls.push(m.payload.prompt); await new Promise(r => setTimeout(r, 150));
      return { ok: true, data: { enhanced: 'ENHANCED(' + m.payload.prompt + ')', latencyMs: 150, source: 'ai' } }; } },
  };
  window.__set = (k, v) => { window.__store[k] = v; listeners.forEach(f => f({ [k]: { newValue: v } })); };
`;

const profile = mkdtempSync(join(tmpdir(), 'rp-e2e-'));
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', 'about:blank']);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Chrome prints "DevTools listening on ws://127.0.0.1:<port>/..." once it is ready
const port = await new Promise((resolve, reject) => {
  let buf = '';
  chrome.stderr.on('data', (d) => { buf += d; const m = buf.match(/DevTools listening on ws:\/\/[^:]+:(\d+)/); if (m) resolve(m[1]); });
  setTimeout(() => reject(new Error('Chrome did not start')), 20000);
});
let target;
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page'); } catch {}
  if (!target) await sleep(200);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pending = new Map();
ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => (await cdp('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result.result.value;

await cdp('Page.enable');
await cdp('Page.navigate', { url: 'data:text/html;base64,' + Buffer.from(PAGE).toString('base64') });
await sleep(500);
await ev(STUB);
await ev(`(() => { const s = document.createElement('style'); s.textContent = ${JSON.stringify(css)}; document.head.appendChild(s); })()`);
await ev(content);
await sleep(300);

async function key(k, mods = 0) { // mods: 1 Alt, 2 Ctrl, 8 Shift
  const enter = k === 'Enter';
  const base = { key: k, code: enter ? 'Enter' : 'Key' + k.toUpperCase(), windowsVirtualKeyCode: enter ? 13 : k.toUpperCase().charCodeAt(0), modifiers: mods };
  await cdp('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base });
  if (enter && !(mods & 3)) await cdp('Input.dispatchKeyEvent', { type: 'char', text: '\r', ...base });
  await cdp('Input.dispatchKeyEvent', { type: 'keyUp', ...base });
}
async function typeIn(text) {
  await ev(`(() => { const b = document.getElementById('box'); b.focus(); b.value = ''; window.log = []; window.__calls = []; })()`);
  if (text) await cdp('Input.insertText', { text });
}
const state = () => ev(`({ log: window.log, calls: window.__calls, value: document.getElementById('box').value })`);

const results = [];
const check = (name, ok, detail) => { results.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : '  ' + JSON.stringify(detail)}`); };

// 1. toggle off: Enter is the site's own send, untouched
await typeIn('write a poem about rain');
await key('Enter'); await sleep(600);
let s = await state();
check('toggle OFF: Enter sends the raw prompt via the site', s.calls.length === 0 && s.log[0] === 'site-enter:write a poem about rain', s);

// 2. toggle on: Enter enhances first, then sends the enhanced prompt; the site never sees the raw Enter
await ev(`__set('enterToEnhance', true)`);
await typeIn('write a poem about rain');
await key('Enter'); await sleep(1500);
s = await state();
check('toggle ON: Enter enhances, then sends the enhanced text', s.calls.length === 1 && s.log.length === 1 && s.log[0] === 'button:ENHANCED(write a poem about rain)', s);

// 3. Shift+Enter still adds a new line
await typeIn('line one');
await key('Enter', 8); await sleep(400);
s = await state();
check('toggle ON: Shift+Enter is left to the site (new line)', s.calls.length === 0 && s.log.length === 0, s);

// 4. Empty box: Enter is left to the site
await typeIn('');
await key('Enter'); await sleep(400);
s = await state();
check('toggle ON: empty box, Enter is not intercepted', s.calls.length === 0 && s.log[0] === 'site-enter:', s);

// 5. Pressing Enter again while enhancing does not send the raw prompt
await typeIn('explain quantum computing');
await key('Enter'); await sleep(30); await key('Enter'); await sleep(1500);
s = await state();
check('toggle ON: second Enter during enhancing is swallowed', s.calls.length === 1 && s.log.length === 1 && s.log[0].startsWith('button:ENHANCED('), s);

// 6. Ctrl+Alt+Enter still works with the toggle on
await typeIn('summarize this article');
await key('Enter', 3); await sleep(1500);
s = await state();
check('Ctrl+Alt+Enter still enhances and sends', s.calls.length === 1 && s.log[0] === 'button:ENHANCED(summarize this article)', s);

// 7. Toggle off again at runtime (storage change) restores normal Enter
await ev(`__set('enterToEnhance', false)`);
await typeIn('hello there friend');
await key('Enter'); await sleep(500);
s = await state();
check('toggle switched OFF live: Enter is normal again', s.calls.length === 0 && s.log[0] === 'site-enter:hello there friend', s);

ws.close(); chrome.kill();
console.log(results.every(Boolean) ? 'ALL PASS' : 'SOME FAILED');
process.exit(results.every(Boolean) ? 0 : 1);
