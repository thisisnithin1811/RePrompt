// Prints buildMessages output for every dataset prompt (JS side) as JSON lines.
import { readFileSync } from 'node:fs';
import * as core from '../extension/src/core.js';
const [cfgPath, sysPath, dataPath] = process.argv.slice(2);
const config = JSON.parse(readFileSync(cfgPath, 'utf8'));
const system = readFileSync(sysPath, 'utf8');
for (const line of readFileSync(dataPath, 'utf8').split('\n').filter(Boolean)) {
  const it = JSON.parse(line);
  const m = core.buildMessages({ prompt: it.prompt, config, systemTemplate: system, mode: 'balanced', target: process.argv[5] || 'claude', context: { aboutMe: it.profile || '', targetName: 'claude' } });
  console.log(JSON.stringify({ id: it.id, system: m.system, user: m.user, intent: m.intent }));
}
