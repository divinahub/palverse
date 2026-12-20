// Tool groups (2026-12-16): the ☰ → Tools page and Agent Settings → Tools list tools by business group, with an All / group filter,
// so a long list stays easy to scan. A skill's group is its palverse.json "category"; older categories map onto the groups here.
export const GROUPS = ['Marketing', 'Sales', 'Content', 'Performance', 'Productivity'];
const OLD = { Social: 'Marketing', Communication: 'Sales', Apps: 'Content', Data: 'Performance', Work: 'Productivity', Web: 'Productivity' };

export const groupOf = category => GROUPS.includes(category) ? category : OLD[category] || category || 'Other';

// [[group, items]] in GROUPS order (unknown groups after, alphabetically); only groups that have items.
export function byGroup(items, key = x => x.category) {
  const m = new Map();
  for (const x of items) { const g = groupOf(key(x)); if (!m.has(g)) m.set(g, []); m.get(g).push(x); }
  const rank = g => { const i = GROUPS.indexOf(g); return i < 0 ? GROUPS.length : i; };
  return [...m].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b));
}

// The filter bar: a group dropdown on the left (All groups, then each group that has items), a keyword box on the right.
// name: prefix of the two fields' names (<name>Group, <name>Query).
export function filterBarHTML(groups, current, query, name, esc) {
  const opt = (v, label) => `<option value="${esc(v)}"${(current || '') === v ? ' selected' : ''}>${esc(label)}</option>`;
  return `<div class="tgbar"><select name="${name}Group" aria-label="Group">${opt('', 'All groups')}${groups.map(g => opt(g, g)).join('')}</select>`
    + `<input type="search" name="${name}Query" value="${esc(query || '')}" placeholder="Filter by keyword" aria-label="Filter by keyword" autocomplete="off"></div>`;
}

// Does the item match the keyword (every word, in any of its texts, case ignored)?
export function matches(query, ...texts) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean), hay = texts.join(' ').toLowerCase();
  return words.every(w => hay.includes(w));
}

export const BAR_CSS = (root) => `${root} .tgbar{display:flex;gap:8px;align-items:center;margin-top:8px}${root} .tgbar select{flex:0 1 auto;width:auto;min-width:140px}`
  + `${root} .tgbar input{flex:1 1 160px;min-width:0;width:auto;margin-left:auto;max-width:280px}`;
