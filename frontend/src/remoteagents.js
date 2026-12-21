// Remote Agents (platform owner): Chrome instances on the Selenium Grid and Claude Code sessions on the agent host.
// Also Agents → Sessions (openRemoteAgents({workspace: true}), workspace owner/admin): only this workspace's agent sessions, through
// /api/sessions (api-py remote_agents.ws_api), filtered by agent and time; no Chrome, no workspace filter, no host details.
let WS = false;
import { statusHTML } from './turnstatus.mjs';  // the session's status line: – ready │ model │ tokens │ context │ ✓ 3s
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = async (method, path='', body) => {
  const r = await fetch((WS ? './api/sessions' : './api/ra')+path, {method, credentials:'same-origin', headers:{'content-type':'application/json'}, body:body ? JSON.stringify(body) : undefined});
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Request failed'); return d;
};
const ago = t => { if (!t) return ''; const s = Math.max(0, Date.now()/1000 - (typeof t === 'number' ? t : Date.parse(t)/1000)); return s < 90 ? Math.round(s)+'s ago' : s < 5400 ? Math.round(s/60)+' min ago' : Math.round(s/3600)+' h ago'; };
const STATUS = {running:'⏳ Working', idle:'✅ Ready', failed:'❌ Failed', stopped:'⏹ Stopped'};
const realUrl = x => x.url && !/^(data:|about:|chrome:)/.test(x.url);
const pageName = x => (x.title && x.title !== x.url) ? x.title : realUrl(x) ? x.url : 'Blank page';
let root, timer;
let st;
const fresh = () => ({tab:'claude', info:null, busy:false, error:'', chrome:null, sel:null, shot:null, text:null, js:'return document.title', jsOut:null, url:'https://', label:'', profile:'', confirmClose:false,
  pool:[], brainId:null, agents:[], names:{}, agentId:null, range:localStorage.getItem('pv-ra-range') || 'all', fTen:WS ? '' : localStorage.getItem('pv-ra-ten') || '', fAgent:localStorage.getItem(WS ? 'pv-ses-agent' : 'pv-ra-agent') || '', from:'', to:'', group:localStorage.getItem('pv-ra-group') === '1', poolSession:null, conn:null, connOpen:null, claude:null, cid:null, events:[], next:0, session:null, prompt:'', model:'', reply:''});
const css = `#rap{position:fixed;inset:0;background:#000a;z-index:95;color:#eef;font:14px system-ui}#rap .window{position:absolute;inset:4%;padding:18px;border-radius:16px;border:1px solid #fff2;background:var(--pv-bg2);display:flex;flex-direction:column;box-sizing:border-box}#rap .ra-gh{display:block;margin:12px 2px 2px;color:#7fb3ff;font-weight:700;letter-spacing:.3px}#rap .head,#rap .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}#rap h2{flex:1;margin:0;font-size:20px}#rap .tabs button.on{background:var(--pv-accent,#086fe2)}#rap .body{display:grid;grid-template-columns:minmax(260px,1fr) minmax(0,2fr);gap:12px;flex:1;min-height:0;padding-top:12px}#rap .col{overflow:auto;min-height:0}#rap .box{padding:12px;background:var(--pv-panel2);border:1px solid #fff1;border-radius:12px;margin:0 0 10px}#rap .item{display:block;width:100%;text-align:left;margin:6px 0;padding:9px;border-radius:10px;background:var(--pv-panel);border:1px solid #fff2;color:#eef;cursor:pointer}#rap .item.on{border-color:var(--pv-accent,#086fe2);box-shadow:0 0 0 1px var(--pv-accent,#086fe2)}#rap .item small,#rap .muted,#rap small{color:#9ab}#rap .tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:#ffffff1a;margin-left:4px}#rap .tag.ext{background:#6b4a1a}#rap input,#rap textarea,#rap select{box-sizing:border-box;width:100%;background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:8px;font:13px system-ui}#rap textarea{min-height:70px;resize:vertical;font-family:ui-monospace,monospace}#rap button{padding:7px 11px;background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;font:600 13px system-ui;cursor:pointer}#rap button.ok{background:var(--pv-accent,#086fe2)}#rap button.bad{background:#7a2232}#rap button:disabled{opacity:.5;cursor:default}#rap .error{background:#4a1f2a;padding:9px;border-radius:8px}#rap img.shot{max-width:100%;border-radius:8px;border:1px solid #fff2;margin-top:8px;cursor:zoom-in}#rap pre{white-space:pre-wrap;word-break:break-word;background:#0006;padding:9px;border-radius:8px;max-height:320px;overflow:auto;font:12px ui-monospace,monospace}#rap .ev{margin:8px 0;padding:8px 10px;border-radius:10px;background:var(--pv-panel);white-space:pre-wrap}#rap .ev.prompt{background:#0b3a6e;margin-left:15%}#rap .ev.tool,#rap .ev.tool_result{font:12px ui-monospace,monospace;color:#b9c7d6;background:#ffffff0d;padding:5px 9px}#rap .ev.result{border:1px solid #2e7d4f}#rap .ev.result.err,#rap .ev.tool_result.err{border:1px solid #a33}#rap .log{flex:1;overflow:auto;min-height:120px}#rap .grow{flex:1;min-width:0}#rap .cc{padding:4px}#rap .cc-response{position:relative;display:flow-root;padding-left:26px}#rap .cc-response:before{content:'';position:absolute;left:9px;top:10px;bottom:10px;width:2px;background:#ffffff1f}#rap .cc-time{text-align:right;color:#9ab;font-size:12px;margin:14px 0 4px}#rap .cc-who{font:600 12px system-ui;color:#9fb4d8;margin:0 0 4px 2px}#rap .cc-who.ai{color:#63d49c}#rap .cc-user{position:relative;margin:0 0 12px;padding:10px 14px;border-radius:12px;background:rgba(255,255,255,.07);border:1px solid #fff3;white-space:pre-wrap;font-size:14px}#rap .cc-row{position:relative;margin:10px 0}#rap .cc-row>.dot{position:absolute;left:-22px;top:5px;width:10px;height:10px;border-radius:50%;background:#7d8a99;box-shadow:0 0 0 3px var(--pv-bg2)}#rap .dot.green{background:#3fb950}#rap .dot.red{background:#e5534b}#rap .dot.busy{background:#d29922;animation:ccp 1s infinite alternate}@keyframes ccp{to{opacity:.35}}#rap .cc-text{line-height:1.55}#rap .cc-text p{margin:0 0 8px}#rap .cc-text ul,#rap .cc-text ol{margin:0 0 8px;padding-left:20px}#rap .cc-text code{background:rgba(255,255,255,.08);padding:1px 5px;border-radius:5px;font:12px ui-monospace,monospace;color:#ffb4a8}#rap .cc-text a{color:#7fb3ff}
#rap .cc-tbl,#agc .cc-tbl{border-collapse:collapse;margin:4px 0 10px;font-size:13px;display:block;overflow-x:auto}#rap .cc-tbl th,#rap .cc-tbl td,#agc .cc-tbl th,#agc .cc-tbl td{border:1px solid #ffffff26;padding:5px 9px;text-align:left;vertical-align:top}#rap .cc-tbl th,#agc .cc-tbl th{background:#ffffff12}#rap .cc-h{font-weight:700;margin:8px 0 4px}#rap .cc-code{margin:6px 0 10px}#rap .cc-th{margin:0 0 6px;color:#cfd8e3}#rap .cc-th b{color:#fff;margin-right:4px}#rap .cc-io{border:1px solid #fff2;border-radius:10px;overflow:hidden;background:rgba(0,0,0,.25)}#rap .io{display:grid;grid-template-columns:44px minmax(0,1fr);gap:8px;padding:8px 10px}#rap .io+.io{border-top:1px solid #fff1}#rap .io>span{color:#8796a8;font:12px ui-monospace,monospace;padding-top:2px}#rap .io pre{margin:0;padding:0;background:none;max-height:180px;color:#dfe7f0}#rap .io.out pre{background:rgba(255,255,255,.05);padding:4px 6px;border-radius:5px}#rap .io.err pre{color:#ffb3ad}#rap .cc-think summary{cursor:pointer;color:#8796a8;list-style:none}#rap .cc-think summary:before{content:'▸ '}#rap .cc-think[open] summary:before{content:'▾ '}#rap .cc-think pre{margin-top:6px}#rap .cc-meta{font-size:12px;color:#8bd5a0;margin:6px 0 4px}#rap .cc-meta.err{color:#ffb3ad}#rap form>label{display:block;margin:8px 0}#rap form>b{display:block}#rap .window{background:var(--pv-bg2);border:1px solid var(--pv-accent);border-radius:16px;box-shadow:0 10px 40px #000a;color:#eef}#rap .head{padding-bottom:10px;border-bottom:1px solid #fff1}#rap h2{font:700 18px system-ui;color:#fff}#rap .box{background:rgba(255,255,255,.04);border:1px solid #fff1;border-radius:12px}#rap .col:first-child .box>.row>b.grow,#rap form>b,#rap .box>b{font:700 11px system-ui;letter-spacing:.6px;text-transform:uppercase;color:#7fb3ff}#rap .item{background:rgba(255,255,255,.07);border:1px solid #fff1;border-radius:12px;color:#eef;font-weight:600}#rap .item:hover{background:rgba(255,255,255,.11)}#rap .item small{font-weight:500}#rap .item.on{border-color:var(--pv-accent);box-shadow:0 0 0 1px var(--pv-accent)}#rap input,#rap textarea,#rap select{background:rgba(0,0,0,.25);border:1px solid #fff2;border-radius:8px;color:#eef}#rap input:focus,#rap textarea:focus,#rap select:focus{outline:none;border-color:var(--pv-accent)}#rap button{background:rgba(255,255,255,.07);border:1px solid #fff2;border-radius:8px;color:#fff}#rap button:hover:not(:disabled){background:rgba(255,255,255,.12)}#rap button.ok,#rap .tabs button.on{background:var(--pv-accent);border-color:var(--pv-accent)}#rap button.ok:hover:not(:disabled){filter:brightness(1.1);background:var(--pv-accent)}#rap button.bad{background:#7a2232;border-color:#a33}#rap .tag{background:rgba(255,255,255,.08);border:1px solid #fff2;color:#cfe3f5}#rap .tag.ext{background:#5a3d14;border-color:#8a6a2a;color:#ffd79a}#rap small,#rap .muted,#rap .item small{color:#9ab}#rap .error{background:#4a1f2a;border:1px solid #a33}#rap pre{background:rgba(0,0,0,.25)}#rap img.shot{border-color:#fff2}#rap .conn-head{cursor:pointer;user-select:none}#rap .conn-head .chev{color:#7fb3ff;width:14px;text-align:center}#rap .conn-card .ov{display:block;margin-top:4px;color:#cfd8e3;font-family:ui-monospace,monospace;font-size:12px}#rap .conn-card .kv th{width:42%}#rap .conn-card.open{border-color:#ffffff2a}#rap .kv{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}#rap .kv th{width:38%;text-align:left;font-weight:500;color:#9ab;padding:5px 10px 5px 0;vertical-align:top}#rap .kv td{padding:5px 0;color:#eef;word-break:break-all;font-family:ui-monospace,monospace;font-size:12px}#rap .kv tr+tr{border-top:1px solid #ffffff10}#rap .conn-card .sub{margin-top:10px;padding:10px;border:1px solid #fff1;border-radius:10px;background:rgba(255,255,255,.03)}#rap .tag.okt{background:#14432a;border-color:#2e7d4f;color:#9be0b0}@media(max-width:800px){#rap .window{inset:8px;padding:12px}#rap .body{grid-template-columns:1fr}}`;

