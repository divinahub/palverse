// v93: customizable metrics bar (MOCK: industry packs use SAMPLE data; nothing connected or charged)
// Widget model: { id, label, icon, value, unit, pre, target, th: { g, a, dir: 'up'|'down' }, source: 'builtin'|'agent'|'connector' }
// v94: SaaS pack is LIVE: values come from POST /api/metrics/push (agent key) via GET /api/metrics -> .pushed (see docs/metrics-api.md).
// Other industry packs are still SAMPLE previews.
const esc = x => String(x == null ? '' : x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const I = { usd: '<path d="M12 3v18M16 7.5c0-1.7-1.8-2.5-4-2.5s-4 1-4 3 2 2.6 4 3 4 1.2 4 3.2-1.8 3-4 3-4-.8-4-2.5"/>', bag: '<path d="M5 8h14l-1 12H6z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>', pct: '<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2"/><circle cx="17" cy="17" r="2"/>',
  back: '<path d="M9 14l-5-5 5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>', ai: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>', up: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  down: '<path d="M3 7l6 6 4-4 8 8"/><path d="M15 17h6v-6"/>', user: '<circle cx="10" cy="8" r="3.5"/><path d="M3 20c0-3.5 3-5.5 7-5.5s7 2 7 5.5M19 8v6M16 11h6"/>', pulse: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  folder: '<path d="M3 6h6l2 2h10v11H3z"/>', check: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', hour: '<path d="M6 3h12M6 21h12M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9"/>',
  doc: '<path d="M6 3h9l4 4v14H6z"/><path d="M9 12h7M9 16h7"/>', eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>', heart: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
  users: '<circle cx="9" cy="8" r="3"/><path d="M3 19c0-3.3 2.7-5 6-5s6 1.7 6 5"/><path d="M16 5.5a3 3 0 0 1 0 5.5M18 14c2 .6 3 2.2 3 5"/>', gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>' };
const AI = (v = 4.2) => ({ id: 'ai_spend', label: 'AI spend (today)', icon: 'ai', value: v, pre: '$', unit: '', target: 5, th: { g: 5, a: 8, dir: 'down' } });
export const PACKS = {
  default: { n: 'Default / Ops', d: 'Built-in Palverse metrics', m: [] }, // filled from /api/metrics (builtin)
  ecommerce: { n: 'E-commerce', d: 'Online store', m: [{ id: 'revenue_today', label: 'Revenue today', icon: 'usd', value: 1284, pre: '$', target: 1500, th: { g: 1500, a: 1000, dir: 'up' } }, { id: 'orders', label: 'Orders today', icon: 'bag', value: 37, target: 40, th: { g: 40, a: 25, dir: 'up' } },
    { id: 'conversion', label: 'Conversion', icon: 'pct', value: 2.8, unit: '%', target: 3, th: { g: 3, a: 2, dir: 'up' } }, { id: 'refunds', label: 'Refunds today', icon: 'back', value: 2, target: 1, th: { g: 1, a: 3, dir: 'down' } }, AI(4.2)] },
  saas: { n: 'SaaS', d: 'Software / subscriptions', m: [{ id: 'mrr', label: 'MRR', icon: 'up', value: 12450, pre: '$', target: 15000, th: { g: 15000, a: 12000, dir: 'up' } }, { id: 'signups', label: 'Signups today', icon: 'user', value: 23, target: 25, th: { g: 25, a: 15, dir: 'up' } },
    { id: 'churn', label: 'Churn (30d)', icon: 'down', value: 1.9, unit: '%', target: 2, th: { g: 2, a: 3, dir: 'down' } }, { id: 'uptime', label: 'Uptime (30d)', icon: 'pulse', value: 99.95, unit: '%', target: 99.9, th: { g: 99.9, a: 99.5, dir: 'up' } }, AI(6.1)] },
  agency: { n: 'Agency / Services', d: 'Client projects', m: [{ id: 'projects', label: 'Active projects', icon: 'folder', value: 8, target: 8, th: { g: 6, a: 3, dir: 'up' } }, { id: 'tasks_done', label: 'Tasks done (week)', icon: 'check', value: 46, target: 50, th: { g: 50, a: 35, dir: 'up' } },
    { id: 'on_time', label: 'On-time delivery', icon: 'clock', value: 87, unit: '%', target: 90, th: { g: 90, a: 80, dir: 'up' } }, { id: 'billable', label: 'Billable hours (week)', icon: 'hour', value: 31.5, unit: 'h', target: 40, th: { g: 40, a: 30, dir: 'up' } }, AI(3.4)] },
  content: { n: 'Content / Media', d: 'Creators & publishers', m: [{ id: 'posts', label: 'Posts published (week)', icon: 'doc', value: 5, target: 7, th: { g: 7, a: 4, dir: 'up' } }, { id: 'reach', label: 'Reach (week)', icon: 'eye', value: 18200, target: 20000, th: { g: 20000, a: 12000, dir: 'up' } },
    { id: 'engagement', label: 'Engagement', icon: 'heart', value: 4.6, unit: '%', target: 4, th: { g: 4, a: 2, dir: 'up' } }, { id: 'followers', label: 'Followers', icon: 'users', value: 3412, target: 3500, th: { g: 3500, a: 3000, dir: 'up' } }, AI(2.7)] } };
const KW = { ecommerce: 'shop store ecommerce e-commerce order orders product products sell selling retail cart shopify woocommerce amazon etsy fashion', saas: 'saas software app apps subscription subscriptions platform startup api cloud tool b2b users churn',
  agency: 'agency client clients consulting consultancy services project projects freelance studio design marketing law accounting', content: 'content media blog youtube creator podcast social newsletter influencer video channel publisher writer tiktok instagram' };
export function suggestPack(t) { const w = String(t || '').toLowerCase().split(/[^a-z0-9-]+/).filter(Boolean); let best = ['default', 0]; for (const k in KW) { const ks = KW[k].split(' '); const n = w.filter(x => ks.includes(x)).length; if (n > best[1]) best = [k, n]; } return best[0]; }
const st = (w, v, tg) => { const t = w.th; if (!t || v == null || isNaN(v)) return 'n'; const g = tg != null && tg !== '' ? +tg : t.g; return t.dir == 'down' ? (v <= g ? 'g' : v <= t.a ? 'a' : 'r') : (v >= g ? 'g' : v >= t.a ? 'a' : 'r'); };
const fmt = (w, v) => v == null ? '—' : (w.pre || '') + (Math.abs(v) >= 10000 ? (v / 1000).toFixed(1).replace(/\.0$/, '') + 'k' : Number(v).toLocaleString('en-US')) + (w.unit || '');
const SRC = { builtin: 'Built-in (Palverse)', agent: 'Pushed by an agent', connector: 'Connector', sample: 'SAMPLE data (preview)', nodata: 'No data yet' };
const LIVE = { saas: 1 }; let PUSH = {};
const when = t => new Date(t).toLocaleString('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' (UTC+7)';
const svg = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${I[k] || k}</svg>`;
const css = `#metrics{flex-wrap:nowrap!important;max-width:100%;overflow:hidden;align-items:center}@media(max-width:700px){#metrics:not(.ex){overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;overscroll-behavior-x:contain}#metrics::-webkit-scrollbar{display:none}#metrics .mchip{flex:none}}#metrics.ex{flex-wrap:wrap!important}.mchip i.sd{width:7px;height:7px;border-radius:50%;flex:none;background:#8a96a3}.mchip i.sd.g{background:#3ecf8e}.mchip i.sd.a{background:#f2c14e}.mchip i.sd.r{background:#ef5b5b}
.mchip{cursor:pointer;white-space:nowrap}.mchip.mx,.mchip.mg{background:rgba(255,255,255,.18)}.msm{font:700 9px system-ui;background:#f2c14e;color:#222;border-radius:5px;padding:1px 4px;letter-spacing:.3px}
#mtip{position:fixed;z-index:95;background:var(--pv-panel);color:#fff;border:1px solid #fff3;border-radius:10px;padding:8px 10px;font:12px/1.45 system-ui;box-shadow:0 6px 20px #0008;max-width:240px;display:none}#mtip b{font-size:13px}#mtip a{color:#5ec8f2;cursor:pointer}
#mcP{position:fixed;left:0;right:0;top:0;height:calc(var(--vh,1vh) * 100);z-index:90;background:#000a;display:none;align-items:center;justify-content:center;box-sizing:border-box;padding:calc(10px + env(safe-area-inset-top,0px)) 10px calc(10px + env(safe-area-inset-bottom,0px))}
#mcP .w{width:min(460px,100%);max-height:100%;overflow:auto;-webkit-overflow-scrolling:touch;background:var(--pv-bg2);color:#eef;border:1px solid #fff2;border-radius:16px;padding:14px;box-sizing:border-box;font:14px system-ui}
#mcP .hd{display:flex;align-items:center;gap:8px}#mcP h3{margin:0;flex:1;font-size:18px}#mcP button,#mcP select,#mcP input,#mcP textarea{background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:6px 9px;font:13px system-ui}#mcP button{cursor:pointer}#mcP .pri{background:var(--pv-accent);border-color:var(--pv-accent);font-weight:700}
#mcP select{-webkit-appearance:none;appearance:none;width:100%;padding-right:26px;background:var(--pv-panel) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%23aabbcc'/%3E%3C/svg%3E") no-repeat right 9px center}
#mcP .sec{margin-top:12px}#mcP .sec>small{display:block;color:#9ab;margin-bottom:5px}#mcP .ai{display:flex;gap:6px}#mcP .ai textarea{flex:1;min-width:0;height:38px;resize:none}#mcP .sg{margin-top:6px;font-size:13px}
#mcP .row{display:flex;align-items:center;gap:6px;padding:6px 0;border-bottom:1px solid #ffffff12}#mcP .row svg{width:16px;height:16px;flex:none}#mcP .row span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#mcP .row input[type=number]{width:72px}#mcP .row button{padding:4px 7px}#mcP .row.off span,#mcP .row.off svg{opacity:.45}
#mcP .pv{display:inline-block;background:#f2c14e;color:#222;font:700 10px system-ui;border-radius:5px;padding:1px 5px;vertical-align:middle;margin-left:4px}`;
let BUILT = [], tid = 'default', ex = false; const KEY = () => 'pv-metrics:' + tid;
const cfg = () => { try { return JSON.parse(localStorage.getItem(KEY())) || {}; } catch (e) { return {}; } }; let sT = null; const save = c => { try { localStorage.setItem(KEY(), JSON.stringify(c)); } catch (e) {} clearTimeout(sT); sT = setTimeout(() => fetch('./api/tenant/settings', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ metrics: c }) }).catch(() => {}), 800); };
const packOf = c => PACKS[c.pack] ? c.pack : 'default';
const list = (c = cfg()) => { const p = packOf(c); const base = p == 'default' ? BUILT : LIVE[p] ? livePack(p) : PACKS[p].m.map(m => ({ ...m, source: 'sample' })); const pc = (c.p || {})[p] || {}; const ord = pc.order || [];
  const L = [...base].sort((x, y) => (ord.indexOf(x.id) + 1 || 99) - (ord.indexOf(y.id) + 1 || 99)); return L.map(m => ({ ...m, on: !(pc.off || []).includes(m.id), tg: (pc.tg || {})[m.id] != null ? (pc.tg || {})[m.id] : m.target })); };
function livePack(p) { const ids = PACKS[p].m.map(m => m.id);
  const L = PACKS[p].m.map(m => { const x = PUSH[m.id]; return x ? { ...m, value: x.value, target: x.target != null ? x.target : m.target, source: 'agent', ts: x.ts, agent: x.agent_id } : { ...m, value: null, source: 'nodata' }; });
  for (const k in PUSH) if (!ids.includes(k)) { const x = PUSH[k]; L.push({ id: k, label: k.replace(/_/g, ' '), icon: 'pulse', value: x.value, unit: x.unit || '', target: x.target, th: x.target != null ? { g: x.target, a: x.target, dir: 'up' } : null, source: 'agent', ts: x.ts, agent: x.agent_id }); }
  return L; }
export function setPushed(o) { PUSH = o && typeof o == 'object' ? o : {}; render(); }
const upd = (fn) => { const c = cfg(); const p = packOf(c); c.p = c.p || {}; c.p[p] = c.p[p] || {}; fn(c, c.p[p], p); save(c); };
// builtin metrics come from the existing /api/metrics feed (main.js passes them in)
export function setBuiltin(arr) { BUILT = arr.map(m => ({ ...m, source: 'builtin' })); render(); }
export function setTenant(id, server) { if (id && id != tid) { tid = id; if (server && typeof server == 'object') try { localStorage.setItem(KEY(), JSON.stringify(server)); } catch (e) {} render(); } }
let after = null; export function onRender(f) { after = f; }
function render() { const el = document.getElementById('metrics'); if (!el) return; if (!document.getElementById('mbcss')) { const s = document.createElement('style'); s.id = 'mbcss'; s.textContent = css; document.head.appendChild(s); }
  const c = cfg(), p = packOf(c), L = list(c).filter(m => m.on), ph = matchMedia('(max-width:700px)').matches, max = ph && !ex ? 4 : 99, more = L.length - max;
  el.classList.toggle('ex', ex);
  el.innerHTML = (p != 'default' && !LIVE[p] ? '<span class="msm" title="Sample data - nothing connected yet">SAMPLE</span>' : '') + L.slice(0, max).map(m => `<span class="chip mchip" data-mid="${esc(m.id)}" tabindex="0"><i class="sd ${st(m, m.value, m.tg)}"></i>${svg(m.icon)}<b>${esc(fmt(m, m.value))}</b></span>`).join('')
    + (more > 0 ? `<span class="chip mchip mx" data-mmore>+${more}</span>` : ex && ph ? '<span class="chip mchip mx" data-mmore>−</span>' : '') + `<span class="chip mchip mg" data-mcfg title="Customize metrics">${svg('gear')}</span>`;
  if (after) after(); }
function tip(ch) { let t = document.getElementById('mtip'); if (!t) { t = document.createElement('div'); t.id = 'mtip'; document.body.appendChild(t); }
  const m = list().find(x => x.id == ch.dataset.mid); if (!m) return; const s = st(m, m.value, m.tg);
  t.innerHTML = `<b>${esc(m.label)}</b><br>${esc(fmt(m, m.value))}${m.tg != null && m.tg !== '' ? ` vs target <b>${esc(fmt(m, +m.tg))}</b>` : ''} <span style="color:${{ g: '#3ecf8e', a: '#f2c14e', r: '#ef5b5b', n: '#9ab' }[s]}">● ${{ g: 'on track', a: 'watch', r: 'off track', n: 'no target' }[s]}</span><br><small style="color:#9ab">${m.source == 'nodata' ? 'No data yet - your agent can push it via POST /api/metrics/push' : m.source == 'agent' ? `Updated ${esc(when(m.ts))}<br>by agent <b>${esc(m.agent || '?')}</b>` : 'Source: ' + (SRC[m.source] || m.source)}</small><br><a data-mcfg>Customize metrics…</a>`;
  const r = ch.getBoundingClientRect(); t.style.display = 'block'; t.style.left = Math.max(6, Math.min(innerWidth - t.offsetWidth - 6, r.left)) + 'px'; t.style.top = (r.bottom + 6) + 'px'; }
function openCfg() { const tp = document.getElementById('mtip'); if (tp) tp.style.display = 'none'; let P = document.getElementById('mcP'); if (!P) { P = document.createElement('div'); P.id = 'mcP'; document.body.appendChild(P);
    P.addEventListener('click', e => { if (e.target === P) return close(); const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
      if (d.x != null) return close();
      if (d.sg != null) { const k = suggestPack(P.querySelector('textarea').value); P._sg = k; return draw(); }
      if (d.use) { upd(c => { c.pack = d.use; }); P._sg = null; return draw(); }
      if (d.mv) { upd((c, pc) => { const ids = list(c).map(m => m.id); const i = ids.indexOf(d.id), j = i + +d.mv; if (j < 0 || j >= ids.length) return; [ids[i], ids[j]] = [ids[j], ids[i]]; pc.order = ids; }); return draw(); }
      if (d.rs != null) { upd((c, pc, p) => { delete c.p[p]; }); return draw(); } });
    P.addEventListener('change', e => { const d = e.target.dataset;
      if (d.pk != null) { upd(c => { c.pack = e.target.value; }); return draw(); }
      if (d.on) { upd((c, pc) => { pc.off = (pc.off || []).filter(x => x != d.on); if (!e.target.checked) pc.off.push(d.on); }); return draw(); }
      if (d.tg) { upd((c, pc) => { pc.tg = pc.tg || {}; if (e.target.value === '') delete pc.tg[d.tg]; else pc.tg[d.tg] = +e.target.value; }); render(); } }); }
  const close = () => { P.style.display = 'none'; }; const draw = () => { const c = cfg(), p = packOf(c), L = list(c);
    P.innerHTML = `<div class="w"><div class="hd"><h3>Customize metrics</h3><button data-x title="Close">✕</button></div>
      <div class="sec"><small>Industry pack</small><select data-pk>${Object.entries(PACKS).map(([k, v]) => `<option value="${k}"${k == p ? ' selected' : ''}>${esc(v.n)}${k == 'default' ? '' : LIVE[k] ? ' (live via API)' : ' (sample data)'}</option>`).join('')}</select></div>
      <div class="sec"><small>✨ Suggest with AI <span class="pv">PREVIEW</span> - describe your business</small><div class="ai"><textarea placeholder="e.g. We sell handmade jewelry online">${esc(P._t || '')}</textarea><button data-sg>Suggest</button></div>
        ${P._sg ? `<div class="sg">Suggested pack: <b>${esc(PACKS[P._sg].n)}</b> ${P._sg == p ? '<small>(already selected)</small>' : `<button class="pri" data-use="${P._sg}">Use it</button>`}</div>` : ''}</div>
      <div class="sec"><small>Metrics - toggle, reorder, set targets${p == 'default' ? '' : LIVE[p] ? ' · live values pushed by your agent' : ' · values are SAMPLE data'}</small>${L.map((m, i) => `<div class="row ${m.on ? '' : 'off'}"><input type="checkbox" data-on="${esc(m.id)}"${m.on ? ' checked' : ''} aria-label="Show ${esc(m.label)}">${svg(m.icon)}<span title="${esc(m.label)}">${esc(m.label)}</span>
        ${m.th ? `<input type="number" step="any" data-tg="${esc(m.id)}" value="${m.tg != null ? esc(m.tg) : ''}" placeholder="target" aria-label="Target">` : ''}<button data-mv="-1" data-id="${esc(m.id)}"${i ? '' : ' disabled'}>▲</button><button data-mv="1" data-id="${esc(m.id)}"${i < L.length - 1 ? '' : ' disabled'}>▼</button></div>`).join('') || '<small>Loading built-in metrics…</small>'}</div>
      <div class="sec" style="display:flex;gap:8px;justify-content:space-between"><button data-rs>Reset this pack</button><button class="pri" data-x>Done</button></div>
      <small style="display:block;margin-top:8px;color:#9ab">Saved for this workspace${p == 'default' || LIVE[p] ? '' : '. Preview pack: nothing is connected or charged'}.</small></div>`;
    P.querySelector('textarea').oninput = e => { P._t = e.target.value; }; render(); };
  P.style.display = 'flex'; draw(); }
document.addEventListener('click', e => { const t = document.getElementById('mtip');
  const m = e.target.closest('#metrics [data-mid]'); if (m) { e.stopPropagation(); if (t && t.style.display == 'block' && t._id == m.dataset.mid) { t.style.display = 'none'; t._id = null; return; } tip(m); document.getElementById('mtip')._id = m.dataset.mid; return; }
  if (e.target.closest('#metrics [data-mmore]')) { if (t) t.style.display = 'none'; ex = !ex; render(); return; }
  if (e.target.closest('[data-mcfg]') || (e.target.id == 'metrics')) { openCfg(); return; }
  if (t && !e.target.closest('#mtip')) t.style.display = 'none'; }, true);
addEventListener('resize', () => render());
