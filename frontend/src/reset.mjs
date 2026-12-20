// Workspace "Reset settings" (owner/admin): pure helpers, tested in reset.test.mjs.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const canReset = me => !!(me && me.tenant && ['owner', 'admin'].includes(me.tenant.role));

// The confirm button only works once the workspace name is typed (case and outer spaces ignored, like the server).
export const nameMatches = (typed, name) => String(typed ?? '').trim().toLowerCase() === String(name ?? '').trim().toLowerCase() && String(name ?? '').trim() !== '';

// The items that always go are shown ticked and locked; the brains are an extra, optional item.
export const allTicked = (ticks, items) => items.length > 0 && items.every(x => ticks.has(x.id));

const row = (x, attr, fixed = false) => `<label class="rck${fixed ? ' fx' : ''}"><input type="checkbox" ${attr}="${esc(x.id)}"${fixed ? ' checked disabled' : ''}><span>${esc(x.label)}</span></label>`;  // fixed: always removed (ticked, locked)

export function resetDialogHTML(name, preview) {  // preview: GET /api/tenant/reset {items, brains, kept}, or null while it loads
  const p = preview;
  const body = !p ? '<p class="muted">Checking what would be removed…</p>'
    : p.error ? `<p style="color:#f88">${esc(p.error)}</p>`
    : `<p style="margin:0 0 8px">These are removed:</p><div class="rckl">${p.items.map(x => row(x, 'data-ri', true)).join('')}</div>`
      + (p.brains.length ? `<p style="margin:12px 0 6px">Optional:</p><div class="rckl">${row({id: 'brains', label: `Also delete ${p.brains.length} brain${p.brains.length === 1 ? '' : 's'} from the Brain Pool, with ${p.brains.length === 1 ? 'its saved sign-in' : 'their saved sign-ins'}: ${p.brains.map(b => b.name).join(', ')}`}, 'data-rb')}</div>` : '')
      + `<p style="margin:12px 0 0;color:#cde">${esc(p.kept)} This cannot be undone.</p>`;
  return `<div class="b" role="dialog" aria-label="Reset settings" style="max-width:560px"><h3>♻️ Reset ${esc(name)}?</h3>
<style>#pvup .rckl{display:flex;flex-direction:column;gap:6px}#pvup .rck{display:flex;gap:10px;align-items:flex-start;padding:8px 10px;border-radius:8px;background:#ffffff0d;border:1px solid #ffffff1a;cursor:pointer;line-height:1.4;color:#eef}#pvup .rck input{margin-top:3px;flex:none;width:auto}#pvup .rck:has(input:checked){border-color:#ff8f8f66;background:#ff6b6b14}#pvup .rck.fx{cursor:default}#pvup .rck.fx input{accent-color:#e5534b;opacity:1}</style>
${body}
<p data-rerr role="alert" style="color:#f88" hidden></p>
<div class="r"><button data-no>Cancel</button><button class="ok" data-go disabled>Reset settings</button></div></div>`;
}
