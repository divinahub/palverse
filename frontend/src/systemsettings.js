// Platform console → Administration → System Settings (platform owner only): settings for the whole platform.
// Data: GET / PUT /api/admin/settings (api-py/system_settings.py). For now: the most Cloud Brains and Local Brains a workspace may have.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = `#ssp{color:inherit;font:14px system-ui}#ssp h3{margin:0 0 4px;font-size:15px}#ssp .sd{margin:0 0 14px;font-size:13px;opacity:.8}
#ssp .sr{display:flex;align-items:center;justify-content:space-between;gap:14px;border:1px solid #ffffff1a;border-radius:14px;padding:12px 14px;margin:0 0 10px}
#ssp .sr b{font-size:14.5px}#ssp .sr small{display:block;margin-top:3px;font-size:12.5px;opacity:.7}
#ssp input{width:84px;padding:7px 10px;border-radius:10px;border:1px solid #ffffff2e;background:#ffffff0f;color:inherit;font:inherit;text-align:right}
#ssp .sf{display:flex;align-items:center;gap:12px;margin-top:14px}#ssp button{padding:7px 14px;border-radius:10px;border:1px solid #ffffff2e;background:#ffffff0f;color:inherit;font:inherit;cursor:pointer}
#ssp button:disabled{opacity:.5;cursor:default}#ssp .sm{font-size:13px;opacity:.85}#ssp .sm.bad{color:#ff8a80;opacity:1}`;
const ABOUT = {
  cloud_brains: 'Brain Pool brains that run on the Palverse agent host.',
  local_brains: "Brains on a workspace's own computers, through Palverse Agent.",
};
let root, req = 0;
const when = t => t ? new Date(t).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
const getJSON = async x => { const d = await x.json().catch(() => ({})); if (!x.ok) throw new Error(d.error || `HTTP ${x.status}`); return d; };
function render(D, msg = '', bad = false) {
  const rows = Object.entries(D.limits);
  root.innerHTML = `<h3>Brain instances</h3><p class="sd">The most brains each workspace may have. This applies to every workspace. Lowering a limit removes nothing: a workspace already over it keeps its brains but cannot add more. 0 turns that kind of brain off for new brains.</p>`
    + rows.map(([k, x]) => `<label class="sr"><span><b>${esc(x.name)}</b><small>${esc(ABOUT[k] || '')} Default ${x.default}.</small></span>
      <input type="number" min="0" max="${x.max}" step="1" data-ssk="${esc(k)}" value="${x.value}"></label>`).join('')
    + `<div class="sf"><button data-sss>Save</button><span class="sm${bad ? ' bad' : ''}" data-ssm>${esc(msg || (D.updated ? `Last changed ${when(D.updated)}${D.by ? ' by ' + D.by : ''}.` : 'Using the defaults.'))}</span></div>`;
}
function load() {
  const r = ++req;
  root.innerHTML = '<p>Loading…</p>';
  fetch('./api/admin/settings', { credentials: 'same-origin' }).then(getJSON)
    .then(D => { if (r === req) render(D); }, e => { if (r === req) root.innerHTML = `<p>${esc(e.message)}</p>`; });
}
async function save(btn) {
  const msg = root.querySelector('[data-ssm]'), limits = {};
  for (const i of root.querySelectorAll('[data-ssk]')) {
    const v = Number(i.value);
    if (i.value.trim() === '' || !Number.isInteger(v) || v < 0 || v > +i.max) { msg.className = 'sm bad'; msg.textContent = `Enter a whole number from 0 to ${i.max}.`; i.focus(); return; }
    limits[i.dataset.ssk] = v;
  }
  btn.disabled = true;
  try {
    const D = await fetch('./api/admin/settings', { method: 'PUT', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ limits }) }).then(getJSON);
    ++req; render(D, '✓ Saved');
  } catch (e) { msg.className = 'sm bad'; msg.textContent = '⚠ ' + e.message; btn.disabled = false; }
}
export function openSystemSettings() {
  if (!document.getElementById('sspcss')) { const s = document.createElement('style'); s.id = 'sspcss'; s.textContent = css; document.head.appendChild(s); }
  if (!root) { root = document.createElement('div'); root.id = 'ssp'; root.style.display = 'none'; document.body.appendChild(root);
    root.addEventListener('click', e => { const b = e.target.closest('[data-sss]'); if (b) save(b); }); }
  root.style.display = 'block';
  load();
}
