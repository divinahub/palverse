import test from 'node:test';
import assert from 'node:assert/strict';
import { groupState, toggleGroup, toggleCmd, parseCmds, matches, shellLabel, esc } from './console.mjs';

const git = { id: 'git', commands: ['git'] }, files = { id: 'files', commands: ['cp', 'ls', 'mv'] };

test('shell groups: all, some, none and toggling', () => {
  assert.equal(groupState([], files), 'none');
  assert.equal(groupState(['ls'], files), 'some');
  assert.equal(groupState(['cp', 'ls', 'mv', 'git'], files), 'all');
  assert.deepEqual(toggleGroup(['ls', 'git'], files), ['cp', 'git', 'ls', 'mv']);  // partly chosen -> all
  assert.deepEqual(toggleGroup(['cp', 'ls', 'mv', 'git'], files), ['git']);       // all -> none of that group
  assert.deepEqual(toggleCmd(['git'], 'ls'), ['git', 'ls']);
  assert.deepEqual(toggleCmd(['git', 'ls'], 'git'), ['ls']);
  assert.equal(groupState(['git'], git), 'all');
});

test('typed commands keep only program names', () => {
  assert.deepEqual(parseCmds('rsync, JQ  rm -rf ../x'), ['rsync', 'jq', 'rm']);
  assert.deepEqual(parseCmds('a b;c'), ['a']);
});

test('search and labels', () => {
  const t = { id: 'acme', name: 'Acme Co', owner_email: 'boss@acme.test' };
  assert.ok(matches(t, 'BOSS') && matches(t, '') && !matches(t, 'zeta'));
  assert.equal(shellLabel({ mode: 'list', commands: ['git'] }), '1 command');
  assert.equal(shellLabel({ mode: 'off', commands: [] }), 'Off');
  assert.equal(esc('<b>'), '&lt;b&gt;');
});
