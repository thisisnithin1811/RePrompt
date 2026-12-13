import { complete, listModels, pickModel, PROVIDERS } from './providers.js';
import { buildMessages, cleanOutput, restoreBlocks, detectTarget, isTrivial, localEnhance, fillMemoryPrompt } from './core.js';

export const DEFAULTS = {
  enabled: true,
  provider: 'groq',
  providers: Object.fromEntries(Object.entries(PROVIDERS).map(([id, m]) => [id, { apiKey: '', model: m.defaultModel, baseUrl: '' }])),
  mode: 'balanced', // light | balanced | detailed
  autoSend: true, // Ctrl+Alt+Enter sends after enhancing
  enterToEnhance: false, // plain Enter in the chat box enhances and sends (Shift+Enter still adds a new line)
  showButton: true,
  useMemory: true,
  learnMemory: true,
  usePageContext: true,
  aboutMe: '',
  memory: '',
  memoryEvery: 4, // refresh learned profile every N enhanced prompts
  timeoutMs: 6000,
  disabledSites: [],
};

const MAX_HISTORY = 40;
let assets = null;

async function loadAssets() {
  if (assets) return assets;
  const [system, config] = await Promise.all([
    fetch(chrome.runtime.getURL('prompts/system.md')).then((r) => r.text()),
    fetch(chrome.runtime.getURL('prompts/config.json')).then((r) => r.json()),
  ]);
  assets = { system, config };
  return assets;
}

export async function getSettings() {
  const s = await chrome.storage.local.get(null);
  const merged = { ...DEFAULTS, ...s };
  merged.providers = { ...DEFAULTS.providers };
  for (const id of Object.keys(PROVIDERS)) merged.providers[id] = { ...DEFAULTS.providers[id], ...(s.providers?.[id] || {}) };
  return merged;
}

function providerFor(settings) {
  const id = settings.provider;
  return { id, ...settings.providers[id] };
}

function hasKey(settings) {
  const p = providerFor(settings);
  return PROVIDERS[p.id]?.noKey || !!p.apiKey;
}

/**
 * Call the provider; if the configured model was retired (404 "model does not exist"),
 * look up the models this key can use, switch to the best one, save it, and retry once.
 */
async function completeHealing(settings, req) {
  const p = providerFor(settings);
  try {
    return { text: await complete(p, req), switchedTo: null };
  } catch (e) {
    if (!e.modelGone) throw e;
    const available = (await listModels(p)).filter((id) => id !== p.model);
    const next = pickModel(p.id, available);
    if (!next) throw e;
    settings.providers[p.id] = { ...settings.providers[p.id], model: next };
    await chrome.storage.local.set({ providers: settings.providers });
    return { text: await complete({ ...p, model: next }, req), switchedTo: { from: p.model, to: next } };
  }
}

async function enhance({ prompt, host, modelLabel, pageContext, playground = false }) {
  const t0 = performance.now();
  const settings = await getSettings();
  const { system, config } = await loadAssets();

  if (isTrivial(prompt, config)) return { enhanced: prompt, skipped: true, latencyMs: 0 };

  const target = detectTarget(host, modelLabel);
  const { history = [] } = await chrome.storage.local.get('history');
  const twoHours = Date.now() - 2 * 3600 * 1000;
  const recentPrompts = playground ? [] : history.filter((h) => h.host === host && h.ts > twoHours).slice(-3).map((h) => h.original);

  let enhanced;
  let source = 'ai';
  let error = null;
  let intent;
  let switchedTo = null;

  if (!hasKey(settings)) {
    enhanced = localEnhance(prompt, config, { aboutMe: settings.aboutMe, mode: settings.mode });
    source = 'local';
    error = 'NO_KEY';
  } else {
    const msgs = buildMessages({
      prompt,
      config,
      systemTemplate: system,
      mode: settings.mode,
      target,
      context: {
        targetName: modelLabel || host,
        aboutMe: settings.useMemory ? settings.aboutMe : '',
        memory: settings.useMemory ? settings.memory : '',
        recentPrompts: settings.useMemory ? recentPrompts : [],
        pageContext: settings.usePageContext ? pageContext : '',
      },
    });
    intent = msgs.intent;
    try {
      const { text: raw, switchedTo: sw } = await completeHealing(settings, {
        system: msgs.system,
        user: msgs.user,
        maxTokens: settings.mode === 'detailed' ? 1400 : 900,
        timeoutMs: settings.timeoutMs,
      });
      switchedTo = sw;
      enhanced = restoreBlocks(cleanOutput(raw), msgs.blocks);
      if (!enhanced) throw new Error('EMPTY');
    } catch (e) {
      error = e.message;
      enhanced = localEnhance(prompt, config, { aboutMe: settings.aboutMe, mode: settings.mode });
      source = 'local';
    }
  }

  const latencyMs = Math.round(performance.now() - t0);
  await record({ original: prompt, enhanced, host: playground ? `playground (${target})` : host, target, intent, source, latencyMs, ts: Date.now() }, settings);
  return { enhanced, latencyMs, source, error, target, intent, switchedTo };
}

