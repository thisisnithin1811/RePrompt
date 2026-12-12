// Thin, dependency-free clients for fast LLM providers. All return plain text.

export const PROVIDERS = {
  groq: {
    label: 'Groq (fastest, free tier)',
    kind: 'openai',
    baseUrl: 'https://api.groq.com/openai/v1',
    defaultModel: 'openai/gpt-oss-120b',
    preferred: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3-32b', 'llama-3.3-70b-versatile'],
    keyUrl: 'https://console.groq.com/keys',
  },
  gemini: {
    label: 'Google Gemini (free tier)',
    kind: 'gemini',
    baseUrl: 'https://generativelanguage.googleapis.com/v1beta',
    defaultModel: 'gemini-2.5-flash',
    preferred: ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'flash'],
    keyUrl: 'https://aistudio.google.com/apikey',
  },
  openai: {
    label: 'OpenAI',
    kind: 'openai',
    baseUrl: 'https://api.openai.com/v1',
    defaultModel: 'gpt-4.1-mini',
    preferred: ['gpt-4.1-mini', 'gpt-4o-mini', 'gpt-5-mini', 'mini'],
    keyUrl: 'https://platform.openai.com/api-keys',
  },
  anthropic: {
    label: 'Anthropic Claude',
    kind: 'anthropic',
    baseUrl: 'https://api.anthropic.com/v1',
    defaultModel: 'claude-haiku-5-5',
    preferred: ['claude-haiku-5-5', 'haiku', 'claude-sonnet-5-5', 'sonnet'],
    keyUrl: 'https://console.anthropic.com/settings/keys',
  },
  openrouter: {
    label: 'OpenRouter (any model)',
    kind: 'openai',
    baseUrl: 'https://openrouter.ai/api/v1',
    defaultModel: 'openai/gpt-oss-120b',
    preferred: ['openai/gpt-oss-120b', 'meta-llama/llama-3.3-70b-instruct'],
    keyUrl: 'https://openrouter.ai/keys',
  },
  ollama: {
    label: 'Ollama (local, private)',
    kind: 'openai',
    baseUrl: 'http://localhost:11434/v1',
    defaultModel: 'llama3.2',
    preferred: ['llama3', 'qwen', 'gemma', 'mistral'],
    keyUrl: 'https://ollama.com/download',
    noKey: true,
  },
};

/**
 * @param {{id:string, apiKey?:string, model?:string, baseUrl?:string}} p
 * @param {{system:string, user:string, maxTokens?:number, temperature?:number, timeoutMs?:number}} req
 */
export async function complete(p, { system, user, maxTokens = 900, temperature = 0.3, timeoutMs = 8000 }) {
  const meta = PROVIDERS[p.id];
  if (!meta) throw new Error(`Unknown provider ${p.id}`);
  if (!meta.noKey && !p.apiKey) throw new Error('NO_KEY');
  const model = p.model || meta.defaultModel;
  const baseUrl = (p.baseUrl || meta.baseUrl).replace(/\/$/, '');
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    if (meta.kind === 'openai') return await openaiCompat(baseUrl, p.apiKey, model, system, user, maxTokens, temperature, ctrl.signal, p.id);
    if (meta.kind === 'anthropic') return await anthropic(baseUrl, p.apiKey, model, system, user, maxTokens, temperature, ctrl.signal);
    if (meta.kind === 'gemini') return await gemini(baseUrl, p.apiKey, model, system, user, maxTokens, temperature, ctrl.signal);
    throw new Error('Unsupported provider kind');
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('TIMEOUT');
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

async function postJson(url, headers, body, signal) {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body), signal });
  const text = await res.text();
  if (!res.ok) {
    let msg = text;
    try { msg = JSON.parse(text).error?.message || text; } catch { /* keep raw */ }
    const err = new Error(`HTTP ${res.status}: ${String(msg).slice(0, 300)}`);
    err.status = res.status;
    err.modelGone = isModelGone(res.status, msg);
    throw err;
  }
  return JSON.parse(text);
}

/** True when the error means "this model id no longer exists / was retired". */
export function isModelGone(status, msg) {
  const m = String(msg).toLowerCase();
  return (
    (status === 404 || status === 400) &&
    /model/.test(m) &&
    /(does not exist|not found|decommissioned|deprecated|no longer|not supported|retired|unknown model|invalid model)/.test(m)
  );
}

const NON_CHAT = /(whisper|guard|tts|embed|moderation|image|dall-e|audio|realtime|transcribe|compound|orpheus|playai|vision-preview|search|aqa|imagen|veo|learnlm)/i;

