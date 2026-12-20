// Workspace "Reset settings" popup (menu → Settings, owner/admin). POST /api/tenant/reset {confirm: workspace name}.
import { popCss } from './upgrade.js';
import { allTicked, resetDialogHTML } from './reset.mjs';

export function openReset(me) {
  const name = (me && me.tenant && me.tenant.name) || '';
  popCss();
  let d = document.getElementById('pvup'); if (d) d.remove();
  d = document.createElement('div'); d.id = 'pvup'; d.innerHTML = resetDialogHTML(name, null); document.body.appendChild(d);
  let preview = null;
  const draw = () => { d.innerHTML = resetDialogHTML(name, preview); sync(); };
  const sync = () => {
    const ticks = new Set([...d.querySelectorAll('[data-ri]:checked')].map(x => x.dataset.ri)), go = d.querySelector('[data-go]');
    go.disabled = !(preview && preview.items && allTicked(ticks, preview.items));
    go.textContent = d.querySelector('[data-rb]:checked') ? 'Reset and delete brains' : 'Reset settings';
  };
  fetch('./api/tenant/reset', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json().then(j => r.ok ? j : { error: j.error || 'Could not load what Reset removes.' }))
    .catch(() => ({ error: 'Could not load what Reset removes.' })).then(j => { if (!document.body.contains(d)) return; preview = j; draw(); });
  d.addEventListener('change', sync);
  d.addEventListener('click', async e => {
    if (e.target === d || e.target.closest('[data-no]')) { d.remove(); return; }
    const go = d.querySelector('[data-go]'), err = d.querySelector('[data-rerr]');
    if (!e.target.closest('[data-go]') || go.disabled) return;
    const brains = !!d.querySelector('[data-rb]:checked');
    go.disabled = true; go.textContent = 'Resetting…'; err.hidden = true;
    try {
      const r = await fetch('./api/tenant/reset', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ confirm: name, brains }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || 'Reset failed');
      location.reload();  // fresh office and staff list
    } catch (er) { err.textContent = er.message; err.hidden = false; sync(); }
  });
}
