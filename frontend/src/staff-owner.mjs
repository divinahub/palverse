// v238: bot owner (managed-by) is edited on the AI Staffs row. The Members popup stays human-only.
const esc = x => String(x == null ? '' : x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// Shown client name. Built-in staff still report "Palverse (built-in)" / "Palverse (builtin)"; the list shows "Palverse".
export function clientLabel(name) {
  const s = String(name ?? '').trim();
  return /^palverse\s*\(\s*built-?in\s*\)$/i.test(s) ? 'Palverse' : s;
}

export function ownerLabel(email) {
  const e = String(email || '').trim();
  return e ? e.split('@')[0] : 'none (owner)';
}

// Same rule the API already enforces: only the workspace owner can assign a manager, and only for an office bot.
// Filler characters and built-in products with no office bot (Video Maker, Facebook Post Writer) do not get a control.
export function ownerEditable(bot, role) {
  if (role !== 'owner') return false;
  if (!bot || !bot.id || bot.real === false || bot.office === false || bot.manager === false) return false;
  return true;
}

export function applyManager(managers, botId, email) {
  return { ...(managers || {}), [botId]: String(email || '').trim().toLowerCase() };
}

export function ownerHTML(bot, email, role, staffName) {
  const label = ownerLabel(email);
  if (!ownerEditable(bot, role)) return `<span class="ownro">${esc(label)}</span>`;
  const who = staffName || bot.name || bot.id;
  return `<button type="button" class="own" data-own="${esc(bot.id)}" aria-haspopup="listbox" aria-label="Owner of ${esc(who)}: ${esc(label)}. Change owner">${esc(label)} <span aria-hidden="true">▾</span></button>`;
}

export function ownerSelectHTML(bot, email, members, staffName) {
  const cur = String(email || '').trim().toLowerCase();
  const list = [...(members || [])];
  if (cur && !list.includes(cur)) list.push(cur);
  const who = staffName || (bot && (bot.name || bot.id)) || 'staff';
  const id = bot && bot.id || '';
  const opts = ['<option value="">none (owner)</option>'].concat(list.map(m => `<option value="${esc(m)}"${m === cur ? ' selected' : ''}>${esc(m)}</option>`));
  return `<select class="own" data-bm="${esc(id)}" aria-label="Owner of ${esc(who)}">${opts.join('')}</select>`;
}

export function staffOwnerLine(bot, email, role, staffName, clientHtml = '') {
  const dev = clientHtml ? '<span class="dev" aria-hidden="true">💻</span>' : '';
  return `<span class="ownline"><span class="who">👤 ${ownerHTML(bot, email, role, staffName)}</span>${dev}${clientHtml}</span>`;
}

export function renderMembers({ tenantName, members, own }) {
  const rows = (members || []).map(m => `<div class="m"><span>${esc(m.email)}<br><small>${esc(m.role)} · ${esc(m.status)}</small></span>${own && m.role != 'owner' ? `<button class="no" data-rm="${esc(m.email)}">Remove</button>` : ''}</div>`).join('');
  const foot = own
    ? `<div class="m inv"><input data-em type="email" placeholder="email to invite" aria-label="Email to invite"><button data-inv>Invite</button></div><small>Invited people sign in with Google using that email.</small>`
    : '<small>Only the owner can invite or remove members.</small>';
  return `<div class="m"><b>Members · ${esc(tenantName)}</b><button data-mx type="button" style="background:none" aria-label="Close">✕</button></div>` + rows + foot;
}

// Click the owner name to open the member list (including "none (owner)"). save() persists; onPaint redraws from that stored map.
export function bindOwnerEditor(root, { getRole, getManagers, getMembers, getBot, getStaffName, save, onPaint, onError }) {
  root.addEventListener('click', async e => {
    const hit = e.target.closest('button.own[data-own], select.own');
    if (!hit || !root.contains(hit)) return;
    e.stopPropagation();
    const btn = e.target.closest('button.own[data-own]');
    if (!btn) return;
    const id = btn.dataset.own;
    const bot = getBot(id);
    if (!ownerEditable(bot, getRole())) return;
    const members = await getMembers();
    const email = (getManagers() || {})[id] || '';
    const hold = document.createElement('span');
    hold.innerHTML = ownerSelectHTML(bot, email, members, getStaffName(id));
    const sel = hold.firstElementChild;
    btn.replaceWith(sel);
    sel.focus();
    const close = () => { if (sel.isConnected) onPaint(id); };
    sel.addEventListener('keydown', ev => { if (ev.key === 'Escape') { ev.stopPropagation(); close(); } });
    sel.addEventListener('blur', () => setTimeout(() => { if (sel.isConnected && !sel.disabled) close(); }, 180));
    sel.addEventListener('change', async () => {
      sel.disabled = true;
      try { await save(id, sel.value); onPaint(id); }
      catch (err) { sel.disabled = false; if (onError) onError(err); else throw err; }
    });
  }, true);
}

export const ownerCSS = `#sp button.own,#sp select.own{background:var(--pv-panel,#232d45);color:#e8edf7;border:1px solid #ffffff33;border-radius:6px;padding:0 5px;margin:0;min-height:0;min-width:0;width:fit-content;max-width:100%;height:auto;font:500 11px/1.35 system-ui;cursor:pointer;text-align:left;box-sizing:border-box;field-sizing:content}#sp button.own{display:inline-flex;align-items:center;gap:2px;white-space:nowrap}#sp button.own:hover,#sp button.own:focus-visible,#sp select.own:focus-visible{border-color:#7fb3ff;outline:2px solid #7fb3ff;outline-offset:1px}#sp .r>span:first-child{flex:1;min-width:0}#sp .mi{display:block}#sp .ownline{display:grid;width:100%;grid-template-columns:118px 16px minmax(0,1fr);align-items:center;column-gap:4px;margin-top:1px;font-size:11px}#sp .ownline .who{display:flex;align-items:center;gap:3px;min-width:0;overflow:hidden}#sp .ownline .dev{width:16px;text-align:left;line-height:1;font-size:12px}#sp .ownline .cl{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#sp select.own,#sp select.own option{flex:0 0 auto;width:fit-content;max-width:100%;font-size:11px}#sp .ownro{color:#d7e6ff;font-size:11px}@media (pointer:coarse){#sp button.own,#sp select.own,#sp select.own option{min-height:0;font-size:11px!important}}`;

export const membersCSS = `#mp .m.inv{align-items:center}#mp .m.inv input,#mp .m.inv button{box-sizing:border-box;height:30px;min-height:30px;padding:0 10px;margin:0;line-height:28px}#mp .m.inv button{display:inline-flex;align-items:center;justify-content:center}#mp .m.inv input{font-size:13px}@media (pointer:coarse){#mp .m.inv input,#mp .m.inv button{height:34px;min-height:34px;font-size:16px!important;line-height:32px}}`;
