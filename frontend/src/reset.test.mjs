import test from 'node:test';
import assert from 'node:assert/strict';
import { allTicked, canReset, nameMatches, resetDialogHTML } from './reset.mjs';

test('only workspace owners and admins can reset', () => {
  assert.equal(canReset({ tenant: { role: 'owner' } }), true);
  assert.equal(canReset({ tenant: { role: 'admin' } }), true);
  assert.equal(canReset({ tenant: { role: 'member' } }), false);
  assert.equal(canReset(null), false);
});

test('confirm needs the workspace name', () => {
  assert.equal(nameMatches('  northwind ', 'Northwind'), true);
  assert.equal(nameMatches('Typing', 'Northwind'), false);
  assert.equal(nameMatches('', ''), false);
});

test('dialog lists each item, ticked and locked, escapes, and starts disabled', () => {
  const html = resetDialogHTML('<b>x</b>', { items: [{ id: 'agents', label: '1 agent fired: Luna' }, { id: 'boss', label: 'Alex starts over' }], brains: [{ id: 'b1', name: 'Codex <me>' }], kept: 'Issues are kept.' });
  assert.match(html, /&lt;b&gt;x&lt;\/b&gt;/);
  assert.match(html, /data-go disabled/);
  assert.equal((html.match(/data-ri=/g) || []).length, 2);
  assert.equal((html.match(/data-ri="[a-z]+" checked disabled/g) || []).length, 2);  // always removed: ticked and locked
  assert.doesNotMatch(html, /data-rb="brains" checked/);  // the brains: optional, not ticked
  assert.match(html, /data-rb="brains"/); assert.match(html, /Codex &lt;me&gt;/);
  assert.match(resetDialogHTML('x', null), /Checking what would be removed/);
});

test('Reset needs every item ticked', () => {
  const items = [{ id: 'agents' }, { id: 'boss' }];
  assert.equal(allTicked(new Set(['agents']), items), false);
  assert.equal(allTicked(new Set(['agents', 'boss']), items), true);
  assert.equal(allTicked(new Set(), []), false);
});
