// Platform console: 🏢 Workspaces (Palverse master workspace, platform owner only). Every workspace's owner email, access,
// plan (set by Palverse, no charge) and permissions: AI staff to hire, channels, brains & tools, Shell (off / chosen commands / full).
import { esc, groupState, toggleGroup, toggleCmd, parseCmds, matches, shellLabel } from './console.mjs';

const api = async (method, path = '', body) => {
  const r = await fetch('./api/admin/tenants' + path, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Request failed'); return d;
};
const css = `#pvcon{position:fixed;inset:0;background:#000a;z-index:96;color:#eef;font:14px system-ui}
#pvcon .win{position:absolute;left:50%;top:4%;transform:translateX(-50%);width:min(1100px,96vw);max-height:92%;display:flex;flex-direction:column;background:var(--pv-bg2,#0f1d2a);border:1px solid #fff2;border-radius:16px;box-sizing:border-box;overflow:hidden}
#pvcon .hd{display:flex;gap:10px;align-items:center;padding:14px 16px;border-bottom:1px solid #fff1}#pvcon h2{margin:0;flex:1;font:700 18px system-ui}
#pvcon input,#pvcon select{background:rgba(0,0,0,.25);color:#eef;border:1px solid #fff2;border-radius:8px;padding:7px 9px;font:13px system-ui}
#pvcon button{padding:7px 11px;background:rgba(255,255,255,.07);color:#fff;border:1px solid #fff2;border-radius:8px;font:600 13px system-ui;cursor:pointer}
#pvcon button.ok{background:var(--pv-accent,#2b7cff);border-color:var(--pv-accent,#2b7cff)}#pvcon button.bad{background:#7a2232;border-color:#a33}#pvcon button:disabled{opacity:.5;cursor:default}
#pvcon .body{display:grid;grid-template-columns:minmax(280px,1fr) minmax(0,1.5fr);min-height:0;flex:1}
#pvcon .list{overflow:auto;border-right:1px solid #fff1}#pvcon .t{padding:10px 14px;border-bottom:1px solid #fff1;cursor:pointer}#pvcon .t:hover{background:#ffffff0a}#pvcon .t.sel{background:#2b7cff22}
#pvcon .t small,#pvcon .mu{color:#9ab}#pvcon .tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:#ffffff14;margin-left:4px}#pvcon .tag.off{background:#5a3d14;color:#ffd79a}#pvcon .tag.on{background:#14432a;color:#9be0b0}
#pvcon .det{overflow:auto;padding:14px 16px}#pvcon .box{padding:12px;background:rgba(255,255,255,.04);border:1px solid #fff1;border-radius:12px;margin-bottom:12px}
#pvcon .box>b{display:block;font:700 11px system-ui;letter-spacing:.6px;text-transform:uppercase;color:#7fb3ff;margin-bottom:8px}
#pvcon .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}#pvcon label.ck{display:inline-flex;gap:6px;align-items:center;margin:3px 12px 3px 0;cursor:pointer}
#pvcon .grp{padding:8px;border:1px solid #fff1;border-radius:10px;margin:6px 0}#pvcon .cmds{display:flex;flex-wrap:wrap;gap:4px 10px;margin:4px 0 0 24px}#pvcon code{font:12px ui-monospace,monospace}
#pvcon .msg{padding:8px 10px;border-radius:8px;margin-bottom:10px}#pvcon .msg.ok{background:#14432a;border:1px solid #2e7d4f}#pvcon .msg.err{background:#4a1f2a;border:1px solid #a33}
@media(max-width:760px){#pvcon .body{grid-template-columns:1fr}#pvcon .list{max-height:35vh;border-right:0;border-bottom:1px solid #fff1}}`;

let root, S;
const cur = () => S.data?.tenants.find(t => t.id === S.sel);

function listHTML() {
  const rows = (S.data?.tenants || []).filter(t => matches(t, S.q));
  return rows.map(t => `<div class="t${t.id === S.sel ? ' sel' : ''}" data-pick="${esc(t.id)}"><b>${esc(t.name)}</b>${t.suspended ? '<span class="tag off">Paused</span>' : ''}${t.admin ? '<span class="tag on">Master</span>' : ''}
    <br><small>${esc(t.owner_email || '—')} · ${esc(planName(t.plan))} · ${t.members} member${t.members == 1 ? '' : 's'} · ${t.staff} staff · Shell: ${esc(shellLabel(t.perms.shell))}</small></div>`).join('') || '<p class="mu" style="padding:14px">No workspace matches.</p>';
}
const planName = id => (S.data?.plans.find(p => p.id === id) || {}).name || id;
const ck = (sec, id, label, on) => `<label class="ck"><input type="checkbox" data-perm="${sec}" value="${esc(id)}"${on ? ' checked' : ''}> ${esc(label)}</label>`;

function detailHTML() {
  const t = cur(); if (!t) return '<p class="mu">Pick a workspace on the left.</p>';
  const c = S.data.catalog, P = S.draft, sh = P.shell, dis = S.busy ? ' disabled' : '';
  const groups = c.shell_groups.map(g => { const st = groupState(sh.commands, g);
    return `<div class="grp"><label class="ck"><input type="checkbox" data-group="${esc(g.id)}"${st === 'all' ? ' checked' : ''}${st === 'some' ? ' data-some' : ''}> <b>${esc(g.label)}</b></label>
      <div class="cmds">${g.commands.map(x => `<label class="ck"><input type="checkbox" data-cmd="${esc(x)}"${sh.commands.includes(x) ? ' checked' : ''}> <code>${esc(x)}</code></label>`).join('')}</div></div>`; }).join('');
  const known = new Set(c.shell_groups.flatMap(g => g.commands)), extra = sh.commands.filter(x => !known.has(x));
  const pk = '';
  const del = '';
  return `${S.msg ? `<div class="msg ${S.msg.ok ? 'ok' : 'err'}" role="status">${esc(S.msg.text)}</div>` : ''}
  <h3 style="margin:0 0 4px">${esc(t.name)} <small class="mu">${esc(t.id)}</small></h3>
  <p class="mu" style="margin:0 0 12px">${t.members} members · ${t.staff} AI staff${t.unlimited ? ' · no plan limits' : ''}</p>
  <div class="box"><b>Owner email</b>
    <div class="row"><input data-f="owner" value="${esc(S.owner)}" style="flex:1;min-width:220px" autocomplete="off"${t.admin ? ' disabled' : ''}>
    <select data-f="oldRole"${t.admin ? ' disabled' : ''}><option value="admin">old owner → admin</option><option value="member">old owner → member</option><option value="remove">remove old owner</option></select>
    <button class="ok" data-save="owner"${dis}${t.admin ? ' disabled' : ''}>Change owner</button></div>
    ${t.admin ? '<small class="mu">The master workspace keeps its owner.</small>' : ''}</div>
  <div class="box"><b>Access</b><div class="row"><span style="flex:1">${t.suspended ? '⏸ Paused: members cannot use this workspace and its Telegram bots answer that it is paused.' : '🟢 Active'}</span>
    ${t.admin ? '' : `<button class="${t.suspended ? 'ok' : 'bad'}" data-save="access"${dis}>${t.suspended ? 'Restore access' : 'Pause workspace'}</button>`}</div></div>
  ${del}
  <div class="box"><b>Plan (set by Palverse, no charge)</b><div class="row">
    <select data-f="plan">${S.data.plans.map(p => `<option value="${esc(p.id)}"${p.id === S.plan ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select>
    <button class="ok" data-save="plan"${dis}>Set plan</button></div>
    <small class="mu">A plan set here starts now and renews monthly like any plan. "No limits" lifts every plan limit.</small></div>
  <div class="box"><b>Permissions</b>
    <p class="mu" style="margin:0 0 4px">AI staff they may hire</p><div>${c.hire.map(x => ck('hire', x.id, x.label, P.hire[x.id])).join('')}</div>
    <p class="mu" style="margin:10px 0 4px">Channels</p><div>${c.channels.map(x => ck('channels', x.id, x.label, P.channels[x.id])).join('')}</div>
    <p class="mu" style="margin:10px 0 4px">Brains &amp; tools</p><div>${c.brains.map(x => ck('brains', x.id, x.label, P.brains[x.id])).join('')}</div>
    ${c.computers ? `<p class="mu" style="margin:10px 0 4px">Computers: the owner's own use of paired computers (off by default)</p><div>${c.computers.map(x => ck('computers', x.id, x.label, P.computers?.[x.id])).join('')}</div>` : ''}
    ${pk}
    <p class="mu" style="margin:10px 0 4px">Shell on the agent host</p>
    <div>${[['off', 'Off'], ['list', 'Only chosen commands'], ['full', 'Full shell (root)']].map(([m, l]) => `<label class="ck"><input type="radio" name="shmode" value="${m}"${sh.mode === m ? ' checked' : ''}> ${l}</label>`).join('')}</div>
    ${sh.mode === 'full' ? '<p class="msg err" style="margin:8px 0">Full shell is root on the shared agent host: this workspace\'s agents could read other workspaces\' files and our server setup.</p>' : ''}
    ${sh.mode === 'list' ? `<p class="mu" style="margin:8px 0 2px">Tick a group for all its commands, or single commands. Each runs with any arguments; anything not listed is refused.</p>${groups}
      <div class="row"><input data-f="extra" placeholder="Other commands, e.g. rsync jq" style="flex:1"><button data-addcmd>Add</button></div>
      ${extra.length ? `<div class="cmds" style="margin-left:0">${extra.map(x => `<label class="ck"><input type="checkbox" data-cmd="${esc(x)}" checked> <code>${esc(x)}</code></label>`).join('')}</div>` : ''}
      <small class="mu">${sh.commands.length} chosen.</small>` : ''}
    <div class="row" style="margin-top:12px"><button class="ok" data-save="perms"${dis}>Save permissions</button></div></div>`;
}


function render() {
  if (!root) return;
  const list = root.querySelector('.list'), det = root.querySelector('.det'), top = list.scrollTop, dtop = det.scrollTop;
  list.innerHTML = S.data ? listHTML() : `<p class="mu" style="padding:14px">${S.err ? esc(S.err) : 'Loading…'}</p>`;
  det.innerHTML = S.data ? detailHTML() : '';
  det.querySelectorAll('[data-some]').forEach(x => { x.indeterminate = true; });
  list.scrollTop = top; det.scrollTop = dtop;
}
function pick(id) {
  const t = S.data.tenants.find(x => x.id === id); if (!t) return;
  S.sel = id; S.msg = null; S.owner = t.owner_email; S.plan = t.plan;
  S.draft = JSON.parse(JSON.stringify(t.perms)); render();
}
async function load(keep) {
  try { S.data = await api('GET'); S.err = ''; } catch (e) { S.err = e.message; }
  if (S.data && (keep || !S.sel) && S.data.tenants.length) pick(keep || S.sel || S.data.tenants[0].id); else render();
}
async function save(what) {
  const t = cur(); if (!t || S.busy) return;
  const body = what === 'owner' ? { email: S.owner, old_role: root.querySelector('[data-f="oldRole"]').value }
    : what === 'access' ? { suspended: !t.suspended }
    : what === 'plan' ? { plan: S.plan } : S.draft;
  if (what === 'access' && !t.suspended && !confirm(`Pause ${t.name}? Its members cannot use it until you restore access.`)) return;
  if (what === 'perms' && S.draft.shell.mode === 'full' && t.perms.shell.mode !== 'full' && !confirm('Give this workspace a full root shell on the shared agent host?')) return;
  S.busy = true; render();
  try { const row = await api('PUT', `/${encodeURIComponent(t.id)}/${what}`, body); Object.assign(t, row); pick(t.id); S.msg = { ok: true, text: { owner: 'Owner changed.', access: row.suspended ? 'Workspace paused.' : 'Access restored.', plan: 'Plan set.', perms: 'Permissions saved.' }[what] }; }
  catch (e) { S.msg = { ok: false, text: e.message }; }
  S.busy = false; render();
}

export function openConsole() {
  if (!document.getElementById('pvconcss')) { const s = document.createElement('style'); s.id = 'pvconcss'; s.textContent = css; document.head.appendChild(s); }
  S = { data: null, q: '', sel: '', draft: null, msg: null, busy: false, owner: '', plan: '', err: '', del: null };
  root?.remove(); root = document.createElement('div'); root.id = 'pvcon';
  root.innerHTML = `<div class="win" role="dialog" aria-label="Workspaces"><div class="hd"><h2>🏢 Workspaces</h2><input data-f="q" placeholder="Search name, id or owner email" style="width:min(280px,40vw)"><button data-x aria-label="Close">✕</button></div><div class="body"><div class="list"></div><div class="det"></div></div></div>`;
  document.body.appendChild(root);
  root.addEventListener('click', e => {
    if (e.target === root || e.target.closest('[data-x]')) { root.remove(); root = null; return; }
    const p = e.target.closest('[data-pick]'); if (p) return pick(p.dataset.pick);
    const s = e.target.closest('[data-save]'); if (s) return save(s.dataset.save);
    if (e.target.closest('[data-addcmd]')) { const f = root.querySelector('[data-f="extra"]'); S.draft.shell.commands = [...new Set([...S.draft.shell.commands, ...parseCmds(f.value)])].sort(); return render(); }
  });
  root.addEventListener('change', e => {
    const x = e.target, d = S.draft; if (!d) return;
    if (x.dataset.perm) { d[x.dataset.perm][x.value] = x.checked; return; }
    if (x.name === 'shmode') { d.shell.mode = x.value; return render(); }
    if (x.dataset.group) { d.shell.commands = toggleGroup(d.shell.commands, S.data.catalog.shell_groups.find(g => g.id === x.dataset.group)); return render(); }
    if (x.dataset.cmd) { d.shell.commands = toggleCmd(d.shell.commands, x.dataset.cmd); return render(); }
    if (x.dataset.f === 'plan') S.plan = x.value;
  });
  root.addEventListener('input', e => {
    const f = e.target.dataset.f;
    if (f === 'q') { S.q = e.target.value; root.querySelector('.list').innerHTML = listHTML(); }
    else if (f === 'owner') S.owner = e.target.value;
  });
  addEventListener('keydown', function k(e) { if (!root) return removeEventListener('keydown', k); if (e.key === 'Escape') { root.remove(); root = null; } });
  render(); load();
}
