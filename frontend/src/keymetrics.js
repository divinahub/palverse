// v153: tenant-reported key metrics in the top bar (non-palverse workspaces). Data: GET /api/metrics -> pushed; live via SSE 'metrics'.
const BASE = 'https://palverse.io';
let W = null, ME = null, M = [], KEY = null;
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const css = `body.pvt .bar>#pvkm{display:flex!important;flex:1 1 auto;min-width:0;flex-wrap:nowrap;overflow:hidden;gap:3px;align-items:center;white-space:nowrap}
#pvkm button{flex:0 0 64px;width:64px;min-width:0;overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;line-height:1.05;min-height:32px;box-sizing:border-box;border:1px solid #fff2;background:rgba(255,255,255,.1);border-radius:9px;padding:3px 4px;font:700 12px system-ui,-apple-system,sans-serif;color:#fff;cursor:pointer;white-space:nowrap}#pvkm button small{font:500 9px system-ui,-apple-system,sans-serif;color:#fff;align-self:stretch;text-align:left;max-width:100%;overflow:hidden;text-overflow:ellipsis}
#pvkm .num{min-width:0;overflow:hidden;text-overflow:ellipsis}#pvkm .li{display:none}#pvkm button .mv{display:flex;align-items:center;justify-content:flex-start;gap:4px;width:100%;white-space:nowrap}#pvkm .ic{display:inline-block;flex:none;font-style:normal;font-size:12px}@media(max-width:700px){body.pvt .bar>#pvkm{gap:3px;overflow:hidden}body.pvt .bar>#pvkm::-webkit-scrollbar{display:none}#pvkm button{flex:0 0 calc((100% - 12px)/5);width:calc((100% - 12px)/5);min-width:0;max-width:64px;padding:4px 2px;min-height:36px;font-size:11px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:-.3px;overflow:hidden}#pvkm button .mv{max-width:100%;gap:3px}#pvkm button .li{display:none}#pvkm button:not(.noic) .ic{display:inline;font-size:10px;margin-right:0;letter-spacing:0}#pvkm button .lb{display:block;max-width:100%;overflow:hidden;text-overflow:ellipsis;font-size:9px;opacity:1;margin-bottom:2px}}
#pvkm .add{flex:0 0 32px;width:32px;height:32px;padding:0;font-size:18px;color:#fff}
#pvkmPop{position:fixed;z-index:99999;background:#fff;color:#223;border-radius:10px;box-shadow:0 6px 24px #0003;padding:10px 12px;font:13px system-ui,-apple-system,sans-serif;min-width:140px}#pvkmPop b{display:block;font-size:18px;margin:2px 0}#pvkmPop small{color:#889}#pvkmPop .ds{font-size:11.5px;line-height:1.35;color:#778;margin:2px 0 4px;max-width:240px;white-space:normal;overflow-wrap:anywhere}
#pvkmPop .del{margin-top:8px;border:0;background:none;color:#c33;font:600 12px system-ui;padding:0;cursor:pointer}
#pvkmG{position:fixed;inset:0;z-index:99998;background:#0006;display:flex;align-items:center;justify-content:center}
#pvkmG .c{background:#fff;color:#223;border-radius:14px;width:min(420px,92vw);max-height:86vh;overflow:auto;padding:14px 16px;box-sizing:border-box;font:14px system-ui,-apple-system,sans-serif}
#pvkmG h3{margin:0 0 6px;font-size:16px;display:flex;justify-content:space-between}#pvkmG h3 span{cursor:pointer;color:#889}#pvkmG p{color:#556;margin:6px 0 10px;font-size:13px}
#pvkmG .o{border:1px solid #e3e3ea;border-radius:10px;padding:10px;margin-bottom:10px}#pvkmG .o div{display:flex;justify-content:space-between;align-items:center;font-weight:600}
#pvkmG pre{white-space:pre-wrap;word-break:break-all;background:#f4f4f6;border-radius:8px;padding:8px;font-size:11px;margin:8px 0 0;max-height:120px;overflow:auto}
#pvkmG button{border:0;background:#011953;color:#fff;border-radius:8px;padding:5px 10px;font:600 12px system-ui;cursor:pointer}#pvkmG small{color:#889;font-size:11px}#pvkmG .rot{background:none;color:#556;padding:0;text-decoration:underline}`;
const adm = () => ME && ME.tenant && (ME.tenant.role === 'owner' || ME.tenant.role === 'admin');
const abbr = v => { const a = Math.abs(v), t = (x, d) => { const p = 10 ** d; return String(Math.trunc(x * p) / p); }; return a >= 1e6 ? t(v / 1e6, a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? t(v / 1e3, a >= 1e4 ? 0 : 1) + 'k' : null; };
function fmt(m) { const v = m.value, a = Math.abs(v), u = m.unit || ''; let s = abbr(v) ?? String(Math.round(v * 100) / 100);
  if (u === '$' || u === '€' || u === '£') s = u + s; else if (u) s += u === '%' ? '%' : ' ' + u; return s; }
function full(m) { const u = m.unit || '', v = Number(m.value).toLocaleString('en-US', { maximumFractionDigits: 2 }); return u === '$' || u === '€' || u === '£' ? u + v : u === '%' ? v + '%' : u ? v + ' ' + u : v; }
function ago(ts) { const d = (Date.now() - ts) / 1000; return d < 60 ? 'just now' : d < 3600 ? Math.floor(d / 60) + ' min ago' : d < 86400 ? Math.floor(d / 3600) + ' h ago' : new Date(ts).toLocaleString(); }
function pick(p) { const a = Object.entries(p || {}).map(([id, x]) => ({ id, ...x })).filter(x => typeof x.value === 'number');
  const o = a.filter(x => x.order >= 1 && x.order <= 5).sort((x, y) => x.order - y.order || y.ts - x.ts);
  return (o.length ? o : a.sort((x, y) => y.ts - x.ts)).slice(0, 5); }
function closePop() { const p = document.getElementById('pvkmPop'); if (p) p.remove(); }
function chipPop(b, m) { closePop(); const r = b.getBoundingClientRect();
  const p = document.createElement('div'); p.id = 'pvkmPop'; p.innerHTML = `<small>${esc(m.icon || '')} ${esc(m.label || m.id)}</small>${m.description ? `<div class="ds">${esc(m.description)}</div>` : ''}<b>${esc(full(m))}</b><small>${m.dummy ? 'Debug dummy (not stored)' : 'Updated ' + esc(ago(m.ts))}</small>${adm() && !m.dummy ? '<br><button class="del">Remove</button>' : ''}`;
  p.onclick = async e => { e.stopPropagation(); if (!e.target.classList.contains('del')) return; if (!confirm('Remove metric "' + (m.label || m.id) + '"? It comes back if it is reported again.')) return;
    const r = await fetch('./api/metrics/' + encodeURIComponent(m.id), { method: 'DELETE', credentials: 'same-origin' }); closePop(); if (r.ok) refresh(); };
  document.body.appendChild(p); p.style.top = (r.bottom + 6) + 'px'; p.style.left = Math.max(8, Math.min(r.left, innerWidth - p.offsetWidth - 8)) + 'px'; }
const texts = k => ({ curl: `curl -X POST ${BASE}/api/metrics/push \\\n  -H 'Authorization: Bearer ${k}' \\\n  -H 'Content-Type: application/json' \\\n  -d '{"metrics":[{"metric_id":"users","label":"Users","icon":"👥","value":1234,"unit":"","order":1,"description":"Registered accounts, all time"}]}'`,
  prompt: `Report this product's key metrics to Palverse.\nEndpoint: POST ${BASE}/api/metrics/push\nHeaders: Authorization: Bearer ${k} ; Content-Type: application/json\nBody: {"metrics":[{metric_id,label,icon,value,unit,order,description}]}\n- metric_id: short id (a-z0-9_), label: up to 24 chars, icon: one emoji, value: number, unit: "", "$", "%" etc., order: 1-5 (position in the top bar), description: optional, up to 200 chars, one line saying what the number means (shown when the chip is tapped)\n- Max 5 metrics are shown; send the same metric_id again to update its value (up to 20 metrics per request).\n- Report every hour (or when values change) with real numbers only. Keep the key secret; never post it anywhere.` });
function copy(t, b) { const fb = () => { const a = document.createElement('textarea'); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand('copy'); } catch (e) {} a.remove(); };
  try { navigator.clipboard.writeText(t).catch(fb); } catch (e) { fb(); } b.textContent = 'Copied ✓'; setTimeout(() => { b.textContent = 'Copy'; }, 1500); }
