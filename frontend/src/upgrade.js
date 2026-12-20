// v212: one upgrade popup for every plan limit (2026-12-14: no credits any more). The server marks those responses with
// the x-palverse-upgrade header; this wraps fetch once, so every panel gets the popup without its own handling.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = `#pvup{position:fixed;inset:0;z-index:200;background:#000a;display:flex;align-items:center;justify-content:center;padding:calc(12px + env(safe-area-inset-top,0px)) 12px calc(12px + env(safe-area-inset-bottom,0px));box-sizing:border-box;font:14px system-ui;color:#eef}
#pvup .b{width:min(400px,100%);background:var(--pv-bg2,#0f1d2a);border:1px solid var(--pv-accent,#2b7cff);border-radius:14px;padding:16px;box-shadow:0 10px 40px #000c}
#pvup h3{margin:0 0 8px;font-size:17px}#pvup p{margin:0 0 14px;color:#cde;line-height:1.45}#pvup .r{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
#pvup button{background:var(--pv-panel,#1c2b3a);color:#eef;border:1px solid #fff3;border-radius:8px;padding:8px 14px;font:600 13px system-ui;cursor:pointer}#pvup button.ok{background:var(--pv-accent,#2b7cff);border-color:var(--pv-accent,#2b7cff)}`;
let last = 0;
function openBilling() { const b = document.querySelector('#admP [data-bil]'); if (b) b.click(); }
// v229: small question popup (title, text, one action); also used by the menu for "hire your first AI staff" and paid-only features
export function popCss() { if (!document.getElementById('pvupcss')) { const s = document.createElement('style'); s.id = 'pvupcss'; s.textContent = css; document.head.appendChild(s); } }
export function askPop({ title, text, ok, onOk }) {
  popCss();
  let d = document.getElementById('pvup'); if (d) d.remove();
  d = document.createElement('div'); d.id = 'pvup';
  d.innerHTML = `<div class="b" role="dialog" aria-label="${esc(title)}"><h3>${esc(title)}</h3><p>${esc(text)}</p><div class="r"><button data-no>Not now</button><button class="ok" data-go>${esc(ok)}</button></div></div>`;
  document.body.appendChild(d);
  d.addEventListener('click', e => { if (e.target === d || e.target.closest('[data-no]')) d.remove(); else if (e.target.closest('[data-go]')) { d.remove(); onOk(); } });
}
export const paidOnly = what => askPop({ title: `⭐ ${what} is on paid plans`, text: `${what} is not included in the Free plan. Pick a plan to unlock it.`, ok: 'See plans', onOk: openBilling });
export function showUpgrade(j) {
  if (Date.now() - last < 1500) return; last = Date.now();  // one popup when several calls hit the same limit
  askPop({ title: '⭐ You reached your plan limit', text: (j && j.error) || 'Upgrade your plan to keep going.', ok: 'See plans', onOk: openBilling });
}
export function initUpgrade() {
  if (window.__pvUpWrapped) return; window.__pvUpWrapped = 1;
  const f0 = window.fetch.bind(window);
  window.fetch = (...a) => f0(...a).then(r => { if (r.headers.get('x-palverse-upgrade')) r.clone().json().then(showUpgrade).catch(() => showUpgrade(null)); return r; });
  addEventListener('keydown', e => { if (e.key == 'Escape') { const d = document.getElementById('pvup'); if (d) d.remove(); } });
}
