// v107: ⚙︎ sender-name settings (enforced before Send), optional Check message (rules + AI).
// v106: real Send (with confirm), ↻ reload, 60s auto-refresh.
// v105: per-staff mailbox (read inbox, view a message, save drafts). Sending stays off until the owner approves.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = (m, u, b) => fetch(u, { method: m, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  .then(async r => { const j = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(j.error || 'HTTP ' + r.status), { status: r.status, body: j }); return j; });
export const MAILBOX = new Set(); let BOXES = {};
export async function loadMailboxes() { try { const j = await api('GET', '/api/mail'); BOXES = {}; MAILBOX.clear(); (j.mailboxes || []).forEach(b => { MAILBOX.add(b.staff); BOXES[b.staff] = b; }); } catch (e) {} }
const css = `#mlp{position:fixed;inset:0;z-index:85;background:#000a;color:#eef;font:14px system-ui}
#mlp>.w{position:absolute;left:5vw;top:5%;width:90vw;height:90%;box-sizing:border-box;padding:16px 20px;background:var(--pv-bg2);border:1px solid #fff2;border-radius:16px;box-shadow:0 12px 50px #000c;display:flex;flex-direction:column}
@media(max-width:700px){#mlp>.w{left:2vw;width:96vw;top:calc(8px + env(safe-area-inset-top,0px));height:calc(100% - 16px - env(safe-area-inset-top,0px) - env(safe-area-inset-bottom,0px));padding:12px}}
#mlp .hd{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}#mlp h2{margin:0;font-size:20px;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#mlp .sc{flex:1;min-height:0;overflow:auto;padding:10px 2px}#mlp button{background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:7px 12px;font:600 13px system-ui;cursor:pointer}#mlp button.on{background:var(--pv-muted)}#mlp button:disabled{opacity:.5;cursor:not-allowed}
#mlp select{-webkit-appearance:none;appearance:none;background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:7px 12px;font:600 13px system-ui;cursor:pointer}#mlp select:disabled{opacity:.6;cursor:default}#mlp input,#mlp textarea{background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:8px 9px;font:14px system-ui;width:100%;box-sizing:border-box;margin:4px 0}#mlp textarea{min-height:180px;resize:vertical}
#mlp .it{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;padding:9px 12px;border:1px solid #fff1;border-radius:10px;margin:6px 0;background:var(--pv-panel2);cursor:pointer}#mlp .it:hover{border-color:#5ec8f2}#mlp .it.u b{color:#fff}
#mlp .it span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#mlp small,#mlp .mu{color:#9ab}#mlp .dot{display:inline-block;width:8px;height:8px;border-radius:4px;background:#5ec8f2;margin-right:6px}
#mlp pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.45 system-ui;margin:10px 0}#mlp iframe{width:100%;height:60vh;border:0;border-radius:10px;background:#fff}
#mlp .rl.spin{animation:mlspin .8s linear infinite}@keyframes mlspin{to{transform:rotate(360deg)}}#mlp .cf{position:absolute;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;border-radius:16px}#mlp .cf>div{background:var(--pv-panel2);border:1px solid #fff3;border-radius:12px;padding:16px;width:min(420px,90%)}#mlp .cf td{padding:3px 8px 3px 0;vertical-align:top;overflow-wrap:anywhere}#mlp .cf td:first-child{color:#9ab}#mlp .tst{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);padding:9px 14px;border-radius:8px;background:#2a3b1f;box-shadow:0 4px 20px #000a}#mlp .tst.e{background:#4a1f2a}#mlp button.snd{background:var(--pv-accent);border-color:var(--pv-accent)}
#mlp .msg{margin:8px 0;padding:8px 10px;border-radius:8px;background:#2a3b1f}#mlp .msg.e{background:#4a1f2a}`;
let root, st = {};
const SPAM = ['free', 'winner', 'win', 'urgent', 'boss', 'cash', 'prize', 'guarantee', 'guaranteed', 'act now', 'limited time', 'click here', 'congratulations', 'risk-free', 'no cost', 'cheap', '100%', 'earn money', 'make money', 'bonus', 'offer expires', 'buy now', 'order now', 'deal', 'discount', 'lottery', 'credit', 'viagra', 'crypto', 'bitcoin', 'casino', 'loan', 'miễn phí', 'khuyến mãi', 'trúng thưởng', 'gấp'];
export function nameCheck(n) { n = String(n || '').trim(); const w = []; if (!n) return ['empty'];  // mirrors mail_name_check in api-py/app.py
  if (n.length > 40) w.push('longer than 40 characters');
  if (/[\w.+-]+@[\w-]+\.\w+|https?:\/\/|www\.|\b[\w-]+\.(com|net|org|io|vn|site|co)\b/i.test(n)) w.push('contains an email address or URL');
  if (/[^\p{L}\p{M}\s.'&-]/u.test(n)) w.push("contains symbols, digits or emoji (only letters, spaces and . ' & - are allowed)");
  if (/[.'&-]{2,}|!!|\?\?/.test(n)) w.push('has repeated punctuation');
  const t = n.replace(/(?<=\p{L})\.(?=\s|$)/gu, '').replaceAll(' & ', ' '); if (/(^|[^\p{L}\p{M}])[.'&-]|[.'&-](?!\p{L})/u.test(t)) w.push("punctuation (. ' & -) must sit between words, e.g. O'Neil, Mary-Jane, J. Smith, Tom & Co");
  const L = [...n].filter(c => /\p{L}/u.test(c)); if (L.length >= 4 && L.every(c => c == c.toUpperCase() && c != c.toLowerCase())) w.push('is ALL CAPS');
  const lo = ' ' + n.toLowerCase() + ' ', sw = SPAM.filter(x => /^[a-z]+$/.test(x) ? new RegExp('(?<![\\p{L}\\d_])' + x + '(?![\\p{L}\\d_])', 'u').test(lo) : lo.includes(x)); if (n.includes('$')) sw.push('$');
  if (sw.length) w.push('contains spammy words: ' + sw.join(', ')); return w; }
const nameLine = n => { const w = nameCheck(n); return w.length ? `<span style="color:#ff8a8a">✗ ${esc(w.join('; '))}</span>` : '<span style="color:#7bd88f">✓ Good sender name</span>'; };
async function loadSet() { const s = st, bot = s.bot; let v = null; try { v = await api('GET', `/api/mail/${bot}/settings`); } catch (e) {} if (s.bot === bot) s.set = v; }
function openSet(prefill, why) { st.view = 'set'; st.sf = { from_name: prefill ?? (st.set ? st.set.from_name : ''), signature: st.set ? st.set.signature : '' }; st.msg = why || ''; st.err = why ? 1 : 0; draw(); }
const when = t => t ? new Date(t).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
const close = () => { if (root) root.style.display = 'none'; };
setInterval(() => { if (root && root.style.display != 'none' && st.view == 'inbox' && !st.loading && !document.hidden) loadList(true); }, 60000);
function draw() {
  const b = BOXES[st.bot] || {}, sc = root.querySelector('.sc');
  const ids = Object.keys(BOXES), own = st.view == 'draft' || st.view == 'set', mb = root.querySelector('[data-mb]');
  root.querySelector('h2').textContent = ids.length > 1 ? '✉️ Mailbox' : `✉️ ${b.name || st.bot} · ${b.address || ''}`;
  mb.hidden = ids.length < 2; mb.disabled = st.view == 'draft' && !!(st.draft.reply_to_uid || st.draft.draft_uid);  // a reply or a saved draft stays in its mailbox
  mb.innerHTML = (own ? '' : '<option value="">All mailboxes</option>') + ids.map(i => `<option value="${esc(i)}">${esc(boxName(i))} · ${esc(BOXES[i].address || '')}</option>`).join('');
  mb.value = own || st.view == 'msg' ? st.bot : st.sel;
  root.querySelectorAll('[data-v]').forEach(x => x.classList.toggle('on', x.dataset.v == st.view));
  const m = st.msg ? `<div class="msg${st.err ? ' e' : ''}">${esc(st.msg)}</div>` : '';
  if (st.view == 'set') {
    const f = st.sf, S = st.set || {}; sc.innerHTML = m + `<h3 style="margin:4px 0">Sender settings</h3><label><small>Sender name (shown as From)</small><input data-s="from_name" maxlength="60" value="${esc(f.from_name)}"></label><div data-nl style="font-size:13px;margin:2px 0 8px">${nameLine(f.from_name)}</div>
      ${S.suggestion ? `<p><small>Suggestion: </small><button data-sugg>${esc(S.suggestion)}</button></p>` : ''}<label><small>Signature (plain text, added to the end of every email you send)</small><textarea data-s="signature" style="min-height:90px" placeholder="Alex&#10;Acme · example.com">${esc(f.signature)}</textarea></label>
      <div class="hd"><button data-ssave class="snd" ${st.busy || nameCheck(f.from_name).length ? 'disabled' : ''}>Save</button><small>${S.saved ? 'Last saved ' + when(S.updated) : 'Not saved yet — using the staff name'}</small></div>`;
  } else if (st.view == 'inbox') {
    const L = st.list, total = L && (st.sel ? L.total : Object.values(L).reduce((n, p) => n + p.total, 0)); sc.innerHTML = m + `<div class="hd"><small style="flex:1">${L ? `${total} messages` : 'Loading…'}</small><button data-reload class="rl${st.loading ? ' spin' : ''}" title="Reload" style="padding:4px 9px">↻</button><button data-unread class="${st.unread ? 'on' : ''}">Unread only</button></div>` +
      (L && !st.sel ? allHtml() : L ? L.messages.map(x => mailRow(x, st.sel)).join('') +
        (L.messages.length ? '' : '<p class="mu">No messages.</p>') + `<div class="hd"><button data-pg="-1" ${L.page > 1 ? '' : 'disabled'}>‹ Newer</button><small>Page ${L.page}</small><button data-pg="1" ${L.page * L.size < L.matching ? '' : 'disabled'}>Older ›</button></div>` : '');
  } else if (st.view == 'msg') {
    const x = st.cur; sc.innerHTML = m + (!x ? 'Loading…' : `<button data-v="inbox">‹ Inbox</button><h3>${esc(x.subject || '(no subject)')}</h3><small>From ${esc(x.from)}<br>To ${esc(x.to)}${x.cc ? '<br>Cc ' + esc(x.cc) : ''}<br>${when(x.date)}</small>` +
      (x.attachments.length ? `<p><small>📎 ${x.attachments.map(a => esc(a.name)).join(' · ')}</small></p>` : '') +
      (x.html && !st.plain ? `<p><button data-plain>Plain text</button></p><iframe sandbox referrerpolicy="no-referrer"></iframe>` : `${x.html ? '<p><button data-plain>Formatted</button></p>' : ''}<pre>${esc(x.text || '')}</pre>`) +
      `<p><button data-reply>Reply as draft</button></p>`);
    const f = sc.querySelector('iframe'); if (f) f.srcdoc = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><base target="_blank">' + x.html;
  } else {
    const d = st.draft; sc.innerHTML = m + `${d.reply_to_uid ? '<small>Replying to the opened message</small>' : ''}<input data-f="to" placeholder="To" value="${esc(d.to)}"><input data-f="cc" placeholder="Cc" value="${esc(d.cc || '')}"><input data-f="bcc" placeholder="Bcc" value="${esc(d.bcc || '')}"><input data-f="subject" placeholder="Subject" value="${esc(d.subject)}"><textarea data-f="body" placeholder="Message">${esc(d.body)}</textarea>
      <div class="hd"><button data-save ${st.busy ? 'disabled' : ''}>Save draft</button><button data-check ${st.busy || st.checking ? 'disabled' : ''}>${st.checking ? 'Checking…' : 'Check message'}</button><button data-send class="snd" ${st.busy ? 'disabled' : ''}>Send…</button><small>${d.draft_uid ? 'Saved as draft · ' : ''}Drafts go to the Drafts folder; sent mail is copied to Sent.</small></div>` + chkHtml();
  }
}
const PAGE = 20, mailUrl = (bot, page) => `/api/mail/${encodeURIComponent(bot)}/messages?folder=INBOX&page=${page}&size=${PAGE}${st.unread ? '&unread=1' : ''}`;
// st.sel: the mailbox listed ('' = all of them together). st.bot: the one the open message, draft or settings belong to.
function setBot(bot) { if (bot && st.bot !== bot) { st.bot = bot; st.set = null; st.chk = null; } }
function openDraft(d) { if (d) st.draft = d; st.draft.bot ||= (st.view == 'inbox' && st.sel) || st.bot; setBot(st.draft.bot); st.view = 'draft'; st.msg = ''; draw(); }
async function loadList(quiet) {
  const s = st, n = s.seq = (s.seq || 0) + 1, stale = () => st !== s || s.seq !== n;  // another mailbox or filter was chosen meanwhile
  s.loading = true; if (!quiet) { s.list = null; s.parts = {}; } draw();
  if (!s.sel) { await Promise.all(Object.keys(BOXES).map(b => loadPart(b, 1, stale))); if (stale()) return; s.list = s.parts; }
  else try { const l = await api('GET', mailUrl(s.sel, s.page)); if (stale()) return; s.list = l; s.msg = ''; } catch (e) { if (stale()) return; s.msg = e.message; s.err = 1; s.list = s.list || { total: 0, messages: [], page: 1, size: PAGE, matching: 0 }; }
  s.loading = false; if (!quiet || s.view == 'inbox') draw(); }
async function loadPart(bot, page, stale) {  // one page of one mailbox for the "All mailboxes" list; a mailbox that fails keeps what it had
  const p = st.parts[bot] ||= { messages: [], pages: 0, total: 0, matching: 0 };
  try { const l = await api('GET', mailUrl(bot, page)); if (stale()) return;
    const fresh = new Set(l.messages.map(x => x.uid)); p.messages = p.messages.filter(x => !fresh.has(x.uid)).concat(l.messages.map(x => ({ ...x, bot })));
    p.pages = Math.max(p.pages, page); p.total = l.total; p.matching = l.matching; p.error = ''; } catch (e) { if (!stale()) p.error = e.message; } }
const hasMore = p => p.pages * PAGE < p.matching;
async function loadOlder() { const s = st, n = s.seq = (s.seq || 0) + 1, stale = () => st !== s || s.seq !== n; s.loading = true; draw();
  await Promise.all(Object.entries(s.parts).filter(([, p]) => hasMore(p)).map(([b, p]) => loadPart(b, p.pages + 1, stale))); if (stale()) return; s.loading = false; if (s.view == 'inbox') draw(); }
export function mergeMail(parts) {  // newest first; nothing older than what every unfinished mailbox has loaded, so "Older" never inserts above
  const L = Object.values(parts), at = x => x.date || 0;
  const cut = Math.max(0, ...L.filter(p => hasMore(p) && p.messages.length).map(p => Math.min(...p.messages.map(at).filter(Boolean))).filter(Number.isFinite));
  return { messages: L.flatMap(p => p.messages).filter(x => at(x) >= cut).sort((a, b) => at(b) - at(a)), more: L.some(hasMore) }; }
const boxName = b => (BOXES[b] || {}).name || b;
const mailRow = (x, bot, tag) => `<div class="it${x.unread ? ' u' : ''}" data-uid="${x.uid}" data-bot="${esc(bot)}"><span>${x.unread ? '<i class="dot"></i>' : ''}<b>${esc(x.subject || '(no subject)')}</b></span><small>${when(x.date)}</small><span class="mu">${esc(x.from)}</span>${tag ? `<small>${esc(boxName(bot))}</small>` : '<span></span>'}</div>`;
function allHtml() { const P = Object.entries(st.parts), { messages, more } = mergeMail(st.parts);
  return P.filter(([, p]) => p.error).map(([b, p]) => `<div class="msg e">${esc(boxName(b))}: ${esc(p.error)}</div>`).join('') + messages.map(x => mailRow(x, x.bot, true)).join('')
    + (messages.length ? '' : '<p class="mu">No messages.</p>') + (more ? `<div class="hd"><button data-older ${st.loading ? 'disabled' : ''}>Older ›</button></div>` : ''); }
function chkHtml() { const c = st.chk; if (!c) return ''; const col = { 'Looks good': '#7bd88f', 'Could land in spam': '#e09f3e', 'Likely spam': '#ff8a8a' }[c.verdict] || '#9ab';
  return `<div style="background:var(--pv-panel2);border:1px solid #fff1;border-radius:10px;padding:10px 12px;margin:10px 0"><b style="color:${col}">${esc(c.verdict)}</b>${c.ai && c.ai.verdict ? ' <small>· AI review</small>' : c.ai_available ? '' : ' <small>· rules only</small>'}
    <div style="font-size:13px;margin-top:6px">${c.rules.map(r => `<div>${r.ok ? '✓' : '⚠️'} ${esc(r.check)}${r.ok ? '' : ` — <span class="mu">${esc(r.tip || '')}</span>`}</div>`).join('')}</div>
    ${c.ai && c.ai.fixes && c.ai.fixes.length ? `<div style="font-size:13px;margin-top:8px"><b>Suggested fixes</b>${c.ai.fixes.map(x => `<div>• ${esc(x)}</div>`).join('')}</div>` : ''}${c.ai && c.ai.error ? `<small>${esc(c.ai.error)}</small>` : ''}
    ${c.ai && c.ai.rewrite ? `<div style="margin-top:8px;border-top:1px dashed #fff2;padding-top:8px"><b style="font-size:13px">Suggested rewrite</b><div style="font-size:13px"><span class="mu">Subject:</span> ${esc(c.ai.rewrite.subject)}</div><pre style="font-size:13px;margin:6px 0">${esc(c.ai.rewrite.body)}</pre><button data-userw>Use this</button></div>` : ''}
    ${c.name_ok ? '' : '<p><button data-set>Fix sender name</button></p>'}</div>`; }
function toast(t, e) { const d = document.createElement('div'); d.className = 'tst' + (e ? ' e' : ''); d.textContent = t; root.querySelector('.w').appendChild(d); setTimeout(() => d.remove(), 4000); }
async function confirmSend() { const b = BOXES[st.bot] || {}, d = st.draft; if (!d.to.trim()) return toast('Add a To address first.', 1);
  if (!st.set) await loadSet(); if (st.set && nameCheck(st.set.from_name).length) { st.back = 'draft'; return openSet(st.set.suggestion, `Your sender name "${st.set.from_name}" may send mail to spam: ${nameCheck(st.set.from_name).join('; ')}. Save a better name to send.`); }
  const c = document.createElement('div'); c.className = 'cf'; c.innerHTML = `<div><h3 style="margin:0 0 8px">Send this email?</h3><table>${[['From', `${(st.set && st.set.from_name) || ''} <${b.address}>`], ['To', d.to], ['Cc', d.cc], ['Bcc', d.bcc], ['Subject', d.subject || '(no subject)']].filter(x => x[1]).map(x => `<tr><td>${x[0]}</td><td>${esc(x[1])}</td></tr>`).join('')}</table><div class="hd" style="margin-top:12px;justify-content:flex-end"><button data-cno>Cancel</button><button data-cyes class="snd">Send</button></div></div>`;
  root.querySelector('.w').appendChild(c); c.addEventListener('click', async e => { e.stopPropagation(); if (e.target.closest('[data-cno]') || e.target === c) return c.remove(); if (!e.target.closest('[data-cyes]')) return; c.remove(); st.busy = true; draw();
    try { const r = await api('POST', `/api/mail/${st.bot}/send`, d); toast('Sent to ' + r.to.join(', ')); st.chk = null; st.draft = { to: '', cc: '', bcc: '', subject: '', body: '' }; st.view = 'inbox'; st.msg = ''; st.busy = false; loadList(true); } catch (x) { if (x.status == 409) { st.busy = false; await loadSet(); st.back = 'draft'; return openSet(x.body.suggestion, 'Sender name needs changing: ' + (x.body.reasons || []).join('; ')); } st.busy = false; toast(x.message, 1); draw(); } }); }
async function openMsg(uid, bot) { setBot(bot); st.view = 'msg'; st.cur = null; st.plain = false; draw(); try { st.cur = await api('GET', `/api/mail/${st.bot}/messages/${uid}?folder=INBOX&mark=1`); const it = (st.sel ? st.list?.messages : st.parts[bot]?.messages)?.find(x => x.uid == uid); if (it) it.unread = false; } catch (e) { st.msg = e.message; st.err = 1; st.view = 'inbox'; } draw(); }
export function openMail() {  // 🧰 Tools → Mailbox (workspace owner): every mailbox connected to an agent
  const ids = Object.keys(BOXES); if (!ids.length) return;
  if (!root) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); root = document.createElement('div'); root.id = 'mlp'; document.body.appendChild(root);
    root.innerHTML = `<div class="w"><div class="hd"><h2></h2><select data-mb aria-label="Mailbox" style="max-width:min(340px,100%)"></select><button data-v="inbox">Inbox</button><button data-v="draft">Compose</button><button data-set title="Mailbox settings">⚙︎ Settings</button><button data-x>✕</button></div><div class="sc"></div></div>`;
    root.addEventListener('click', async e => { const t = e.target;
      if (t === root || t.closest('[data-x]')) return close();
      const v = t.closest('[data-v]'); if (v) { if (v.dataset.v == 'draft') return openDraft(); st.view = v.dataset.v; st.msg = ''; if (st.view == 'inbox' && !st.list) return loadList(); return draw(); }
      if (t.closest('[data-reload]')) return loadList(true);
      if (t.closest('[data-set]')) { st.back = null; if (st.view == 'inbox') setBot(st.sel); await loadSet(); return openSet(); }
      if (t.closest('[data-sugg]')) { st.sf.from_name = st.set.suggestion; return draw(); }
      if (t.closest('[data-ssave]')) { st.busy = true; draw(); try { st.set = { ...st.set, ...(await api('PUT', `/api/mail/${st.bot}/settings`, st.sf)) }; await loadSet(); st.busy = false; toast('Settings saved.'); if (st.back) { st.view = st.back; st.back = null; st.msg = ''; } draw(); } catch (x) { st.busy = false; st.msg = x.message + (x.body && x.body.reasons ? ': ' + x.body.reasons.join('; ') : ''); st.err = 1; draw(); } return; }
      if (t.closest('[data-check]')) { st.checking = true; draw(); try { st.chk = await api('POST', `/api/mail/${st.bot}/check`, { subject: st.draft.subject, body: st.draft.body }); } catch (x) { toast(x.message, 1); } st.checking = false; return draw(); }
      if (t.closest('[data-userw]')) { const w = st.chk.ai.rewrite; st.draft.subject = w.subject; st.draft.body = w.body; st.chk = null; toast('Rewrite applied — review it before sending.'); return draw(); }
      if (t.closest('[data-send]')) return confirmSend();
      if (t.closest('[data-unread]')) { st.unread = !st.unread; st.page = 1; return loadList(); }
      const pg = t.closest('[data-pg]'); if (pg) { st.page += +pg.dataset.pg; return loadList(); }
      const it = t.closest('[data-uid]'); if (it) return openMsg(+it.dataset.uid, it.dataset.bot);
      if (t.closest('[data-older]')) return loadOlder();
      if (t.closest('[data-plain]')) { st.plain = !st.plain; return draw(); }
      if (t.closest('[data-reply]')) { const x = st.cur; return openDraft({ to: (x.from.match(/<([^>]+)>/) || [, x.from])[1], cc: '', bcc: '', subject: /^re:/i.test(x.subject) ? x.subject : 'Re: ' + x.subject, body: '', reply_to_uid: x.uid, reply_folder: x.folder, bot: st.bot }); }
      if (t.closest('[data-save]')) { st.busy = true; draw(); try { if (st.draft.draft_uid) await api('DELETE', `/api/mail/${st.bot}/drafts/${st.draft.draft_uid}`).catch(() => {}); const r = await api('POST', `/api/mail/${st.bot}/drafts`, st.draft); st.draft.draft_uid = r.uid; st.msg = 'Draft saved.'; st.err = 0; } catch (e) { st.msg = e.message; st.err = 1; } st.busy = false; draw(); }
    });
    root.addEventListener('change', async e => { if (e.target.dataset.mb === undefined) return; const id = e.target.value;
      if (st.view == 'draft') { setBot(id); st.draft.bot = id; return draw(); }
      if (st.view == 'set') { setBot(id); await loadSet(); return openSet(); }
      st.sel = id; setBot(id); st.page = 1; st.view = 'inbox'; st.msg = ''; loadList(); });
    root.addEventListener('input', e => { const f = e.target.dataset.f; if (f) st.draft[f] = e.target.value; const g = e.target.dataset.s; if (g) { st.sf[g] = e.target.value; const nl = root.querySelector('[data-nl]'); if (nl) nl.innerHTML = nameLine(st.sf.from_name); const sv = root.querySelector('[data-ssave]'); if (sv) sv.disabled = !!nameCheck(st.sf.from_name).length; } });
  }
  st = { sel: ids.length > 1 ? '' : ids[0], bot: ids[0], parts: {}, view: 'inbox', page: 1, unread: false, list: null, draft: { to: '', cc: '', bcc: '', subject: '', body: '' }, msg: '' }; root.style.display = ''; loadList(); loadSet();
}
