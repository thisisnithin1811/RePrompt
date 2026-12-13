// Run: node --test extension/tests
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as core from '../src/core.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const config = JSON.parse(readFileSync(join(root, 'prompts/config.json'), 'utf8'));
const system = readFileSync(join(root, 'prompts/system.md'), 'utf8');

test('intent detection', () => {
  assert.equal(core.detectIntent('fix this python function, it throws an exception', config).id, 'coding');
  assert.equal(core.detectIntent('write a linkedin post about my internship', config).id, 'writing');
  assert.equal(core.detectIntent('explain how transformers work', config).id, 'learning');
  assert.equal(core.detectIntent('give me ideas for a startup name', config).id, 'brainstorm');
  assert.equal(core.detectIntent('zzz', config).id, 'general');
});

test('trivial prompts are skipped', () => {
  assert.ok(core.isTrivial('thanks!', config));
  assert.ok(core.isTrivial('ok', config));
  assert.ok(!core.isTrivial('ok now make it shorter', config));
});

test('code blocks are protected and restored verbatim', () => {
  const prompt = 'why does this fail\n\n```python\nprint($1 + "$&")\n```\n\nthanks';
  const { text, blocks } = core.protectBlocks(prompt);
  assert.ok(text.includes('{{BLOCK_1}}'));
  assert.ok(!text.includes('print('));
  assert.equal(core.restoreBlocks('Debug this:\n{{BLOCK_1}}', blocks), 'Debug this:\n' + blocks[0]);
  // missing placeholder gets appended rather than lost
  assert.ok(core.restoreBlocks('Debug this', blocks).endsWith(blocks[0]));
});

test('long pasted paragraphs are protected', () => {
  const para = 'lorem ipsum '.repeat(150);
  const { text, blocks } = core.protectBlocks(`summarize this\n\n${para}`);
  assert.equal(blocks.length, 1);
  assert.equal(text, 'summarize this\n\n{{BLOCK_1}}');
});

test('buildMessages fills every template slot and survives $ patterns', () => {
  const m = core.buildMessages({
    prompt: 'cost is $& and $1',
    config,
    systemTemplate: system,
    target: 'claude',
    context: { aboutMe: 'PhD student', memory: '- works on NLP' },
  });
  assert.ok(!/\{\{(TARGET|INTENT|MODE)_GUIDE\}\}/.test(m.system));
  assert.ok(m.system.includes('XML tags'));
  assert.ok(m.user.includes('cost is $& and $1'));
  assert.ok(m.user.includes('PhD student'));
});

test('target detection', () => {
  assert.equal(core.detectTarget('claude.ai'), 'claude');
  assert.equal(core.detectTarget('chatgpt.com', 'ChatGPT 4o'), 'chatgpt');
  assert.equal(core.detectTarget('chatgpt.com', 'o3'), 'chatgpt+reasoning');
  assert.equal(core.detectTarget('chatgpt.com', 'ChatGPT 5 Thinking'), 'chatgpt+reasoning');
  assert.equal(core.detectTarget('claude.ai', 'Opus 5.5 · Extended thinking'), 'claude+reasoning');
  assert.equal(core.detectTarget('claude.ai', 'Sonnet 5.5'), 'claude');
  assert.equal(core.detectTarget('chat.deepseek.com', 'R1 reasoning'), 'generic+reasoning');
  assert.equal(core.detectTarget('poe.com'), 'generic');
});

test('reasoning style keeps the site style and adds the addendum', () => {
  const g = core.targetGuide('claude+reasoning', config);
  assert.ok(g.includes('XML tags') && g.includes('step by step'));
  assert.ok(!core.targetGuide('claude', config).includes('step by step'));
  assert.equal(core.targetGuide('nonsense', config), config.targets.generic);
});

test('cleanOutput strips wrappers', () => {
  assert.equal(core.cleanOutput("Here's the enhanced prompt:\n\nDo X"), 'Do X');
  assert.equal(core.cleanOutput('```markdown\nDo X\n```'), 'Do X');
  assert.equal(core.cleanOutput('"Do X"'), 'Do X');
  assert.equal(core.cleanOutput('<think>hmm</think>\nDo X'), 'Do X');
  assert.equal(core.cleanOutput('Write a function that returns ```code```'), 'Write a function that returns ```code```');
});

test('localEnhance adds intent guidance and context', () => {
  const out = core.localEnhance('write a python script to parse logs', config, { aboutMe: 'DevOps engineer' });
  assert.ok(out.startsWith('write a python script'));
  assert.ok(out.includes('runnable'));
  assert.ok(out.includes('DevOps engineer'));
});

test('memory prompt', () => {
  const m = core.fillMemoryPrompt(config, '', ['help with my thesis on GNNs']);
  assert.ok(m.user.includes('(empty)'));
  assert.ok(m.user.includes('GNNs'));
});