/** List the chat models this key can use (newest-first where the API says so). */
export async function listModels(p, timeoutMs = 10000) {
  const meta = PROVIDERS[p.id];
  const baseUrl = (p.baseUrl || meta.baseUrl).replace(/\/$/, '');
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    let url;
    let headers = {};
    if (meta.kind === 'openai') {
      url = `${baseUrl}/models`;
      if (p.apiKey) headers.Authorization = `Bearer ${p.apiKey}`;
    } else if (meta.kind === 'anthropic') {
      url = `${baseUrl}/models?limit=100`;
      headers = { 'x-api-key': p.apiKey, 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true' };
    } else {
      url = `${baseUrl}/models?pageSize=200`;
      headers = { 'x-goog-api-key': p.apiKey };
    }
    const res = await fetch(url, { headers, signal: ctrl.signal });
    const text = await res.text();
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${text.slice(0, 200)}`);
    const data = JSON.parse(text);
    let ids;
    if (meta.kind === 'gemini')
      ids = (data.models || []).filter((m) => (m.supportedGenerationMethods || []).includes('generateContent')).map((m) => m.name.replace(/^models\//, ''));
    else ids = (data.data || []).filter((m) => m.active !== false).map((m) => m.id);
    return ids.filter((id) => !NON_CHAT.test(id));
  } finally {
    clearTimeout(timer);
  }
}

/** Pick the best available model using the provider's preference list (exact id first, then substring). */
export function pickModel(providerId, available) {
  const prefs = PROVIDERS[providerId]?.preferred || [];
  for (const want of prefs) if (available.includes(want)) return want;
  for (const want of prefs) {
    const hit = available.find((id) => id.includes(want));
    if (hit) return hit;
  }
  return available[0] || null;
}

async function openaiCompat(baseUrl, key, model, system, user, maxTokens, temperature, signal, id) {
  const bare = model.replace(/^openai\//, '');
  const reasoningModel = /^(o\d|gpt-5)/i.test(bare);
  const body = { model, messages: [{ role: 'system', content: system }, { role: 'user', content: user }] };
  if (/^gpt-oss/i.test(bare) || /qwen3/i.test(bare)) {
    // open-weight reasoning models: keep reasoning short for speed, leave token headroom for it
    body.max_tokens = maxTokens + 1500;
    body.temperature = temperature;
    if (id === 'groq') {
      if (/gpt-oss/i.test(bare)) {
        body.reasoning_effort = 'low';
        body.include_reasoning = false;
      } else {
        body.reasoning_effort = 'none';
        body.reasoning_format = 'hidden';
      }
    }
  } else if (reasoningModel) {
    body.max_completion_tokens = maxTokens + 1500;
    body.reasoning_effort = 'low';
  } else {
    body.max_tokens = maxTokens;
    body.temperature = temperature;
  }
  const headers = key ? { Authorization: `Bearer ${key}` } : {};
  if (id === 'openrouter') {
    headers['HTTP-Referer'] = 'https://github.com/reprompt';
    headers['X-Title'] = 'RePrompt';
  }
  let data;
  try {
    data = await postJson(`${baseUrl}/chat/completions`, headers, body, signal);
  } catch (e) {
    // A provider may reject an optional speed parameter: retry once with a plain request.
    if (e.status !== 400 || e.modelGone) throw e;
    const plain = { model, messages: body.messages, max_tokens: body.max_tokens || body.max_completion_tokens || maxTokens };
    data = await postJson(`${baseUrl}/chat/completions`, headers, plain, signal);
  }
  return data.choices?.[0]?.message?.content ?? '';
}

/**
 * Claude 5.x models reject sampling params (temperature etc.) and think by default.
 * For a ~1 s rewrite we turn thinking off where the model allows it and use low effort.
 */
export function anthropicSpeedParams(model) {
  const m = model.toLowerCase();
  if (/claude-haiku-5/.test(m)) return { thinking: { type: 'disabled' }, output_config: { effort: 'low' } };
  if (/claude-sonnet-5-5/.test(m)) return { thinking: { type: 'between_tools' }, output_config: { effort: 'low' } };
  if (/claude-(opus|sonnet|fable|mythos)-5|claude-opus-4-[678]|claude-sonnet-4-6/.test(m)) return { output_config: { effort: 'low' } };
  return {}; // older models: plain request
}

async function anthropic(baseUrl, key, model, system, user, maxTokens, _temperature, signal) {
  const data = await postJson(
    `${baseUrl}/messages`,
    { 'x-api-key': key, 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true' },
    { model, system, max_tokens: maxTokens + 1000, messages: [{ role: 'user', content: user }], ...anthropicSpeedParams(model) },
    signal,
  );
  if (data.stop_reason === 'refusal') throw new Error('REFUSAL');
  return (data.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('');
}

async function gemini(baseUrl, key, model, system, user, maxTokens, temperature, signal) {
  const generationConfig = { maxOutputTokens: maxTokens, temperature };
  // 2.5-series models "think" by default, which adds seconds. Turn it off for speed (Pro cannot disable it).
  if (/2\.5-flash/.test(model)) generationConfig.thinkingConfig = { thinkingBudget: 0 };
  const data = await postJson(
    `${baseUrl}/models/${encodeURIComponent(model)}:generateContent`,
    { 'x-goog-api-key': key },
    { systemInstruction: { parts: [{ text: system }] }, contents: [{ role: 'user', parts: [{ text: user }] }], generationConfig },
    signal,
  );
  return (data.candidates?.[0]?.content?.parts || []).map((p) => p.text || '').join('');
}
