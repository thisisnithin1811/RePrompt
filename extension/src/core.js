// RePrompt core: pure functions only (no chrome.* APIs) so it can be unit-tested in Node
// and mirrored 1:1 by research/reprompt_core.py.

const BLOCK_MIN_CHARS = 1200; // paragraphs longer than this are treated as pasted material

/** Detect the most likely intent from the prompt using the shared regex rules. */
export function detectIntent(prompt, config) {
  const text = prompt.toLowerCase();
  let best = null;
  let bestScore = 0;
  for (const intent of config.intents) {
    let score = 0;
    for (const p of intent.patterns) {
      const m = text.match(new RegExp(p, 'gi'));
      if (m) score += m.length;
    }
    if (score > bestScore) {
      bestScore = score;
      best = intent;
    }
  }
  return best ? { id: best.id, guide: best.guide } : { id: 'general', guide: config.default_intent_guide };
}

export function isTrivial(prompt, config) {
  const t = prompt.trim().toLowerCase();
  if (t.length === 0) return true;
  return config.trivial_patterns.some((p) => new RegExp(p, 'i').test(t));
}

/**
 * Replace code fences and very long pasted paragraphs with {{BLOCK_n}} placeholders.
 * They are not sent through the rewriter (faster, cheaper, and guarantees they are not altered).
 */
export function protectBlocks(prompt) {
  const blocks = [];
  let text = prompt.replace(/```[\s\S]*?```/g, (m) => {
    blocks.push(m);
    return `{{BLOCK_${blocks.length}}}`;
  });
  text = text
    .split(/\n{2,}/)
    .map((para) => {
      if (para.length > BLOCK_MIN_CHARS && !/^\{\{BLOCK_\d+\}\}$/.test(para.trim())) {
        blocks.push(para);
        return `{{BLOCK_${blocks.length}}}`;
      }
      return para;
    })
    .join('\n\n');
  return { text, blocks };
}

