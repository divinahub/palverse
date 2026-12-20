import test from 'node:test';
import assert from 'node:assert/strict';
import { statusParts, kfmt, dfmt, cfmt } from './turnstatus.mjs';

test('numbers read like a coding agent footer', () => {
  assert.deepEqual([kfmt(12), kfmt(12600), kfmt(1300000), kfmt(200000)], ['12', '13k', '1.3m', '200k']);
  assert.deepEqual([dfmt(400), dfmt(3100), dfmt(912000)], ['400ms', '3s', '15m 12s']);
});

test('ready, model, tokens, context bar and the last turn', () => {
  const p = statusParts({ ok: true, ms: 3100, model: 'claude-opus-5-5', in: 14100, out: 45, context: 12100, window: 1000000 });
  assert.deepEqual(p.map(x => x.text), ['– ready', 'claude-opus-5-5', '14k in · 45 out', '[░░░░░░░░░░] 1% 12k/1m', '✓ 3s']);
  assert.equal(p[4].title, 'The last turn finished successfully and took 3s');
});

test('thinking hides the last time; a failure and a nearly full context stand out', () => {
  assert.deepEqual(statusParts({ ms: 3000, ok: true, model: 'gpt-5' }, true).map(x => x.text), ['● thinking', 'gpt-5']);
  const p = statusParts({ ok: false, ms: 65000, context: 170000, window: 200000 });
  assert.deepEqual(p.map(x => x.cls || ''), ['ok', 'warn', 'bad']);
  assert.equal(p[2].text, '✗ 1m 5s');
  assert.deepEqual(statusParts({ context: 5000 }).map(x => x.text), ['– ready', 'context 5k']);  // no window known
  assert.deepEqual(statusParts({ model: 'Codex', ok: true }).map(x => x.text), ['– ready', 'Codex', '✓ done']);  // no time known
  assert.equal(statusParts({ ok: false }).at(-1).text, '✗ failed');
});

test('a turn on an API key shows what it cost', () => {
  assert.deepEqual([cfmt(0.0076), cfmt(0.052), cfmt(1.254), cfmt(0)], ['$0.0076', '$0.052', '$1.25', '$0']);
  const p = statusParts({ ok: true, ms: 2000, model: 'OpenAI · gpt-6.1-terra', in: 1000, out: 20, cost: 0.0012 });
  assert.deepEqual(p.map(x => x.text), ['– ready', 'OpenAI · gpt-6.1-terra', '1k in · 20 out', '$0.0012', '✓ 2s']);
});
