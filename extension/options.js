const $ = (id) => document.getElementById(id);
const send = (msg) => chrome.runtime.sendMessage(msg);
let settings;
let PROVIDERS;

async function init() {
  PROVIDERS = (await send({ type: 'providers' })).data;
  settings = (await send({ type: 'getSettings' })).data;

  for (const [id, m] of Object.entries(PROVIDERS)) $('provider').add(new Option(m.label, id));
  $('provider').value = settings.provider;
  showProvider();

  macKeys();
  for (const id of ['autoSend', 'enterToEnhance', 'showButton', 'usePageContext', 'useMemory', 'learnMemory']) {
    $(id).checked = !!settings[id];
    $(id).onchange = () => save({ [id]: $(id).checked });
  }
  $('aboutMe').value = settings.aboutMe;
  $('memory').value = settings.memory;
  $('timeoutMs').value = settings.timeoutMs;
  $('disabledSites').value = (settings.disabledSites || []).join('\n');
  setMode(settings.mode);
  memAge(settings.memoryUpdatedAt);

  $('provider').onchange = () => {
    settings.provider = $('provider').value;
    save({ provider: settings.provider });
    showProvider();
  };
  for (const id of ['apiKey', 'model', 'baseUrl']) $(id).oninput = debounce(saveProvider, 400);
  $('timeoutMs').oninput = debounce(() => save({ timeoutMs: Math.max(1500, +$('timeoutMs').value || 6000) }), 400);
  $('aboutMe').oninput = debounce(() => save({ aboutMe: $('aboutMe').value }), 400);
  $('memory').oninput = debounce(() => save({ memory: $('memory').value }), 400);
  $('disabledSites').oninput = debounce(
    () => save({ disabledSites: $('disabledSites').value.split('\n').map((s) => s.trim()).filter(Boolean) }),
    400,
  );
  $('mode').onclick = (e) => {
    const v = e.target.dataset.v;
    if (v) { setMode(v); save({ mode: v }); }
  };

  $('test').onclick = async () => {
    $('testResult').textContent = 'Testing…';
    await saveProvider();
    const r = await send({ type: 'test' });
    if (r.ok && r.data.switchedTo) {
      $('model').value = r.data.switchedTo.to;
      await saveProvider();
    }
    $('testResult').innerHTML = r.ok
      ? `<span class="pill ok">Connected · ${r.data.latencyMs} ms</span>` +
        (r.data.switchedTo ? ` <span class="pill warn">${escapeHtml(r.data.switchedTo.from)} is retired; switched to ${escapeHtml(r.data.switchedTo.to)}</span>` : '')
      : `<span class="pill err">${r.error === 'NO_KEY' ? 'Add an API key first' : escapeHtml(r.error)}</span>`;
    if (r.ok) loadModels(false);
  };
  $('loadModels').onclick = (e) => {
    e.preventDefault();
    loadModels(true);
  };

  $('refreshMem').onclick = async () => {
    $('memResult').textContent = 'Updating…';
    const r = await send({ type: 'refreshMemory' });
    if (r.ok) {
      $('memory').value = r.data.memory;
      memAge(r.data.memoryUpdatedAt);
      $('memResult').textContent = 'Done';
    } else $('memResult').textContent = r.error;
  };
  $('clearMem').onclick = async () => {
    if (!confirm('Clear learned memory and prompt history?')) return;
    await chrome.storage.local.set({ memory: '', history: [], sinceMemory: 0 });
    $('memory').value = '';
    renderHistory([]);
  };

  $('pgGo').onclick = playground;
  const { history = [] } = await chrome.storage.local.get('history');
  renderHistory(history);
}

async function loadModels(verbose) {
  const id = settings.provider;
  if (!PROVIDERS[id].noKey && !$('apiKey').value.trim()) {
    if (verbose) $('modelHint').textContent = 'Add an API key first.';
    return;
  }
  await saveProvider();
  if (verbose) $('modelHint').textContent = 'Loading models…';
  const r = await send({ type: 'listModels' });
  if (settings.provider !== id) return; // user switched provider meanwhile
  if (!r.ok) {
    $('modelHint').textContent = `Could not list models: ${r.error}`;
    return;
  }
  const { models, recommended, current } = r.data;
  $('modelList').innerHTML = '';
  for (const m of models) $('modelList').appendChild(new Option(m === recommended ? `${m} (recommended)` : m, m));
  const ok = models.includes(current);
  $('modelHint').innerHTML = ok
    ? `${models.length} models available · click the box to choose`
    : `<span class="pill warn">"${escapeHtml(current)}" is not available for this key</span> <a href="#" id="useRec">use ${escapeHtml(recommended || '')}</a>`;
  if (!ok && recommended)
    $('useRec').onclick = async (e) => {
      e.preventDefault();
      $('model').value = recommended;
      await saveProvider();
      loadModels(false);
    };
}