export function describeBlocks(blocks) {
  return blocks
    .map((b, i) => {
      const lines = b.split('\n').length;
      const lang = (b.match(/^```(\w+)/) || [])[1];
      const kind = b.startsWith('```') ? `code${lang ? ` (${lang})` : ''}` : 'pasted text';
      const first = b.replace(/^```\w*\n?/, '').trim().split('\n')[0].slice(0, 80);
      return `{{BLOCK_${i + 1}}} = ${kind}, ${lines} lines, begins: "${first}"`;
    })
    .join('\n');
}

export function restoreBlocks(text, blocks) {
  let out = text;
  const missing = [];
  blocks.forEach((b, i) => {
    const tag = `{{BLOCK_${i + 1}}}`;
    if (out.includes(tag)) out = out.split(tag).join(b);
    else missing.push(b);
  });
  if (missing.length) out = `${out.trim()}\n\n${missing.join('\n\n')}`;
  return out;
}

/**
 * Map a hostname (and the model label shown in the page) to a style key.
 * A thinking/reasoning model adds "+reasoning" to the site style, e.g. "chatgpt+reasoning".
 */
export function detectTarget(host = '', modelLabel = '') {
  let base = 'generic';
  if (/claude\.ai/.test(host)) base = 'claude';
  else if (/chatgpt\.com|openai\.com/.test(host)) base = 'chatgpt';
  else if (/gemini\.google|aistudio\.google/.test(host)) base = 'gemini';
  else if (/perplexity/.test(host)) base = 'perplexity';
  const thinking = /\b(r1|reasoner|reasoning|think|thinking|extended thinking|o1|o3|o4|o4-mini|deep ?think)\b/i.test(modelLabel);
  return thinking ? `${base}+reasoning` : base;
}

export function targetGuide(target, config) {
  const [base, flag] = String(target).split('+');
  const guide = config.targets[base] || config.targets.generic;
  return flag === 'reasoning' ? `${guide}\n\n${config.reasoning_addendum}` : guide;
}

export function buildContext({ aboutMe, memory, recentPrompts, pageContext, blocksInfo, targetName }) {
  const parts = [];
  if (targetName) parts.push(`Target assistant: ${targetName}`);
  if (aboutMe && aboutMe.trim()) parts.push(`About the person (self-described):\n${aboutMe.trim()}`);
  if (memory && memory.trim()) parts.push(`Learned profile of the person:\n${memory.trim()}`);
  if (recentPrompts && recentPrompts.length)
    parts.push(`Their recent prompts in this session (oldest first):\n${recentPrompts.map((p) => `- ${truncate(p, 300)}`).join('\n')}`);
  if (pageContext && pageContext.trim())
    parts.push(`Current conversation on screen (latest part, truncated):\n${truncate(pageContext.trim(), 1500, true)}`);
  if (blocksInfo) parts.push(`Protected blocks (keep placeholders as-is):\n${blocksInfo}`);
  return parts.length ? parts.join('\n\n') : '(none)';
}

/** Build the system + user messages for the rewriter. */
export function buildMessages({ prompt, config, systemTemplate, mode = 'balanced', target = 'generic', context = {} }) {
  const intent = detectIntent(prompt, config);
  const { text, blocks } = protectBlocks(prompt);
  const system = systemTemplate
    .replace('{{TARGET_GUIDE}}', () => targetGuide(target, config))
    .replace('{{INTENT_GUIDE}}', () => intent.guide)
    .replace('{{MODE_GUIDE}}', () => config.modes[mode] || config.modes.balanced);
  const ctx = buildContext({ ...context, blocksInfo: blocks.length ? describeBlocks(blocks) : '' });
  const user = config.user_template.replace('{{CONTEXT}}', () => ctx).replace('{{PROMPT}}', () => text);
  return { system, user, blocks, intent: intent.id };
}

/** Strip wrappers that models sometimes add despite instructions. */
export function cleanOutput(raw) {
  let t = (raw || '').trim();
  t = t.replace(/^<think>[\s\S]*?<\/think>\s*/i, '');
  t = t.replace(/^(sure|okay|ok)[,!.]?\s*/i, '');
  t = t.replace(/^(here('|’)?s|here is|below is)\s+(the|your|an?)?\s*(rewritten|enhanced|improved|optimi[sz]ed|refined|revised)?\s*(version of the )?prompt\s*:?\s*\n+/i, '');
  t = t.replace(/^(rewritten|enhanced|improved|optimi[sz]ed) prompt\s*:\s*/i, '');
  t = t.replace(/^<<<\s*\n?/, '').replace(/\n?>>>\s*$/, '');
  const fence = t.match(/^```(?:markdown|md|text|txt)?\s*\n([\s\S]*?)\n```$/i);
  if (fence) t = fence[1];
  if (/^"[\s\S]*"$/.test(t) && !t.slice(1, -1).includes('"')) t = t.slice(1, -1);
  return t.trim();
}

/** No-API fallback: deterministic enhancement from the intent guide. */
export function localEnhance(prompt, config, { aboutMe = '', mode = 'balanced' } = {}) {
  const intent = detectIntent(prompt, config).id;
  const extras = {
    coding: 'Provide complete, runnable code (not fragments), explain key decisions briefly, handle edge cases and errors, and include a short usage example or test.',
    writing: 'Make it specific and natural (no clichés or filler), suited to the intended audience and platform, with an appropriate tone and length.',
    analysis: 'Start with a clear conclusion or recommendation, then the supporting reasoning; use a table when comparing options, and note key assumptions and uncertainties.',
    learning: 'Start with the intuition, then the precise details, include a concrete example or analogy, and mention common misconceptions.',
    research: 'Distinguish established facts from uncertain claims, cite sources where possible, and do not invent references.',
    math: 'Show a worked solution step by step, mark the final answer clearly, and verify it.',
    planning: 'Give an actionable, ordered plan with concrete steps, priorities and milestones, tailored to realistic constraints.',
    brainstorm: 'Give diverse options (not variations of one idea), each with a one-line rationale, and highlight your top pick.',
    image: 'Describe subject, composition, setting, lighting, style/medium, color palette, mood and aspect ratio in concrete visual terms.',
    general: 'Be specific and well-structured, and use the most useful format for the answer.',
  };
  const lines = [prompt.trim(), ''];
  if (aboutMe.trim()) lines.push(`Context about me: ${truncate(aboutMe.trim(), 300)}`);
  lines.push(extras[intent] || extras.general);
  if (mode !== 'light') lines.push('If anything important is ambiguous, state your assumptions briefly and proceed.');
  return lines.join('\n');
}

export function fillMemoryPrompt(config, memory, prompts) {
  return {
    system: config.memory_system,
    user: config.memory_user_template
      .replace('{{MEMORY}}', () => (memory && memory.trim() ? memory.trim() : '(empty)'))
      .replace('{{PROMPTS}}', () => prompts.map((p, i) => `${i + 1}. ${truncate(p, 500)}`).join('\n')),
  };
}

export function truncate(s, n, keepEnd = false) {
  if (!s || s.length <= n) return s || '';
  return keepEnd ? `…${s.slice(-n)}` : `${s.slice(0, n)}…`;
}
