// End-to-end test of the REAL extension in Chrome: loads the unpacked folder (DevTools pipe +
// Extensions.loadUnpacked), configures it through its own options page, checks Enter mode on a chatgpt.com
// page, then updates the extension while the tab stays open: the tab must keep working without a reload
// (no "Extension context invalidated"). Chat pages are served locally; the AI is a fake local server.
// Run: node extension/tests/real_extension.e2e.mjs      (CHROME=/path/to/chrome to override; Node 22+)
import { spawn } from 'node:child_process';
import { mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import http from 'node:http';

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
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- fake AI provider ----------
const prompts = [];
const srv = http.createServer((req, res) => {
  let body = '';
  req.on('data', (d) => (body += d));
  req.on('end', () => {
    res.setHeader('Content-Type', 'application/json');
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Headers', '*');
    if (req.method === 'OPTIONS') return res.end();
    if (req.url.endsWith('/models')) return res.end(JSON.stringify({ data: [{ id: 'fake-model' }] }));
    const j = JSON.parse(body || '{}');
    const user = j.messages?.at(-1)?.content || '';
    const m = user.match(/<<<\n([\s\S]*?)\n>>>/);
    const p = (m ? m[1] : user).trim();
    prompts.push(p);
    const out = j.messages?.[0]?.content?.includes('Reply with exactly: OK') ? 'OK' : `Please ${p}, in detail and with examples.`;
    setTimeout(() => res.end(JSON.stringify({ choices: [{ message: { content: out } }] })), 200);
  });
});
await new Promise((r) => srv.listen(0, '127.0.0.1', r));
const AI = `http://127.0.0.1:${srv.address().port}/v1`;

// ---------- Chrome over a CDP pipe ----------
const profile = mkdtempSync(join(tmpdir(), 'rp-real-'));
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-pipe', '--enable-unsafe-extension-debugging',
  `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--window-size=1280,900', 'about:blank'],
  { stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'] });
const out = chrome.stdio[3], inp = chrome.stdio[4];
let id = 0; const pending = new Map(); let buf = '';
inp.on('data', (d) => {
  buf += d.toString('utf8');
  let i;
  while ((i = buf.indexOf('\0')) >= 0) {
    const msg = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
    else if (msg.method === 'Fetch.requestPaused') onPaused(msg);
  }
});
const cdp = (method, params = {}, sessionId) => new Promise((r) => {
  const i = ++id; pending.set(i, r);
  out.write(JSON.stringify({ id: i, method, params, ...(sessionId ? { sessionId } : {}) }) + '\0');
});
const must = async (method, params, sid) => { const r = await cdp(method, params, sid); if (r.error) throw new Error(`${method}: ${r.error.message}`); return r.result; };

// ---------- fake chat pages that mimic the real sites' chat box ----------
const pageFor = (site) => `<!doctype html><html><head><title>${site}</title></head><body style="padding:120px 80px">
<div style="width:600px">
  <div ${site === 'chatgpt' ? 'id="prompt-textarea" class="ProseMirror"' : 'data-testid="chat-input" class="ProseMirror"'} contenteditable="true"
       style="min-height:60px;border:1px solid #888;padding:8px"></div>
  <button ${site === 'chatgpt' ? 'data-testid="send-button"' : 'aria-label="Send message"'} style="width:70px;height:32px">Send</button>
</div>
<script>
  window.log = [];
  const ed = document.querySelector('[contenteditable]');
  const btn = document.querySelector('button');
  const take = () => { const t = ed.innerText.trim(); ed.innerHTML = ''; return t; };
  ed.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.altKey) { e.preventDefault(); log.push('site-enter:' + take()); } });
  btn.onclick = () => log.push('button:' + take());
</script></body></html>`;
let sitePage = 'chatgpt';
async function onPaused(msg) {
  const { requestId, request, resourceType, sessionId } = { ...msg.params, sessionId: msg.sessionId };
  const u = new URL(request.url);
  if ((u.hostname === 'chatgpt.com' || u.hostname === 'claude.ai') && resourceType === 'Document')
    return cdp('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'text/html' }],
      body: Buffer.from(pageFor(u.hostname === 'chatgpt.com' ? 'chatgpt' : 'claude')).toString('base64') }, sessionId);
  return cdp('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' }, sessionId);
}

const results = [];
const check = (name, ok, detail) => { results.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : '  ' + JSON.stringify(detail)}`); };

