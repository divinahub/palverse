// ☰ menu → 🧰 Tools → 📅 Calendar (owner/admin): the automations of every agent in one month view (GET /api/wiring/_/calendar,
// automations.calendar in api-py/automations.py). Runs that already started and the times still planned, in the viewer's own timezone.
// Also the events agents add themselves (api-py/agent_calendar.py), with labels. Filters: agent, and label (or automations only).
// An automation is changed in Agent Settings → Automations, which Open goes to; an event by asking its agent, or deleted here.
import { openWiring } from './staffwire.js';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = `#calp{position:fixed;inset:0;z-index:85;background:#000a;color:#eef;font:14px system-ui}#calp *{box-sizing:border-box}
#calp>.w{position:absolute;left:5vw;top:5%;width:90vw;height:90%;padding:16px 20px;background:var(--pv-bg2,#011953);border:1px solid #fff2;border-radius:16px;box-shadow:0 12px 50px #000c;display:flex;flex-direction:column}
#calp .hd{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap;margin-bottom:10px}#calp h2{margin:0;font-size:20px;flex:1}#calp .mo{font-size:15px;min-width:130px;text-align:center}
#calp button,#calp select{background:var(--pv-panel,#232d45);color:#eef;border:1px solid #fff3;border-radius:8px;padding:7px 12px;font:600 13px system-ui;cursor:pointer}#calp select{max-width:200px}
#calp small,#calp .mu{color:#9ab}#calp .err{margin:0 0 10px;padding:8px 10px;border-radius:8px;background:#4a1f2a}
#calp .bd{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:16px}
#calp .mg{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));grid-template-rows:auto repeat(6,minmax(0,1fr));gap:4px;min-height:0}
#calp .dn{font:600 11px system-ui;color:#9ab;text-align:center;padding:2px 0}
#calp button.d{display:flex;flex-direction:column;align-items:stretch;gap:2px;min-width:0;min-height:0;overflow:hidden;padding:4px 5px;text-align:left;background:var(--pv-panel2,#ffffff0d);border-color:#fff1;font:500 11px system-ui}
#calp .d.out{opacity:.45}#calp .d.sel{border-color:var(--pv-accent,#0b6fe0);box-shadow:0 0 0 1px var(--pv-accent,#0b6fe0)}#calp .d .n{font:700 12px system-ui;align-self:flex-start;padding:1px 5px;border-radius:6px}#calp .d.now .n{background:var(--pv-accent,#0b6fe0);color:#fff}
#calp .e{display:block;flex:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-left:3px solid var(--c);padding:1px 4px;border-radius:3px;background:#ffffff12}#calp .e.past{opacity:.7}#calp .e.failed{background:#e5383b40}#calp .e.ev{background:color-mix(in srgb,var(--c) 32%,transparent)}#calp .lb{display:inline-block;font:600 11px system-ui;border:1px solid #fff3;border-radius:999px;padding:1px 8px;margin:5px 4px 0 0}#calp .nt{white-space:pre-wrap}#calp button.bad{background:#9d2a2a}
#calp .m1{display:none}
#calp .ag{overflow:auto;min-height:0}#calp .ag h3{margin:0 0 8px;font-size:15px}#calp .it{border-left:3px solid var(--c);background:var(--pv-panel2,#ffffff0d);border-radius:8px;padding:8px 10px;margin-bottom:8px;overflow-wrap:anywhere}
#calp .it small{display:block;margin-top:2px}#calp .it button{margin-top:6px;padding:4px 9px;font-size:12px}#calp .tg{font:700 11px system-ui;border-radius:6px;padding:1px 6px;background:#fff2;white-space:nowrap}#calp .tg.done{background:#2f7d4a}#calp .tg.failed{background:#9d2a2a}
@media(max-width:800px){#calp>.w{left:2vw;width:96vw;top:calc(8px + env(safe-area-inset-top,0px));height:calc(100% - 16px - env(safe-area-inset-top,0px) - env(safe-area-inset-bottom,0px));padding:12px}
#calp .bd{display:block;overflow:auto}#calp .mg{grid-template-rows:auto repeat(6,50px);margin-bottom:14px}#calp .ag{overflow:visible}#calp button.d{align-items:center;padding:3px 1px}#calp .d .n{align-self:center}#calp .d .e,#calp .d .more{display:none}
#calp .m1{display:flex;gap:2px;justify-content:center;flex-wrap:wrap;max-height:14px;overflow:hidden}#calp .m1 i{width:6px;height:6px;border-radius:3px;background:var(--c)}#calp h2{flex:1 1 60%}#calp .mo{flex:1;min-width:0}#calp button,#calp select{min-height:40px}}`;
const PALETTE = ['#5ec8f2', '#f4a261', '#7bd389', '#b388eb', '#f2c14e', '#ff8a8c', '#2a9d8f', '#e07be0'];
const key = t => { const d = new Date(t); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
function onDay(ev, d) {  // an all-day event is on its dates everywhere; a timed one on the viewer's days it touches (ending at midnight is not the next day)
  if (ev.all_day) return ymd(d) >= ev.start && ymd(d) <= (ev.end || ev.start);
  const next = +new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1);
  return ev.start_at < next && (ev.end_at > +d || ev.start_at >= +d);
}
const hm = t => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
let root, st = null, seq = 0;