function showProvider() {
  const id = settings.provider;
  const p = settings.providers[id];
  $('apiKey').value = p.apiKey || '';
  $('apiKey').disabled = !!PROVIDERS[id].noKey;
  $('apiKey').placeholder = PROVIDERS[id].noKey ? 'Not needed (local)' : 'Paste your API key';
  $('model').value = p.model || PROVIDERS[id].defaultModel;
  $('baseUrl').value = p.baseUrl || '';
  $('keyLink').href = PROVIDERS[id].keyUrl;
  $('testResult').textContent = '';
  $('modelHint').textContent = '';
  $('modelList').innerHTML = '';
  if (p.apiKey || PROVIDERS[id].noKey) loadModels(false);
}

async function saveProvider() {
  const id = settings.provider;
  settings.providers[id] = { apiKey: $('apiKey').value.trim(), model: $('model').value.trim(), baseUrl: $('baseUrl').value.trim() };
  await save({ providers: settings.providers });
}

async function save(patch) {
  Object.assign(settings, patch);
  await chrome.storage.local.set(patch);
  $('saved').textContent = 'Saved ✓';
  setTimeout(() => ($('saved').textContent = ''), 1200);
}

function setMode(v) {
  for (const b of $('mode').querySelectorAll('button')) b.classList.toggle('on', b.dataset.v === v);
}

function memAge(ts) {
  $('memAge').textContent = ts ? `(updated ${new Date(ts).toLocaleString()})` : '';
}

async function playground() {
  const prompt = $('pgIn').value.trim();
  if (!prompt) return;
  $('pgGo').disabled = true;
  $('pgMeta').textContent = 'Enhancing…';
  const [host, modelLabel = ''] = $('pgTarget').value.split('|');
  const r = await send({ type: 'enhance', payload: { prompt, host, modelLabel, pageContext: '', playground: true } });
  $('pgGo').disabled = false;
  if (!r.ok) {
    $('pgMeta').textContent = r.error;
    return;
  }
  const d = r.data;
  $('pgOut').textContent = d.enhanced;
  $('pgMeta').innerHTML =
    d.source === 'ai'
      ? `<span class="pill ok">${(d.latencyMs / 1000).toFixed(2)} s</span> intent: ${d.intent} · style: ${d.target}`
      : `<span class="pill warn">offline fallback</span> ${escapeHtml(d.error || '')}`;
  const { history = [] } = await chrome.storage.local.get('history');
  renderHistory(history);
}

function renderHistory(history) {
  const el = $('history');
  if (!history.length) {
    el.textContent = 'None yet.';
    return;
  }
  el.innerHTML = '';
  for (const h of history.slice(-15).reverse()) {
    const d = document.createElement('details');
    d.className = 'hist';
    d.innerHTML = `<summary><span class="pill ${h.source === 'ai' ? 'ok' : 'warn'}">${h.latencyMs} ms</span> <b>${escapeHtml(h.host)}</b> · ${escapeHtml(h.original.slice(0, 90))}</summary>`;
    const pre = document.createElement('pre');
    pre.className = 'out';
    pre.style.marginTop = '6px';
    pre.textContent = h.enhanced;
    d.appendChild(pre);
    el.appendChild(d);
  }
}

// On a Mac the Alt key is labelled Option.
function macKeys() {
  if (!/mac/i.test(navigator.userAgentData?.platform || navigator.platform || '')) return;
  for (const k of document.querySelectorAll('kbd')) if (k.textContent === 'Alt') k.textContent = 'Option';
  for (const el of document.querySelectorAll('label.toggle')) if (el.firstChild?.nodeType === 3) el.firstChild.textContent = el.firstChild.textContent.replace('Ctrl+Alt', 'Ctrl+Option');
}

const debounce = (fn, ms) => {
  let t;
  return (...a) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...a), ms);
  };
};
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

init();
