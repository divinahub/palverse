import test from 'node:test';
import assert from 'node:assert/strict';
import { applyManager, clientLabel, ownerHTML, ownerLabel, ownerSelectHTML, ownerEditable, renderMembers } from './staff-owner.mjs';

const alex = { id: 'alpha', name: 'Alex · Strategy' };
const wren = { id: 'web-1', name: 'Website Builder', note: 'Builds your websites' };
const juno = { id: 'juno', name: 'Video Maker', office: false };
const filler = { id: 'alpha', name: 'Nora', real: false };

test('members popup keeps invites and has no bot section', () => {
  const html = renderMembers({
    tenantName: 'Palverse', own: true,
    members: [{ email: 'ada@palverse.test', role: 'owner', status: 'active' }, { email: 'bob@palverse.test', role: 'member', status: 'invited' }],
  });
  assert.match(html, /Members · Palverse/);
  assert.match(html, /data-inv/);
  assert.match(html, /data-rm="bob@palverse\.test"/);
  assert.doesNotMatch(html, /data-rm="ada@palverse\.test"/);
  assert.doesNotMatch(html, /Bots ·/);
  assert.doesNotMatch(html, /data-bm|data-brn|data-brm|data-cn|data-as-open|Managed by|🗑|🔑/);
  const guest = renderMembers({ tenantName: 'Palverse', own: false, members: [{ email: 'ada@palverse.test', role: 'owner', status: 'active' }] });
  assert.match(guest, /Only the owner can invite or remove members/);
  assert.doesNotMatch(guest, /data-inv|data-rm|Bots ·/);
});

test('built-in client displays as Palverse', () => {
  assert.equal(clientLabel('Palverse (built-in)'), 'Palverse');
  assert.equal(clientLabel('Palverse (builtin)'), 'Palverse');
  assert.equal(clientLabel('  Palverse (built-in) '), 'Palverse');
  for (const name of ['Palverse', 'macOS', 'Windows', 'Linux', 'Chrome', 'desk', 'Safari']) assert.equal(clientLabel(name), name);
});

test('owner name opens an editor, including none (owner)', () => {
  assert.equal(ownerLabel(''), 'none (owner)');
  assert.equal(ownerLabel('ada@palverse.test'), 'ada');
  const empty = ownerHTML(alex, '', 'owner', 'Alex');
  assert.match(empty, /data-own="alpha"/);
  assert.match(empty, />none \(owner\) </);
  assert.match(empty, /aria-label="Owner of Alex: none \(owner\)\. Change owner"/);
  const sel = ownerSelectHTML(alex, '', ['ada@palverse.test', 'bob@palverse.test'], 'Alex');
  assert.match(sel, /<option value="">none \(owner\)<\/option>/);
  assert.match(sel, /value="ada@palverse\.test"/);
  assert.match(sel, /value="bob@palverse\.test"/);
  assert.doesNotMatch(sel, /data-cn|data-brm|Regenerate|🗑/);
});

test('choosing an owner persists in the manager map and redraws', () => {
  let managers = { alpha: '', beta: 'keep@other.test' };
  managers = applyManager(managers, 'alpha', 'Bob@Palverse.test');
  assert.equal(managers.alpha, 'bob@palverse.test');
  assert.equal(managers.beta, 'keep@other.test');
  const saved = ownerHTML(alex, managers.alpha, 'owner', 'Alex');
  assert.match(saved, />bob </);
  assert.match(saved, /data-own="alpha"/);
  const again = ownerSelectHTML(alex, managers.alpha, ['ada@palverse.test', 'bob@palverse.test'], 'Alex');
  assert.match(again, /value="bob@palverse\.test" selected/);
  managers = applyManager(managers, 'alpha', '');
  assert.equal(managers.alpha, '');
  assert.equal(managers.beta, 'keep@other.test');
  assert.equal(ownerLabel(managers.alpha), 'none (owner)');
  assert.match(ownerHTML(alex, managers.alpha, 'owner', 'Alex'), />none \(owner\) </);
});

test('current owner stays selectable when they are missing from the member list', () => {
  const sel = ownerSelectHTML(alex, 'gone@palverse.test', ['ada@palverse.test'], 'Alex');
  assert.match(sel, /value="gone@palverse\.test" selected/);
  assert.match(sel, /none \(owner\)/);
});

test('non-owners and unsupported built-in staff get no owner control', () => {
  assert.equal(ownerEditable(alex, 'member'), false);
  assert.equal(ownerEditable(alex, 'admin'), false);
  assert.equal(ownerEditable(alex, 'owner'), true);
  assert.equal(ownerEditable(wren, 'owner'), true);
  assert.equal(ownerEditable(juno, 'owner'), false);
  assert.equal(ownerEditable(filler, 'owner'), false);
  assert.equal(ownerEditable({ id: 'quill', manager: false }, 'owner'), false);
  for (const [bot, role] of [[alex, 'member'], [alex, 'admin'], [juno, 'owner'], [filler, 'owner']]) {
    const html = ownerHTML(bot, '', role, bot.name);
    assert.doesNotMatch(html, /data-own|data-bm|<button|<select/);
    assert.match(html, /none \(owner\)/);
  }
  assert.match(ownerHTML(wren, 'ada@palverse.test', 'owner', 'Wren'), /data-own="web-1"/);
});