async function getKey(rot) { if (!adm()) return null; try { const r = await fetch('./api/metrics/key' + (rot ? '/rotate' : ''), { method: rot ? 'POST' : 'GET', credentials: 'same-origin' }); if (r.ok) KEY = (await r.json()).key; } catch (e) {} return KEY; }
async function guide() { const g = document.createElement('div'); g.id = 'pvkmG'; document.body.appendChild(g);
  const draw = () => { const k = KEY || '<YOUR_KEY>', t = texts(k);
    g.innerHTML = `<div class="c"><h3>Add key metrics<span>✕</span></h3><p>Report up to 5 numbers from your product and they show in the top bar. Send the same id again to update a value.</p>
<div class="o"><div>1. curl command<button data-k="curl">Copy</button></div><pre>${esc(t.curl)}</pre></div><div class="o"><div>2. Prompt for your AI agent<button data-k="prompt">Copy</button></div><pre>${esc(t.prompt)}</pre></div>
<small>${adm() ? (KEY ? 'Your workspace metrics key is included. It can only report metrics. Only owners and admins see it. <button class="rot">Rotate key</button>' : 'Could not load the key; try again.') : 'Ask a workspace owner or admin for the metrics key and replace &lt;YOUR_KEY&gt;.'}</small></div>`; };
  g.onclick = async e => { if (e.target === g || e.target.tagName === 'SPAN') return g.remove(); const k = e.target.dataset && e.target.dataset.k;
    if (k) return copy(texts(KEY || '<YOUR_KEY>')[k], e.target);
    if (e.target.classList.contains('rot') && confirm('Rotate the key? The old key stops working immediately.')) { await getKey(true); draw(); } };
  draw(); if (adm() && !KEY) { await getKey(); draw(); } }