const stlCss = `#rap .nsm{position:absolute;inset:0;z-index:5;display:grid;place-items:center;background:#000b}#rap .nsm form{width:min(560px,92vw);margin:0;background:#141c30;opacity:1;backdrop-filter:none;border:1px solid #ffffff2b;box-shadow:0 20px 60px #000c}
#rap .nsm label{display:block;margin-top:10px}#rap .nsm textarea{width:100%;box-sizing:border-box;min-height:120px}#rap .nsm select{width:100%}
#rap .ses-stl{display:flex;flex-wrap:wrap;gap:2px 8px;margin-top:8px;padding:7px 10px;border-radius:8px;background:#0b1020;font:12.5px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;color:#b9c4dc}
#rap .ses-stl.turn{margin:2px 0 6px;padding:2px 0;background:none;font-size:12px;color:#8fa0c0}
#rap .ses-stl i{font-style:normal;color:#4a5570}#rap .ses-stl .ok{color:#7fd8a4}#rap .ses-stl .busy{color:#f6db70}#rap .ses-stl .bad{color:#ff8585}#rap .ses-stl .warn{color:#ffb35c}`;
const mobileClaudeCss = `
#rap .slot-status { display:grid; gap:4px; margin-top:8px }
#rap .slot-status small { justify-self:end }
#rap .slot-usage { appearance:none; -webkit-appearance:none; display:block; width:100%; height:8px; border:0; border-radius:999px; overflow:hidden; background:#626c80 }
#rap .slot-usage::-webkit-progress-bar { background:#626c80 }
#rap .slot-usage::-webkit-progress-value { background:var(--pv-accent,#086fe2); border-radius:999px }
#rap .slot-usage::-moz-progress-bar { background:var(--pv-accent,#086fe2); border-radius:999px }
#rap .session-actions { display:flex; align-items:center; gap:8px }
#rap .mobile-heading, #rap .claude-toolbar, #rap .conn-card .mobile-login { display:none }
@media (max-width:800px) {
  #rap .head, #rap .head .tabs { flex-wrap:nowrap; gap:4px }
  #rap .head h2 { font-size:15px; white-space:nowrap }
  #rap .head button { font-size:12px; padding-inline:7px; white-space:nowrap }
  #rap .desktop-heading { display:none }
  #rap .mobile-heading { display:inline }
  #rap .claude-view { grid-template-rows:minmax(0,1fr) }
  #rap .claude-view:not(.show-session) .claude-detail,
  #rap .show-session .claude-list,
  #rap .session-view .head,
  #rap .session-view .workspace-status { display:none }
  #rap .show-session .claude-detail { display:flex; flex-direction:column; gap:8px }
  #rap .show-session .claude-toolbar { display:flex; justify-content:space-between; gap:8px; align-items:center }
  #rap .session-header .session-actions { display:none }
  #rap .claude-detail > .box { flex:1; min-height:0 }
  #rap .session-header { flex-wrap:nowrap; align-items:flex-start }
  #rap .session-title { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  #rap .session-actions { flex:none; flex-direction:column; align-items:flex-end; gap:4px }
  #rap .conn-card .desktop-login { display:none }
  #rap .conn-card .mobile-login { display:block; overflow-wrap:anywhere }
}
`;

