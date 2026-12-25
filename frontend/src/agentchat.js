// Agents → Chat (workspace owner/admin): talk to one of your agents, in a window that looks like the computer terminal
// (computerterminal.js). It works like the agent's Telegram chat (api-py/app_chat.py): the same commands (/help, /new, /stop,
// /status, /automations…), tools and automations, which report back here. Send, Stop, 🗑 = /new.
import { chatTurn, chatPrompt } from './chat-progress.mjs';
import { statusHTML } from './turnstatus.mjs';
import { md, timeline, ccCss } from './remoteagents.js';  // Chat looks as Sessions: the session's steps, tool calls, replies  // – ready │ model │ tokens │ context │ ✓ 3s
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = async (method, path = '', body) => {
  const r = await fetch('./api/agentchat' + path, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Something went wrong'); return d;
};
const css = `#agc{position:fixed;inset:0;z-index:96;background:#000a;display:grid;place-items:center;color-scheme:dark}
#agc .term{width:min(960px,96vw);height:min(640px,88dvh);display:flex;flex-direction:column;border:1px solid #444;border-radius:16px;background:#1e1e1e;color:#d6d6d6;overflow:hidden;box-shadow:0 20px 80px #0008}
#agc header,#agc footer{display:flex;align-items:center;gap:10px;padding:0 16px;flex:none;font:13px system-ui}
#agc header{height:48px;border-bottom:1px solid #333}
#agc header strong{line-height:46px;border-bottom:2px solid #ddd;font-weight:500;letter-spacing:.06em}
#agc header select{margin-left:auto;max-width:50%}
#agc button,#agc select{color:#ddd;background:transparent;border:1px solid transparent;padding:4px 7px;font:13px system-ui;min-height:30px;width:auto;margin:0;border-radius:5px;cursor:pointer}
#agc button:hover,#agc select{background:#333}#agc button:disabled{opacity:.5;cursor:default}
#agc header button{padding:4px;display:grid;place-items:center;min-width:30px}
#agc button:focus-visible,#agc select:focus-visible{outline:2px solid #76adff}
#agc form{display:flex;flex-direction:column;flex:1;min-height:0;margin:0}
#agc .screen{flex:1;min-height:0;overflow:auto;padding:16px 20px 28px 32px;scrollbar-color:#555 #252525;font:15px/1.52 ui-monospace,SFMono-Regular,Consolas,monospace;overflow-wrap:anywhere;user-select:text;cursor:text}
#agc .path{color:#66aaff;font-weight:600}#agc .path.agent{color:#c49bff}
#agc .cmd{position:relative;display:flex;gap:10px;white-space:pre-wrap}
#agc .cc{font:14px system-ui;color:#e3e7ee;--pv-bg2:#1e1e1e}#agc .cc-who{font:600 12px system-ui;color:#9fb4d8;margin:14px 0 4px 2px}#agc .cc-who.ai{color:#63d49c}#agc .cc-user{margin:0 0 6px;padding:10px 14px;border-radius:12px;background:rgba(255,255,255,.07);border:1px solid #fff3;white-space:pre-wrap;font:14px/1.5 system-ui;color:#eef}
#agc .cc-text{font:14px/1.55 system-ui;color:#e3e7ee}#agc .cc-text p{margin:0 0 8px}#agc .cc-text ul,#agc .cc-text ol{margin:0 0 8px;padding-left:20px}#agc .cc-text code{background:rgba(255,255,255,.08);padding:1px 5px;border-radius:5px;font:12px ui-monospace,monospace;color:#ffb4a8}#agc .cc-text a{color:#7fb3ff}#agc .cc-h{font-weight:700;margin:8px 0 4px}#agc .cc-code{margin:6px 0 10px;white-space:pre-wrap}
#agc .cc-tbl{border-collapse:collapse;margin:4px 0 10px;font-size:13px;display:block;overflow-x:auto}#agc .cc-tbl th,#agc .cc-tbl td{border:1px solid #ffffff26;padding:5px 9px;text-align:left;vertical-align:top}#agc .cc-tbl th{background:#ffffff12}
#agc .cimg{display:block;max-width:min(100%,640px);max-height:420px;margin:6px 0 4px;border-radius:8px;border:1px solid #ffffff26;background:#fff}#agc .cmd:before{content:'❯';color:#63d49c;font-weight:bold}
#agc .cmd:after{content:'';position:absolute;left:-19px;top:.53em;width:8px;height:8px;border-radius:50%;background:#4387ae}
#agc .cmd.live:after{background:none;border:1px solid #888}
#agc textarea{background:transparent;border:0;box-shadow:none;outline:none;color:#f1f1f1;caret-color:#82efb3;font:inherit;padding:0;margin:0;min-height:1.52em;max-height:35dvh;field-sizing:content;resize:none;flex:1;min-width:0}
#agc .output{white-space:pre-wrap;color:#ccc;margin-bottom:14px}#agc .fail{color:#ff8585;white-space:pre-wrap;margin-bottom:14px}
#agc .progress{margin:6px 0 10px}
#agc .progress>summary{cursor:pointer;color:#aabbd1;font:13px system-ui;padding:5px 0;width:fit-content}
#agc .progress>summary:hover{color:white}
#agc .progress[open]>summary{margin-bottom:8px}
#agc .info{color:#aaa;font-size:13px;margin-bottom:14px}#agc .time{color:#f6db70;margin-bottom:14px}
#agc footer{border-top:1px solid #383838;padding-block:10px;color:#bbb}#agc footer .copy{margin-left:auto}
#agc footer .run{background:#95e5b6;color:#10291b;font-weight:600;padding-inline:16px}#agc footer .stop{background:#5a2a2a;color:#ffd6d6}
#agc .stl{display:flex;flex-wrap:wrap;gap:2px 8px;padding:7px 16px;border-top:1px solid #333;font:12.5px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;color:#b9b9b9;flex:none}
#agc .tst{display:flex;flex-wrap:wrap;gap:2px 8px;margin:-8px 0 16px;font-size:12px;color:#8b8b8b}#agc .tst i{font-style:normal;color:#4a4a4a}#agc .tst .ok{color:#6fbf90}#agc .tst .bad{color:#e57373}#agc .tst .warn{color:#e0a050}
#agc .stl i{font-style:normal;color:#555}#agc .stl .ok{color:#7fd8a4}#agc .stl .busy{color:#f6db70}#agc .stl .bad{color:#ff8585}#agc .stl .warn{color:#ffb35c}
@media(max-width:580px){#agc .hint{display:none}#agc header,#agc footer{padding-inline:10px;gap:4px}#agc .screen{font-size:16px;padding-right:12px}}`;

let root, st, timer;
const cur = () => st.agents.find(a => a.staff === st.staff);

function byTurn(events, extra, turn, one) {  // each turn's steps, then the chat-log items (errors, files, notices) of that turn, by time
  const chunks = [];
  for (const e of events) { if (e.kind === 'prompt' || !chunks.length) chunks.push({ ts: e.kind === 'prompt' ? (e.ts || 0) * 1000 : 0, ev: [] }); chunks.at(-1).ev.push(e); }
  const before = extra.filter(m => (m.ts || 0) < chunks[0].ts).map(one).join('');
  return before + chunks.map((c, i) => { const next = i + 1 < chunks.length ? chunks[i + 1].ts : Infinity;
    return turn(c.ev, i === chunks.length - 1, i) + extra.filter(m => (m.ts || 0) >= c.ts && (m.ts || 0) < next).map(one).join(''); }).join('');
}
function render() {
  const a = cur(), log = st.log || [], me = st.me || 'you';
  const extra = st.events?.length ? log.filter(m => m.r === 'file' || (m.r === 'out' && !m.m) || m.r === 'error') : null;  // with the steps: only files, notices and errors from the chat log
  // Capture open disclosures before polling replaces the conversation DOM.
  const expanded = new Set(Array.from(root.querySelectorAll('details[data-progress][open]'), el => el.dataset.progress));
  const lines = st.events?.length ? byTurn(st.events, extra, (events, last, index) => {
    const live = last && st.busy;
    const { prompt, progress, answer, result } = chatTurn(events, live);
    const key = JSON.stringify([st.staff, st.sid, prompt?.turn ?? index]);
    const steps = progress.filter(e => e.kind !== 'tool_result').length || progress.length;
    const label = live ? 'Working…' : 'Progress';
    const details = progress.length ? `<details class="progress" data-progress="${esc(key)}"${expanded.has(key) ? ' open' : ''}>
      <summary>${label} · ${steps} step${steps === 1 ? '' : 's'}</summary>
      ${timeline(progress, false, '', me, { model: st.meta?.model || '' })}</details>` : live ? '<div class="info">Working…</div>' : '';
    return `<div class="cc">${prompt ? timeline([chatPrompt(prompt)], false, '', me) : ''}
      <div class="cc-who ai">${esc(a?.name || 'agent')}</div>${details}
      ${answer ? result?.error ? `<div class="fail">${esc(answer)}</div>` : `<div class="cc-text">${md(answer)}</div>` : ''}</div>`;
  }, one) : log.map(m => one(m)).join('');
  function one(m) { return m.r === 'user'
    ? `<div class="cc-who">${esc(m.by || me)}</div><div class="cc-user">${esc(m.t)}</div>`
    : `<div class="cc-who ai">${esc(a ? a.name : 'agent')}</div>${m.r === 'file'
        ? `<div class="output">${/\.(png|jpe?g|gif|webp)$/i.test(m.name || '') ? `<a href="./api/agentchat/${encodeURIComponent(st.staff)}/file/${esc(m.fid)}?inline=1" target="_blank" rel="noopener"><img class="cimg" src="./api/agentchat/${encodeURIComponent(st.staff)}/file/${esc(m.fid)}?inline=1" alt="${esc(m.name)}" loading="lazy"></a><br>` : ''}📎 <a href="./api/agentchat/${encodeURIComponent(st.staff)}/file/${esc(m.fid)}" download="${esc(m.name)}">${esc(m.name)}</a></div>`
        : m.r === 'error' ? `<div class="fail">${esc(m.t)}</div>` : `<div class="cc-text">${md(m.t)}</div>`}${m.m ? `<div class="tst">${statusHTML(m.m, false, esc, false)}</div>` : ''}`; }
  const off = !a || !a.brain, live = !off && !st.busy;
  const last = [...log].reverse().find(m => m.r === 'assistant');
  const info = !st.agents.length ? 'This workspace has no agents yet.'
    : off ? `${a.name} has no brain yet. Give it one in Agent Settings (⚙ → AI Agents), then come back.`
    : `${a.name}${a.boss ? ' (the boss)' : ''} answers with ${a.brain}. Like its Telegram chat: /help shows the commands; automations you set up here report here. 🗑 starts a new conversation.`;
  const screen = root.querySelector('.screen'), stick = !screen || screen.scrollTop + screen.clientHeight >= screen.scrollHeight - 30, keep = screen ? screen.scrollTop : 0;
  root.innerHTML = `<div class="term" role="dialog" aria-label="Chat with an agent"><header><strong>CHAT</strong>
      <select name="agent" aria-label="Agent">${st.agents.map(x => `<option value="${esc(x.staff)}"${x.staff === st.staff ? ' selected' : ''}>${esc(x.name)}${x.role ? ' · ' + esc(x.role) : ''}</option>`).join('')}</select>
      <button type="button" data-clear title="New chat (clears this one)" aria-label="New chat" ${st.busy || !log.length ? 'disabled' : ''}><svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7" fill="none"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 9v9m4-9v9"/></svg></button>
      <button type="button" data-x aria-label="Close chat" title="Close"><svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path d="M5 5l14 14M19 5 5 19"/></svg></button></header>
    <form data-send><div class="screen"><div class="info">${esc(info)}</div>${lines}
      ${st.error ? `<div class="fail" role="alert">${esc(st.error)}</div>` : ''}
      ${st.busy ? `<div class="path agent">${esc(a ? a.name : '')}</div><div class="time" role="status">Thinking…</div>`
        : `<div class="path">${esc(me + '@' + st.ws)}</div><div class="cmd live"><textarea name="msg" rows="1" aria-label="Message" placeholder="${off ? '' : 'Message ' + esc(a ? a.name : '')}" spellcheck="true" ${live ? '' : 'disabled'}>${esc(st.draft)}</textarea></div>`}</div>
      ${a && a.brain ? `<div class="stl" aria-label="Status">${statusHTML({ ...st.meta, model: st.meta?.model || a.model || a.brain }, st.busy, esc)}</div>` : ''}
      <footer><span class="hint">↑ ↓ History · Shift+Enter New line</span>
        <button type="button" class="copy" data-copy ${last ? '' : 'disabled'}>Copy reply</button>
        ${st.busy ? '<button type="button" class="stop" data-stop>Stop</button>' : `<button class="run" ${live ? '' : 'disabled'}>Send ↵</button>`}</footer></form></div>`;
  const s2 = root.querySelector('.screen'); s2.scrollTop = stick ? s2.scrollHeight : keep;  // reading higher up: stay there when new steps come in
  if (live) { const t = root.querySelector('textarea'); t.focus(); t.setSelectionRange(t.value.length, t.value.length); }
}

async function load() {
  const d = st.staff ? await api('GET', '/' + encodeURIComponent(st.staff)) : { log: [], busy: false, error: '' };
  if (d.session !== st.sid) { st.sid = d.session || null; st.events = []; st.next = 0; }  // a new conversation (🗑 or another agent): its own steps
  if (st.sid) try {  // the steps of this chat's agent-host session (Sessions' own route)
    const r = await fetch(`./api/sessions/claude/${encodeURIComponent(st.sid)}?after=${st.next}`, { credentials: 'same-origin' });
    if (r.ok) { const e = await r.json(); st.events.push(...(e.events || [])); st.next = e.next ?? st.next; }
  } catch (e) {}
  const last = [...(d.log || [])].reverse().find(m => m.m);  // the bottom bar: the latest reply's status
  Object.assign(st, { log: d.log, busy: d.busy, error: '', meta: last ? last.m : {} });  // a failed turn is in the log, with its status line
}
function poll() { clearTimeout(timer); const waiting = st.busy || (st.log || []).at(-1)?.r === 'user';  // sent, no answer yet: keep looking even before the turn shows as busy
  if (!root || root.style.display === 'none' || !waiting) return;
  timer = setTimeout(async () => { try { await load(); } catch (e) { st.error = e.message; st.busy = false; } render(); poll(); }, 1500); }
async function act(fn) { try { await fn(); } catch (e) { st.error = e.message; } render(); poll(); }
function close() { clearTimeout(timer); if (root) root.style.display = 'none'; }

export async function openAgentChat(me, staff) {  // staff: open on that agent (its popup, Agent Settings)
  if (!document.getElementById('agc-cc')) { const c2 = document.createElement('style'); c2.id = 'agc-cc'; c2.textContent = ccCss('#agc'); document.head.appendChild(c2); }
  if (!document.getElementById('agc-css')) { const s = document.createElement('style'); s.id = 'agc-css'; s.textContent = css; document.head.appendChild(s); }
  st = { agents: [], staff: staff || localStorage.getItem('pv-chat-agent') || '', log: [], busy: false, error: '', draft: '', hi: null,
         me: (me && (me.name || (me.email || '').split('@')[0])) || 'you', ws: (me && me.tenant && me.tenant.name || 'palverse').toLowerCase().replace(/\s+/g, '-') };
  if (!root) {
    root = document.createElement('div'); root.id = 'agc'; document.body.appendChild(root);
    root.addEventListener('click', e => {
      if (e.target === root) return close();
      const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
      if (d.x !== undefined) return close();
      if (d.copy !== undefined) { const last = [...st.log].reverse().find(m => m.r === 'assistant'); if (last) navigator.clipboard?.writeText(last.t); b.textContent = 'Copied'; setTimeout(() => render(), 900); return; }
      if (d.stop !== undefined) return act(async () => { await api('POST', '/' + encodeURIComponent(st.staff) + '/stop', {}); await load(); });
      if (d.clear !== undefined) return act(async () => { await api('DELETE', '/' + encodeURIComponent(st.staff)); st.error = ''; await load(); });
    });
    root.addEventListener('change', e => { if (e.target.name !== 'agent') return; st.staff = e.target.value; localStorage.setItem('pv-chat-agent', st.staff); st.draft = ''; st.hi = null; act(load); });
    root.addEventListener('input', e => { if (e.target.name === 'msg') { st.draft = e.target.value; st.hi = null; } });
    root.addEventListener('keydown', e => {
      const a = e.target; if (a.name !== 'msg' || e.isComposing) return;
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!e.repeat) a.form.requestSubmit(); return; }
      if (!['ArrowUp', 'ArrowDown'].includes(e.key) || e.shiftKey || e.metaKey || e.ctrlKey || e.altKey || a.selectionStart !== a.selectionEnd) return;
      const mine = st.log.filter(m => m.r === 'user').map(m => m.t), up = e.key === 'ArrowUp';
      if (!mine.length || (up ? a.value.slice(0, a.selectionStart) : a.value.slice(a.selectionEnd)).includes('\n')) return;
      e.preventDefault(); const i = st.hi ?? mine.length; if (i === mine.length) st.saved = a.value;
      st.hi = Math.max(0, Math.min(mine.length, i + (up ? -1 : 1))); a.value = st.draft = mine[st.hi] ?? st.saved ?? '';
      a.setSelectionRange(a.value.length, a.value.length); });
    root.addEventListener('submit', e => { e.preventDefault(); const text = st.draft.trim(); if (!text || st.busy) return;
      act(async () => { st.error = ''; await api('POST', '/' + encodeURIComponent(st.staff), { text }); st.draft = ''; st.hi = null; await load(); }); });
    addEventListener('keydown', e => { if (e.key === 'Escape' && root.style.display !== 'none') { e.stopImmediatePropagation(); close(); } }, true);
  }
  root.style.display = 'grid'; root.innerHTML = '<div class="term"><div class="screen"><div class="info">Loading…</div></div></div>';
  await act(async () => {
    st.agents = (await api('GET')).agents;
    if (!st.agents.some(a => a.staff === st.staff)) st.staff = (st.agents.find(a => a.boss && a.brain) || st.agents.find(a => a.brain) || st.agents[0] || {}).staff || '';
    await load();
  });
}