test('Anthropic requests never send temperature and use speed settings', async () => {
  const { complete } = await import('../src/providers.js');
  const bodies = [];
  globalThis.fetch = async (url, init) => {
    bodies.push({ url, body: JSON.parse(init.body), headers: init.headers });
    return { ok: true, text: async () => JSON.stringify({ stop_reason: 'end_turn', content: [{ type: 'text', text: 'OK' }] }) };
  };
  for (const model of ['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5']) {
    assert.equal(await complete({ id: 'anthropic', apiKey: 'k', model }, { system: 's', user: 'u' }), 'OK');
  }
  for (const { body } of bodies) {
    assert.ok(!('temperature' in body) && !('top_p' in body));
    assert.equal(body.output_config.effort, 'low');
  }
  assert.equal(bodies[0].body.thinking.type, 'disabled');
  assert.equal(bodies[1].body.thinking.type, 'between_tools');
  assert.ok(!('thinking' in bodies[2].body)); // Opus 5.5 rejects disabling thinking
  globalThis.fetch = async () => ({ ok: true, text: async () => JSON.stringify({ stop_reason: 'refusal', content: [] }) });
  await assert.rejects(complete({ id: 'anthropic', apiKey: 'k', model: 'claude-haiku-5-5' }, { system: 's', user: 'u' }), /REFUSAL/);
});

test('retired-model errors are recognised (exact Groq message)', async () => {
  const { isModelGone } = await import('../src/providers.js');
  assert.ok(isModelGone(404, 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.'));
  assert.ok(isModelGone(400, 'The model `x` has been decommissioned and is no longer supported.'));
  assert.ok(!isModelGone(401, 'Invalid API Key'));
  assert.ok(!isModelGone(429, 'Rate limit reached for model `x`'));
});

test('pickModel prefers the best available model and skips retired ones', async () => {
  const { pickModel } = await import('../src/providers.js');
  assert.equal(pickModel('groq', ['openai/gpt-oss-20b', 'openai/gpt-oss-120b', 'whisper-large-v3']), 'openai/gpt-oss-120b');
  assert.equal(pickModel('groq', ['openai/gpt-oss-20b']), 'openai/gpt-oss-20b');
  assert.equal(pickModel('anthropic', ['claude-opus-5-5', 'claude-haiku-6-0']), 'claude-haiku-6-0');
  assert.equal(pickModel('groq', ['some-new-model']), 'some-new-model');
  assert.equal(pickModel('groq', []), null);
});

test('listModels filters non-chat models; gpt-oss on Groq uses low reasoning', async () => {
  const { listModels, complete } = await import('../src/providers.js');
  globalThis.fetch = async () => ({ ok: true, text: async () => JSON.stringify({ data: [{ id: 'openai/gpt-oss-120b' }, { id: 'whisper-large-v3' }, { id: 'meta-llama/llama-guard-4-12b' }, { id: 'old', active: false }] }) });
  assert.deepEqual(await listModels({ id: 'groq', apiKey: 'k' }), ['openai/gpt-oss-120b']);
  let body;
  globalThis.fetch = async (_u, init) => { body = JSON.parse(init.body); return { ok: true, text: async () => JSON.stringify({ choices: [{ message: { content: 'OK' } }] }) }; };
  await complete({ id: 'groq', apiKey: 'k', model: 'openai/gpt-oss-120b' }, { system: 's', user: 'u', maxTokens: 900 });
  assert.equal(body.reasoning_effort, 'low');
  assert.equal(body.include_reasoning, false);
  assert.ok(body.max_tokens >= 2000);
});

test('a rejected optional parameter falls back to a plain request', async () => {
  const { complete } = await import('../src/providers.js');
  const bodies = [];
  globalThis.fetch = async (_u, init) => {
    const b = JSON.parse(init.body); bodies.push(b);
    if ('include_reasoning' in b) return { ok: false, status: 400, text: async () => JSON.stringify({ error: { message: 'property include_reasoning is unsupported' } }) };
    return { ok: true, text: async () => JSON.stringify({ choices: [{ message: { content: 'OK' } }] }) };
  };
  assert.equal(await complete({ id: 'groq', apiKey: 'k', model: 'openai/gpt-oss-120b' }, { system: 's', user: 'u' }), 'OK');
  assert.equal(bodies.length, 2);
  assert.ok(!('reasoning_effort' in bodies[1]));
});

test('every chat site is also a host permission (needed to re-inject into open tabs after an update)', () => {
  const m = JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'manifest.json'), 'utf8'));
  assert.ok(m.permissions.includes('scripting'));
  for (const cs of m.content_scripts) for (const u of cs.matches) assert.ok(m.host_permissions.includes(u), `${u} missing from host_permissions`);
});
