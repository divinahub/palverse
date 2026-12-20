// Platform console (Workspaces): pure helpers, tested in console.test.mjs.
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const CMD_RE = /^[a-z0-9][a-z0-9._+-]{0,39}$/;

// A Shell group's tick box: all its commands chosen, some, or none.
export const groupState = (chosen, group) => { const n = group.commands.filter(c => chosen.includes(c)).length; return n === 0 ? 'none' : n === group.commands.length ? 'all' : 'some'; };

// Ticking a group adds all its commands; unticking (or a partly chosen group) removes them.
export const toggleGroup = (chosen, group) => groupState(chosen, group) === 'all'
  ? chosen.filter(c => !group.commands.includes(c)) : [...new Set([...chosen, ...group.commands])].sort();

export const toggleCmd = (chosen, cmd) => chosen.includes(cmd) ? chosen.filter(c => c !== cmd) : [...chosen, cmd].sort();

// Commands typed by hand ("git, rsync  jq"): valid program names only.
export const parseCmds = text => [...new Set(String(text || '').toLowerCase().split(/[\s,]+/).filter(c => CMD_RE.test(c)))];

export const matches = (t, q) => { q = String(q || '').trim().toLowerCase(); return !q || [t.id, t.name, t.owner_email].some(x => String(x || '').toLowerCase().includes(q)); };

export const shellLabel = sh => sh.mode === 'full' ? 'Full shell' : sh.mode === 'list' ? `${sh.commands.length} command${sh.commands.length === 1 ? '' : 's'}` : 'Off';
