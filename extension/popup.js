const $ = (id) => document.getElementById(id);

async function init() {
  const s = (await chrome.runtime.sendMessage({ type: 'getSettings' })).data;
  const PROVIDERS = (await chrome.runtime.sendMessage({ type: 'providers' })).data;
  const { stats = { count: 0, totalMs: 0, aiCount: 0 } } = await chrome.storage.local.get('stats');

  $('enabled').checked = s.enabled;
  $('onLabel').textContent = s.enabled ? 'On' : 'Off';
  $('enabled').onchange = () => {
    chrome.storage.local.set({ enabled: $('enabled').checked });
    $('onLabel').textContent = $('enabled').checked ? 'On' : 'Off';
  };

  $('enterToEnhance').checked = !!s.enterToEnhance;
  $('enterToEnhance').onchange = () => chrome.storage.local.set({ enterToEnhance: $('enterToEnhance').checked });
  if (/mac/i.test(navigator.userAgentData?.platform || navigator.platform || ''))
    for (const k of document.querySelectorAll('kbd')) if (k.textContent === 'Alt') k.textContent = 'Option';

  const p = s.providers[s.provider];
  const ready = PROVIDERS[s.provider].noKey || p.apiKey;
  $('status').innerHTML = ready
    ? `<span class="pill ok">● ${PROVIDERS[s.provider].label.split(' (')[0]} · ${escapeHtml(p.model)}</span>`
    : `<span class="pill warn">No API key: offline boost only</span> <a href="#" id="fix">Add key</a>`;
  if (!ready) $('fix').onclick = () => chrome.runtime.openOptionsPage();

  $('count').textContent = stats.count;
  $('avg').textContent = stats.aiCount ? `${(stats.totalMs / stats.aiCount / 1000).toFixed(1)} s` : '–';

  for (const b of $('mode').querySelectorAll('button')) b.classList.toggle('on', b.dataset.v === s.mode);
  $('mode').onclick = (e) => {
    const v = e.target.dataset.v;
    if (!v) return;
    chrome.storage.local.set({ mode: v });
    for (const b of $('mode').querySelectorAll('button')) b.classList.toggle('on', b.dataset.v === v);
  };

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let host = '';
  try { host = new URL(tab.url).hostname; } catch { /* chrome:// pages */ }
  const disabled = s.disabledSites || [];
  $('siteOff').checked = disabled.includes(host);
  $('siteOff').disabled = !host;
  $('siteOff').onchange = () => {
    const set = new Set(disabled);
    $('siteOff').checked ? set.add(host) : set.delete(host);
    chrome.storage.local.set({ disabledSites: [...set] });
  };

  $('settings').onclick = () => chrome.runtime.openOptionsPage();
}
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
init();