const days = () => { const y = st.month.getFullYear(), m = st.month.getMonth(), lead = (st.month.getDay() + 6) % 7;  // 6 weeks, Monday first
  return Array.from({ length: 42 }, (_, i) => new Date(y, m, 1 - lead + i)); };
const AUTO = ':auto';  // the label filter's own entry for automations; labels are 'l:<label>'
const pick = e => (!st.staff || e.staff === st.staff) && (!st.label || (e.labels || []).some(l => st.label === 'l:' + l));
const agent = id => (st.data.agents || []).find(a => a.staff === id);
const agentName = id => agent(id)?.name || id;
function color(id) { const c = agent(id)?.color; if (/^#[0-9a-f]{3,8}$/i.test(c || '')) return c;
  return PALETTE[[...id].reduce((n, x) => n + x.charCodeAt(0), 0) % PALETTE.length]; }
// One line per automation, day and kind: an every-15-minutes automation is one line (its first time, × how many), not 96
function byDay() {
  const D = {};
  const add = (a, t, run) => { const L = D[key(t)] ||= {}, k = a.id + (run ? ':' + run.status : ''), g = L[k] ||= { a, status: run ? run.status : '', times: [], runs: [] }; g.times.push(t); if (run) g.runs.push(run); };
  for (const ev of (st.data?.events || []).filter(pick)) for (const d of days()) if (onDay(ev, d)) (D[key(d)] ||= {})[ev.id] = { ev, a: ev, status: '', runs: [], times: [ev.all_day || ev.start_at < +d ? +d : ev.start_at] };
  for (const a of st.label && st.label !== AUTO ? [] : st.data?.automations || []) { if (st.staff && a.staff !== st.staff) continue; a.runs.forEach(r => add(a, r.started, r)); a.times.forEach(t => add(a, t)); }
  return Object.fromEntries(Object.entries(D).map(([k, L]) => [k, Object.values(L).map(g => ({ ...g, times: g.times.sort((x, y) => x - y) })).sort((x, y) => x.times[0] - y.times[0])]));
}
const many = g => g.ev ? '' : g.times.length > 1 ? ` ×${g.times.length}` : '';
function eventItem(ev) {
  const t = x => new Date(x).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }), one = key(ev.start_at) === key(ev.end_at);
  const when = ev.all_day ? 'All day' + (ev.end ? ` · ${ev.start} to ${ev.end}` : '') : ev.end_at === ev.start_at ? hm(ev.start_at) : one ? `${hm(ev.start_at)}–${hm(ev.end_at)}` : `${t(ev.start_at)} – ${t(ev.end_at)}`;
  return `<div class="it" style="--c:${color(ev.staff)}"><b>${esc(ev.title)}</b> <span class="tg">event</span><small>${esc(when)} · ${esc(agentName(ev.staff))}</small>
    ${ev.notes ? `<small class="nt">${esc(ev.notes)}</small>` : ''}${ev.labels.length ? `<div>${ev.labels.map(l => `<span class="lb">${esc(l)}</span>`).join('')}</div>` : ''}
    ${st.del === ev.id ? `<button class="bad" data-del-yes="${esc(ev.id)}">Delete</button> <button data-keep>Keep</button>` : `<button data-del="${esc(ev.id)}">Delete event</button>`}</div>`;
}
function item(g) {
  if (g.ev) return eventItem(g.ev);
  const { a } = g, last = g.runs.length && g.runs.reduce((x, y) => x.started > y.started ? x : y), shown = g.times.slice(0, 8).map(hm).join(', ') + (g.times.length > 8 ? ` … ${hm(g.times[g.times.length - 1])}` : '');
  return `<div class="it" style="--c:${color(a.staff)}"><b>${esc(a.name)}</b> <span class="tg ${esc(g.status)}">${esc(g.status || 'planned')}${many(g)}</span>
    <small>${esc(shown)} · ${esc(agentName(a.staff))}</small><small>${esc(a.schedule)}${a.trigger === 'webhook' ? '' : ' · ' + esc(a.tz)}</small>
    <small>${esc(((last && last.detail) || a.prompt).slice(0, 200))}</small><button data-open="${esc(a.staff)}">Open in Agent Settings</button></div>`;
}
function draw() {
  const D = st.data ? byDay() : {}, today = key(Date.now()), autos = (st.data?.automations || []).filter(a => !st.staff || a.staff === st.staff);
  const withAutos = [...new Set([...(st.data?.automations || []), ...(st.data?.events || [])].map(a => a.staff).concat(st.staff || []))], labels = st.data?.labels || [], paused = autos.filter(a => !a.enabled).length;
  const cell = d => { const k = key(d), L = D[k] || [], more = L.length - 3;
    return `<button class="d${d.getMonth() === st.month.getMonth() ? '' : ' out'}${k === today ? ' now' : ''}${k === st.day ? ' sel' : ''}" data-d="${k}" aria-pressed="${k === st.day}" aria-label="${esc(d.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' }))}, ${L.length} item${L.length === 1 ? '' : 's'}"><span class="n">${d.getDate()}</span>${
      L.slice(0, more > 0 ? 2 : 3).map(g => `<span class="e${g.ev ? ' ev' : g.status ? ' past ' + esc(g.status) : ''}" style="--c:${color(g.a.staff)}" title="${esc(agentName(g.a.staff) + ': ' + (g.a.name || g.a.title))}">${g.ev && (g.ev.all_day || g.ev.start_at < g.times[0]) ? '' : hm(g.times[0]) + ' '}${esc(g.a.name || g.a.title)}${many(g)}</span>`).join('')}${
      more > 0 ? `<small class="more">+${more + 1} more</small>` : ''}<span class="m1">${L.slice(0, 6).map(g => `<i style="--c:${color(g.a.staff)}"></i>`).join('')}</span></button>`; };
  const sel = days().find(d => key(d) === st.day), L = D[st.day] || [];
  const empty = !st.data ? (st.error ? '' : 'Loading…') : !st.label && !autos.length && !(st.data.events || []).length && !labels.length ? 'Nothing here yet. Ask an agent in its chat, for example “every Monday 9am, draft the week\'s posts”.' : 'Nothing on this day.';
  const at = ['.ag', '.bd'].map(q => root.querySelector(q)?.scrollTop || 0), focus = root.contains(document.activeElement) && document.activeElement.dataset, f = focus && Object.keys(focus)[0], fv = f && focus[f];
  root.innerHTML = `<div class="w" role="dialog" aria-modal="true" aria-label="Calendar"><div class="hd"><h2>📅 Calendar</h2>
      <select data-staff aria-label="Agent"><option value="">All agents</option>${withAutos.map(s => `<option value="${esc(s)}"${s === st.staff ? ' selected' : ''}>${esc(agentName(s))}</option>`).join('')}</select>
      <select data-label aria-label="Label"><option value="">All labels</option><option value="${AUTO}"${st.label === AUTO ? ' selected' : ''}>⏰ Automations</option>${[...new Set([...labels, ...(st.label.startsWith('l:') ? [st.label.slice(2)] : [])])].map(l => `<option value="${esc('l:' + l)}"${st.label === 'l:' + l ? ' selected' : ''}>🏷 ${esc(l)}</option>`).join('')}</select>
      <button data-go="-1" aria-label="Previous month">‹</button><b class="mo">${esc(st.month.toLocaleDateString([], { month: 'long', year: 'numeric' }))}</b><button data-go="1" aria-label="Next month">›</button>
      <button data-go="0">Today</button><button data-x aria-label="Close">✕</button></div>
    ${st.error ? `<div class="err" role="alert">${esc(st.error)} <button data-retry>Try again</button></div>` : ''}${st.data?.truncated ? '<div class="err">Too many runs to show them all in this month.</div>' : ''}
    <div class="bd"><div class="mg">${days().slice(0, 7).map(d => `<span class="dn">${esc(d.toLocaleDateString([], { weekday: 'short' }))}</span>`).join('')}${days().map(cell).join('')}</div>
    <div class="ag">${sel ? `<h3>${esc(sel.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' }))}</h3>` : ''}${L.map(item).join('') || `<p class="mu">${esc(empty)}</p>`}
      <small>Times in your timezone (${esc(Intl.DateTimeFormat().resolvedOptions().timeZone)}).${paused ? ` ${paused} paused automation${paused === 1 ? ' has' : 's have'} no planned runs.` : ''} Past days show the latest 30 runs of each automation.</small></div></div></div>`;
  ['.ag', '.bd'].forEach((q, i) => { root.querySelector(q).scrollTop = at[i]; });  // .bd scrolls on phones
  if (f) [...root.querySelectorAll('button,select')].find(x => x.dataset[f] === fv)?.focus({ preventScroll: true });  // keep the keyboard where it was
}
async function load() {
  const n = ++seq, s = st, D = days(), to = new Date(D[41]); to.setDate(to.getDate() + 1);
  try {
    const r = await fetch(`./api/wiring/_/calendar?from=${+D[0]}&to=${+to}`, { credentials: 'same-origin', cache: 'no-store' }), j = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(j.error || 'Could not load the calendar.');
    if (n !== seq || st !== s) return; st.data = j; st.error = '';
  } catch (e) { if (n !== seq || st !== s) return; st.error = e.message; }
  if (shown()) draw();
}
async function remove(id) {
  const s = st;
  try {
    const r = await fetch('./api/wiring/_/calendar/' + encodeURIComponent(id), { method: 'DELETE', credentials: 'same-origin' }), j = await r.json().catch(() => ({}));
    if (!r.ok && r.status !== 404) throw Error(j.error || 'Could not delete the event.');
    if (st !== s) return; st.del = ''; st.data.events = st.data.events.filter(e => e.id !== id);
  } catch (e) { if (st !== s) return; st.error = e.message; }
  draw(); load();
}
const shown = () => root && root.style.display !== 'none';
const close = () => { root.style.display = 'none'; };
function go(step) {
  const now = new Date(); st.month = step ? new Date(st.month.getFullYear(), st.month.getMonth() + step, 1) : new Date(now.getFullYear(), now.getMonth(), 1);
  st.day = key(st.month.getMonth() === now.getMonth() && st.month.getFullYear() === now.getFullYear() ? now : st.month); st.data = st.data && { ...st.data, events: [], automations: st.data.automations.map(a => ({ ...a, times: [], runs: [] })) };
  draw(); load();
}
export function openCalendar() {
  if (!root) {
    const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s);
    root = document.createElement('div'); root.id = 'calp'; document.body.appendChild(root);
    root.addEventListener('click', e => {
      if (e.target === root || e.target.closest('[data-x]')) return close();
      const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
      if (d.go !== undefined) return go(+d.go);
      if (d.retry !== undefined) return void load();
      if (d.del) { st.del = d.del; return draw(); }
      if (d.keep !== undefined) { st.del = ''; return draw(); }
      if (d.delYes) { b.disabled = true; return void remove(d.delYes); }
      if (d.d) { st.day = d.d; st.del = ''; root.querySelector('.ag').scrollTop = 0; draw(); return; }
      if (d.open) { close(); openWiring(d.open, 'automations'); }
    });
    root.addEventListener('change', e => { if (e.target.dataset.staff !== undefined) { st.staff = e.target.value; draw(); } if (e.target.dataset.label !== undefined) { st.label = e.target.value; draw(); } });
    addEventListener('keydown', e => { if (e.key === 'Escape' && shown()) { e.preventDefault(); close(); } });
    setInterval(() => { if (shown() && !document.hidden && document.activeElement?.tagName !== 'SELECT') load(); }, 60000);
  }
  const now = new Date(); st = { month: new Date(now.getFullYear(), now.getMonth(), 1), day: key(now), staff: '', label: '', del: '', data: null, error: '' };
  root.style.display = ''; draw(); load();
}