function chromeList() {
  const c = st.chrome; if (!c) return '<p class="muted">Loading…</p>';
  const items = c.instances.map(x => `<button class="item${st.sel===x.id?' on':''}" data-sel="${esc(x.id)}"><b>${esc(pageName(x))}</b>${x.via==='external' ? '<span class="tag ext">external</span>' : `<span class="tag">${esc(x.tenant)}</span>`}${x.label ? `<span class="tag">${esc(x.label)}</span>` : ''}${realUrl(x) ? `<br><small>${esc(x.url)}</small>` : ''}<br><small>${esc(x.id.slice(0,8))} · Chrome ${esc(x.version)} · started ${esc(ago(x.start))}</small></button>`).join('');
  return `${connCard('chrome')}<div class="box"><div class="row"><b class="grow">Chrome instances</b><button data-refresh title="Refresh">↻</button></div><small>${c.instances.length} running · ${c.free} free of ${c.total} slots. Idle instances close after 5 minutes.</small>${items || '<p class="muted">No Chrome running.</p>'}</div>
  <form class="box" data-new-chrome><b>New Chrome</b><label><small>Label (optional)</small><input name="label" maxlength="80" value="${esc(st.label)}"></label><label><small>Profile that keeps sign-ins (optional)</small><input name="profile" maxlength="40" placeholder="e.g. gmail" value="${esc(st.profile)}"></label><button class="ok"${st.busy || !c.free ? ' disabled' : ''}>Start Chrome</button></form>`;
}
function chromeDetail() {
  const x = st.chrome?.instances.find(i => i.id === st.sel);
  if (!x) return '<div class="box muted">Select a Chrome instance, or start one.</div>';
  return `<div class="box"><div class="row"><b class="grow">${esc(pageName(x))}</b><small>${esc(x.id)}</small></div>${realUrl(x) ? `<small>${esc(x.url)}</small>` : ''}
    <form class="row" data-open style="margin-top:10px"><input class="grow" name="url" value="${esc(st.url)}" placeholder="https://…" style="width:auto"><button class="ok"${st.busy?' disabled':''}>Open + screenshot</button></form>
    <div class="row" style="margin-top:8px"><button data-shot${st.busy?' disabled':''}>📸 Screenshot</button><button data-text${st.busy?' disabled':''}>📄 Page text</button>${st.confirmClose ? `<button class="bad" data-close-yes>Confirm close</button><button data-close-no>Keep</button>` : `<button class="bad" data-close-chrome${st.busy?' disabled':''}>✕ Close instance</button>`}${x.via==='external' ? '<small>Started outside Palverse: someone may be using it.</small>' : ''}</div>
    ${st.shot ? `<img class="shot" data-zoom src="data:image/png;base64,${st.shot}" alt="Screenshot">` : ''}${st.text != null ? `<pre>${esc(st.text)}</pre>` : ''}</div>
    <form class="box" data-js><b>Run JavaScript in the page</b><small> (use <code>return …</code>; e.g. click, fill a form, list links)</small><textarea name="js">${esc(st.js)}</textarea><button class="ok"${st.busy?' disabled':''}>Run</button>${st.jsOut != null ? `<pre>${esc(st.jsOut)}</pre>` : ''}</form>`;
}
function sessionProfile(session) {
  if (!Object.prototype.hasOwnProperty.call(session, 'brain')) return 'Unknown profile';
  let brain = session.brain;
  if (typeof brain === 'string') {
    try { brain = JSON.parse(brain); }
    catch { return 'Unknown profile'; }
  }
  if (brain?.profile) {
    return brain.name || st.pool.find(b => b.id === brain.profile)?.name || brain.profile;
  }
  if (brain?.auth === 'token') return 'Staff API key';
  const email = st.conn?.claude?.login?.email;
  return email ? `Server profile (current login ${email})` : 'Server profile';
}
const RANGES = [['all', 'Any time'], ['today', 'Today'], ['yesterday', 'Yesterday'], ['thisweek', 'This week'], ['lastweek', 'Last week'], ['thismonth', 'This month'], ['lastmonth', 'Last month'], ['custom', 'Custom range…']];
// [since, until) in Unix seconds for the chosen range, in this computer's time; weeks start on Monday. null = any time.
export function rangeOf(range, from, to, now = new Date()) {
  const day = (y, m, d) => new Date(y, m, d).getTime() / 1000, Y = now.getFullYear(), M = now.getMonth(), D = now.getDate(), mon = D - (now.getDay() + 6) % 7;
  const R = {today: [day(Y, M, D), day(Y, M, D + 1)], yesterday: [day(Y, M, D - 1), day(Y, M, D)], thisweek: [day(Y, M, mon), day(Y, M, mon + 7)],
    lastweek: [day(Y, M, mon - 7), day(Y, M, mon)], thismonth: [day(Y, M, 1), day(Y, M + 1, 1)], lastmonth: [day(Y, M - 1, 1), day(Y, M, 1)]};
  if (range === 'custom') { const p = v => v && v.split('-').map(Number); const f = p(from), t = p(to);  // whole days, both included
    return f || t ? [f ? day(f[0], f[1] - 1, f[2]) : 0, t ? day(t[0], t[1] - 1, t[2] + 1) : day(Y, M, D + 1)] : null; }
  return R[range] || null;
}
const agentName = s => s.agent ? s.agent_name || st.names[s.agent] || s.agent : 'No agent';  // agent_name: api-py names agents of every workspace
function claudeList() {
  const c = st.claude; if (!c) return '<p class="muted">Loading…</p>';
  const item = s => `<button class="item${st.cid===s.id?' on':''}" data-cid="${esc(s.id)}"><b>${esc(s.title)}</b>${WS ? '' : `<span class="tag">${esc(s.tenant)}</span>`}<br><small>${esc(s.kind === 'chat' ? (st.group ? '' : agentName(s) + ' · ') + esc(s.brain_name) + ' · Codex chat' : st.group || !s.agent ? sessionProfile(s) : agentName(s) + ' · ' + sessionProfile(s))}</small><br><small>${STATUS[s.status] || esc(s.status)} · ${s.turns} message${s.turns===1?'':'s'}${s.kind === 'chat' ? '' : ` · $${(s.cost||0).toFixed(2)}`}${s.model ? ' · '+esc(s.model) : ''} · ${esc(ago(s.updated))}</small></button>`;
  const rg = rangeOf(st.range, st.from, st.to);  // also here: an agent host from before ?since= sends every session
  const tens = [...new Map(c.sessions.map(s => [s.tenant, s.tenant_name || s.tenant])).entries()].sort((a, b) => a[1].localeCompare(b[1]));
  const ags = [...new Map(c.sessions.filter(s => s.agent && (!st.fTen || s.tenant === st.fTen)).map(s => [s.tenant + '/' + s.agent, agentName(s) + (st.fTen || WS ? '' : ' · ' + (s.tenant_name || s.tenant))])).entries()].sort((a, b) => a[1].localeCompare(b[1]));
  const list = c.sessions.filter(s => (!rg || (s.updated >= rg[0] && s.updated < rg[1])) && (!st.fTen || s.tenant === st.fTen) && (!st.fAgent || s.tenant + '/' + s.agent === st.fAgent)).sort((a, b) => (b.updated || 0) - (a.updated || 0));  // the latest message first
  let ours;
  if (st.group) { const g = new Map(); list.forEach(s => { const k = s.agent ? (WS ? agentName(s) : `${agentName(s)} · ${s.tenant_name || s.tenant}`) : 'No agent'; if (!g.has(k)) g.set(k, []); g.get(k).push(s); });  // the same name in two workspaces is two agents
    ours = [...g].sort(([a], [b]) => a === 'No agent' ? 1 : b === 'No agent' ? -1 : 0).map(([k, ss]) => `<div class="ra-grp"><small class="ra-gh">${esc(k)} (${ss.length})</small>${ss.map(item).join('')}</div>`).join(''); }
  else ours = list.map(item).join('');
  const pick = (name, label, all, opts, cur) => `<select name="${name}" aria-label="${label}" style="width:auto;max-width:100%"><option value="">${all}</option>${opts.map(([k, l]) => `<option value="${esc(k)}"${cur === k ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
  const filter = `<div class="row ra-filter" style="flex-wrap:wrap;margin:8px 0">${WS ? '' : pick('fTen', 'Workspace', 'All workspaces', tens, st.fTen)}${pick('fAgent', 'Agent', 'All agents', ags, st.fAgent)}<select name="range" aria-label="Last message" style="width:auto">${RANGES.map(([k, l]) => `<option value="${k}"${st.range === k ? ' selected' : ''}>${l}</option>`).join('')}</select>
    ${st.range === 'custom' ? `<input type="date" name="from" value="${esc(st.from)}" aria-label="From" style="width:auto"><input type="date" name="to" value="${esc(st.to)}" aria-label="To" style="width:auto">` : ''}
    <label style="display:flex;gap:6px;align-items:center;margin:0"><input type="checkbox" name="group" style="width:auto"${st.group ? ' checked' : ''}> Group by agent</label></div>`;
  const host = c.host.map(p => `<div class="item" style="cursor:default"><b>PID ${p.pid}</b><span class="tag ext">${esc(p.mode)}</span><br><small>started ${esc(ago(p.started))}</small><br><small style="word-break:break-all">${esc(p.cmd)}</small></div>`).join('');
  return `<div class="box"><div class="row"><b class="grow">Agent sessions</b><button data-refresh title="Refresh">↻</button><button class="ok" data-new-claude>＋ New</button></div>${filter}${ours || `<p class="muted">${st.range === 'all' && !st.fTen && !st.fAgent ? 'No sessions yet.' : 'No sessions match these filters.'}</p>`}</div>
    ${WS ? '' : `<div class="box"><b>Other Claude Code on the host</b><small> (read-only)</small>${host || '<p class="muted">None running.</p>'}</div>`}`;
}
// Links in escaped text: [label](https://…) and bare https://… URLs (a secure link an agent sends, a page it found). Trailing
// punctuation and escaped quotes stay outside the link; code spans are never linked (md splits them off first).
const URL_TAIL = /((?:[.,;:!?)\]]|&(?:quot|#39|gt|lt|amp);)+)$/;
function linkify(h) {
  const a = (href, label) => `<a href="${href}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  return h.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|(https?:\/\/[^\s<]+)/g, (m, label, href, bare) => {
    if (href) return a(href, label);
    const tail = (bare.match(URL_TAIL) || ['', ''])[1], url = bare.slice(0, bare.length - tail.length);
    return url.length > 8 ? a(url, url) + tail : m;
  });
}
// Simple Markdown for Claude's replies: code blocks, inline code, bold, headings, bullet and numbered lists, links.
export function md(text) {  // also Chat's replies (agentchat.js)
  const blocks = String(text ?? '').split(/```/);
  return blocks.map((b, i) => {
    if (i % 2) return `<pre class="cc-code">${esc(b.replace(/^[a-z0-9_-]*\n/i, ''))}</pre>`;
    const inline = t => esc(t).split(/(`[^`]+`)/).map((p, k) => k % 2 ? `<code>${p.slice(1, -1)}</code>` : linkify(p.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>'))).join('');
    let html = '', list = '', rows = [];
    const flushT = () => { if (!rows.length) return; const cells = r => r.replace(/^\s*\||\|\s*$/g, '').split('|').map(c => c.trim());
      const body = rows.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r)), [h, ...rest] = body;
      html += `<table class="cc-tbl"><thead><tr>${cells(h).map(c => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rest.map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`; rows = []; };
    const flush = () => { if (list) { html += `</${list}>`; list = ''; } };
    for (const line of b.split('\n')) {
      if (/^\s*\|.*\|\s*$/.test(line)) { flush(); rows.push(line); continue; }  // a markdown table
      flushT();
      const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*\d+[.)]\s+(.*)/), h = line.match(/^(#{1,4})\s+(.*)/);
      if (ul || ol) { const tag = ul ? 'ul' : 'ol'; if (list !== tag) { flush(); html += `<${tag}>`; list = tag; } html += `<li>${inline((ul || ol)[1])}</li>`; continue; }
      flush();
      if (h) html += `<div class="cc-h">${inline(h[2])}</div>`;
      else if (line.trim()) html += `<p>${inline(line)}</p>`;
    }
    flush(); flushT(); return html;
  }).join('');
}
const clock = ts => ts ? new Date(ts * 1000).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'}) : '';
const dur = ms => ms == null ? '' : ms < 60000 ? Math.round(ms / 1000) + 's' : Math.round(ms / 60000) + ' min';
const firstLine = t => { const l = String(t || '').split('\n'); return l.length > 1 ? l[0] + ' …' : l[0]; };
// Claude Code-style timeline: your message in a box with its time, then a line of steps (dot + tool card with IN/OUT, thoughts, replies).
export function timeline(events, running, agent = '', me = '', session = null) {  // also Chat (agentchat.js)  // agent / me: the names over each reply and each question
  const results = {}; for (const e of events) if (e.kind === 'tool_result' && e.id) results[e.id] = e;
  const out = [], steps = [];
  const flush = () => {
    if (steps.length) out.push(`${agent ? `<div class="cc-who ai">${esc(agent)}</div>` : ''}<div class="cc-response">${steps.splice(0).join('')}</div>`);
  };
  for (const e of events) {
    if (e.kind === 'prompt') { flush(); out.push(`<div class="cc-time">${esc(clock(e.ts))}</div><div class="cc-who">${esc(e.who || me || 'You')}</div><div class="cc-user">${esc(e.show || e.text)}</div>`); continue; }
    if (e.kind === 'thinking') { steps.push(`<div class="cc-row"><i class="dot grey"></i><details class="cc-think"><summary>Thought</summary>${e.text ? `<pre>${esc(e.text)}</pre>` : '<small>(hidden)</small>'}</details></div>`); continue; }
    if (e.kind === 'text') { steps.push(`<div class="cc-row"><i class="dot grey"></i><div class="cc-text">${md(e.text)}</div></div>`); continue; }
    if (e.kind === 'tool') {
      const r = results[e.id], state = !r ? 'busy' : r.error ? 'red' : 'green';
      const body = e.name === 'Skill' ? '' : `<div class="cc-io"><div class="io"><span>IN</span><pre>${esc(e.input || e.text)}</pre></div>${r ? `<div class="io out${r.error ? ' err' : ''}"><span>OUT</span><pre>${esc(r.text || '(no output)')}</pre></div>` : ''}</div>`;
      steps.push(`<div class="cc-row"><i class="dot ${state}"></i><div class="cc-tool"><div class="cc-th"><b>${esc(e.name)}</b> ${esc(e.desc || (e.name === 'Skill' ? e.text : firstLine(e.text)))}</div>${body}</div></div>`); continue;
    }
    if (e.kind === 'tool_result') { if (!e.id || !events.some(x => x.kind === 'tool' && x.id === e.id)) steps.push(`<div class="cc-row"><i class="dot ${e.error ? 'red' : 'green'}"></i><div class="cc-tool"><div class="cc-io"><div class="io out"><span>OUT</span><pre>${esc(e.text)}</pre></div></div></div></div>`); continue; }
    if (e.kind === 'result') steps.push(`<div class="ses-stl turn">${statusHTML(turnMeta(e, session || (st && st.session) || {}), false, esc, false)}</div>`);
    if (e.kind === 'result') steps.push(`<div class="cc-meta${e.error ? ' err' : ''}">${e.error ? '❌ ' + esc(firstLine(e.text)) : 'Done'}${e.cost != null ? ` · $${Number(e.cost).toFixed(3)}` : ''}${e.turns ? ` · ${e.turns} steps` : ''}${e.ms ? ' · ' + dur(e.ms) : ''}</div>`);
  }
  if (running) steps.push('<div class="cc-row"><i class="dot busy"></i><div class="cc-text"><p class="muted">Agent is working…</p></div></div>');
  flush();
  return `<div class="cc">${out.join('')}</div>`;
}
function poolSessionBox() {
  const session = st.poolSession;
  if (!session) return '';
  return `<div class="box"><div class="row"><b class="grow">${esc(session.name)}</b><button data-new-claude>New session</button></div>
    ${session.turns.map(turn => `<div class="ev prompt">${esc(turn.prompt)}</div><div class="ev result">${md(turn.reply)}
      ${turn.screenshot ? `<img class="shot" data-zoom src="data:image/png;base64,${esc(turn.screenshot)}" alt="Remote Chrome screenshot">` : ''}</div>`).join('')}
    <form data-pool-reply><textarea name="reply" maxlength="4000" placeholder="Send the next message…" required>${esc(st.reply)}</textarea><button class="ok"${st.busy ? ' disabled' : ''}>Send</button></form></div>`;
}
function sessionActions(s) {
  const running = s.status === 'running';
  return `<div class="session-actions"><small>${STATUS[s.status] || esc(s.status)} · $${(s.cost||0).toFixed(2)}</small>${running ? '<button class="bad" data-stop>⏹ Stop</button>' : `<button data-delete-claude${st.busy?' disabled':''}>🗑 Delete</button>`}</div>`;
}
function chatBox() {
  const c = st.chat; if (!c || c.chat.id !== st.cid) return '<p class="muted">Loading…</p>';
  const msgs = c.messages.map(m => m.role === 'user'
    ? `<div class="cc-time">${esc(clock(m.ts))}${m.by ? ' · ' + esc(m.by) : ''}</div><div class="cc-user">${esc(m.text)}</div>`
    : `<div class="cc-response"><div class="cc-row"><i class="dot grey"></i><div class="cc-text">${md(m.text)}</div></div></div>`).join('');
  return `<div class="box" style="display:flex;flex-direction:column;height:100%;box-sizing:border-box;margin:0"><div class="row session-header"><b class="grow session-title">${esc(c.chat.title)}</b></div>
    <small class="muted">${esc(c.chat.agent_name)} · ${esc(c.chat.tenant_name || c.chat.tenant)} · 🧠 ${esc(c.chat.brain_name)} · Read-only chat history. The last 40 messages are kept.</small>
    <div class="cc-log" style="flex:1;overflow:auto;margin-top:8px">${msgs || '<p class="muted">No messages kept.</p>'}</div></div>`;
}
function sessionMeta(s) { return turnMeta([...(st.events || [])].reverse().find(e => e.kind === 'result') || {}, s); }  // the session's last turn
function turnMeta(r, s) {  // one turn's result event (agent host parse_events) -> its status line
  const u = r.usage || {};
  let spec = {}; try { spec = typeof s.brain === 'string' ? JSON.parse(s.brain || '{}') || {} : s.brain || {}; } catch {}
  const inp = ['input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'].reduce((n, k) => n + (u[k] || 0), 0);
  const kind = { codex: 'Codex', fireworks: 'Fireworks AI' }[spec.type] || 'Claude Code';  // the brain, then the model it ran
  return { model: `${kind} · ${r.model || s.model || spec.model || 'default model'}`, ok: r.kind ? !r.error : undefined, ms: r.ms ?? undefined,
           in: r.usage ? inp : undefined, out: r.usage ? u.output_tokens || 0 : undefined, context: r.context, window: r.window };
}
function newSessionPopup() {  // Sessions → ＋ New: the agent, its first message, Submit opens the new session as it runs
  const none = !st.agents.length;
  return `<div class="nsm" data-nsm><form class="box" data-new-session role="dialog" aria-modal="true" aria-label="New session"><b>New session</b>
    ${none ? '<p class="muted">No agent here has a Claude Code or Codex brain. Give one a brain in Agent Settings, then come back.</p>'
      : `<label><small>Agent</small><select name="agentId">${st.agents.map(a => `<option value="${esc(a.staff)}"${st.agentId === a.staff ? ' selected' : ''}>${esc(a.name)} · ${esc(a.brain)}</option>`).join('')}</select></label>
    <label><small>Message</small><textarea name="prompt" rows="5" required placeholder="What should the agent do? (Ctrl/⌘+Enter to submit)">${esc(st.prompt)}</textarea></label>
    <small class="muted">Runs as that agent: its brain, tools and workspace.</small>`}
    <div class="row" style="justify-content:flex-end;margin-top:12px"><button type="button" data-new-cancel>Cancel</button>${none ? '' : `<button class="ok"${st.busy ? ' disabled' : ''}>Submit</button>`}</div></form></div>`;
}
function claudeDetail() {
  if (st.cid?.startsWith('chat_')) return chatBox();
  if (st.poolSession) return poolSessionBox();
  if (WS && (st.cid === 'new' || !st.cid)) return `<div class="box"><p class="muted">${st.claude?.sessions?.length ? 'Choose a session on the left.' : 'No sessions yet. ＋ New starts one as one of your agents.'}</p></div>`;
  if (st.cid === 'new' || !st.cid) return `<form class="box" data-start><b>New agent session</b><label><small>Agent</small><select name="agentId">${st.agents.map(a => `<option value="${esc(a.staff)}"${st.agentId === a.staff ? ' selected' : ''}>${esc(a.name)} · ${esc(a.brain)}</option>`).join('')}</select></label>
    ${st.agents.length ? '<small class="muted">Runs as that agent: its brain, tools and workspace.</small>' : '<p class="muted">No agent here has a hosted Claude Code or Codex brain. Assign one in Agent Settings.</p>'}<textarea name="prompt" style="min-height:140px" placeholder="What should the agent do?">${esc(st.prompt)}</textarea><div class="row" style="margin-top:8px"><button class="ok"${st.busy || !st.agentId ? ' disabled' : ''}>Start</button></div></form>`;
  const s = st.session; if (!s) return '<p class="muted">Loading…</p>';
  const running = s.status === 'running';
  return `<div class="box" style="display:flex;flex-direction:column;height:100%;box-sizing:border-box;margin:0"><div class="row session-header"><b class="grow session-title">${esc(s.title)}</b>${sessionActions(s)}</div>${s.error && !running ? `<p class="error">${esc(s.error)}</p>` : ''}
    <small>Profile · ${esc(sessionProfile(s))}</small>
    <div class="log" data-log>${timeline(st.events, running, s.agent ? agentName(s) : '', window.__pvDname?.() || '')}</div>
    <div class="ses-stl" aria-label="Status">${statusHTML(sessionMeta(s), running, esc)}</div>
    <form class="row" data-reply style="margin-top:8px;flex-wrap:nowrap"><textarea class="grow" name="reply" style="min-height:44px" placeholder="${running ? 'Wait for the agent to finish…' : 'Send the next message… (Ctrl/⌘+Enter)'}"${running?' disabled':''}>${esc(st.reply)}</textarea><button class="ok"${running || st.busy || !s.session_id ? ' disabled' : ''}>Send</button></form></div>`;
}
// Connection details helpers (never passwords or tokens).
const kv = rows => `<table class="kv">${rows.filter(r => r && r[1] !== undefined && r[1] !== null && r[1] !== '' && r[1] !== false).map(([k, v, raw]) => `<tr><th>${esc(k)}</th><td>${raw ? v : esc(v)}</td></tr>`).join('')}</table>`;
const pill = (ok, yes, no) => `<span class="tag ${ok ? 'okt' : 'ext'}">${esc(ok ? yes : no)}</span>`;
const since = t => t ? `${new Date(t * 1000).toLocaleString()} (${ago(t)})` : '';
const shortVer = v => String(v || '').split(' (')[0];
function serviceRows(c) {  // shared by both cards: how Palverse reaches the agent service, and the machine it runs on
  const sv = c.service || {}, h = c.host || {};
  return `<div class="sub"><b>Palverse → Agent service</b> ${pill(sv.reachable, 'connected', 'unreachable')}${kv([
    ['Workspace', c.tenant], ['Service URL', sv.url], ['API path', sv.path], ['Auth', sv.auth], ['Config', sv.source]])}</div>
  <div class="sub"><b>Agent host</b>${kv([['Hostname', h.hostname], ['Platform', h.platform], ['Python', h.python], ['Service PID', h.pid], ['Service started', since(h.started)],
    ['Home', h.home], ['Agent sessions folder', h.sessions_dir]])}</div>`;
}
// Connection card at the top of a tab: one overview line; click to expand the full details (never passwords or tokens).
function connCard(kind) {
  const c = st.conn, open = st.connOpen === kind, err = c && (c.error || (kind === 'chrome' ? c.grid?.error : ''));
  const title = kind === 'chrome' ? 'Selenium Grid' : 'Claude Code · Server profile';
  if (!c) return `<div class="box conn-card"><div class="row"><b class="grow">${title}</b><small>Loading connection…</small></div></div>`;
  const g = c.grid || {}, n = (g.nodes || [])[0] || {}, cl = c.claude || {}, lg = cl.login || {};
  const badge = kind === 'chrome' ? pill(g.ok, 'ready', 'unavailable')
    : pill(cl.installed && lg.loggedIn !== false, lg.loggedIn ? 'signed in' : 'installed', cl.installed ? 'signed out' : 'not installed');
  const overview = kind === 'chrome'
    ? [g.host && `${g.host}:${g.port}`, n.version && 'Selenium ' + shortVer(n.version), n.os && n.os.replace(/ \d+(\.\d+)* \w+$/, ''), g.total != null && `${g.total - g.free}/${g.total} slots busy`]
    : [cl.version && 'v' + cl.version, lg.subscriptionType && lg.subscriptionType + ' plan', lg.email, c.host?.hostname && 'on ' + c.host.hostname, `${cl.running ?? 0}/${cl.max_running ?? '?'} working`];
  const mobileLogin = [lg.email, lg.subscriptionType && `${lg.subscriptionType} plan`].filter(Boolean).map(esc).join(' · ');
  const details = !open ? '' : kind === 'chrome'
    ? kv([['URL', g.url], ['Host', g.host], ['Port', g.port], ['Scheme', g.scheme], ['Login', g.user && `${g.user} (${g.auth} auth)`],
        ['Slots', g.total != null && `${g.total - g.free} busy · ${g.free} free · ${g.total} total`], ['Status', g.message], ['Config', g.config], ['Error', g.error]])
      + (g.nodes || []).map((nd, i) => `<div class="sub"><b>Node ${i + 1}</b> ${pill(nd.availability === 'UP' || !nd.availability, nd.availability || 'UP', nd.availability || 'DOWN')}${kv([
        ['Node URI', nd.uri], ['Selenium', nd.version], ['OS', nd.os], ['Max sessions', nd.max_sessions], ['Idle timeout', nd.session_timeout_s && nd.session_timeout_s + ' s'],
        ['Heartbeat', nd.heartbeat_s && nd.heartbeat_s + ' s'],
        ['Browsers', (nd.browsers || []).map(b => `${esc(b.name)} ${b.version ? esc(b.version) + ' ' : ''}· ${b.busy}/${b.slots} busy`).join('<br>'), true]])}</div>`).join('')
      + serviceRows(c)
    : kv([['Binary', cl.path], ['Version', cl.version], ['Signed in', lg.loggedIn === undefined ? '' : lg.loggedIn ? 'yes' : 'no'], ['Method', lg.authMethod], ['Provider', lg.apiProvider],
        ['Plan', lg.subscriptionType], ['Account', lg.email], ['Organisation', lg.orgName], ['Login expires', lg.loginExpiresAt && new Date(lg.loginExpiresAt).toLocaleString()],
        ['Config folder', lg.configDirectory], ['Sessions', `${cl.running ?? 0} working · max ${cl.max_running ?? '?'} at once`], ['Turn timeout', cl.turn_timeout_s && Math.round(cl.turn_timeout_s / 60) + ' min'],
        ['Models', (cl.models || []).join(', ')], ['Pre-approved tools', (cl.allowed_tools || []).length ? cl.allowed_tools.map(esc).join('<br>') : 'host settings.json', true]])
      + serviceRows(c);
  return `<div class="box conn-card${open ? ' open' : ''}"><div class="row conn-head" data-conn-toggle="${kind}" title="${open ? 'Hide' : 'Show'} connection details"><b class="grow">${title}</b>${badge}<button data-conn-refresh title="Refresh connection details">↻</button><span class="chev">${open ? '▾' : '▸'}</span></div>
    <small class="ov${kind === 'claude' ? ' desktop-login' : ''}">${overview.filter(Boolean).map(esc).join(' · ')}</small>${kind === 'claude' && mobileLogin ? `<small class="ov mobile-login">${mobileLogin}</small>` : ''}${err ? `<p class="error">${esc(err)}</p>` : ''}${details}</div>`;
}
function render() {
  const i = st.info;
  const claude = st.tab === 'claude', showSession = claude && Boolean(st.cid);
  const grid = st.chrome || i?.grid;
  const total = claude ? st.claude?.max_running ?? i?.claude?.max_running : grid?.total;
  const used = claude ? st.claude?.sessions.filter(s => s.status === 'running').length ?? i?.claude?.running : grid?.total - grid?.free;
  const top = WS && i?.configured ? '' : i && !i.configured
    ? `<p class="error">The agent host is unreachable${i.error ? ': '+esc(i.error) : ''}.</p>`
    : total > 0 && Number.isFinite(used) && (claude ? i?.claude?.installed : grid?.ok !== false)
      ? `<div class="slot-status"><small>${used}/${total} slots busy</small><progress class="slot-usage" aria-label="${claude ? 'Claude Code' : 'Chrome'} slots in use" value="${used}" max="${total}"></progress></div>` : '';
  // Keep every scroll position across redraws (auto refresh every few seconds); the transcript follows new output only
  // while you are at its bottom. Scroll areas are matched by order, and only when the same view is redrawn.
  const scrollers = () => [...root.querySelectorAll('.col, [data-log]')];
  const view = st.tab + ':' + (st.tab === 'claude' ? st.cid : st.sel), keep = root._view === view ? scrollers().map(e => e.scrollTop) : [];
  const log = root.querySelector('[data-log]'); const stick = !log || root._view !== view || log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
  const focus = document.activeElement && root.contains(document.activeElement) ? document.activeElement.name : null;
  root.innerHTML = `<div class="window${showSession ? ' session-view' : ''}"><div class="head">${WS ? '<h2>🗂 Sessions</h2>' : `<h2>🖥 <span class="desktop-heading">Remote Agents</span><span class="mobile-heading">Agents</span></h2><span class="row tabs"><button data-tab="chrome" class="${st.tab==='chrome'?'on':''}">🌐 Chrome</button><button data-tab="claude" class="${st.tab==='claude'?'on':''}">🤖 Sessions</button></span>`}<button data-x aria-label="Close">✕</button></div><div class="workspace-status">${top}</div>${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}
    <div class="body${claude ? ' claude-view' : ''}${showSession ? ' show-session' : ''}">
      <div class="col${claude ? ' claude-list' : ''}">${claude ? claudeList() : chromeList()}</div>
      <div class="col${claude ? ' claude-detail' : ''}">
        ${showSession ? `<div class="claude-toolbar"><button data-claude-back${st.busy ? ' disabled' : ''}>← Back to sessions</button>${st.session ? sessionActions(st.session) : ''}</div>` : ''}
        ${claude ? claudeDetail() : chromeDetail()}
      </div>
    </div>${st.newOpen ? newSessionPopup() : ''}</div>`;
  scrollers().forEach((e, i) => { if (keep[i] != null) e.scrollTop = keep[i]; });
  root._view = view;
  const nl = root.querySelector('[data-log]'); if (nl && stick) nl.scrollTop = nl.scrollHeight;
  if (focus) { const el = root.querySelector(`[name="${focus}"]`); if (el && !el.disabled) { el.focus(); if (/^(text|search|url|tel|password)$|^textarea$/.test(el.type)) el.setSelectionRange(el.value.length, el.value.length); } }
}
async function loadChrome(quick) { st.chrome = await api('GET', '/chrome' + (quick ? '?details=0' : '')); if (st.sel && !st.chrome.instances.some(i => i.id === st.sel)) { st.sel = null; st.shot = st.text = null; } }
async function loadClaude() {
  const rg = rangeOf(st.range, st.from, st.to), p = new URLSearchParams(rg ? {since: Math.floor(rg[0]), until: Math.floor(rg[1])} : {});
  if (st.fTen || st.fAgent) p.set('limit', 500);  // a workspace or agent filter: older sessions too, not only the 50 latest
  const q = p.toString() ? '?' + p : '';
  const [sessions, wiring, chats] = await Promise.all([api('GET', '/claude' + q), fetch('./api/wiring', {credentials:'same-origin'}).then(r => {
    if (!r.ok) throw Error('Could not load the Brain pool');
    return r.json();
  }), api('GET', '/chats' + (rg ? `?since=${Math.floor(rg[0])}&until=${Math.floor(rg[1])}` : '')).catch(() => ({chats: []}))]);  // Codex agents' chats
  st.claude = {...sessions, sessions: [...sessions.sessions, ...chats.chats]}; st.pool = (wiring.pool || []).filter(b => !b.local);
  if (st.brainId === null || (st.brainId && !st.pool.some(b => b.id === st.brainId))) st.brainId = st.pool[0]?.id || '';
  st.names = Object.fromEntries((wiring.staff || []).map(a => [a.staff, a.name]));
  st.agents = (wiring.staff || []).filter(a => ['claude_code', 'codex'].includes(a.wiring?.brain?.type) && a.wiring.brain.id && !a.wiring.brain.local)  // agents a session can run as
    .map(a => ({staff: a.staff, name: a.name, brain: a.wiring.brain.name || 'Claude Code'}));
  if (!st.agents.some(a => a.staff === st.agentId)) st.agentId = st.agents[0]?.staff || '';
}
async function runPool(session, prompt) {
  const r = await fetch('./api/wiring/_/brain-pool/' + encodeURIComponent(session.id) + '/run', {
    method:'POST', credentials:'same-origin', headers:{'content-type':'application/json'}, body:JSON.stringify({prompt, history:session.history}),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(data.error || 'Brain request failed');
  session.history = data.history;
  session.turns.push({prompt, reply:data.reply, screenshot:data.screenshot});
}
async function loadSession(reset) {
  const cid = st.cid;
  if (!cid || cid === 'new') return;
  if (cid.startsWith('chat_')) { st.chat = await api('GET', '/chats/' + cid); return; }  // a Codex chat: its messages, read-only
  if (reset) { st.session = null; st.events = []; st.next = 0; }
  const after = st.next;
  const d = await api('GET', `/claude/${cid}?after=${after}`);
  if (st.cid !== cid || st.next !== after) return;
  st.session = d.session; st.events.push(...d.events); st.next = d.next;
}
function schedule() {
  clearTimeout(timer); if (!root || root.style.display === 'none') return;
  const working = st.tab === 'claude' && (st.session?.status === 'running' || st.claude?.sessions.some(s => s.status === 'running'));
  timer = setTimeout(async () => { if (!st.busy) { try { if (st.tab === 'claude') { await loadClaude(); await loadSession(false); } else await loadChrome(true); st.error = ''; } catch (e) { st.error = e.message; } if (!st.busy) render(); } schedule(); }, working ? 2000 : 15000);
}
async function act(fn) { if (st.busy) return; st.busy = true; st.error = ''; render(); try { await fn(); } catch (e) { st.error = e.message; } st.busy = false; render(); schedule(); }
function close() { clearTimeout(timer); if (root) root.style.display = 'none'; }

export async function openRemoteAgents(opts = {}) {
  WS = !!opts.workspace; st = fresh();
  if (!document.getElementById('racss')) { const s = document.createElement('style'); s.id = 'racss'; s.textContent = css + mobileClaudeCss + stlCss; document.head.appendChild(s); }
  if (!root) {
    root = document.createElement('div'); root.id = 'rap'; document.body.appendChild(root);
    root.addEventListener('click', e => {
      const tg = e.target.closest('[data-conn-toggle]');  // connection card header: expand / collapse (its ↻ button is handled below)
      if (tg && !e.target.closest('button')) { st.connOpen = st.connOpen === tg.dataset.connToggle ? null : tg.dataset.connToggle; return render(); }
      if (e.target.matches?.('[data-nsm]')) { st.newOpen = false; return render(); }  // outside the New session popup
      const b = e.target.closest('button, img[data-zoom]'); if (!b) { if (e.target === root) close(); return; } const d = b.dataset;
      if (d.x !== undefined) return close();
      if (d.zoom !== undefined) { const w = window.open(''); if (w) w.document.write(`<title>Screenshot</title><img src="${b.src}" style="max-width:100%">`); return; }
      if (d.tab) return act(async () => { st.tab = d.tab; if (d.tab === 'chrome') await loadChrome(); else { await loadClaude(); await loadSession(true); } });
      if (d.connRefresh !== undefined) return act(async () => { st.conn = await api('GET', '?details=1'); st.info = st.conn; });
      if (d.refresh !== undefined) return act(async () => { st.info = await api('GET'); if (st.tab === 'chrome') await loadChrome(); else await loadClaude(); });
      if (d.sel) { st.sel = d.sel; st.shot = st.text = st.jsOut = null; st.confirmClose = false; const x = st.chrome.instances.find(i => i.id === d.sel); if (x?.url?.startsWith('http')) st.url = x.url; return render(); }
      if (d.shot !== undefined) return act(async () => { const r = await api('GET', `/chrome/${st.sel}/screenshot`); st.shot = r.screenshot; st.text = null; await loadChrome(); });
      if (d.text !== undefined) return act(async () => { const r = await api('GET', `/chrome/${st.sel}/text`); st.text = r.text + (r.truncated ? '\n[… truncated]' : ''); });
      if (d.closeChrome !== undefined) { st.confirmClose = true; return render(); }
      if (d.closeNo !== undefined) { st.confirmClose = false; return render(); }
      if (d.closeYes !== undefined) return act(async () => { await api('DELETE', `/chrome/${st.sel}`); st.sel = null; st.shot = st.text = null; st.confirmClose = false; await loadChrome(); st.info = await api('GET'); });
      if (d.claudeBack !== undefined) { st.cid = st.session = st.poolSession = null; st.error = ''; return render(); }
      if (d.newClaude !== undefined && WS) { st.newOpen = true; st.prompt = ''; render(); root.querySelector('[data-new-session] textarea')?.focus(); return; }
      if (d.newCancel !== undefined) { st.newOpen = false; return render(); }
      if (d.newClaude !== undefined) { st.cid = 'new'; st.session = st.poolSession = null; st.reply = ''; return render(); }
      if (d.cid) return act(async () => { st.cid = d.cid; st.poolSession = null; st.reply = ''; await loadSession(true); });
      if (d.stop !== undefined) return act(async () => { await api('POST', `/claude/${st.cid}/stop`, {}); await loadSession(false); await loadClaude(); });
      if (d.deleteClaude !== undefined) return act(async () => { await api('DELETE', `/claude/${st.cid}`); st.cid = null; st.session = null; await loadClaude(); if (WS) await openLatest(); });
    });
    root.addEventListener('input', e => { const n = e.target.name; if (n === 'url') st.url = e.target.value; else if (n === 'js') st.js = e.target.value; else if (n === 'label') st.label = e.target.value; else if (n === 'profile') st.profile = e.target.value; else if (n === 'prompt') st.prompt = e.target.value; else if (n === 'reply') st.reply = e.target.value; });
    root.addEventListener('change', e => { if (e.target.name === 'model') st.model = e.target.value; if (e.target.name === 'brainId') { st.brainId = e.target.value; render(); }
      const n = e.target.name;
      if (n === 'agentId') { st.agentId = e.target.value; return render(); }
      if (n === 'fTen' || n === 'fAgent') {  // workspace, then an agent in it
        st[n] = e.target.value; if (n === 'fTen') st.fAgent = '';
        if (WS) localStorage.setItem('pv-ses-agent', st.fAgent); else { localStorage.setItem('pv-ra-ten', st.fTen); localStorage.setItem('pv-ra-agent', st.fAgent); } return act(loadClaude); }
      if (n === 'group') { st.group = e.target.checked; localStorage.setItem('pv-ra-group', st.group ? '1' : '0'); return render(); }
      if (n === 'range' || n === 'from' || n === 'to') { st[n] = e.target.value; if (n === 'range') localStorage.setItem('pv-ra-range', st.range); return act(loadClaude); } });
    root.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && e.target.matches('textarea')) { e.preventDefault(); e.target.form?.requestSubmit(); } });
    root.addEventListener('submit', e => {
      e.preventDefault(); const f = e.target;
      if (f.matches('[data-open]')) return act(async () => { const r = await api('POST', `/chrome/${st.sel}/open`, {url: st.url.trim()}); st.shot = r.screenshot; st.text = null; await loadChrome(); });
      if (f.matches('[data-js]')) return act(async () => { const r = await api('POST', `/chrome/${st.sel}/js`, {script: st.js}); st.jsOut = JSON.stringify(r.result, null, 1) ?? 'undefined'; await loadChrome(); });
      if (f.matches('[data-new-chrome]')) return act(async () => { const r = await api('POST', '/chrome', {label: st.label.trim(), profile: st.profile.trim() || undefined}); st.label = st.profile = ''; await loadChrome(); st.sel = r.id; st.info = await api('GET'); });
      if (f.matches('[data-pool-reply]')) return act(async () => { await runPool(st.poolSession, st.reply); st.reply = ''; });
      // A brain instance runs a normal Claude Code session (tools, IN/OUT timeline, follow-ups) with its own login and tools.
      if (f.matches('[data-start]') && st.agentId) return act(async () => {  // as an agent: its brain, tools and workspace
        const r = await api('POST', '/claude', {prompt: st.prompt, staff: st.agentId}); st.prompt = ''; st.cid = r.id; st.poolSession = null;
        await loadClaude(); await loadSession(true);
      });
      if (f.matches('[data-new-session]') && st.agentId && st.prompt.trim()) return act(async () => {  // then straight to it, while it runs
        const r = await api('POST', '/claude', {prompt: st.prompt, staff: st.agentId}); st.prompt = ''; st.newOpen = false; st.cid = r.id; st.poolSession = null;
        await loadClaude(); await loadSession(true);
      });
      if (f.matches('[data-reply]')) return act(async () => { await api('POST', `/claude/${st.cid}/message`, {prompt: st.reply}); st.reply = ''; await loadSession(false); await loadClaude(); });
    });
    addEventListener('keydown', e => { if (e.key === 'Escape' && root.style.display !== 'none') { e.stopImmediatePropagation(); if (st.newOpen) { st.newOpen = false; render(); } else close(); } }, true);
  }
  root.style.display = 'block'; render();
  // connection details load in the background (reading Claude's version and login takes a moment)
  if (!WS) api('GET', '?details=1').then(d => { st.conn = d; if (!st.busy) render(); }).catch(e => { st.conn = {error: e.message}; if (!st.busy) render(); });
  await act(async () => { st.info = await api('GET'); await loadClaude(); if (WS) await openLatest(); });
}
async function openLatest() {  // Sessions opens on the session with the latest activity (on a phone: the list first)
  if (matchMedia('(max-width:800px)').matches) return;
  const s = [...(st.claude?.sessions || [])].sort((a, b) => (b.updated || 0) - (a.updated || 0))[0];
  if (s) { st.cid = s.id; await loadSession(true); }
}

export const ccCss = scope => css.split('}').filter(r => /\.cc-|\.dot\b|#rap pre\{|\.io\b|\.ses-stl/.test(r) && !r.includes('@keyframes') && !r.trim().startsWith('{')).map(r => r.replace(/#rap /g, scope + ' ') + '}').join('\n')
  + `@keyframes ccp{to{opacity:.35}}`;  // the timeline's styles, for Chat (agentchat.js)