try {
  await sleep(1500);
  const { id: extId } = await must('Extensions.loadUnpacked', { path: EXT });
  check(`real extension loaded (id ${extId})`, !!extId);

  async function openTab(url) {
    const { targetId } = await must('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await must('Target.attachToTarget', { targetId, flatten: true });
    await must('Page.enable', {}, sessionId);
    await must('Runtime.enable', {}, sessionId);
    return { sessionId, targetId, async go(u) { await must('Page.navigate', { url: u }, sessionId); await sleep(1200); } };
  }
  const evalIn = async (sid, expr, contextId) => {
    const r = await must('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true, ...(contextId ? { contextId } : {}) }, sid);
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };

  // 1) Configure through the REAL options page: provider + base URL in storage, then click the real Enter-mode checkbox.
  const opt = await openTab();
  await opt.go(`chrome-extension://${extId}/options.html`);
  await evalIn(opt.sessionId, `chrome.storage.local.get('providers').then(async ({ providers = {} }) => {
    providers.ollama = { apiKey: '', model: 'fake-model', baseUrl: ${JSON.stringify(AI)} };
    await chrome.storage.local.set({ provider: 'ollama', providers, learnMemory: false });
  })`);
  await opt.go(`chrome-extension://${extId}/options.html`);
  const optState = await evalIn(opt.sessionId, `({ hasToggle: !!document.getElementById('enterToEnhance'), checked: document.getElementById('enterToEnhance').checked,
    provider: document.getElementById('provider').value })`);
  check('options page shows the "Enter key enhances & sends" switch, off by default', optState.hasToggle && !optState.checked && optState.provider === 'ollama', optState);
  await evalIn(opt.sessionId, `document.getElementById('test').click()`);
  await sleep(1500);
  const testText = await evalIn(opt.sessionId, `document.getElementById('testResult').innerText`);
  check('Test connection works against the provider', /Connected/.test(testText), testText);

  const tab = await openTab();
  await must('Fetch.enable', { patterns: [{ urlPattern: '*' }] }, tab.sessionId);
  const S = tab.sessionId;
  const key = async (k, mods = 0) => {
    const enter = k === 'Enter';
    const base = { key: k, code: enter ? 'Enter' : 'Key' + k.toUpperCase(), windowsVirtualKeyCode: enter ? 13 : k.toUpperCase().charCodeAt(0), modifiers: mods };
    await must('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...base }, S);
    if (enter && !(mods & 3)) await must('Input.dispatchKeyEvent', { type: 'char', text: '\r', ...base }, S);
    await must('Input.dispatchKeyEvent', { type: 'keyUp', ...base }, S);
  };
  const typeIn = async (text) => {
    await evalIn(S, `(() => { const e = document.querySelector('[contenteditable]'); e.innerHTML=''; e.focus(); window.log = []; })()`);
    if (text) await must('Input.insertText', { text }, S);
    prompts.length = 0;
  };
  const state = () => evalIn(S, `({ log: window.log, box: document.querySelector('[contenteditable]').innerText.trim(),
    btn: !!document.querySelector('.reprompt-btn') && getComputedStyle(document.querySelector('.reprompt-btn')).display !== 'none',
    toast: document.querySelector('.reprompt-toast')?.textContent || '' })`);


  // ---------- the bug: extension reloaded/updated while a chat tab stays open ----------
  await evalIn(opt.sessionId, `chrome.storage.local.set({ enterToEnhance: true })`);
  await tab.go('https://chatgpt.com/');
  await typeIn('write a poem about rain');
  await key('Enter'); await sleep(2000);
  let s = await state();
  check('before update: Enter mode works', s.log[0] === 'button:Please write a poem about rain, in detail and with examples.', s);

  // update/reload the extension (same as clicking reload in chrome://extensions or installing v1.2.0 over v1.0.0)
  const { id: id2 } = await must('Extensions.loadUnpacked', { path: EXT });
  check(`extension reloaded in place (same id)`, id2 === extId, id2);
  await sleep(3000);
  // the chat tab is NOT reloaded by the user
  const btns = await evalIn(S, `document.querySelectorAll('.reprompt-btn').length`);
  check('after update: exactly one ✦ button on the page (no leftovers)', btns === 1, btns);

  await typeIn('write a poem about snow');
  await key('Enter'); await sleep(2500);
  s = await state();
  const reinjected = s.log[0] === 'button:Please write a poem about snow, in detail and with examples.';
  check('after update, no page reload: Enter mode still enhances & sends', reinjected, s);

  await typeIn('explain how vaccines work');
  await key('Enter', 3); await sleep(2500);
  s = await state();
  check('after update: Ctrl+Alt+Enter gives no "Extension context invalidated" error', !/context invalidated/i.test(s.toast), s);
} catch (e) {
  console.log('ERROR', e.message);
  results.push(false);
} finally {
  chrome.kill(); srv.close();
  console.log(results.every(Boolean) ? 'ALL PASS' : 'SOME FAILED');
  process.exit(results.every(Boolean) ? 0 : 1);
}
