import { linkifyEl } from './linkify.js';
// v121 (+v129 links): clamp long message text to 5 lines; "Show more" appears only when the text actually overflows.
const css = `.cl5{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;line-clamp:5;overflow:hidden}.cl5.open{display:block;-webkit-line-clamp:unset;overflow:visible}
.clm{all:unset;color:#5ec8f2!important;font-size:13px!important;cursor:pointer;display:block!important;padding:2px 0!important;margin:2px 0!important;background:none!important;border:0!important;box-shadow:none!important}
.pvl{color:var(--pv-link,#4da3ff)!important;text-decoration:underline;text-underline-offset:2px;word-break:break-all;cursor:pointer}.pvl:hover{color:var(--pv-accent-hi,#1f8cfe)!important}`;
const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
// v131: .pvlk = linkify only (no clamp), used by Live feed / Chat rows
function lk(el) { if (el.dataset.clk) return; el.dataset.clk = 1; try { linkifyEl(el); } catch {} }
function check(el) {
  if (el.classList.contains('pvlk') && !el.classList.contains('cl5')) return lk(el);
  if (el.dataset.clk) return; el.dataset.clk = 1; try { linkifyEl(el); } catch {}
  requestAnimationFrame(() => {
    if (el.scrollHeight - el.clientHeight < 2) return;
    const b = document.createElement('button'); b.type = 'button'; b.className = 'clm'; b.textContent = 'Show more';
    b.onclick = e => { e.preventDefault(); e.stopPropagation(); const o = el.classList.toggle('open'); b.textContent = o ? 'Show less' : 'Show more'; };
    el.after(b);
  });
}
const scan = r => r.querySelectorAll && r.querySelectorAll('.cl5:not([data-clk]),.pvlk:not([data-clk])').forEach(check);
new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType == 1) { if (n.classList.contains('cl5') || n.classList.contains('pvlk')) check(n); scan(n); } }).observe(document.body, { childList: true, subtree: true });
scan(document);