// v161: Debug ON shows client-only dummy chips (never stored or pushed); each ON cycles to the next set of 5
const DUMMY = [['d0', 0, '', '⚪', 'Zero'], ['d1', 999, '', '🔢', 'Small'], ['d2', 9300, '', '👥', 'Users', 'Registered accounts across all your apps, counted since launch (debug sample description)'], ['d3', 123000, '', '🏃', 'Runs'], ['d4', 1250000, '', '🛒', 'Orders'], ['d5', 12300000, '', '👀', 'Views'], ['d6', 56800, '$', '💰', 'MRR'], ['d7', 12, '%', '📈', 'Growth'], ['d8', 4200, '', '🧪', 'Very long metric label'], ['d9', 777, '', '', 'No icon']].map(([id, value, unit, icon, label, description], i) => ({ id, value, unit, icon, label, description, order: i + 1, ts: Date.now(), dummy: true }));
const dbgOn = () => { try { return localStorage.getItem('pv-griddbg') == '1'; } catch (e) { return false; } };
function dummies() { const n = (+localStorage.getItem('pv-dbgset') || 1) - 1, k = Math.floor(DUMMY.length / 5), o = (n % k) * 5; return DUMMY.slice(o, o + 5); }
function render() { if (!W) return; W.innerHTML = ''; closePop(); const L = dbgOn() ? dummies() : M;
  if (!L.length) { const a = document.createElement('button'); a.className = 'add'; a.title = 'Add key metrics'; a.textContent = '＋'; a.onclick = e => { e.stopPropagation(); guide(); }; W.appendChild(a); return; }
  for (const m of L) { const b = document.createElement('button'); b.innerHTML = `<small class="lb">${esc(m.label || m.id)}</small><span class="mv">${m.icon ? `<i class="ic">${esc(m.icon)}</i>` : ''}<span class="num">${esc(fmt(m))}</span></span>`; if (!m.icon) b.classList.add('noic'); b.title = m.label || m.id; b.onclick = e => { e.stopPropagation(); chipPop(b, m); }; W.appendChild(b); }
  if (matchMedia('(max-width:700px)').matches) return;
  const kids = [...W.children]; for (let i = kids.length - 1; i > 0 && W.scrollWidth > W.clientWidth + 1; i--) kids[i].remove(); }
export async function refresh() { if (!W) return; try { const r = await fetch('./api/metrics', { credentials: 'same-origin' }); if (!r.ok) return; M = pick((await r.json()).pushed); render(); } catch (e) {} }
export function initKeyMetrics(me) {
  if (W || !me || !me.tenant || me.tenant.id === me.admin_tenant) return; ME = me;
  const s = document.createElement('style'); s.textContent = css + 'body.pvt .bar>#pvq{display:none!important}'; document.head.appendChild(s);
  const logo = document.getElementById('pvlogo'); if (!logo) return; W = document.createElement('span'); W.id = 'pvkm'; logo.after(W);
  render(); let lw = -1; if (window.ResizeObserver) new ResizeObserver(() => { if (W.clientWidth !== lw) { lw = W.clientWidth; render(); } }).observe(W);
  document.addEventListener('click', closePop); window.__pvKM = refresh; window.addEventListener('pvdebug', render); refresh(); }
