// Agent Settings → Files & devices → Workspace: the agent's files (api-py/workspace_files.py). A tree of folders, the open folder's
// content, open and edit a text file, rename or delete a file (AGENT.md is only edited), download a file, export a folder or everything
// as a zip, import a zip (replace or keep files that exist). The self-hosted edition has no export or import.
// kind 'brain': the same for the workspace's company brain (docs/agent-brain.md): no AGENT.md and no import, a New note button, and
// a save sends the mtime the note was opened with, so a note an agent wrote meanwhile is not overwritten (the server answers 409).
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const one = v => String(Math.round(v * 10) / 10);
export const size = n => n >= 1073741824 ? one(n / 1073741824) + ' GB' : n >= 1048576 ? one(n / 1048576) + ' MB' : n >= 1024 ? Math.round(n / 1024) + ' KB' : n + ' B';
const when = ms => new Date(ms).toLocaleString([], {year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'});
const many = (n, one) => `${n.toLocaleString('en-US')} ${one}${n === 1 ? '' : 's'}`;
const parents = p => p.split('/').map((_, i, a) => a.slice(0, i + 1).join('/')).filter(Boolean);  // 'a/b' → ['a', 'a/b']
const svg = d => `<svg class="sic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
export const FOLDER = svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>');
const PEN = svg('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/>'), BIN = svg('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>');
const FILE = svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/>'), DOWN = svg('<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>'), UP = svg('<path d="M12 16V5M7 9l5-5 5 5M5 20h14"/>');

export const filesCss = `
#swp .sec-dialog.files{width:min(920px,calc(100% - 32px))}
#swp .wbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}#swp .wbar button,#swp .wbar a.btn{display:inline-flex;align-items:center;gap:7px}#swp .wbar .sic{width:15px;height:15px}
#swp a.btn{box-sizing:border-box;padding:7px 11px;background:rgba(255,255,255,.07);color:#fff;border:1px solid #fff2;border-radius:8px;font:600 13px system-ui;text-decoration:none}#swp a.btn:hover{background:rgba(255,255,255,.12)}
#swp .crumbs{flex:1;min-width:180px;display:flex;flex-wrap:wrap;align-items:center;gap:2px}#swp .crumbs button{padding:4px 7px;background:none;border:0;color:#7fb3ff}#swp .crumbs b{padding:4px 7px;color:#fff;overflow-wrap:anywhere}
#swp .wpanes{display:grid;grid-template-columns:230px minmax(0,1fr);border:1px solid #fff1;border-radius:12px;overflow:hidden}
#swp .wtree,#swp .wlist{height:min(52vh,460px);overflow:auto}#swp .wtree{padding:6px;background:rgba(0,0,0,.18);border-right:1px solid #fff1}
#swp .wnode{display:flex;align-items:center}#swp .wnode button{border:0;background:none;font-weight:500;padding:6px 6px}#swp .wnode .tw{flex:none;width:24px;padding:4px 0;font-size:17px;line-height:1.2;color:#9ab}#swp .wnode .nm{flex:1;min-width:0;display:flex;align-items:center;gap:7px;text-align:left;border-radius:7px}#swp .wnode .nm span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#swp .wnode .nm:hover{background:rgba(255,255,255,.08)}#swp .wnode .nm.sel{background:var(--pv-accent)}
#swp .wrow{display:flex;align-items:center;gap:10px;min-height:40px;padding:3px 10px;border-bottom:1px solid #ffffff0d}#swp .wrow:hover{background:rgba(255,255,255,.04)}#swp .wrow .sic{color:#9fb4d9}#swp .wrow .nm{flex:1;min-width:0;padding:7px 0;border:0;background:none;text-align:left;font-weight:500;color:#eef;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#swp .wrow button.nm:hover{color:#7fb3ff;background:none}#swp .wrow small{flex:none;text-align:right}#swp .wrow .sz{width:64px}#swp .wrow .dt{width:140px}#swp .wrow a.dn{flex:none;display:flex;padding:8px;border-radius:7px;color:#cfe3f5}#swp .wrow a.dn:hover{background:rgba(255,255,255,.12)}
#swp .wimp{margin-bottom:10px}#swp .wpop{position:fixed;inset:0;z-index:50;display:grid;place-items:center;background:#000b}#swp .wpbox{width:min(1000px,calc(100vw - 32px));height:min(760px,calc(100dvh - 40px));display:flex;flex-direction:column;margin:0;background:#141c30;border:1px solid #ffffff2b;border-radius:14px;box-shadow:0 20px 60px #000c;overflow:hidden}
#swp .wphd{display:flex;align-items:center;gap:10px;padding:12px 16px;border-bottom:1px solid #fff1}#swp .wphd b{flex:1;min-width:0;overflow-wrap:anywhere}#swp .wphd .sic{width:16px;height:16px;color:#9fb4d9}
#swp .wpbox textarea{flex:1;width:100%;box-sizing:border-box;margin:0;border:0;border-radius:0;padding:14px 16px;background:#0e1424;color:#e8ecf6;font:13.5px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace;resize:none;outline:none}
#swp .wren{flex:1;display:flex;gap:6px;align-items:center}#swp .wren input{flex:1;min-width:0;margin:0}#swp .wrow button.dn{background:none;border:0;padding:6px;color:#9fb4d9;cursor:pointer}#swp .wimp label.opt{display:flex;gap:8px;align-items:flex-start;margin:6px 0}#swp .wimp label.opt input{width:auto;margin-top:2px}#swp .wprog{height:8px;border-radius:9px;background:#ffffff14;overflow:hidden;margin:8px 0}#swp .wprog i{display:block;height:100%;background:var(--pv-accent)}
@media(max-width:700px){#swp .wpanes{grid-template-columns:1fr}#swp .wtree{height:auto;max-height:24vh;border-right:0;border-bottom:1px solid #fff1}#swp .wlist{height:auto;max-height:44vh}#swp .wrow .dt{display:none}}`;

export const freshFiles = (kind = '') => ({kind, data: null, path: '', open: new Set(), loading: false, imp: null, edit: null, ren: null, err: ''});
const brain = w => w?.kind === 'brain', rootName = w => brain(w) ? 'Company brain' : 'Workspace';

function treeHTML(w) {
  const all = w.data.folders, kids = new Set(all.filter(p => p.includes('/')).map(p => p.slice(0, p.lastIndexOf('/'))));
  const shown = all.filter(p => parents(p).slice(0, -1).every(x => w.open.has(x)));
  const node = (p, name, depth, twist) => `<div class="wnode" role="treeitem" aria-level="${depth + 1}" aria-selected="${p === w.path}"${twist ? ` aria-expanded="${w.open.has(p)}"` : ''} style="padding-left:${depth * 14}px">
    ${twist ? `<button class="tw" data-ws-twist="${esc(p)}" aria-label="${w.open.has(p) ? 'Close' : 'Open'} ${esc(name)}">${w.open.has(p) ? '▾' : '▸'}</button>` : '<span class="tw"></span>'}<button class="nm${p === w.path ? ' sel' : ''}" data-ws-open="${esc(p)}" title="${esc(p || name)}">${FOLDER}<span>${esc(name)}</span></button></div>`;
  return node('', rootName(w), 0, false) + shown.map(p => node(p, p.slice(p.lastIndexOf('/') + 1), p.split('/').length, kids.has(p))).join('');
}

function importHTML(w, zipMax) {
  const m = w.imp; if (!m) return '';
  const into = m.path ? `the folder <b>${esc(m.path)}</b>` : 'the <b>whole workspace</b>';
  if (m.step === 'done') { const r = m.result;
    return `<div class="note wimp"><b>Import finished.</b> ${[`${many(r.added, 'file')} added`, r.replaced ? `${r.replaced.toLocaleString('en-US')} replaced` : '', r.kept ? `${r.kept.toLocaleString('en-US')} already there and kept` : '', r.left_out ? `${r.left_out.toLocaleString('en-US')} hidden or linked left out` : ''].filter(Boolean).join(' · ')}.
      ${r.clashes ? `<br>Not imported, because a file and a folder share the name: ${esc(r.clash.slice(0, 5).join(', '))}${r.clashes > 5 ? '…' : ''}` : ''} <button data-ws-import-close style="margin-left:6px">OK</button></div>`; }
  if (m.step === 'sending' || m.step === 'unpacking') {
    const pc = m.step === 'unpacking' ? 100 : Math.round(m.sent / m.file.size * 100);
    return `<div class="box wimp" role="status"><b class="ttl">${m.step === 'unpacking' ? 'Unpacking…' : `Uploading ${esc(m.file.name)} · ${pc}%`}</b><div class="wprog"><i style="width:${pc}%"></i></div>
      ${m.step === 'sending' ? '<button data-ws-import-cancel>Cancel</button>' : '<small class="muted">The agent can work again when this is finished.</small>'}</div>`; }
  return `<form class="box wimp" data-ws-import-form><b class="ttl">Import a zip</b><p style="margin:8px 0">Into ${into}. Files that are not in the zip stay as they are.</p>
    <label><small>Zip file (up to ${size(zipMax)})</small><input type="file" name="wsZip" accept=".zip,application/zip" required></label>
    <label class="opt"><input type="radio" name="wsMode" value="keep"${m.overwrite ? '' : ' checked'}><span>Keep files that already exist<br><small>Only new files are added.</small></span></label>
    <label class="opt"><input type="radio" name="wsMode" value="replace"${m.overwrite ? ' checked' : ''}><span>Replace files that already exist<br><small>The old versions are lost. Export first if you may need them.</small></span></label>
    ${m.error ? `<p class="error" role="alert">${esc(m.error)}</p>` : ''}
    <div class="row"><button class="ok">Import</button><button type="button" data-ws-import-close>Cancel</button></div></form>`;
}

// canEdit: AGENT.md (the agent's instructions) opens the editor with its earlier versions, also before the agent has one
export function workspaceBox(w, staff, canEdit) {
  if (!w?.data && w?.seq && !w.loading) return '<div class="box" data-ws-failed><p class="muted" style="margin-top:0">The files could not be loaded.</p><button data-ws-refresh>Retry</button></div>';
  if (!w?.data) return '<div class="box"><p class="muted">Loading…</p></div>';
  const cb = brain(w), base = cb ? './api/wiring/_/company-brain' : `./api/wiring/${encodeURIComponent(staff)}/workspace`;
  const d = w.data, p = w.path, url = (kind, path) => `${base}/${kind}?path=${encodeURIComponent(path)}`, at = n => p ? p + '/' + n : n;
  const crumbs = [['', rootName(w)], ...parents(p).map(x => [x, x.slice(x.lastIndexOf('/') + 1)])];
  const zips = window.PV_EDITION !== 'self', imports = zips && !cb;  // the self-hosted edition has no export or import; notes are not imported
  const top = n => !cb && !p && n === 'AGENT.md';  // the agent's instructions: edited like any text file, never renamed or deleted
  const fileRow = (name, e) => {
    const path = at(name), ren = w.ren?.path === path;
    return `<div class="wrow">${FILE}${ren ? `<form class="wren" data-ws-rename-form><input name="wsName" value="${esc(w.ren.name)}" maxlength="200" aria-label="New name" required><button class="ok">Save</button><button type="button" data-ws-rename-cancel>Cancel</button></form>`
      : `<button class="nm" data-ws-edit="${esc(path)}" title="Open ${esc(name)}">${esc(name)}${top(name) ? ` <small class="muted">· instructions${e ? '' : ', not written yet'}</small>` : ''}</button>`}
      ${e ? `<small class="muted dt">${esc(when(e.mtime))}</small><small class="muted sz">${esc(size(e.size))}</small>` : '<small class="muted dt"></small><small class="muted sz"></small>'}
      ${canEdit && e && !top(name) && !ren ? `<button class="dn" data-ws-rename="${esc(path)}" title="Rename" aria-label="Rename ${esc(name)}">${PEN}</button><button class="dn" data-ws-del="${esc(path)}" title="Delete" aria-label="Delete ${esc(name)}">${BIN}</button>` : ''}
      ${e ? `<a class="dn" href="${esc(url('file', path))}" download="${esc(name)}" title="Download" aria-label="Download ${esc(name)}">${DOWN}</a>` : ''}</div>`;
  };
  const rows = d.entries.map(e => e.dir
    ? `<div class="wrow">${FOLDER}<button class="nm" data-ws-open="${esc(at(e.name))}" title="Open ${esc(e.name)}">${esc(e.name)}</button><small class="muted dt">${esc(when(e.mtime))}</small><small class="muted sz"></small>${zips ? `<a class="dn" href="${esc(url('export', at(e.name)))}" download title="Download this folder as a zip" aria-label="Download folder ${esc(e.name)} as a zip">${DOWN}</a>` : ''}</div>`
    : fileRow(e.name, e)).join('')
    + (canEdit && !cb && !p && !d.more && !d.entries.some(e => e.name === 'AGENT.md') ? fileRow('AGENT.md', null) : '');
  const busy = w.imp && ['sending', 'unpacking'].includes(w.imp.step), empty = !d.files && !d.folders.length;
  const working = cb ? 'An agent is working now, so notes may change. If one changes the note you are editing, saving tells you instead of overwriting it.' : 'The agent is working now, so files may change. Importing has to wait until it finishes.';
  const intro = cb ? '<p class="muted" style="margin-top:0">Notes shared by every agent of this workspace that has the Second brain skill. Each agent’s own notes are in its Workspace, in the brain folder.</p>' : '';
  return `<div data-workspace>${intro}${d.working ? `<p class="muted" style="margin-top:0">${working}</p>` : ''}
    <div class="wbar"><nav class="crumbs" aria-label="Folder">${crumbs.map(([x, n], i) => i === crumbs.length - 1 ? `<b aria-current="page">${esc(n)}</b>` : `<button data-ws-open="${esc(x)}">${esc(n)}</button><span class="muted">/</span>`).join('')}</nav>
      <button data-ws-refresh title="Refresh" aria-label="Refresh">↻</button>
      ${cb && canEdit ? `<button data-ws-new>${PEN}New note</button>` : ''}
      ${!zips || empty ? '' : `<a class="btn" href="${esc(url('export', p))}" download data-ws-export>${DOWN}${p ? 'Export folder' : cb ? 'Export all notes' : 'Export workspace'}</a>`}
      ${imports ? `<button data-ws-import${busy ? ' disabled' : ''}>${UP}${p ? 'Import here' : 'Import'}</button>` : ''}</div>
    ${imports ? importHTML(w, d.zip_max) : ''}${w.err ? `<p class="error" role="alert">${esc(w.err)}</p>` : ''}
    ${w.edit ? editorHTML(w) : ''}
    <div class="wpanes"><div class="wtree" role="tree" aria-label="Folders">${treeHTML(w)}</div>
      <div class="wlist"${w.loading ? ' style="opacity:.5"' : ''}>${rows || `<p class="muted" style="padding:12px;margin:0">${empty ? (cb ? 'No notes yet. They appear here when an agent with the Second brain skill writes one, or add one with New note.' : 'No files yet. They appear here when the agent creates some, or import a zip.') : 'This folder is empty.'}</p>`}${d.more ? `<p class="muted" style="padding:8px 12px;margin:0">and ${d.more.toLocaleString('en-US')} more: export the folder to get them all.</p>` : ''}</div></div>
    <small class="muted" style="display:block;margin-top:8px">${cb ? 'All notes' : 'Whole workspace'}: ${many(d.files, 'file')} · ${esc(size(d.bytes))}</small></div>`;
}

// The text editor: a file opened from the list (w.edit {path, text, saved, loading, saving, error}); AGENT.md keeps its earlier versions.
function editorHTML(w) {  // its own popup over the workspace; ← Back returns to the folder it was opened from
  const e = w.edit, agent = !brain(w) && e.path === 'AGENT.md', dirty = e.text != null && e.text !== e.saved;
  const body = e.loading ? '<p class="muted" style="padding:16px">Opening…</p>'
    : e.text == null ? `<p class="error" role="alert" style="margin:16px">${esc(e.error || 'This file cannot be opened.')}</p>`
    : `<textarea name="wsText" spellcheck="false" aria-label="Content of ${esc(e.path)}">${esc(e.text)}</textarea>`;
  return `<div class="wpop" role="dialog" aria-modal="true" aria-label="${esc(e.path)}"><form class="wpbox" data-ws-edit-form>
    <div class="wphd"><button type="button" data-ws-edit-close title="Back to the folder">← Back</button>${FILE}<b class="grow">${esc(e.path)}${agent ? ' <small class="muted">· the agent’s instructions</small>' : ''}</b>
      ${agent ? '<button type="button" data-section="instructions" title="Earlier versions of the instructions">Versions</button>' : ''}
      ${e.text != null ? `<small class="muted" data-ws-state>${e.saving ? 'Saving…' : dirty ? 'Not saved yet' : 'Saved'}</small><button class="ok"${e.saving ? ' disabled' : ''}>Save</button>` : ''}</div>
    ${e.error && e.text != null ? `<p class="error" role="alert" style="margin:8px 16px 0">${esc(e.error)}</p>` : ''}${body}</form></div>`;
}
export async function openText(h, path) {
  const {w} = h; w.edit = {path, loading: true}; w.ren = null; h.render();
  try { const d = await h.api('GET', `${h.path}/text?path=${encodeURIComponent(path)}`); w.edit = {path, text: d.text, saved: d.text, mtime: d.mtime}; }
  catch (e) { w.edit = !brain(w) && path === 'AGENT.md' && /not found|no files/i.test(e.message) ? {path, text: '', saved: ''} : {path, error: e.message}; }  // instructions not written yet: start empty
  if (h.live()) h.render();
}
export async function saveText(h, text) {
  const {w} = h, e = w.edit; if (!e) return;
  e.text = text; e.saving = true; e.error = ''; h.render();
  try { const r = await h.api('PUT', h.path + '/text', {path: e.path, text, ...(Number.isInteger(e.mtime) ? {mtime: e.mtime} : {})}); e.saved = text; if (Number.isInteger(r?.mtime)) e.mtime = r.mtime; await openFolder(h, w.path).catch(() => {}); }
  catch (er) { e.error = er.message; }
  e.saving = false; if (h.live()) h.render();
}
// Company brain → New note: an empty editor for <open folder>/<name>.md; mtime 0 means "must not exist yet" (409 when it does)
export function newNote(h, name) {
  const {w} = h; name = String(name || '').trim(); if (!name) return;
  if (name.includes('/') || name.startsWith('.')) { w.err = 'Give the note a name without "/" (not starting with a dot).'; return h.render(); }
  if (!/\.[A-Za-z0-9]{1,8}$/.test(name)) name += '.md';
  const path = w.path ? w.path + '/' + name : name;
  if (w.data?.entries.some(e => e.name === name)) { w.err = `${name} already exists here: open it from the list.`; return h.render(); }
  w.err = ''; w.ren = null; w.edit = {path, text: '', saved: '', mtime: 0}; h.render();
}
export async function renameEntry(h, name) {
  const {w} = h, r = w.ren; if (!r) return;
  try { await h.api('POST', h.path + '/rename', {path: r.path, to: name.trim()}); w.ren = null; w.err = ''; await openFolder(h, w.path); }
  catch (e) { w.err = e.message; }
  if (h.live()) h.render();
}
export async function deleteEntry(h, path) {
  const {w} = h;
  try { await h.api('POST', h.path + '/delete', {path}); w.err = ''; await openFolder(h, w.path); } catch (e) { w.err = e.message; }
  if (h.live()) h.render();
}
// h: {w: the state, api, path: '/<staff>/workspace', render, live: () => still the same open popup, reload}
export async function openFolder(h, path) {
  const {w} = h, n = w.seq = (w.seq || 0) + 1; w.loading = true;
  if (w.data) h.render();
  try {
    const d = await h.api('GET', `${h.path}?path=${encodeURIComponent(path)}`);
    if (n !== w.seq || !h.live()) return;
    w.data = d; w.path = d.path; parents(d.path).forEach(x => w.open.add(x));
  } finally { if (n === w.seq) w.loading = false; }
}
const pause = ms => new Promise(r => setTimeout(r, ms));
export async function runImport(h, file, overwrite) {
  const {w} = h, m = w.imp = {step: 'sending', path: w.imp.path, file, sent: 0, id: ''}, on = () => h.live() && w.imp === m;
  const fail = e => { if (on()) { w.imp = {step: 'form', path: m.path, overwrite, error: e.message}; h.render(); } };
  h.render();
  try {
    if (!file?.size) throw Error('Choose a zip file.');
    const start = await h.api('POST', h.path + '/imports', {path: m.path, size: file.size, overwrite}); m.id = start.id;
    const url = `${h.path}/imports/${m.id}`;
    for (let at = 0; at < file.size;) {
      const part = file.slice(at, at + start.piece);
      for (let t = 0; ; t++) {  // a dropped connection: the same piece again
        if (!on()) return void h.api('DELETE', url).catch(() => {});
        const r = await fetch(`./api/wiring${url}?offset=${at}`, {method: 'PUT', credentials: 'same-origin', headers: {'content-type': 'application/octet-stream'}, body: part}).catch(() => null);
        if (r?.ok) break;
        if (t >= 3 || (r && r.status < 500)) throw Error((await r?.json().catch(() => null))?.error || 'The upload was interrupted. Try again.');
        await pause(1000 * (t + 1));
      }
      at += part.size; m.sent = at; if (on()) h.render();
    }
    let s = await h.api('POST', url); m.step = 'unpacking'; if (on()) h.render();
    while (s.status === 'unpacking') { await pause(700); s = await h.api('GET', url); }  // also after the popup closed: the server tells the agent on the last one
    if (s.status !== 'done') throw Error(s.error || 'The import did not finish. Try again.');
    m.step = 'done'; m.result = s.result;
    if (on()) { await openFolder(h, w.path).catch(() => {}); h.render(); }
  } catch (e) { if (m.id && m.step === 'sending') h.api('DELETE', `${h.path}/imports/${m.id}`).catch(() => {}); fail(e); }
}
