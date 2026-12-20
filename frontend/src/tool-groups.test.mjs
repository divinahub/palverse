// Tool groups for ☰ → Tools and Agent Settings → Tools. Run: node frontend/src/tool-groups.test.mjs
import assert from 'node:assert/strict';
import { groupOf, byGroup, filterBarHTML, matches } from './tool-groups.mjs';
const esc = s => String(s).replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);
assert.equal(groupOf('Marketing'), 'Marketing'); assert.equal(groupOf('Data'), 'Performance'); assert.equal(groupOf('Work'), 'Productivity'); assert.equal(groupOf(''), 'Other'); assert.equal(groupOf('Legal'), 'Legal');
const g = byGroup([{ id: 'a', category: 'Productivity' }, { id: 'b', category: 'Legal' }, { id: 'c', category: 'Marketing' }, { id: 'd', category: 'Social' }]);
assert.deepEqual(g.map(([k, l]) => [k, l.map(x => x.id)]), [['Marketing', ['c', 'd']], ['Productivity', ['a']], ['Legal', ['b']]]);
const h = filterBarHTML(['Marketing', 'Sales'], 'Sales', 'a"b', 'tg', esc);
assert.match(h, /<select name="tgGroup"[^>]*><option value="">All groups<\/option><option value="Marketing">Marketing<\/option><option value="Sales" selected>Sales/);
assert.match(h, /name="tgQuery" value="a&#34;b" placeholder="Filter by keyword"/);
assert(matches('', 'x') && matches('mail OWN', 'Email', 'its own mailbox') && !matches('mail video', 'Email', 'its own mailbox'));
console.log('tool-groups ok');
