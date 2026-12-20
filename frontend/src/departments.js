const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const paths = { save: '<path d="m5 12 4 4L19 6"/>', cancel: '<path d="m6 6 12 12M6 18 18 6"/>', edit: '<path d="m16 3 5 5-12 12-6 1 1-6Z M14 5l5 5"/>', delete: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/>' };
const icon = (action, label, attrs = '') => `<button type="${action == 'save' ? 'submit' : 'button'}" class="dept-icon" ${attrs} title="${label}" aria-label="${label}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[action]}</svg></button>`;
export function initDepartments(me) {
  if (!me?.tenant || (!me.platform_owner && !['owner', 'admin'].includes(me.tenant.role))) return;
  let panel, departments = [], staff = [], busy = false, tab = 'departments', editing = null, draft = '';
  const api = async (method, body) => {
    const r = await fetch('./api/departments', { method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, ...(body ? { body: JSON.stringify(body) } : {}) });
    const j = await r.json(); if (!r.ok) throw Error(j.error || 'Could not save departments'); return j;
  };
  const editor = () => `<form class="dept-row" data-editor><input name="name" aria-label="Department name" maxlength="60" value="${esc(draft)}" required ${busy ? 'disabled' : ''}>${icon('save', 'Save department')}${icon('cancel', 'Cancel', 'data-cancel')}</form>`;
  const draw = (message = '') => {
    panel.innerHTML = `<div class="dept-tabs" role="tablist" aria-label="Departments manager"><button role="tab" id="dept-tab-departments" aria-controls="dept-content" aria-selected="${tab == 'departments'}" data-tab="departments">🏢 Departments</button><button role="tab" id="dept-tab-staff" aria-controls="dept-content" aria-selected="${tab == 'staff'}" data-tab="staff">🤖 AI Staffs</button></div><div role="status">${esc(message)}</div><div id="dept-content" role="tabpanel" aria-labelledby="dept-tab-${tab}">${tab == 'departments' ? `
      <p>Create up to 8 departments.</p>${editing == 'new' ? editor() : '<button type="button" data-new>+ New Department</button>'}
      ${departments.map(d => editing == d.id ? editor() : `<div class="dept-row"><span title="${esc(d.name)}">${esc(d.name)}</span>${icon('edit', 'Edit department', `data-edit="${esc(d.id)}"`)}${icon('delete', 'Delete department', `data-delete="${esc(d.id)}"`)}</div>`).join('')}${!departments.length ? '<p>No departments yet.</p>' : ''}` : `
      <p>Assign each AI staff member to one department. Their characters share that department’s room.</p>${staff.map(b => `<label class="dept-row"><span>${esc(b.name)}</span><select data-staff="${esc(b.id)}" ${busy ? 'disabled' : ''}><option value="">Unassigned</option>${departments.map(d => `<option value="${esc(d.id)}" ${d.staff.includes(b.id) ? 'selected' : ''}>${esc(d.name)}</option>`).join('')}</select></label>`).join('')}`}</div>`;
    panel.querySelectorAll('button').forEach(b => b.disabled = busy);
  };
  const save = async (next, finishEdit = false) => {
    if (busy) return; busy = true; draw();
    let message;
    try { await api('PUT', { departments: next }); departments = next; if (finishEdit) { editing = null; draft = ''; } message = 'Saved.'; }
    catch (e) { message = e.message; }
    finally { busy = false; draw(message); }
  };
  const beginEdit = id => { editing = id; draft = id == 'new' ? '' : departments.find(d => d.id == id).name; draw(); panel.querySelector('input[name=name]')?.focus(); };
  window.__pvDepartments = async () => {
    if (!panel) {
      const style = document.createElement('style'); style.textContent = '#depP .dept-tabs{display:flex;gap:6px;margin:10px 0 16px;overflow-x:auto}#depP .dept-tabs button{white-space:nowrap;background:#0e2c67;border:1px solid #ffffff33;border-radius:8px;padding:8px 12px;color:#eef;font:600 14px system-ui}#depP .dept-tabs [aria-selected=true]{background:#b5179e;border-color:#b5179e}#depP .dept-row{display:flex;align-items:center;gap:10px;margin:12px 0}#depP .dept-row>span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#depP input,#depP select{background:#ffffff14;color:#eef;border:1px solid #fff4;border-radius:6px;padding:8px;min-width:0;max-width:100%}#depP input{flex:1}#depP select{max-width:60%}#depP option{background:#011953}#depP .dept-icon{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;padding:7px;flex:none}#depP .dept-icon svg{width:20px;height:20px}#depP button{cursor:pointer}#depP button:disabled{opacity:.5;cursor:wait}'; document.head.appendChild(style);
      panel = document.createElement('div'); panel.id = 'depP'; panel.style.display = 'none'; document.body.appendChild(panel);
      panel.addEventListener('input', e => { if (e.target.name == 'name') draft = e.target.value; });
      panel.addEventListener('submit', e => {
        e.preventDefault(); if (busy || !editing || !draft.trim()) return;
        const name = draft.trim(); save(editing == 'new' ? [...departments, { id: crypto.randomUUID(), name, staff: [] }] : departments.map(d => d.id == editing ? { ...d, name } : d), true);
      });
      panel.addEventListener('change', e => {
        if (e.target.dataset.staff) { const id = e.target.dataset.staff; save(departments.map(d => ({ ...d, staff: [...d.staff.filter(x => x != id), ...(d.id == e.target.value ? [id] : [])] }))); }
      });
      panel.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b || busy) return;
        if (b.dataset.tab) { tab = b.dataset.tab; draw(); return; }
        if (b.hasAttribute('data-new')) return beginEdit('new');
        if (b.dataset.edit) return beginEdit(b.dataset.edit);
        if (b.hasAttribute('data-cancel')) { editing = null; draft = ''; draw(); return; }
        const id = b.dataset.delete; if (id && confirm('Delete this department? Its staff will become unassigned.')) save(departments.filter(d => d.id != id));
      });
    }
    panel.style.display = 'block'; panel.textContent = 'Loading departments…';
    try { const j = await api('GET'); departments = j.departments; staff = j.staff; draw(); } catch (e) { panel.textContent = e.message; }
  };
}
