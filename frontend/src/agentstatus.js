// v109: second line with YouTube Data API units (estimate counted by Palverse, /api/ins/quota), refreshed every 5 min.
// v103: Claude agent status card, shown only to the platform owner inside the Palverse admin workspace.
// Session (5h) and weekly usage remaining for the Claude login the Website Builder runs on, plus the build queue.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = `#agst{position:fixed;top:calc(52px + env(safe-area-inset-top,0px));left:50%;transform:translateX(-50%);z-index:6;background:rgba(1,25,83,.9);color:#eef;border:1px solid var(--pv-accent);border-radius:12px;padding:7px 12px;font:13px system-ui;cursor:pointer;max-width:calc(100vw - 24px);box-sizing:border-box;box-shadow:0 4px 18px #0008}
#agst .ln{display:flex;gap:10px;align-items:center;flex-wrap:wrap;white-space:nowrap}#agst b{color:#fff}#agst .lo{color:#f6a}#agst .mid{color:#f2c14e}#agst .ok{color:#5ee08a}
#agst .dt{display:none;margin-top:8px;min-width:min(340px,80vw)}#agst.open .dt{display:block}#agst .bar{height:8px;border-radius:5px;background:var(--pv-panel);overflow:hidden;margin:3px 0 8px}#agst .bar i{display:block;height:100%}
#agst .ln.yt{margin-top:3px;gap:6px 10px}#agst small{color:#9ab}@media(max-width:700px){#agst{top:auto;bottom:calc(10px + env(safe-area-inset-bottom,0px));font-size:12px}}`;
let el, timer, last = null, lastErr = null;
export let youtubeQuota = null;
const n = v => Number(v).toLocaleString('en-US');
function ytLine() { const q = youtubeQuota; if (!q) return '';
  const h = Math.max(0, Math.round((q.resets_at - Date.now()) / 3600000)), pct = q.used / q.limit, col = q.exhausted ? '#e5383b' : pct > .8 ? '#f2c14e' : '#3ecf8e';
  const tip = `YouTube Data API units today (Pacific day ${q.day_pt}). Estimate counted by Palverse from its own calls; resets at midnight Pacific.${Object.keys(q.calls || {}).length ? ' ' + Object.entries(q.calls).map(([k, v]) => k + ' ×' + v).join(', ') : ''}`;
  return `<div class="ln yt" title="${esc(tip)}"><i style="width:7px;height:7px;border-radius:50%;background:${col};display:inline-block"></i><span>YouTube API <b>${q.exhausted ? 'quota exhausted' : n(q.used) + ' / ' + n(q.limit)}</b> units</span><span>${n(q.remaining)} left · resets in ${h}h</span></div>`; }
const loadYT = () => fetch('./api/ins/quota', { cache: 'no-store', credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).catch(() => null).then(j => { youtubeQuota = j?.youtube ?? null; if (el) render(last, lastErr); window.dispatchEvent(new Event('pv-youtube-quota')); });

const pctLeft = u => u == null || u === '' ? null : Math.max(0, Math.round((1 - parseFloat(u)) * 100));
const cls = p => p == null ? '' : p < 15 ? 'lo' : p < 40 ? 'mid' : 'ok';
const when = t => { if (!t) return '—'; const d = new Date(+t * 1000); return d.toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' }); };
const bar = p => `<div class="bar"><i style="width:${p ?? 0}%;background:${p == null ? '#555' : p < 15 ? '#e05' : p < 40 ? '#f2c14e' : '#2ecc71'}"></i></div>`;

function render(d, err) { last = d; lastErr = err; if (!d && !err) return;
  if (err) { el.innerHTML = `<div class="ln">🤖 <b>Claude agent</b> <span class="lo">${esc(err)}</span></div>` + ytLine(); return; }
  const c = d.claude || {}, q = c.quota || {}, j = d.jobs || {}, cr = d.crawls || {};
  if (c.mode == 'api_key') { el.innerHTML = `<div class="ln">🤖 <b>Claude agent</b> · API key (pay per use, no session/week limit) · ${j.running || 0} building · ${j.queued || 0} waiting</div>` + ytLine(); return; }
  const s = pctLeft(q['5h-utilization']), w = pctLeft(q['7d-utilization']);
  // status: allowed | allowed_warning (past a warning threshold, e.g. 75% of the week) | rejected (requests refused)
  const blocked = [q.status, q['5h-status'], q['7d-status']].includes('rejected');
  const warn = !blocked && [q['5h-status'], q['7d-status']].includes('allowed_warning') ? (q['7d-status'] == 'allowed_warning' ? 'near weekly limit' : 'near session limit') : '';
  el.innerHTML = `<div class="ln">🤖 <b>Claude agent</b>${blocked ? ' <span class="lo">⛔ limit reached</span>' : warn ? ` <span class="mid">⚠️ ${warn}</span>` : ''}
      <span>Session <b class="${cls(s)}">${s ?? '—'}%</b> left</span><span>Week <b class="${cls(w)}">${w ?? '—'}%</b> left</span>
      <span>${j.running || 0} building · ${j.queued || 0} waiting</span></div>${ytLine()}
    <div class="dt">Session (5 hours): <b>${s ?? '—'}%</b> left · resets ${esc(when(q['5h-reset']))}${bar(s)}
      Week: <b>${w ?? '—'}%</b> left · resets ${esc(when(q['7d-reset']))}${bar(w)}
      Builds: ${j.running || 0} running · ${j.queued || 0} waiting · last 24h ${j.done_24h || 0} done, ${j.failed_24h || 0} failed<br>
      Site scans: ${cr.running || 0} running · ${cr.queued || 0} waiting<br>
      <small>Status ${esc(q.status || '—')} · extra usage ${esc(q['overage-status'] || '—')} · reading from ${c.age_s == null ? '—' : c.age_s < 90 ? 'just now' : Math.round(c.age_s / 60) + ' min ago'}</small></div>`;
}
async function load() {
  try {
    const r = await fetch('./api/admin/agent', { credentials: 'same-origin' }); const d = await r.json().catch(() => ({}));
    r.ok ? render(d) : render(null, d.error || 'unavailable');
  } catch (e) { render(null, 'unavailable'); }
}
export function initAgentStatus(me) {
  if (!me || !me.platform_owner || !me.tenant || me.tenant.id != me.admin_tenant || el) return;
  const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s);
  el = document.createElement('div'); el.id = 'agst'; el.title = 'Claude agent usage (tap for details)'; document.body.appendChild(el);
  try { if (localStorage.getItem('pv-agst-open') == '1') el.classList.add('open'); } catch (e) {}
  el.addEventListener('click', () => { el.classList.toggle('open'); try { localStorage.setItem('pv-agst-open', el.classList.contains('open') ? '1' : '0'); } catch (e) {} });
  el.innerHTML = '<div class="ln">🤖 <b>Claude agent</b> <small>loading…</small></div>';
  load(); loadYT(); timer = setInterval(() => { if (!document.hidden) load(); }, 60000); setInterval(() => { if (!document.hidden) loadYT(); }, 5 * 60 * 1000);
}