async function record(entry, settings) {
  const { history = [], stats = { count: 0, totalMs: 0, aiCount: 0 }, sinceMemory = 0 } = await chrome.storage.local.get(['history', 'stats', 'sinceMemory']);
  history.push(entry);
  while (history.length > MAX_HISTORY) history.shift();
  stats.count += 1;
  if (entry.source === 'ai') {
    stats.aiCount += 1;
    stats.totalMs += entry.latencyMs;
  }
  const next = sinceMemory + 1;
  await chrome.storage.local.set({ history, stats, sinceMemory: next });
  if (settings.learnMemory && entry.source === 'ai' && next >= settings.memoryEvery) {
    updateMemory().catch((e) => console.warn('[RePrompt] memory update failed', e)); // fire and forget, never blocks the user
  }
}

async function updateMemory() {
  const settings = await getSettings();
  if (!hasKey(settings)) return;
  const { config } = await loadAssets();
  const { history = [], sinceMemory = 0 } = await chrome.storage.local.get(['history', 'sinceMemory']);
  const recent = history.slice(-Math.max(sinceMemory, 1)).map((h) => h.original);
  await chrome.storage.local.set({ sinceMemory: 0 });
  const { system, user } = fillMemoryPrompt(config, settings.memory, recent);
  const { text: out } = await completeHealing(settings, { system, user, maxTokens: 400, temperature: 0.2, timeoutMs: 20000 });
  const memory = cleanOutput(out).slice(0, 2000);
  if (memory) await chrome.storage.local.set({ memory, memoryUpdatedAt: Date.now() });
}

async function testProvider() {
  const settings = await getSettings();
  const t0 = performance.now();
  const { text, switchedTo } = await completeHealing(settings, { system: 'Reply with exactly: OK', user: 'ping', maxTokens: 20, timeoutMs: 20000 });
  return { ok: true, latencyMs: Math.round(performance.now() - t0), reply: text.trim().slice(0, 40), switchedTo, model: providerFor(settings).model };
}

async function getModels() {
  const settings = await getSettings();
  const p = providerFor(settings);
  const models = await listModels(p);
  return { models, recommended: pickModel(p.id, models), current: p.model };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  const handlers = {
    enhance: () => enhance(msg.payload),
    getSettings: () => getSettings(),
    test: () => testProvider(),
    listModels: () => getModels(),
    refreshMemory: () => updateMemory().then(() => getSettings()),
    providers: () => Promise.resolve(PROVIDERS),
  };
  const h = handlers[msg.type];
  if (!h) return false;
  h()
    .then((data) => sendResponse({ ok: true, data }))
    .catch((e) => sendResponse({ ok: false, error: e.message || String(e) }));
  return true; // async response
});

chrome.runtime.onInstalled.addListener(async ({ reason }) => {
  loadAssets();
  if (reason === 'install') chrome.runtime.openOptionsPage();
  if (reason === 'install' || reason === 'update') injectIntoOpenTabs();
});

/**
 * Chrome doesn't add content scripts to tabs that were already open when the extension was installed,
 * updated or reloaded, and the copy already running in such a tab is cut off ("Extension context
 * invalidated"). Inject a fresh copy into open chat tabs, so they work without a page reload.
 */
async function injectIntoOpenTabs() {
  for (const cs of chrome.runtime.getManifest().content_scripts || []) {
    const tabs = await chrome.tabs.query({ url: cs.matches }).catch(() => []);
    for (const tab of tabs) {
      if (tab.discarded || !tab.id) continue;
      const target = { tabId: tab.id };
      await chrome.scripting.insertCSS({ target, files: cs.css || [] }).catch(() => {});
      await chrome.scripting.executeScript({ target, files: cs.js }).catch(() => {});
    }
  }
}
