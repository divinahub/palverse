import {terminal, terminalCss, commandKey} from './computerterminal.js';
import {openAgentChat} from './agentchat.js';  // the Chat button in the top bar
import {byGroup, filterBarHTML, matches, BAR_CSS} from './tool-groups.mjs';
import {openDesktop} from './desktopview.js';
import {groupedModelSelect, bindModelHints} from './model-groups.mjs';
import {workspaceBox, openFolder, runImport, freshFiles, filesCss, FOLDER, openText, saveText, renameEntry, deleteEntry} from './workspacefiles.js';
const sessionBrain = b => b?.type === 'claude_code' || b?.type === 'fireworks' || ((b?.type === 'codex' || (b?.type === 'api' && st.meta?.agent_host !== false)) && b.id && !b.local);  // Direct API: Claude Code / Codex on its key when there is an agent host  // Fireworks AI: Claude Code on a Fireworks model, same tools (staff_wiring.py)
// Per-staff Telegram channel and CLI brain settings.
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = async (method, path = '', body) => {
  const r = await fetch('./api/wiring' + path, {method, credentials: 'same-origin', headers: {'content-type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Request failed'); return d;
};
const ago = ms => { if (!ms) return ''; const s = Math.max(0, (Date.now() - ms) / 1000); return s < 90 ? Math.round(s) + 's ago' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' d ago'; };
const popupDismiss = '[data-computer-dismiss], [data-back], [data-conn-cancel]';
let OK = null;  // null = unknown, false = not allowed (not owner/admin)
let root, st, tick, renamed = false;  // renamed: the office shows names on its 3D figures, so it reloads when Agent Settings closes
const fresh = staff => ({meta: null, staff, wire: null, busy: false, error: '', note: '', chType: 'telegram_bot', token: '', changeBot: false,
  brType: '', brainName: '', poolPanel: '', browserLogin: null, reconnectAuth: '', model: '', auth: 'login', confirm: '',
  offerAssign: '', instr: null, instrText: '', instrView: null, section: '', ws: freshFiles(), toolsDraft: null, appsDraft: null, mcpDraft: null, autos: null, autoOpen: '', mcp: null, mcpAdd: {name: '', url: '', auth: 'oauth', header: 'Authorization', token: ''}, mcpOpen: '', mcpToken: '', conn: null, connOpen: '', connPop: '', mailProvider: 'google', renaming: false});
const staffApi = async (method, id, sub = '', body) => {  // /api/staff (POST: create), /api/staff/<id> (DELETE), /api/staff/<id>/impact (GET)
  const r = await fetch('./api/staff' + (id ? '/' + encodeURIComponent(id) : '') + sub, {method, credentials: 'same-origin', headers: {'content-type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Request failed'); return d;
};
// Rename (AI Staffs → ✏️ → Agent Settings): the person's name shown in the office. Wiring is keyed by the bot id, so it is kept.
const renameStaff = async (id, staff) => {
  const r = await fetch('./api/staff/' + encodeURIComponent(id), {method: 'PATCH', credentials: 'same-origin', headers: {'content-type': 'application/json'}, body: JSON.stringify({staff})});
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Rename failed'); return d;
};

export async function loadWiring() { try { await api('GET'); OK = true; } catch (e) { OK = false; } }
export const wireBtn = b => OK ? `<br><button data-swopen="${esc(b.id)}" style="margin-top:6px;background:var(--pv-muted);color:#fff;border:0;border-radius:6px;padding:6px 9px;cursor:pointer">⚙️ Agent Settings</button>` : '';

const css = `#swp{position:fixed;inset:0;background:#000a;z-index:95;color:#eef;font:14px system-ui}
#swp .window{position:absolute;left:50%;top:5%;transform:translateX(-50%);width:min(860px,94vw);max-height:90%;overflow:auto;padding:18px;border-radius:16px;box-sizing:border-box}
#swp .head,#swp .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}#swp .head form.rn{flex:1;display:flex;gap:8px;align-items:center;min-width:240px}#swp .head form.rn input{flex:1;width:auto;font:600 15px system-ui}#swp h2{flex:1;margin:0;font:700 18px system-ui;color:#fff}
#swp .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:12px;margin-top:12px;align-items:start}
#swp .box{padding:12px;background:rgba(255,255,255,.04);border:1px solid #fff1;border-radius:12px;margin-bottom:12px}
#swp .box>b,#swp .box>.row>b.ttl{font:700 11px system-ui;letter-spacing:.6px;text-transform:uppercase;color:#7fb3ff}
#swp label{display:block;margin:8px 0}#swp label>small{display:block;margin-bottom:4px}
#swp input,#swp select,#swp textarea{box-sizing:border-box;width:100%;background:rgba(0,0,0,.25);color:#eef;border:1px solid #fff2;border-radius:8px;padding:8px;font:13px system-ui}
#swp input:focus,#swp select:focus,#swp textarea:focus{outline:none;border-color:var(--pv-accent)}
#swp button{padding:7px 11px;background:rgba(255,255,255,.07);color:#fff;border:1px solid #fff2;border-radius:8px;font:600 13px system-ui;cursor:pointer}
#swp button:hover:not(:disabled){background:rgba(255,255,255,.12)}#swp button.ok,#swp a.dl{background:var(--pv-accent);border-color:var(--pv-accent)}#swp a.dl{color:#fff;text-decoration:none;display:inline-block;padding:6px 12px;border-radius:8px;border:1px solid var(--pv-accent)}#swp button.bad{background:#7a2232;border-color:#a33}#swp button:disabled{opacity:.5;cursor:default}
#swp small,#swp .muted{color:#9ab}#swp .error{background:#4a1f2a;border:1px solid #a33;padding:9px;border-radius:8px}#swp .note{background:#14432a;border:1px solid #2e7d4f;padding:9px;border-radius:8px}
#swp .tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:rgba(255,255,255,.08);border:1px solid #fff2;color:#cfe3f5}#swp .tag.on{background:#14432a;border-color:#2e7d4f;color:#9be0b0}#swp .tag.off{background:#5a3d14;border-color:#8a6a2a;color:#ffd79a}
#swp .code{font:700 22px ui-monospace,monospace;letter-spacing:2px;color:#fff;padding:8px 12px;background:rgba(0,0,0,.3);border-radius:8px;display:inline-block}
#swp .kv{display:grid;grid-template-columns:110px minmax(0,1fr);gap:4px 10px;margin:8px 0;font-size:13px}#swp .kv>span:nth-child(odd){color:#9ab}#swp .kv code,#swp code{font:12px ui-monospace,monospace;word-break:break-all}
#swp .chat{display:flex;align-items:center;gap:8px;padding:7px 9px;margin:6px 0;border:1px solid #fff1;border-radius:10px;background:rgba(255,255,255,.05)}#swp .chat .grow{flex:1;min-width:0}
#swp .grow{flex:1;min-width:0}#swp a{color:#7fb3ff}#swp pre{white-space:pre-wrap;word-break:break-word;background:rgba(0,0,0,.25);padding:9px;border-radius:8px;max-height:240px;overflow:auto;font:12px ui-monospace,monospace}
#swp .pick{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}#swp .pick button.sel{background:var(--pv-accent);border-color:var(--pv-accent)}#swp .pick i{font-style:normal;margin-left:4px}
#swp .sgroup{margin:0 0 12px}#swp .sglabel{display:block;margin:0 0 6px 2px;font:600 11px system-ui;letter-spacing:.7px;text-transform:uppercase;color:#8a96ad}
#swp .sections button{display:flex;align-items:center;justify-content:center;gap:9px;padding:11px 12px;font:500 14px system-ui;border-radius:10px}#swp .sic{width:17px;height:17px;flex:none;opacity:.85}
#swp .sections{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:0}#swp .sections button{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#swp .trow{display:flex;align-items:center;gap:8px;border-top:1px solid #fff1}#swp .tstat{display:flex;flex-direction:column;align-items:flex-end;gap:5px;align-self:flex-start;margin-top:8px;flex:none}
#swp button.ico{display:inline-flex;flex-direction:column;align-items:center;gap:0;padding:3px 8px;min-width:54px;line-height:1.1}#swp button.ico span{font-size:14px}#swp button.ico small{font:600 10px system-ui;color:inherit}#swp button.ico .sic{width:18px;height:18px;margin:2px 0 3px;opacity:.9}#swp .cacts{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}#swp .cshot{display:block;max-width:100%;border-radius:8px;border:1px solid #fff2;margin-top:8px}#swp pre.cout{max-height:50vh}#swp .trow>label{flex:1;min-width:0;margin:6px 0}#swp .trow>.tag,#swp .trow>button{flex:none}
#swp .conn{padding:10px 0;border-top:1px solid #fff1}#swp .conn:first-child{border-top:0}#swp .conn form{margin-top:8px;padding:10px;border:1px solid #fff1;border-radius:10px;background:rgba(0,0,0,.15)}#swp .two{display:grid;grid-template-columns:1fr 110px;gap:0 8px}
#swp .sec-dialog{width:min(640px,calc(100% - 32px))}#swp .sec-dialog.wide{width:min(624px,calc(100% - 32px))}#swp .sec-dialog .dhead{position:sticky;top:-1px;z-index:1;background:var(--pv-bg2);padding:2px 0 8px;margin-bottom:6px}
#swp .unsaved{color:#ffd79a}#swp .tag.bad{background:#4a1f2a;border-color:#a33;color:#ffb3b3}
#swp .sec{display:block;margin:12px 0 2px;color:#cfe3f5;font-weight:700}#swp .ctrs{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:6px;margin-top:6px}#swp .ctr{display:flex;align-items:center;gap:8px;padding:7px 9px;border:1px solid #fff1;border-radius:10px;background:rgba(255,255,255,.03)}#swp .ctr.on{border-color:#3ad07a55}#swp .ctr b{flex:1;min-width:0;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#swp .ctr img,#swp .ctr .nl{width:22px;height:22px;border-radius:5px;flex:none;text-align:center}#swp .ctr button{padding:4px 9px;font-size:12.5px}#swp .auto{padding:10px;margin:8px 0;border:1px solid #fff1;border-radius:10px;background:rgba(255,255,255,.04)}
#swp .auto .row{margin-top:6px}#swp .hist{width:100%;border-collapse:collapse;margin-top:8px;font-size:12px}#swp .hist td{padding:5px 6px;border-top:1px solid #fff1;vertical-align:top}
#swp button.hb2{display:inline-flex;align-items:center;gap:7px}#swp button.hb2 .sic{width:14px;height:14px}
#swp button.off{position:relative;overflow:visible;cursor:not-allowed;color:#ffffff73;border-color:#ffffff14}#swp button.off:hover:not(:disabled){background:rgba(255,255,255,.05)}#swp button.off .sic{opacity:.45}
#swp .off .why{display:none;pointer-events:none;position:absolute;right:0;bottom:calc(100% + 7px);z-index:9;width:max-content;max-width:240px;padding:8px 10px;box-sizing:border-box;white-space:normal;text-align:left;font:500 12px/1.4 system-ui;color:#eef;background:#0b1120;border:1px solid #fff4;border-radius:8px;box-shadow:0 8px 24px #000b}#swp .off:hover .why,#swp .off:focus-visible .why,#swp .off.show .why{display:block}#swp .hb2.off .why{right:auto;left:0}
#swp .bmenu .off .why{right:calc(100% + 12px);bottom:auto;top:0}#swp .bmenu .danger.off{color:#ff9d9d80}
#swp .bmenu{position:relative;margin-left:auto}#swp .bmenu summary{list-style:none;cursor:pointer;width:36px;height:33px;box-sizing:border-box;display:flex;align-items:center;justify-content:center;font:700 17px system-ui;border:1px solid #fff2;border-radius:8px;background:rgba(255,255,255,.07)}#swp .bmenu summary::-webkit-details-marker{display:none}#swp .bmenu summary:hover,#swp .bmenu[open] summary{background:rgba(255,255,255,.14)}
#swp .bmenu>div{position:absolute;right:0;top:calc(100% + 5px);z-index:5;min-width:200px;padding:5px;background:#1d273b;border:1px solid #fff3;border-radius:10px;box-shadow:0 10px 30px #000a}#swp .bmenu>div button{display:block;width:100%;text-align:left;border:0;background:none;padding:9px 10px;font-weight:500}#swp .bmenu>div button:hover:not(:disabled){background:rgba(255,255,255,.1)}#swp .bmenu .danger{color:#ff9d9d}
#swp .head button.hb{display:inline-flex;align-items:center;gap:7px}#swp .head button.hb.pri{background:#3b6cf0;border-color:#3b6cf0;color:#fff}#swp .head button.hb.pri:hover{background:#4a79f5}#swp .head button.hb .sic{width:15px;height:15px}
@media(max-width:700px){#swp .bmenu .off .why{right:0;top:calc(100% + 2px);max-width:210px}#swp .sections{gap:8px}#swp .sections button{font-size:13px;gap:6px;padding:11px 5px}#swp .sections .sic{width:15px;height:15px}#swp .head form.rn{flex:1 0 100%}#swp .head form.rn input{min-width:0}#swp .head button.hb{justify-content:center;width:38px;height:36px;padding:0}#swp .head button.hb span{display:none}#swp .head button.hb .sic{width:18px;height:18px}#swp .window{top:8px;width:96vw;max-height:calc(100% - 16px);padding:12px}#swp .grid{grid-template-columns:1fr}}`;

const statusLabels = {working: 'Working', failed: 'Connection failed', unverified: 'Unverified'};
const statusText = brain => brain?.local && brain.status === 'working' ? 'Local' : statusLabels[brain?.status] || 'Unverified';
const brainStatus = brain => `<span class="tag ${brain.status === 'working' ? 'on' : 'off'}"${brain.status === 'failed' && brain.last_error ? ` title="${esc('Last error: ' + brain.last_error)}"` : ''}>${statusText(brain)}</span>`;
const brainLocation = brain => brain.local ? 'Local brain' : 'Cloud brain';
const brainSymbol = brain => brain.local ? '🖥️' : '☁️';
const brainIcon = brain => `<span role="img" aria-label="${brainLocation(brain)}" title="${brainLocation(brain)}">${brainSymbol(brain)}</span>`;
const authLabels = {login: 'Browser sign-in', token: 'Provider API key', credentials_file: 'Claude Code credentials JSON'};
const canKeys = () => (st.meta?.auth_methods || []).includes('token');  // API key / credentials JSON: the platform admin only (the server checks it too)
const brainDef = type => st.meta?.brains.find(b => b.type === type);
const keyOnly = type => (brainDef(type)?.auth || []).length > 0;  // Fireworks AI: an API key, no browser sign-in
// Models grouped by family (Fireworks AI: DeepSeek, Qwen, MiniMax, GLM), with what each is best at and its price; other brains list plain model names.
function modelSelect(def, value, extra = '') {
  if (def?.model_groups) return groupedModelSelect(def.model_groups, value || def.default_model, extra);
  const opts = ['', ...new Set([...(def?.models || []), ...(value ? [value] : [])])];
  return `<select name="model"${opts.length > 1 ? extra : ' disabled'}>${opts.map(m => `<option value="${esc(m)}"${m === (value || '') ? ' selected' : ''}>${esc(modelName(m))}</option>`).join('')}</select>`;
}
function authOptions(type, auth) {
  return Object.entries(authLabels).filter(([id]) => keyOnly(type) ? id === 'token' : type === 'claude_code' || id === 'login' || id === 'token')
    .map(([id, label]) => `<option value="${id}"${id === auth ? ' selected' : ''}>${type === 'codex' && id === 'login' ? 'ChatGPT sign-in' : label}</option>`).join('');
}
function staffPicker() {
  const m = st.meta; if (!m) return '';
  return `<div class="pick">${m.staff.map(s => { const w = s.wiring, wired = w?.channel && w.brain?.status === 'working';
    return `<button data-staff="${esc(s.staff)}" class="${s.staff === st.staff ? 'sel' : ''}" title="${esc(w ? `${w.channel ? '@' + w.channel.bot_username : 'no channel'} · ${w.brain ? statusText(w.brain) : 'no brain'}` : 'not set up')}">${esc(s.name)}<i>${wired ? (w.enabled ? ' 🟢' : ' ⏸') : w && (w.channel || w.brain) ? ' 🟡' : ''}</i></button>`; }).join('')}${st.newAgent
    ? `<form class="row" data-new-agent style="display:inline-flex;margin:0 0 0 auto"><input name="agentName" maxlength="60" required placeholder="Agent name" aria-label="New agent name" style="width:180px"><button class="ok"${st.busy ? ' disabled' : ''}>Create</button><button type="button" data-agent-new-cancel>Cancel</button></form>`
    : '<button data-agent-new title="Add an AI agent to this workspace" style="margin-left:auto">＋ AI Agent</button>'}</div>`;
}
function agentDelDialog() {  // 🗑 Delete agent: what would be lost (GET /api/staff/<id>/impact), then DELETE /api/staff/<id>
  if (st.confirm !== 'agentdel') return '';
  const s = st.meta?.staff.find(x => x.staff === st.staff); if (!s) return '';
  const j = st.agentImpact, li = (x, ic) => `<li><span class="ic" aria-hidden="true">${ic}</span><span>${x.n != null ? `<b>${esc(Number(x.n).toLocaleString('en-US'))}</b> ` : ''}${esc(x.label)}</span></li>`;
  const body = !j ? '<p class="muted">Checking what you would lose…</p>' : j.error ? `<p class="muted">${esc(j.error)}</p>`
    : `<b class="dchh">You lose</b><ul class="dchk">${(j.lose || []).map(x => li(x, '✕')).join('')}</ul>` + (j.keep?.length ? `<b class="dchh">Kept</b><ul class="dchk keep">${j.keep.map(x => li(x, '✓')).join('')}</ul>` : '')
      + (j.blocked ? `<p class="error">${esc(j.blocked.charAt(0).toUpperCase() + j.blocked.slice(1))}.</p>` : '');
  const off = st.busy || !j || j.blocked ? ' disabled' : '';
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Delete agent" style="width:min(520px,calc(100% - 32px))">
    <b class="ttl" style="display:block;margin-bottom:10px">🗑 Delete ${esc(s.name)}?</b>
    ${body}<p class="muted" style="margin:10px 0 0">This cannot be undone.</p>
    <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px;padding-top:12px;border-top:1px solid #ffffff1a"><button data-back data-confirm-no>Cancel</button><button class="bad" data-agent-del-yes${off}>🗑 Delete ${esc(s.name)}</button></div></dialog>`;
}
// @BotFather in (already escaped) text -> a link that opens it in Telegram
const botFather = html => html.replace('@BotFather', '<a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer">@BotFather</a>');
function channelBox() {
  const w = st.wire || {}, ch = w.channel, types = st.meta?.channels || [];
  const form = `<form data-channel><label><small>Channel</small><select name="chType">${types.map(t => `<option value="${esc(t.type)}"${st.chType === t.type ? ' selected' : ''}>${esc(t.label)}</option>`).join('')}</select></label>
    <small>${botFather(esc(types.find(t => t.type === st.chType)?.help || ''))}</small>
    <label><small>Bot token (from ${botFather('@BotFather')})</small><input name="token" type="password" autocomplete="off" placeholder="123456789:AA…" value="${esc(st.token)}"></label>
    <div class="row"><button class="ok"${st.busy ? ' disabled' : ''}>${ch ? 'Use this bot' : 'Connect'}</button>${ch ? '<button type="button" data-cancel-bot>Cancel</button>' : ''}</div></form>`;
  if (!ch || st.changeBot) return `<div class="box"><b>Channel</b>${ch ? '' : '<p class="muted">Where people talk to this staff. Each staff gets its own bot.</p>'}${form}</div>`;
  const code = w.pair_code, link = ch.link && code ? `${ch.link}?start=${code}` : '';
  const chats = (w.chats || []).map(c => `<div class="chat"><span class="grow"><b>${esc(c.title || c.chat_id)}</b><br><small>${esc(c.user?.username ? '@' + c.user.username : c.chat_id)} · linked ${esc(ago(c.paired_at))} · last ${esc(ago(c.last_at))}${c.busy ? ' · <b>working</b>' : ''}</small></span>${st.confirm === 'chat:' + c.chat_id ? `<button class="bad" data-unlink-yes="${esc(c.chat_id)}">Unlink</button><button data-confirm-no>Keep</button>` : `<button data-unlink="${esc(c.chat_id)}" title="Unlink this chat">✕</button>`}</div>`).join('');
  return `<div class="box"><div class="row"><b class="ttl grow">Channel</b><span class="tag on">${esc(ch.mode)}</span></div>
    <div class="kv"><span>Type</span><span>Telegram bot</span><span>Bot</span><span>${ch.link ? `<a href="${esc(ch.link)}" target="_blank" rel="noopener">@${esc(ch.bot_username)}</a>` : esc(ch.bot_username)} <small>${esc(ch.bot_name || '')}</small></span>
    <span>Delivery</span><span>${ch.mode === 'webhook' ? 'Webhook (Telegram calls Palverse)' : 'Polling (local development)'}</span></div>
    <div class="row"><button data-change-bot>Change bot</button>${st.confirm === 'channel' ? '<button class="bad" data-remove-channel-yes>Remove bot + unlink chats</button><button data-confirm-no>Keep</button>' : '<button class="bad" data-remove-channel>Remove</button>'}</div>
    <hr style="border:0;border-top:1px solid #fff1;margin:12px 0">
    <b>Linked chats</b>${chats || '<p class="muted">No chat linked yet. Chats must link with a code first; anyone else is refused.</p>'}
    ${code ? `<p>Link code <span class="code">${esc(code)}</span> <small>expires ${esc(new Date(w.pair_expires).toLocaleTimeString())}</small></p>
      <p><a href="${esc(link)}" target="_blank" rel="noopener">Open ${esc(link)}</a> and press Start, or send <code>/start ${esc(code)}</code> to the bot.</p>`
      : `<button data-pair${st.busy ? ' disabled' : ''}>＋ Create link code</button>`}</div>`;
}
// The agents of this workspace using a brain, and how many more use it in workspaces it is shared with.
function brainUsers(b) {
  const here = (st.meta?.staff || []).filter(x => x.wiring?.brain?.id === b.id).map(x => x.name);
  return {here, elsewhere: Math.max(0, (b.assigned_count || 0) - here.length)};
}
const brainName = b => b.name + (b.local && b.computer ? ` · ${b.computer}` : '');  // a local brain says which computer it runs on
// Why a brain cannot be deleted / edited here ('' = it can). A brain in use can: Delete lists its agents to confirm.
function noDelete(b) {
  if (b.shared_from) return `Shared from ${b.shared_from}. Only that workspace can delete it.`;
  if (b.local && b.status !== 'failed') return `It runs on ${b.computer || 'a paired computer'}, which would add it back. Remove it in Palverse Agent on that computer first.`;
  return '';
}
const noEdit = b => b.shared_from ? `Shared from ${b.shared_from}. Its name and model are set there.`
  : b.local ? `Its name and model are set in Palverse Agent on ${b.computer || 'the paired computer'}.` : '';
// An action that is off but says why: on hover, keyboard focus or a tap (a really disabled button shows nothing on phones).
const offBtn = (inner, why, cls = '') => `<button type="button" class="off ${cls}" aria-disabled="true" data-why>${inner}<span class="why" role="tooltip">${esc(why)}</span></button>`;
const modelName = m => { if (!m) return 'Default';
  for (const b of st.meta?.brains || []) for (const g of b.model_groups || []) { const x = g.models.find(y => y.id === m); if (x) return x.label; }
  return m.includes('/') ? m.split('/').pop() : m[0].toUpperCase() + m.slice(1); };
function brainBox() {  // pick, edit, add, and (⋯) share, detach, delete a brain
  const br = st.wire?.brain, canManage = st.meta?.brains.some(b => b.allowed), dis = st.busy ? ' disabled' : '';
  const available = st.meta?.pool || [], mine = br && available.find(b => b.id === br.id);
  const label = br?.name || st.meta?.brains.find(b => b.type === br?.type)?.label;
  const pick = canManage && available.length;
  const own = mine && !mine.shared_from;  // a brain shared from another workspace is managed there
  const menu = [
    own && !mine.local && (st.myWs?.length || mine.shared_with?.length) ? `<button data-pool-share="${esc(mine.id)}"${dis}>Share…</button>` : '',
    br ? `<button data-detach-brain${dis}>Detach from ${esc(staffLabel())}</button>` : '',
    mine ? noDelete(mine) ? offBtn('Delete brain…', noDelete(mine), 'danger') : `<button class="danger" data-pool-delete="${esc(mine.id)}"${dis}>Delete brain…</button>` : '',
    available.length ? '<button data-section="pool">Manage all brains</button>' : ''].join('');
  return `<div class="box" data-brain-box><div class="row"><b class="ttl grow">Assigned brain</b>
    ${!pick || (br && !mine) ? `<span class="tag">${br ? brainIcon(br) + ' ' : ''}${esc(label || 'None')}</span>` : ''}${br ? brainStatus(br) : ''}</div>
    ${pick ? `<label><select name="brainId" aria-label="Assigned brain"${dis}>${mine ? '' : `<option value="" disabled>Choose a brain…</option>`}
    ${available.map(b => `<option value="${esc(b.id)}" aria-label="${esc(`${brainName(b)} · ${brainLocation(b)}${b.status !== 'working' ? ` · ${statusText(b)}` : ''}`)}"${b.status !== 'working' ? ' disabled' : ''}>${brainSymbol(b)} ${esc(brainName(b))}${b.status !== 'working' ? ` · ${statusText(b)}` : ''}</option>`).join('')}</select></label>` : ''}
    ${canManage || menu ? `<div class="row">${canManage ? `${mine ? noEdit(mine) ? offBtn(cic('rename') + 'Edit', noEdit(mine), 'hb2') : `<button class="hb2" data-pool-edit="${esc(mine.id)}"${dis}>${cic('rename')}Edit</button>` : ''}
    ${own && !mine.local && mine.status !== 'working' ? `<button class="ok" data-pool-open="${esc(mine.id)}"${dis}>Connect</button>` : ''}
    <button class="hb2${available.length ? '' : ' ok'}" data-pool-open="add"${dis}>＋ Add brain</button>` : ''}
    ${menu ? `<details class="bmenu"><summary aria-label="More actions" title="More">⋯</summary><div>${menu}</div></details>` : ''}</div>` : ''}</div>`;
}
// Connections: the accounts each tool works through (api-py/tool_accounts.py). Customer workspaces connect their own;
// Palverse's own workspaces fall back to Palverse's accounts.
const CONN_TAG = {connected: ['on', 'Connected'], not_connected: ['off', 'Not connected'], palverse: ['', 'Palverse'], free: ['', 'Free'], soon: ['', 'Coming soon']};
const CONN_TOOLS = [['drive', '📁 Google Drive'], ['airtable', '🗂️ Airtable'], ['supabase', '⚡ Supabase'], ['email', '📧 Email'], ['buffer', '📣 Buffer'], ['composio', '🧩 Composio'], ['images', '🖼️ Images'], ['video-maker', '🎬 Video Maker'], ['speech', '🔊 Speech'], ['remote-chrome', '🌐 Chrome']];
const connTag = c => { const [cls, txt] = CONN_TAG[c.state] || ['', c.state]; return `<span class="tag ${cls}" title="${esc(c.detail)}">${txt}</span>`; };
function toolStatus(id) {  // right side of a row in the Tools list: its state, and icon buttons (Connect; Watch for a connected Drive)
  const c = st.conn?.tools?.[id]; if (!c) return '';
  const dis = st.busy ? ' disabled' : '';
  const btns = ((c.state === 'not_connected' || c.state === 'free') && c.connect !== false ? `<button class="ico" data-conn-go="${esc(id)}"${dis}><span>🔌</span><small>Connect</small></button>` : '')
    + (id === 'drive' && c.state === 'connected' ? `<button class="ico" data-watch-pop${dis} title="Watch Google Sheets for changes"><span>👁</span><small>Watch</small></button>` : '');
  const badge = c.connect === false ? '' : connTag(c);  // nothing to connect (Chrome): no badge
  return badge || btns ? `<div class="tstat">${badge}${btns}</div>` : '';  // badge on top, its buttons under it, right-aligned
}
function llmPick(tool) {
  const keys = (st.conn.llm || []).filter(k => tool === 'images' || k.provider !== 'elevenlabs');  // ElevenLabs: pictures (and voices), not scripts
  const kinds = tool === 'images' ? 'OpenAI, Gemini or ElevenLabs' : 'OpenAI or Gemini';
  if (!keys.length) return `<p class="muted">No ${kinds} key added yet.</p><button type="button" class="ok" data-llm-add>＋ Add AI key</button>`;
  return `<label><small>AI key</small><select name="llm" required>${keys.map(k => `<option value="${esc(k.id)}">${esc(k.name)} · ${esc(k.label)} ${esc(k.hint)}</option>`).join('')}</select></label>
    <label><small>Model (optional)</small><input name="model" maxlength="81" placeholder="${tool === 'images' ? 'Default picture model' : 'Default writing model'}"></label>
    <div class="row"><button class="ok"${st.busy ? ' disabled' : ''}>Connect</button><button type="button" data-llm-add>＋ Add AI key</button><button type="button" data-conn-cancel>Cancel</button></div>`;
}
const SEND_MODES = [['off', 'Drafts only — you send them yourself'], ['approve', 'Ask me each time — Approve / Reject in the chat'], ['on', 'Send freely — whenever asked in chat']];
const sendModeField = cur => `<label><small>Sending by ${esc(staffLabel())}</small><select name="send_mode">${SEND_MODES.map(([v, t]) => `<option value="${v}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
function mailSettingsForm(c) {
  return `<form data-conn-settings><label><small>Sender name (what recipients see)</small><input name="from_name" maxlength="40" value="${esc(c.from_name || '')}" required></label>
    <small class="muted" style="display:block">Letters, spaces and . ' & - only, no email address or ALL CAPS, e.g. “Alex from Acme”.</small>
    ${sendModeField(c.send_mode || 'off')}
    <div class="row" style="margin-top:8px"><button class="ok"${st.busy ? ' disabled' : ''}>Save</button><button type="button" data-conn-cancel>Cancel</button></div></form>`;
}
function mailForm() {
  const provs = st.conn.mail_providers || [], pv = provs.find(x => x.id === st.mailProvider) || provs[0], who = esc(staffLabel());
  const custom = pv.id === 'custom';
  return `<label><small>Mail provider</small><select name="mailProvider">${provs.map(x => `<option value="${esc(x.id)}"${x.id === pv.id ? ' selected' : ''}>${esc(x.label)}</option>`).join('')}</select></label>
    <label><small>Sender name (optional)</small><input name="name" maxlength="80" placeholder="${who}"></label>
    ${sendModeField('off')}
    ${pv.signin ? `<div class="row"><button type="button" class="ok" data-mail-oauth="${esc(pv.id)}"${st.busy ? ' disabled' : ''}>Sign in with ${pv.id === 'google' ? 'Google' : 'Microsoft'}</button><small class="muted">or use ${esc(pv.password.toLowerCase())} below</small></div>` : ''}
    <label><small>Email address</small><input name="address" type="email" autocomplete="off" required></label>
    ${custom ? `<label><small>Username (if not the address)</small><input name="user" autocomplete="off"></label>
      <div class="two"><label><small>IMAP server (reading)</small><input name="imap" placeholder="imap.example.com" required></label><label><small>Port</small><input name="imap_port" value="993"></label></div>
      <div class="two"><label><small>SMTP server (sending)</small><input name="smtp" placeholder="smtp.example.com" required></label><label><small>Port</small><input name="smtp_port" value="465"></label></div>
      <label><small>Sending security</small><select name="tls"><option value="ssl">SSL (usually port 465)</option><option value="starttls">STARTTLS (usually port 587)</option></select></label>` : ''}
    <label><small>${esc(pv.password)}</small><input name="password" type="password" autocomplete="new-password" required></label>
    <small class="muted" style="display:block">${esc(pv.help)}</small>
    <div class="row" style="margin-top:8px"><button class="ok"${st.busy ? ' disabled' : ''}>Connect</button><button type="button" data-conn-cancel>Cancel</button></div>`;
}
function connForm(id) {
  const keyForm = (label, help) => `<label><small>${label}</small><input name="key" type="password" autocomplete="off" required></label><small class="muted" style="display:block">${help}</small>
    <div class="row" style="margin-top:8px"><button class="ok"${st.busy ? ' disabled' : ''}>Connect</button><button type="button" data-conn-cancel>Cancel</button></div>`;
  const driveForm = () => {
    const c = st.conn.tools.drive || {};
    return `<p style="margin:0 0 8px">Sign in with the Google account whose Drive, Docs and Sheets the agents in this workspace should use.</p>
      ${c.signin === false ? '<p class="muted">Google sign-in is not set up on this server yet.</p><div class="row"><button type="button" data-conn-cancel>Close</button></div>'
        : `<div class="row"><button type="button" class="ok" data-drive-oauth${st.busy ? ' disabled' : ''}>Sign in with Google</button><button type="button" data-conn-cancel>Cancel</button></div>`}
      <small class="muted" style="display:block;margin-top:8px">Palverse's Google access is in its test phase: only Google accounts Palverse added as testers can sign in.
      Google shows “Google hasn't verified this app”: choose Continue, and tick Drive, Docs and Sheets. Test sign-ins last 7 days; then Reconnect here.</small>`;
  };
  const ok = `<div class="row" style="margin-top:8px"><button class="ok"${st.busy ? ' disabled' : ''}>Connect</button><button type="button" data-conn-cancel>Cancel</button></div>`;
  const airtableForm = () => `<label><small>Airtable personal access token</small><input name="key" type="password" autocomplete="off" placeholder="pat…" required></label>
    <small class="muted" style="display:block">Create one at <a href="https://airtable.com/create/tokens" target="_blank" rel="noopener">airtable.com/create/tokens</a> with the scopes
    <code>data.records:read</code>, <code>data.records:write</code>, <code>schema.bases:read</code> and <code>schema.bases:write</code>, and add only the bases the agents should use.</small>${ok}`;
  const supabaseForm = () => `<label><small>Project URL</small><input name="url" placeholder="https://abcdefghijklm.supabase.co" required></label>
    <label><small>API key</small><input name="key" type="password" autocomplete="off" placeholder="sb_secret_… or sb_publishable_…" required></label>
    <small class="muted" style="display:block">Supabase → Project Settings → API Keys. A <b>publishable</b> (anon) key follows your Row Level Security policies;
    a <b>secret</b> (service_role) key bypasses them and lets the agents change any table the API exposes.</small>${ok}`;
  const body = id === 'drive' ? driveForm() : id === 'airtable' ? airtableForm() : id === 'supabase' ? supabaseForm() : id === 'email' ? mailForm() : id === 'composio' ? keyForm('Composio API key', 'In Composio: <a href="https://platform.composio.dev" target="_blank" rel="noopener">platform.composio.dev</a> → your project → Settings → API keys. The apps you connect are kept in your Composio project and shared by every agent here that has the Composio tool.')
    : id === 'buffer' ? keyForm('Buffer API key', 'In Buffer: Settings → API (<a href="https://publish.buffer.com/settings/api" target="_blank" rel="noopener">open</a>). Posts go out on the channels connected in that Buffer account.')
    : id === 'speech' ? `<label><small>ElevenLabs API key${st.conn.tools.speech?.elevenlabs ? ' (saved; paste to replace)' : ''}</small><input name="key" type="password" autocomplete="off"></label>
      <label><small>EverAI API key${st.conn.tools.speech?.everai ? ' (saved; paste to replace)' : ''}</small><input name="everai" type="password" autocomplete="off"></label>
      <small class="muted" style="display:block">One is enough. <a href="https://elevenlabs.io/app/settings/api-keys" target="_blank" rel="noopener">ElevenLabs</a>: Premium voices in any language. <a href="https://www.everai.vn" target="_blank" rel="noopener">EverAI</a>: Vietnamese voices.</small>
      <div class="row" style="margin-top:8px"><button class="ok"${st.busy ? ' disabled' : ''}>Connect</button><button type="button" data-conn-cancel>Cancel</button></div>`
    : llmPick(id);
  return `<form data-conn="${esc(id)}">${body}</form>`;
}
// Connect from the Tools list: a popup over Tools; finishing or Back returns to Tools.
function connPopup() {  // Connect, Change or Settings of one tool (from Tools or Connections); Back returns to the list
  if (!st.connPop || !st.conn) return '';
  const [id, part] = st.connPop.split(':'), label = (CONN_TOOLS.find(([x]) => x === id) || [, id])[1], c = st.conn.tools[id];
  const title = part === 'settings' ? `${label} settings` : c?.state === 'connected' ? `Change ${label}` : `Connect ${label}`;
  return `<dialog class="pool-dialog conn-dialog box" aria-label="${esc(title.replace(/<[^>]*>/g, ''))}">
    <div class="row"><button data-conn-cancel>← Back</button><b class="ttl grow">${title}</b>${c ? connTag(c) : ''}</div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${c ? `<small class="muted" style="display:block;margin-top:6px">${esc(c.detail)}</small>` : ''}${part === 'settings' ? mailSettingsForm(c) : connForm(id)}</dialog>`;
}
const LOG_TAG = {done: 'on', waiting: '', rejected: 'off', failed: 'bad', running: ''};
const LOG_TXT = {done: 'Done', waiting: 'Waiting for Approve', rejected: 'Rejected', failed: 'Failed', running: 'Applying'};
function sheetLogPopup() {  // Connections → Google Drive → Changes: what the agents changed in Sheets (90 days)
  if (!st.sheetLog) return '';
  const t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
  const rows = st.sheetLog.map(c => `<div class="auto"><div class="row"><b class="grow"><a href="${esc(c.url || '#')}" target="_blank" rel="noopener">📊 ${esc(c.name || c.file)}</a></b>
      <span class="tag ${LOG_TAG[c.status] ?? ''}">${esc(LOG_TXT[c.status] || c.status)}</span></div>
      <small class="muted" style="display:block">${esc(t(c.ts))} · ${esc(c.agent)}${c.by ? ' for ' + esc(c.by) : ''}${c.approver ? ' · approved by ' + esc(c.approver) : ''}</small>
      ${c.summary ? `<small style="display:block;margin-top:4px">${esc(c.summary)}</small>` : ''}
      <small class="muted" style="display:block;margin-top:4px">${(c.what || []).slice(0, 8).map(esc).join('<br>')}${(c.what || []).length > 8 ? `<br>… and ${c.what.length - 8} more` : ''}</small>
      ${c.error ? `<small class="error" style="display:block">${esc(c.error)}</small>` : ''}</div>`).join('');
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Sheet changes" style="width:min(680px,calc(100% - 32px))">
    <div class="row"><button data-back data-sheet-log-close>← Back</button><b class="ttl grow">📊 Sheet changes</b></div>
    <div class="box"><small class="muted" style="display:block">What the agents changed in Google Sheets, newest first (kept 90 days). Changes that delete or overwrite data run only after an owner or admin taps Approve in the chat. To undo one: open the file → File → Version history.</small>
    ${rows || '<p class="muted">No changes yet.</p>'}</div></dialog>`;
}
function cmpPopup() {  // Connections → Composio → Apps: the workspace's connected apps, and connecting another one (a Composio sign-in link)
  const c = st.cmp; if (!c) return '';
  const dis = st.busy ? ' disabled' : '', tag = x => x === 'ACTIVE' ? 'on' : x === 'INITIATED' ? '' : 'off';
  const apps = !c.apps ? '<p class="muted">Loading…</p>' : !c.apps.length ? '<p class="muted">No app connected yet.</p>'
    : c.apps.map(a => `<div class="chat"><span class="grow"><b>${esc(a.toolkit)}</b>${a.alias ? ` <small class="muted">${esc(a.alias)}</small>` : ''}</span><span class="tag ${tag(a.status)}">${esc(a.status.toLowerCase())}</span>
        ${st.confirm === 'cmp:' + a.id ? `<button class="bad" data-cmp-del-yes="${esc(a.id)}"${dis}>Disconnect</button><button data-confirm-no>Keep</button>` : `<button data-cmp-del="${esc(a.id)}"${dis}>Disconnect</button>`}</div>`).join('');
  const list = !c.list ? '<p class="muted">Loading…</p>' : !c.list.length ? '<p class="muted">No app found.</p>'
    : `<div class="cmpgrid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:6px">${c.list.map(t => `<button data-cmp-link="${esc(t.slug)}" title="${esc(t.description)}" style="display:flex;gap:8px;align-items:center;text-align:left"${dis}>
        ${t.logo ? `<img src="${esc(t.logo)}" alt="" width="20" height="20" style="border-radius:4px;flex:none" loading="lazy" referrerpolicy="no-referrer">` : '🧩'}<span>${esc(t.name)}</span></button>`).join('')}</div>`;
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Composio apps" style="width:min(640px,calc(100% - 32px))">
    <div class="row" style="position:sticky;top:-12px;z-index:1;background:var(--pv-bg2);margin:-12px -12px 0;padding:12px"><b class="ttl grow">🧩 Composio apps</b><button data-cmp-refresh${dis}>↻ Refresh</button><button data-back data-cmp-close>Close</button></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}
    <span class="sec">Connected</span>${apps}
    <span class="sec">Connect an app</span>
    <form class="row" data-cmp-search style="margin:6px 0"><input class="grow" name="q" value="${esc(c.q || '')}" placeholder="Search apps, e.g. Gmail, Slack, Notion" aria-label="Search apps" style="width:auto"><button${dis}>Search</button></form>
    <small class="muted" style="display:block;margin-bottom:6px">Pick an app: its sign-in opens in a new tab. When you are done there, press ↻ Refresh. Agents can also send you these links in chat.</small>
    ${list}</dialog>`;
}
// the ☰ menu → Connectors: everything an agent's tools work through, in one place. Palverse's own (Email, Airtable, Supabase,
// Buffer, the Telegram channel) connect with their forms (connPopup); the rest are apps of the workspace's Composio account
// (api-py/composio.py CATALOG), connected with Composio's sign-in. An agent uses Composio apps with its Composio tool.
async function loadConnectors() {
  st.ctr = {...(st.ctr?.groups ? st.ctr : {}), loading: true}; render();  // the list stays, marked Updating…, until the new one is here
  try {
    const [c, conn] = await Promise.all([api('GET', P() + '/connections/composio/catalog'), st.wire?.brain && 'tools' in (st.meta || {}) ? api('GET', P() + '/connections') : null]);
    if (conn) st.conn = conn;
    st.ctr = {groups: c.groups, composio: c.composio, connect: c.connect || null};
  } catch (e) { st.ctr = {error: e.message}; }
  await autoPick();
}
async function autoPick() {  // Tools: an app connected from here is ticked for this agent and saved (Connect from Tools = this agent uses it)
  if (st.section !== 'tools' || !st.picks?.size || !st.ctr?.groups) return;
  const live = st.ctr.groups.flatMap(g => g.apps).filter(a => a.slug && st.picks.has(a.slug) && a.status === 'ACTIVE').map(a => a.slug);
  if (!live.length) return;
  live.forEach(x => st.picks.delete(x));
  const apps = [...new Set([...appsSaved(), ...live])];
  st.wire = await api('PUT', P() + '/tools', {tools: st.wire?.brain?.tools || [], apps});
  if (st.appsDraft) st.appsDraft = [...new Set([...st.appsDraft, ...live])];
  st.note = 'Connected and ticked for ' + staffLabel() + '.';
}
const AI_PROV = [['openai', 'OpenAI'], ['gemini', 'Google Gemini'], ['elevenlabs', 'ElevenLabs']];  // the workspace's AI keys (api-py/tool_accounts.py LLM_PROV)
function aiGroup() {  // Connectors → AI: one tile per provider; Connect asks for its API key, ✕ removes it (Images, Video Maker and Speech use them)
  if (window.PV_EDITION === 'self' || !(st.meta?.brains || []).some(b => b.allowed)) return '';  // nothing uses these keys in the self-hosted edition
  const keys = st.meta.llm || [], dis = st.busy ? ' disabled' : '';
  const tile = ([id, label]) => {
    const k = keys.filter(x => x.provider === id), one = k[0];
    const act = one && st.confirm === 'llm:' + one.id ? `<button class="bad" data-llm-del-yes="${esc(one.id)}">Disconnect</button><button data-confirm-no>Keep</button>`
      : one ? `<span class="tag on" title="${esc(k.map(x => x.name + ' ' + x.hint + (x.used_by.length ? ' · used by ' + x.used_by.join(', ') : '')).join('\n'))}">${esc(one.hint)}${k.length > 1 ? ' +' + (k.length - 1) : ''}</span><button data-llm-add="${id}" title="Add another key"${dis}>＋</button><button data-llm-del="${esc(one.id)}" title="Remove this key"${dis}>✕</button>`
      : `<button data-llm-add="${id}"${dis}>Connect</button>`;
    return `<div class="ctr${one ? ' on' : ''}" title="Your own ${esc(label)} API key, billed by ${esc(label)}"><span class="nl">🔑</span><b>${esc(label)}</b>${act}</div>`;
  };
  return `<span class="sec">AI</span><div class="ctrs">${AI_PROV.map(tile).join('')}</div>`;
}
function ctrTile(a) {  // one app of the Connectors catalog: its state and Connect / Disconnect (Connectors, and the agent's Tools)
  const c = st.ctr || {}, dis = st.busy ? ' disabled' : '', tools = st.conn?.tools || {}, offYes = id => st.confirm === 'conn:' + id;
    const logo = a.logo ? `<img src="${esc(a.logo)}" alt="" width="22" height="22" loading="lazy" referrerpolicy="no-referrer">` : `<span class="nl">${a.builtin ? '🔌' : '🧩'}</span>`;
    let act, on = false;
    if (a.builtin === 'telegram') { on = !!st.wire?.channel?.type; act = on ? '<span class="tag on">Channel</span>' : '<button data-sw-back title="Connect the agent\'s Telegram bot (Channel)">Set up</button>'; }
    else if (a.builtin) {
      const t = tools[a.builtin] || {}; on = t.state === 'connected';
      act = offYes(a.builtin) ? `<button class="bad" data-conn-off-yes="${esc(a.builtin)}">Disconnect</button><button data-confirm-no>Keep</button>`
        : on ? `<span class="tag on">Connected</span>${t.settings ? `<button data-conn-open="${esc(a.builtin)}:settings"${dis}>Settings</button>` : ''}<button data-conn-open="${esc(a.builtin)}" title="Change"${dis}>✎</button><button data-conn-off="${esc(a.builtin)}" title="Disconnect"${dis}>✕</button>`
        : tools[a.builtin] ? `<button class="ok" data-conn-open="${esc(a.builtin)}"${dis}>Connect</button>` : '<span class="tag off">Needs a brain</span>';
    } else if (!c.composio) act = c.connect?.signed_in ? '<span class="tag on" title="Through your Composio sign-in: its state shows in Composio">Via sign-in</span>' : '<span class="tag off" title="Sign in with Composio above">Composio</span>';
    else if (!a.slug) act = '<span class="tag off" title="Composio does not offer this app">Unavailable</span>';
    else {
      on = a.status === 'ACTIVE';
      act = st.confirm === 'cmp:' + a.account ? `<button class="bad" data-cmp-del-yes="${esc(a.account)}"${dis}>Disconnect</button><button data-confirm-no>Keep</button>`
        : on ? `<span class="tag on">Connected</span><button data-cmp-del="${esc(a.account)}" title="Disconnect"${dis}>✕</button>`
        : `<button data-cmp-link="${esc(a.slug)}"${dis}>${a.status === 'INITIATED' ? 'Finish sign-in' : 'Connect'}</button>`;
    }
    return `<div class="ctr${on ? ' on' : ''}" title="${a.builtin ? 'Built into Palverse' : 'Through your Composio account'}">${logo}<b>${esc(a.name)}</b>${act}</div>`;
  }
function connectorsBox() {
  const c = st.ctr || {loading: true}, dis = st.busy ? ' disabled' : '', tools = st.conn?.tools || {};
  if (c.loading && !c.groups) return '<div class="box"><p class="muted">Loading…</p></div>';
  if (c.error) return `<div class="box"><p class="error" role="alert">${esc(c.error)}</p><button data-ctr-refresh>Retry</button></div>`;
  const cmp = tools.composio || {}, cn = c.connect;
  const signed = cn && cn.signed_in;
  const signin = signed ? `<div class="conn"><div class="row"><b class="grow">🧩 Signed in with Composio</b><span class="tag on">Connected</span><button data-cmp-signout${dis}>Sign out</button></div>
      <small class="muted">Your agents use the apps in your own Composio account (switch it on per agent in its Tools). Connect more apps at <a href="https://app.composio.dev" target="_blank" rel="noopener noreferrer">composio.dev</a>, or ask your agent to connect one.</small></div>`
    : `<div class="conn"><div class="row"><b class="grow">🧩 Composio</b><button class="ok" data-cmp-signin${dis}>Sign in with Composio</button></div>
      <small class="muted">One sign-in gives your agents the apps in your Composio account (Gmail, Slack, Notion, GitHub…). A free account is made when you sign in.${cn && cn.error ? ` <span class="bad">${esc(cn.error)}</span>` : ''}</small></div>`;
  const head0 = c.composio
    ? `<div class="conn"><div class="row"><b class="grow">🧩 Composio account</b><span class="tag on">Connected</span><button data-cmp-open${dis}>All apps</button><button data-conn-open="composio"${dis}>Change key</button><button data-conn-off="composio"${dis}>Disconnect</button></div>
        <small class="muted">${esc(cmp.detail || 'The apps below connect through it, shared by your agents that have the Composio tool.')}</small></div>`
    : `<details class="adv"><summary>Advanced: use a Composio API key instead</summary><div class="conn"><div class="row"><b class="grow">🔑 Composio API key</b><span class="tag off">Not set</span><button data-conn-open="composio"${dis}>Add key</button></div>
        <small class="muted">With a project API key from composio.dev, Palverse connects each app here, shows which are connected, and lets you choose the apps per agent.</small></div></details>`;
  const head = signin + head0;
  return `<div class="box"><div class="row"><b class="ttl grow">Connectors</b>${c.loading ? '<small class="muted" role="status">Updating…</small>' : ''}<button data-ctr-refresh${dis}>↻ Refresh</button></div>
    <small class="muted" style="display:block;margin:4px 0 8px">Connect the accounts your agents can use. 🔌 Built into Palverse; 🧩 through your Composio account (a sign-in opens in a new tab: press ↻ Refresh when you are done). Which agent uses which app: Agent Settings → the agent → Tools.</small>
    ${head}${aiGroup()}${!c.composio && signed ? '<p class="muted">The apps below are reached through your Composio sign-in. Their state shows in Composio.</p>' : ''}${c.groups.map(g => `<span class="sec">${esc(g.group)}</span><div class="ctrs">${g.apps.map(ctrTile).join('')}</div>`).join('')}</div>`;
}
async function loadCmp(apps = true, list = true) {
  const C = P() + '/connections/composio';
  const [a, l] = await Promise.all([apps ? api('GET', C + '/apps') : null, list ? api('POST', C + '/toolkits', {q: st.cmp.q || ''}) : null]);
  if (!st.cmp) return;
  if (a) st.cmp.apps = a.apps; if (l) st.cmp.list = l.toolkits;
}
// The workspace's API keys that Images and Video Maker work with (they are not brains).
function aiKeysBox() {
  if (!(st.meta?.brains || []).some(b => b.allowed)) return '';
  const keys = (st.meta.llm || []).map(k => `<div class="chat" style="flex-wrap:wrap"><span class="grow"><b>${esc(k.name)}</b><br><small>${esc(k.label)} ${esc(k.hint)}${k.used_by.length ? ' · used by ' + esc(k.used_by.join(', ')) : ''}</small></span>
    ${st.confirm === 'llm:' + k.id ? `<button class="bad" data-llm-del-yes="${esc(k.id)}">Delete key</button><button data-confirm-no>Keep</button>` : `<button data-llm-del="${esc(k.id)}">Delete</button>`}</div>`).join('');
  return `<div class="box" data-ai-keys><div class="row"><b class="ttl grow">AI keys</b><button data-llm-add>＋ Add AI key</button></div>
    <small class="muted" style="display:block;margin-top:6px">OpenAI, Gemini or ElevenLabs API keys for Images and Video Maker, shared by the workspace. ElevenLabs keys are for Images only.</small>
    ${keys || '<p class="muted">No AI keys added.</p>'}</div>`;
}
function connectionsBox() {
  if (!st.wire?.brain || !('tools' in (st.meta || {}))) return aiKeysBox();
  if (!st.conn) return '<div class="box"><p class="muted">Loading…</p></div>';
  const gone = window.PV_EDITION === 'self' ? ['drive', 'images', 'video-maker', 'speech', 'remote-chrome'] : [];  // not in the self-hosted edition
  const rows = CONN_TOOLS.filter(([id]) => st.conn.tools[id] && !gone.includes(id)).map(([id, label]) => {
    const c = st.conn.tools[id], own = c.state === 'connected', canOn = c.state !== 'soon' && c.connect !== false && !(id === 'email' && c.state === 'palverse');  // connect:false = nothing to connect (Chrome)
    const btns = st.confirm === 'conn:' + id ? `<button class="bad" data-conn-off-yes="${esc(id)}">Disconnect</button><button data-confirm-no>Keep</button>`
      : (c.settings ? `<button data-conn-open="${esc(id)}:settings">Settings</button>` : '')
        + (id === 'drive' && own ? `<button data-sheet-log>Changes</button>` : '')
        + (id === 'composio' && own ? `<button data-cmp-open>Apps</button>` : '')
        + (own ? `<button data-conn-open="${esc(id)}">Change</button><button data-conn-off="${esc(id)}">Disconnect</button>` : canOn ? `<button class="ok" data-conn-open="${esc(id)}">Connect</button>` : '');
    return `<div class="conn"><div class="row"><b class="grow">${label}</b>${connTag(c)}${btns}</div>
      <small class="muted">${esc(c.detail)}</small></div>`;
  }).join('');
  return `<div class="box"><small class="muted" style="display:block;margin-bottom:6px">The accounts ${esc(staffLabel())}'s tools work through. Email is ${esc(staffLabel())}'s own; the others are shared by the workspace.</small>${rows}</div>${aiKeysBox()}`;
}
const BUILTIN_SKILL = {email: 'email', airtable: 'airtable', supabase: 'supabase', buffer: 'buffer'};  // Connectors' built-in apps = these skills
const appsSaved = () => {  // the agent's Composio apps; none saved yet = every app (as before the choice existed), when it has Composio
  const b = st.wire?.brain || {};
  if (Array.isArray(b.apps)) return b.apps;
  return (b.tools || []).includes('composio') ? (st.ctr?.groups || []).flatMap(g => g.apps).filter(a => !a.builtin && a.slug).map(a => a.slug) : [];
};
function appStatus(a) {  // Tools: connected, or a Connect button (Connectors manages the rest: change, disconnect)
  const c = st.ctr || {}, dis = st.busy ? ' disabled' : '';
  if (a.builtin) { const t = st.conn?.tools?.[a.builtin]; if (!t) return '';
    return t.state === 'connected' ? '<span class="tag on">Connected</span>' : `<button class="ico" data-conn-open="${esc(a.builtin)}"${dis}><span>🔌</span><small>Connect</small></button>`; }
  if (!c.composio) return c.connect?.signed_in ? '<span class="tag on" title="Through your Composio sign-in">Via sign-in</span>'
    : `<button class="ico" data-cmp-signin${dis} title="Apps like this connect through Composio"><span>🧩</span><small>Sign in with Composio</small></button>`;
  if (!a.slug) return '<span class="tag off" title="Composio does not offer this app">Unavailable</span>';
  return a.status === 'ACTIVE' ? '<span class="tag on">Connected</span>' : `<button class="ico" data-cmp-link="${esc(a.slug)}"${dis}><span>🧩</span><small>${a.status === 'INITIATED' ? 'Finish sign-in' : 'Connect'}</small></button>`;
}
function agentToolsBox() {
  // Tools belong to this agent (staff), not to the brain: another agent on the same brain can have different ones.
  const brain = st.wire?.brain;
  if (!sessionBrain(brain) || !('tools' in (st.meta || {}))) return '';  // the platform owner only (meta.tools)
  // Permissions (code-defined, e.g. Shell) and skills (folders deployed to the agent host from the repo's skills/), from the agent host's catalog.
  const cat = st.meta?.tools, saved = brain.tools || [], on = st.toolsDraft || saved;
  if (!cat) return `<div class="box"><small>The agent host is unreachable, so its skills cannot be listed right now.${on.length ? ` Current: ${esc(on.join(', '))}.` : ''}</small></div>`;
  const always = (st.meta?.staff || []).find(a => a.staff === st.staff)?.always_on || [];  // e.g. the boss's browser (self-hosted)
  const box = (x, extra = '') => {
    const fixed = always.includes(x.id), off = fixed || st.busy || (x.available === false && !saved.includes(x.id));
    return `<div class="trow"><label title="${esc(x.description || x.help || '')}"><input style="width:auto" type="checkbox" name="agentTool" value="${esc(x.id)}"${fixed || on.includes(x.id) ? ' checked' : ''}${off ? ' disabled' : ''}>
      ${esc(x.label)}${x.risk === 'high' ? ' ⚠️' : ''} <small class="muted">${esc(x.summary || '')}${extra}${fixed ? ' · always on for the boss' : ''}</small></label>${toolStatus(x.id)}</div>`;
  };
  // One checklist: Connectors' apps (built-in ones are their skills, the others Composio apps) and the other skills, by group.
  const apps = st.appsDraft || appsSaved(), dis = st.busy ? ' disabled' : '';
  const logo = a => a.logo ? `<img src="${esc(a.logo)}" alt="" width="18" height="18" loading="lazy" referrerpolicy="no-referrer" style="vertical-align:-4px">` : `<span aria-hidden="true">${a.builtin ? '🔌' : '🧩'}</span>`;
  const skillById = Object.fromEntries((cat.skills || []).map(x => [x.id, x]));
  const appRow = a => {
    if (a.builtin === 'telegram') return '';  // a channel, set up on the agent itself
    if (a.builtin) { const x = skillById[BUILTIN_SKILL[a.builtin]]; if (!x) return '';
      const fixed = always.includes(x.id);
      return `<div class="trow"><label title="${esc(x.summary || '')}"><input style="width:auto" type="checkbox" name="agentTool" value="${esc(x.id)}"${fixed || on.includes(x.id) ? ' checked' : ''}${fixed || st.busy ? ' disabled' : ''}> ${logo(a)} ${esc(a.name)} <small class="muted">${esc(x.summary || '')}</small></label><div class="tstat">${appStatus(a)}</div></div>`; }
    const noKey = !st.ctr?.composio;  // per-app ticks need the Composio API key; with the sign-in, the Composio apps tick above covers them
    return `<div class="trow"><label${noKey ? ' title="Choosing apps one by one needs a Composio API key (Connectors → Advanced)"' : ''}><input style="width:auto" type="checkbox" name="agentApp" value="${esc(a.slug || '')}"${a.slug && apps.includes(a.slug) && !noKey ? ' checked' : ''}${!a.slug || st.busy || noKey ? ' disabled' : ''}> ${logo(a)} ${esc(a.name)}</label><div class="tstat">${appStatus(a)}</div></div>`;
  };
  const used = new Set(['composio', ...Object.values(BUILTIN_SKILL)]);  // shown as apps, or implied by them
  const appGroups = (st.ctr?.groups || []).map(g => [g.group, g.apps.filter(a => a.builtin !== 'telegram' && (!a.builtin || skillById[BUILTIN_SKILL[a.builtin]]))]);
  const skillGroups = byGroup((cat.skills || []).filter(x => !used.has(x.id)));
  const names = [...new Set([...appGroups.map(([g]) => g), ...skillGroups.map(([g]) => g)])];
  const cur = names.includes(st.toolGroup) ? st.toolGroup : '', q = st.toolQuery || '';
  const missing = on.filter(id => ![...(cat.permissions || []), ...(cat.skills || [])].some(x => x.id === id));
  const hit = x => matches(q, x.label, x.summary, x.description, x.help, x.id);
  const perms = !cur ? (cat.permissions || []).filter(hit) : [];
  const cn = st.ctr?.connect, cnOn = cn?.signed_in ? (st.connectDraft ?? (st.wire?.brain?.mcp || []).includes(cn.id)) : false;
  const cnRow = cn?.signed_in && (!cur || cur === names[0]) && matches(q, 'Composio apps sign-in') ? `<small class="muted tgh">Composio</small><div class="trow"><label><input style="width:auto" type="checkbox" name="agentConnect"${cnOn ? ' checked' : ''}${st.busy ? ' disabled' : ''}> 🧩 Composio apps <small class="muted">every app in your Composio account (Sign in with Composio)</small></label><div class="tstat"><span class="tag on">Signed in</span></div></div>` : '';
  const rows = cnRow + names.filter(g => !cur || g === cur).map(g => {
    const al = ((appGroups.find(([n]) => n === g) || [])[1] || []).filter(a => matches(q, a.name, g)).map(appRow).filter(Boolean);
    const sl = ((skillGroups.find(([n]) => n === g) || [])[1] || []).filter(hit).map(x => box(x, x.available === false && !x.needs ? ' · not installed on the agent host' : ''));
    return al.length || sl.length ? `<small class="muted tgh">${esc(g)}</small>${al.join('')}${sl.join('')}` : '';
  }).join('');
  const loading = !st.ctr || (st.ctr.loading && !st.ctr.groups) ? '<small class="muted" style="display:block;margin-top:8px">Loading apps…</small>' : st.ctr.error ? `<small class="error" style="display:block;margin-top:8px">${esc(st.ctr.error)}</small>` : '';
  return `<div class="box tbox"><small class="muted" style="display:block">What ${esc(staffLabel())} uses. Saved on this agent only; its conversations are told what changed. Connect, change or disconnect accounts in the ☰ menu → Connectors.</small>
    ${filterBarHTML(names, cur, q, 'tool', esc)}
    <div class="tlist">${perms.length ? `<small class="muted tgh">Permissions</small>${perms.map(p => box(p)).join('')}${perms.filter(p => p.help).map(p => `<small style="display:block">${esc(p.help)}</small>`).join('')}` : ''}
    ${rows || (perms.length || loading ? '' : '<small class="muted">No tools match this filter.</small>')}${loading}
    ${missing.length ? `<small class="bad">No longer on the agent host: ${esc(missing.join(', '))}. Deploy skills/ again or untick them.</small>` : ''}</div>
    ${toolsSaveRow(saved)}</div>`;
}
function toolsSaveRow(saved) {  // the skills and the apps save together
  const cn = st.ctr?.connect, cnSaved = !!(cn && (st.wire?.brain?.mcp || []).includes(cn.id));
  const dirty = (st.toolsDraft && !same(st.toolsDraft, saved)) || (st.appsDraft && !same([...st.appsDraft].sort(), [...appsSaved()].sort())) || (st.connectDraft != null && st.connectDraft !== cnSaved);
  return `<div class="row" style="margin-top:10px"><button class="ok" data-save-tools${dirty && !st.busy ? '' : ' disabled'}>Save</button>
    ${dirty ? '<small class="unsaved">Unsaved changes. Back discards them.</small>' : ''}</div>`;
}
function credentialField(auth) {
  if (!authLabels[auth] || auth === 'login') return '';
  const attrs = `name="${auth === 'token' ? 'brainToken' : 'credential'}" autocomplete="off" spellcheck="false" required`;
  const control = auth === 'credentials_file' ? `<textarea ${attrs} rows="3" maxlength="16000"></textarea>`
    : `<input ${attrs} type="password" maxlength="${auth === 'token' ? 1024 : 4096}">`;
  return `<label><small>${authLabels[auth]}</small>${control}</label>`;
}
async function verifyInstance(id, connection) {
  try {
    await api('POST', '/_/brain-pool/' + encodeURIComponent(id) + '/verify', connection);
  } finally {
    await load();
  }
  st.reconnectAuth = '';
}
function connectionForm(instance) {
  // The saved connection: its status, Verify (checks it as saved) and Reconnect (a new sign-in or credential, the same fields as
  // Add brain). After a failed check the brain can also be removed.
  const device = st.browserLogin, dis = st.busy ? ' disabled' : '';
  const signingIn = device && ['starting', 'waiting'].includes(device.status);
  const claude = instance.type === 'claude_code', signIn = `Sign in with ${claude ? 'Claude' : 'ChatGPT'}`;
  const claudeLink = claude && /^https:\/\/claude\.(ai\/oauth\/authorize\?|com\/)/.test(device?.url || '');  // newer Claude Code: claude.com/cai/oauth/...
  const form = inner => `<form data-verify-instance="${esc(instance.id)}">${inner}</form>`;
  if (signingIn) return form(claudeLink ? `<p><a href="${esc(device.url)}" target="_blank" rel="noopener noreferrer">Open Claude sign-in ↗</a></p>
      <label><small>Paste the code shown by Claude after you sign in</small><input name="loginCode" type="password" autocomplete="off" maxlength="2048" required></label>
      <button class="ok"${dis}>Finish sign-in</button>` : device.code ? `<p>Open the sign-in page and enter this one-time code.</p>
      <p class="row"><a href="https://auth.openai.com/codex/device" target="_blank" rel="noopener noreferrer">Open OpenAI sign-in ↗</a><code class="code">${esc(device.code)}</code><button type="button" data-hook-copy="${esc(device.code)}" data-copy-icon title="Copy the code" aria-label="Copy the code">📋</button></p>
      <small>Waiting for you to finish signing in…</small>` : '<p>Requesting a sign-in code…</p>');
  if (st.reconnectAuth) {  // Reconnect: what Add brain asks for (authentication and credential); the name and model stay (Edit)
    const auth = st.reconnectAuth;
    return form(`${canKeys() && !keyOnly(instance.type) ? `<label><small>Authentication</small><select name="reconnectAuth">${authOptions(instance.type, auth)}</select></label>` : ''}
      ${credentialField(auth)}
      ${auth === 'login' ? `<small class="muted" style="display:block;margin-bottom:8px">Next, you sign in with ${claude ? 'Claude' : 'ChatGPT'} in your browser.</small>` : ''}
      <div class="row">${auth === 'login' ? `<button type="button" class="ok" data-browser-login${dis}>${signIn}</button>` : `<button class="ok"${dis}>Reconnect and verify</button>`}
      <button type="button" data-reconnect-cancel${dis}>Cancel</button></div>`);
  }
  const failed = instance.status === 'failed', why = noDelete(instance);
  const remove = !failed ? '' : why ? offBtn('Remove', why, 'bad') : `<button type="button" class="bad" data-pool-delete="${esc(instance.id)}"${dis}>Remove</button>`;
  return form(`${failed && instance.last_error ? `<p class="error">Last error: ${esc(instance.last_error)}</p>` : ''}
    <div class="row"><button formnovalidate${dis}>Verify</button><button type="button" data-reconnect${dis}>Reconnect</button>${remove}
    ${instance.verified_at ? `<small>Last verified ${esc(ago(instance.verified_at))}</small>` : ''}</div>`);
}
async function updateBrowserLogin(id, method = 'GET', body) {
  const current = st;
  const result = await api(method, '/_/brain-pool/' + encodeURIComponent(id) + '/browser-login', body);
  if (st !== current || st.poolPanel !== id || root.style.display === 'none') return;
  const changed = result.status !== st.browserLogin?.status || result.url !== st.browserLogin?.url || result.code !== st.browserLogin?.code;
  st.browserLogin = result;
  if (result.status === 'connected') {
    await verifyInstance(id, {});
    st.note = 'Sign-in verified.';
  } else if (result.status === 'failed') {
    throw Error(result.error);
  } else {
    setTimeout(() => {
      if (st === current && st.poolPanel === id && st.browserLogin === result && root.style.display !== 'none') {
        updateBrowserLogin(id).catch(e => {
          if (st !== current || st.poolPanel !== id) return;
          st.browserLogin = null; st.error = e.message; render();
        });
      }
    }, 2500);
  }
  if (method === 'GET' && changed) render();
}
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
function saveRow(kind, saved) {  // Tools and MCP: ticks change a draft; Save stores them all at once
  const draft = st[kind + 'Draft'], dirty = draft && !same(draft, saved);
  return `<div class="row" style="margin-top:10px"><button class="ok" data-save-${kind}${dirty && !st.busy ? '' : ' disabled'}>Save</button>
    ${dirty ? '<small class="unsaved">Unsaved changes. Back discards them.</small>' : ''}</div>`;
}
function poolBox() {
  const providers = (st.meta?.brains || []).filter(b => b.allowed);
  if (!providers.length) return '';
  // shared_from: a brain another workspace of the same person shared here (usable, managed there); shared_with: where this one is shared
  const pool = st.meta.pool || [];
  // ↑ ↓: the Brain Pool's order, which auto-rotate follows (the next working brain after a failed one)
  const moves = (b, i) => pool.length < 2 ? '' : `<span class="row" style="gap:2px"><button data-pool-move="${esc(b.id)}" data-dir="-1" title="Move up" aria-label="Move ${esc(b.name)} up"${i === 0 || st.busy ? ' disabled' : ''}>↑</button><button data-pool-move="${esc(b.id)}" data-dir="1" title="Move down" aria-label="Move ${esc(b.name)} down"${i === pool.length - 1 || st.busy ? ' disabled' : ''}>↓</button></span>`;
  // Each brain: its name and status, then where it runs, who it is shared with or its last error, then its buttons
  const entry = (b, i, notes, actions) => `<div class="chat" style="display:block">
    <div class="row"><b class="grow">${brainIcon(b)} ${esc(b.name)}</b>${brainStatus(b)}</div>
    ${notes.filter(Boolean).map(n => `<small style="display:block;margin-top:4px">${n}</small>`).join('')}
    <div class="row" style="margin-top:8px">${moves(b, i)}<span class="row" style="margin-left:auto;justify-content:flex-end">${actions}</span></div></div>`;
  const entries = pool.map((b, i) => b.shared_from
    ? entry(b, i, [`Shared from ${esc(b.shared_from)} · managed there`], `${offBtn('Edit', noEdit(b))}${offBtn('Delete', noDelete(b))}`)
    : entry(b, i, [b.local ? `Runs on ${esc(b.computer || 'a paired computer')}` : '', b.shared_with?.length ? `Shared with ${esc(b.shared_with.map(w => w.name).join(', '))}` : '',
        b.status === 'failed' && b.last_error ? `<span class="err">Last error: ${esc(b.last_error)}</span>` : ''],
      `${noEdit(b) ? offBtn('Edit', noEdit(b)) : `<button data-pool-edit="${esc(b.id)}">Edit</button>`}
      <button data-pool-open="${esc(b.id)}">Connection</button>
      ${!b.local && (st.myWs?.length || b.shared_with?.length) ? `<button data-pool-share="${esc(b.id)}" title="Use this brain in your other workspaces">Share</button>` : ''}
      ${noDelete(b) ? offBtn('Delete', noDelete(b)) : `<button data-pool-delete="${esc(b.id)}">Delete</button>`}`)).join('');
  return `<div class="box"><div class="row"><small class="muted grow">All brains of this workspace. Add one once with your own Claude or Codex sign-in, then give it to your agents.</small><button data-pool-open="add">＋ Add</button></div>
    ${pool.length ? `<div class="row"><label class="grow" style="display:flex;gap:10px;align-items:flex-start;cursor:pointer"><input type="checkbox" name="poolRotate" style="width:auto;flex:none;margin:3px 0 0"${st.meta.rotation?.enabled ? ' checked' : ''}${st.busy ? ' disabled' : ''}>
      <span><b>Auto-rotate</b><small class="muted" style="display:block">When a brain is marked Connection failed, its agents move to the next working brain in this order.</small></span></label></div>` : ''}
    ${entries || '<p class="muted">No brains added.</p>'}</div>`;
}

const staffLabel = () => st.meta?.staff?.find(x => x.staff === st.staff)?.name || 'this agent';
// A brain just added (and now working): assign it to the agent being set up, or carry on without assigning.
const needsHost = b => b.type !== 'api' && st.meta.agent_host === false;  // sign-in brains run on the agent host
function assignOffer(instance) {
  if (st.offerAssign !== instance.id || instance.status !== 'working' || st.wire?.brain?.id === instance.id) return '';
  if (!st.staff) return `<div class="note" role="status">${esc(instance.name)} is ready. Give it to every agent that has no brain yet?</div>
    <div class="row" style="margin-top:8px"><button class="ok" data-assign-all="${esc(instance.id)}"${st.busy ? ' disabled' : ''}>Give it to all agents</button>
    <button data-pool-continue${st.busy ? ' disabled' : ''}>Continue</button></div>`;
  const who = esc(staffLabel());
  return `<div class="note" role="status">${esc(instance.name)} is ready. Assign it to ${who} now?</div>
    <div class="row" style="margin-top:8px"><button class="ok" data-assign-brain="${esc(instance.id)}"${st.busy ? ' disabled' : ''}>Assign to ${who}</button>
    <button data-assign-all="${esc(instance.id)}"${st.busy ? ' disabled' : ''}>Give it to all agents</button>
    <button data-pool-continue${st.busy ? ' disabled' : ''}>Continue</button></div>`;
}
function apiBrainFields(def) {  // Direct API: the workspace's own OpenAI / Anthropic key; runs as Claude Code / Codex on the agent host (chat only without one)
  const prov = def.providers.find(p => p.id === st.apiProvider) || def.providers[0];
  return `<label><small>AI service</small><select name="apiProvider">${def.providers.map(p => `<option value="${esc(p.id)}"${p.id === prov.id ? ' selected' : ''}>${esc(p.label)}</option>`).join('')}</select></label>
    <label><small>API key</small><input name="brainToken" type="password" autocomplete="off" required placeholder="Paste the key"></label>
    <label><small>Model</small><select name="model">${prov.models.map((m, i) => `<option value="${esc(m)}"${(st.model || prov.models[0]) === m ? ' selected' : ''}>${esc(m)}${i === 0 ? ' (default)' : ''}</option>`).join('')}</select></label>
    <small class="muted" style="display:block;margin-bottom:8px">${esc(def.help)} Get a key: <a href="${esc(prov.key_url)}" target="_blank" rel="noopener noreferrer">${esc(prov.label)}</a>. Usage is billed to your own account.</small>`;
}
function poolPopup() {
  if (!st.poolPanel) return '';
  const providers = st.meta.brains.filter(b => b.allowed);
  const def = providers.find(b => b.type === st.brType), models = def?.models || [];
  const model = def?.model_groups ? `<label><small>Model</small>${modelSelect(def, st.model)}</label>`
    : models.length ? `<label><small>Model</small><select name="model"><option value="">Default</option>${models.map(m => `<option value="${esc(m)}"${st.model === m ? ' selected' : ''}>${esc(m)}</option>`).join('')}</select></label>` : '';
  const instance = st.meta.pool.find(b => b.id === st.poolPanel);
  let heading = 'Add brain', content;
  if (st.poolPanel === 'addllm') {
    const pv = st.llmProv || '', pl = (AI_PROV.find(([k]) => k === pv) || [, ''])[1];
    heading = pl ? 'Connect ' + pl : 'Add AI key';
    content = `<form data-llm-form><label><small>Name</small><input name="name" maxlength="80" placeholder="e.g. OpenAI · marketing" value="${esc(pl)}" required></label>
      <label><small>Provider</small><select name="provider">${AI_PROV.map(([k, l]) => `<option value="${k}"${k === pv ? ' selected' : ''}>${esc(l)}${k === 'elevenlabs' ? ' (pictures)' : ''}</option>`).join('')}</select></label>
      <label><small>API key</small><input name="key" type="password" autocomplete="off" required></label>
      <small class="muted" style="display:block">Get one at <a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener">OpenAI</a> or <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>. Usage is billed by that provider. ElevenLabs keys make pictures only: they need a Pro plan and the key's “Image &amp; Video” permission.</small>
      <button class="ok" style="margin-top:8px"${st.busy ? ' disabled' : ''}>Add and check</button></form>`;
  } else if (instance) {
    heading = instance.name;
    const id = esc(instance.id), count = instance.assigned_count || 0, users = brainUsers(instance);
    if (st.confirm === 'edit') {  // only the name and the model; sign-in and test are under Connection
      content = `<form data-edit-brain="${id}"><label><small>Name</small><input name="name" value="${esc(instance.name)}" maxlength="80" required></label>
        <label><small>Model</small>${modelSelect(brainDef(instance.type), instance.model || '')}</label>
        ${count > 1 ? `<small class="muted" style="display:block">Used by ${count} agents: the change applies to all of them.</small>` : ''}
        <div class="row" style="margin-top:12px"><button class="ok"${st.busy ? ' disabled' : ''}>Save</button><button type="button" data-pool-close>Cancel</button></div></form>`;
    } else if (st.confirm === 'share') {
      const on = new Set((instance.shared_with || []).map(w => w.id));
      const ws = [...(st.myWs || []), ...(instance.shared_with || []).filter(w => !(st.myWs || []).some(x => x.id === w.id))];
      content = `<p>Use this brain (its sign-in) in your other workspaces too. Their owners and admins can give it to their agents; only this workspace can change or delete it.</p>
        ${ws.length ? ws.map(w => `<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="shareWs" value="${esc(w.id)}" style="width:auto"${on.has(w.id) ? ' checked' : ''}>${esc(w.name)}</label>`).join('')
          : '<p class="muted">You are not an owner or admin of any other workspace.</p>'}
        <small class="muted" style="display:block">Unticking a workspace takes the brain away from its agents there.</small>
        <button class="ok" style="margin-top:8px" data-share-save="${id}"${st.busy || !ws.length ? ' disabled' : ''}>Save sharing</button>`;
    } else if (st.confirm === 'delete') {
      const why = noDelete(instance);  // the button is off then; it can still change while this popup is open
      // in use: name every agent that loses it (with its workspace when elsewhere); deleting detaches them first
      const used = instance.used_by || [], more = Math.max(0, count - used.length);
      const list = used.length || more ? `<p>${count} agent${count === 1 ? ' uses' : 's use'} this brain and will be left without one:</p>
        <ul style="margin:0 0 10px;padding-left:20px;max-height:220px;overflow:auto">${used.map(u => `<li>${esc(u.name)}${u.workspace ? ` <small class="muted">· ${esc(u.workspace)}</small>` : ''}</li>`).join('')}
        ${more ? `<li class="muted">${more} more agent${more === 1 ? '' : 's'} in other workspaces</li>` : ''}</ul>
        <small class="muted" style="display:block;margin-bottom:10px">They stop replying until you give them another brain.</small>` : '';
      content = why ? `<p>${esc(why)}</p>` : `${list}<p>Delete this brain${count ? '' : ' from the workspace'}? Its saved sign-in is removed too. This cannot be undone.</p><button class="bad" data-delete-instance="${id}"${st.busy ? ' disabled' : ''}>${count ? `Detach from ${count} agent${count === 1 ? '' : 's'} and delete` : 'Delete brain'}</button><button type="button" data-pool-close${st.busy ? ' disabled' : ''}>Cancel</button>`;
    } else {
      const offer = assignOffer(instance);
      if (offer) return `<dialog class="pool-dialog box" aria-label="Assign brain">
        ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${offer}</dialog>`;
      content = instance.shared_from ? `<p>Shared from ${esc(instance.shared_from)}. Its name and sign-in are managed there.</p>`
        : instance.local
        ? `<p>${esc(st.meta.brains.find(p => p.type === instance.type)?.label)} runs on ${esc(instance.computer || 'a paired computer')}. Manage its name, model and sign-in in Palverse Agent there.</p>`
        : `<p>${esc(providers.find(p => p.type === instance.type)?.label)} · ${esc(instance.type === 'codex' && instance.auth === 'login' ? 'ChatGPT sign-in' : !canKeys() && instance.auth === 'credentials_file' ? authLabels.login : authLabels[instance.auth] || 'Legacy connection')}</p>
        <p><small>Model</small> ${esc(modelName(instance.model))} · ${count} assigned agent${count === 1 ? '' : 's'}${users.here.length ? ': ' + esc(users.here.join(', ')) : ''}</p>
        ${connectionForm(instance)}`;
    }
  } else {
    content = `
    <form data-pool><label><small>Name</small><input name="brainName" value="${esc(st.brainName)}" maxlength="80" required></label>
    <label><small>Provider</small><select name="brType" required><option value="">Choose…</option>
    ${providers.map(b => { const off = needsHost(b); return `<option value="${esc(b.type)}"${b.type === st.brType ? ' selected' : ''}${off ? ' disabled' : ''}>${esc(b.label)}${off ? ' (needs the agent host)' : ''}</option>`; }).join('')}</select></label>
    ${!st.meta.agent_host && st.meta.agent_host !== undefined ? '<small class="muted" style="display:block;margin-bottom:8px">Claude Code, Codex and Fireworks run on the agent host, which this Palverse does not have yet (docs/self-hosting.md). AI API (direct) works now; you can switch later.</small>' : ''}
    ${def?.providers ? apiBrainFields(def) : def ? `${canKeys() || keyOnly(st.brType) ? `${keyOnly(st.brType) ? '' : `<label><small>Authentication</small><select name="auth">
      ${authOptions(st.brType, st.auth)}</select></label>`}${credentialField(st.auth)}` : ''}${model}${keyOnly(st.brType) ? `<small class="muted" style="display:block;margin-bottom:8px">${esc(def.help)} Get a key at <a href="https://fireworks.ai/account/api-keys" target="_blank" rel="noopener">fireworks.ai</a>. You can switch the model later in Edit.</small>` : ''}${st.auth === 'login' ? `<small class="muted" style="display:block;margin-bottom:8px">Next, you sign in with ${st.brType === 'codex' ? 'ChatGPT' : 'Claude'} in your browser.</small>` : ''}` : ''}
    <button class="ok"${st.busy || !def ? ' disabled' : ''}>${def?.providers ? 'Add and check' : st.auth === 'login' ? 'Add and sign in' : 'Add and verify'}</button></form>`;
  }
  return `<dialog class="pool-dialog box" aria-label="${esc(heading)}">
    <div class="row"><b class="ttl grow">${instance ? brainIcon(instance) + ' ' : ''}${esc(heading)}</b>${instance && st.confirm !== 'edit' ? brainStatus(instance) : ''}<button data-pool-close aria-label="Close brain details">✕</button></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}${content}</dialog>`;
}
// The agent's own instructions (work/AGENT.md in its workspace, docs/agent-standard.md section 4)
function instructionsBox() {
  if (!st.wire?.brain?.type) return '';
  const head = `<div class="box"><p class="muted" style="margin-top:0">The agent's own instructions, kept in its workspace. It updates them when you ask it to change how it works (for example "from now on reply in Vietnamese"). You can edit them or restore an earlier version here.</p>`;
  if (!st.instr) return head + `<button data-instr-load${st.busy ? ' disabled' : ''}>Show instructions</button></div>`;
  const when = ms => new Date(ms).toLocaleString();
  const versions = (st.instr.versions || []).map(v => `<div class="chat"><span class="grow"><small>${esc(when(v.ts * 1000))} · ${esc(v.by || '')}</small></span><button data-instr-view="${esc(v.id)}">View</button></div>`).join('');
  return head + `<textarea name="instrText" rows="8" style="width:100%;box-sizing:border-box" placeholder="No instructions yet.">${esc(st.instrText)}</textarea>
    <div class="row"><button class="ok" data-instr-save${st.busy ? ' disabled' : ''}>Save instructions</button></div>
    ${versions ? `<p class="muted">Earlier versions (newest first)</p>${versions}` : ''}
</div>`;
}
function instrViewPopup() {  // an earlier version of the instructions, over the Instructions page
  const v = st.section === 'instructions' && st.instrView; if (!v) return '';
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Earlier instructions" style="width:min(640px,calc(100% - 32px))"><div class="row"><button data-back data-instr-close>← Back</button><b class="ttl grow">📜 Earlier version</b></div>
    ${v.ts ? `<small class="muted" style="display:block">${esc(new Date(v.ts * 1000).toLocaleString())}${v.by ? ' · ' + esc(v.by) : ''}</small>` : ''}
    <pre style="white-space:pre-wrap">${esc(v.text)}</pre><div class="row"><button class="ok" data-instr-restore${st.busy ? ' disabled' : ''}>Restore this version</button><button data-instr-close>Cancel</button></div></dialog>`;
}
// Automations: scheduled tasks the agent set up (api-py/automations.py), with their run history
const AUTO_TAG = {done: 'on', failed: 'bad', running: '', skipped: 'off'};
const TRIGGER = {scheduled: 'Scheduled', manual: 'Run now', rerun: 'Re-run'};
function automationsBox() {
  if (!sessionBrain(st.wire?.brain)) return '';
  const intro = `<p class="muted" style="margin-top:0">Tasks the agent runs on a schedule in the chat they were set up from. Ask the agent in the chat to add or change one (for example "every Monday 9am, draft the week's posts"); here you can run, pause, delete and see what happened.</p>`;
  if (!st.autos) return `<div class="box">${intro}<p class="muted">Loading…</p></div>`;
  if (!st.autos.length) return `<div class="box">${intro}<p class="muted">No automations yet.</p></div>`;
  const t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
  const rows = st.autos.map(a => {
    const last = a.history?.[0], dis = st.busy ? ' disabled' : '';
    return `<div class="auto"><div class="row"><b class="grow">${esc(a.name)}</b><span class="tag ${a.enabled ? 'on' : 'off'}">${a.enabled ? 'Active' : 'Paused'}</span>
      ${a.queued ? '<span class="tag">Queued</span>' : last ? `<span class="tag ${AUTO_TAG[last.status] ?? ''}">Last: ${esc(last.status)}</span>` : ''}</div>
      <small style="display:block">${esc(a.schedule)} · ${esc(a.tz)} · next ${esc(a.enabled ? t(a.next_at) : '—')} · last ${esc(t(a.last_at))} · ${a.runs} run${a.runs === 1 ? '' : 's'}</small>
      <small class="muted" style="display:block;margin-top:4px" title="${esc(a.prompt)}">${esc(a.prompt.length > 180 ? a.prompt.slice(0, 180) + '…' : a.prompt)}</small>
      ${a.last_status && last?.status !== 'done' ? `<small style="display:block;margin-top:4px">${esc(a.last_status)}</small>` : ''}
      <div class="row"><button data-auto-run="${esc(a.id)}"${dis}>▶ Run now</button>${last?.status === 'failed' ? `<button data-auto-rerun="${esc(a.id)}"${dis}>↻ Re-run failed</button>` : ''}
      <button data-auto-edit="${esc(a.id)}"${dis}>✏️ Edit</button><button data-auto-toggle="${esc(a.id)}"${dis}>${a.enabled ? '⏸ Pause' : '▶ Resume'}</button><button data-auto-hist="${esc(a.id)}">History (${(a.history || []).length})</button>
      ${st.confirm === 'auto:' + a.id ? `<button class="bad" data-auto-del-yes="${esc(a.id)}"${dis}>Delete</button><button data-confirm-no>Keep</button>` : `<button data-auto-del="${esc(a.id)}"${dis}>🗑</button>`}</div></div>`;
  }).join('');
  return `<div class="box">${intro}${rows}</div>`;
}
// Edit an automation (its own popup over the Automations list): name, instruction and when it runs
const DAYS = [['1', 'Mon'], ['2', 'Tue'], ['3', 'Wed'], ['4', 'Thu'], ['5', 'Fri'], ['6', 'Sat'], ['0', 'Sun']];
const pad2 = n => String(n).padStart(2, '0');
function cronList(f, lo, hi) {  // '8,14,20' / '1-5' / '*' -> numbers, or null when it is not a plain list
  if (f === '*') return null; const out = [];
  for (const x of f.split(',')) { const m = x.match(/^(\d+)(?:-(\d+))?$/); if (!m) return undefined; for (let v = +m[1]; v <= +(m[2] ?? m[1]); v++) { if (v < lo || v > hi) return undefined; out.push(v); } }
  return out;
}
function autoDraft(a) {  // an automation -> the editor's fields (simple modes when the cron allows, else Custom)
  const d = {name: a.name, prompt: a.prompt, tz: a.tz, mode: 'daily', times: '09:00', days: ['1', '2', '3', '4', '5'], at: '', cron: a.cron || '', webhook: a.trigger === 'webhook'};
  if (a.at) { d.mode = 'once'; d.at = a.at.replace(' ', 'T'); return d; }
  const f = (a.cron || '').split(' ');
  if (f.length === 5 && /^\d+$/.test(f[0]) && f[2] === '*' && f[3] === '*') {
    const hs = cronList(f[1], 0, 23), dw = cronList(f[4], 0, 7);
    if (hs && dw !== undefined) {
      d.times = hs.map(h => pad2(h) + ':' + pad2(f[0])).join(', ');
      if (dw === null) d.mode = 'daily'; else { d.mode = 'weekly'; d.days = [...new Set(dw.map(x => String(x % 7)))]; }
      return d;
    }
  }
  d.mode = a.cron ? 'cron' : 'daily'; return d;
}
function autoHistPopup() {  // one automation's runs, over the Automations list
  const a = st.autoOpen && st.section === 'automations' && (st.autos || []).find(x => x.id === st.autoOpen); if (!a) return '';
  const t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
  const dur = r => r.finished && r.started ? ` · ${Math.max(1, Math.round((r.finished - r.started) / 1000))} s` : '', dis = st.busy ? ' disabled' : '';
  const rows = (a.history || []).map(r => `<tr><td style="white-space:nowrap">${esc(t(r.started))}<br><small>${esc(TRIGGER[r.trigger] || r.trigger)}${r.by ? ' · ' + esc(r.by) : ''}</small></td>
      <td><span class="tag ${AUTO_TAG[r.status] ?? ''}">${esc(r.status)}</span><small>${esc(dur(r))}</small></td><td class="grow"><small>${esc((r.detail || '').slice(0, 600))}</small></td>
      <td>${r.status === 'failed' ? `<button data-auto-rerun="${esc(a.id)}"${dis}>↻ Re-run</button>` : ''}</td></tr>`).join('');
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Automation history" style="width:min(640px,calc(100% - 32px))">
    <div class="row"><button data-back data-auto-hist="">← Back</button><b class="ttl grow">🕘 ${esc(a.name)}</b></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}
    <div class="box"><small class="muted" style="display:block">${esc(a.schedule)} · ${esc(a.tz)} · ${a.runs} run${a.runs === 1 ? '' : 's'}</small>
    <table class="hist">${rows || '<tr><td><small>No runs yet.</small></td></tr>'}</table></div></dialog>`;
}
function autoEditPopup() {
  const d = st.autoEdit; if (!d) return '';
  const dis = st.busy ? ' disabled' : '', sel = v => d.mode === v ? ' selected' : '';
  const when = d.webhook ? '<small class="muted" style="display:block">Runs on each event of its webhook (no schedule).</small>' : `
    <div class="row"><label style="margin:0"><small>Repeat</small><select name="aeMode" style="width:auto"${dis}><option value="daily"${sel('daily')}>Every day</option>
      <option value="weekly"${sel('weekly')}>On chosen days</option><option value="once"${sel('once')}>Once</option><option value="cron"${sel('cron')}>Custom (cron)</option></select></label>
      <label class="grow" style="margin:0"><small>Timezone</small><input name="aeTz" value="${esc(d.tz || '')}" placeholder="Asia/Ho_Chi_Minh" style="width:auto"></label></div>
    ${d.mode === 'daily' || d.mode === 'weekly' ? `<label><small>At (24-hour, several times: 08:00, 14:00, 20:00; they share the same minutes)</small><input name="aeTimes" value="${esc(d.times)}" placeholder="09:00"></label>` : ''}
    ${d.mode === 'weekly' ? `<div class="row" style="flex-wrap:wrap;gap:10px">${DAYS.map(([v, l]) => `<label style="margin:0;display:flex;gap:4px;align-items:center"><input type="checkbox" name="aeDay" value="${v}" style="width:auto"${d.days.includes(v) ? ' checked' : ''}>${l}</label>`).join('')}</div>` : ''}
    ${d.mode === 'once' ? `<label><small>On</small><input type="datetime-local" name="aeAt" value="${esc(d.at)}"></label>` : ''}
    ${d.mode === 'cron' ? `<label><small>Cron: minute hour day-of-month month day-of-week (e.g. 0 8,14,20 * * 1-5)</small><input name="aeCron" value="${esc(d.cron)}" placeholder="0 9 * * 1-5"></label>` : ''}`;
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Edit automation" style="width:min(640px,calc(100% - 32px))">
    <div class="row"><button data-back data-conn-cancel>← Back</button><b class="ttl grow">✏️ Edit automation</b></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}
    <form data-auto-save class="box">
      <label><small>Name</small><input name="aeName" maxlength="80" value="${esc(d.name)}" required></label>
      <span class="sec">When it runs</span>${when}
      <span class="sec">Instruction</span><textarea name="aePrompt" rows="9" maxlength="8000" required>${esc(d.prompt)}</textarea>
      <div class="row" style="margin-top:8px"><button class="ok"${dis}>Save</button><button type="button" data-conn-cancel>Cancel</button></div></form></dialog>`;
}
function autoGrab(f) {  // the form -> st.autoEdit (kept across re-renders)
  const e = f.elements, d = st.autoEdit, v = n => e[n] ? e[n].value : undefined;
  d.name = v('aeName') ?? d.name; d.prompt = v('aePrompt') ?? d.prompt; d.tz = v('aeTz') ?? d.tz; d.mode = v('aeMode') ?? d.mode;
  d.times = v('aeTimes') ?? d.times; d.at = v('aeAt') ?? d.at; d.cron = v('aeCron') ?? d.cron;
  if (e.aeDay) d.days = [...f.querySelectorAll('[name="aeDay"]:checked')].map(x => x.value);
}
function autoBody(d) {  // st.autoEdit -> the PUT body, or a message for the person
  const o = {name: d.name.trim(), prompt: d.prompt.trim()};
  if (d.webhook) return o;
  o.tz = d.tz.trim();
  if (d.mode === 'once') { if (!d.at) return 'Pick the date and time.'; return {...o, at: d.at.replace('T', ' ')}; }
  if (d.mode === 'cron') { if (!d.cron.trim()) return 'Write the cron.'; return {...o, cron: d.cron.trim()}; }
  const ts = d.times.split(/[,;\s]+/).filter(Boolean).map(t => t.match(/^(\d{1,2})[:.h](\d{2})$/));
  if (!ts.length || ts.some(m => !m || +m[1] > 23 || +m[2] > 59)) return 'Write the times like 08:00, 14:00.';
  if (new Set(ts.map(m => +m[2])).size > 1) return 'Times in one automation share the same minutes (08:00, 14:00). For 08:00 and 14:30 use Custom (cron) or two automations.';
  const hours = [...new Set(ts.map(m => +m[1]))].sort((a, b) => a - b).join(',');
  if (d.mode === 'weekly' && !d.days.length) return 'Choose at least one day.';
  const dow = d.mode === 'weekly' ? [...d.days].sort().join(',') : '*';
  return {...o, cron: `${+ts[0][2]} ${hours} * * ${dow}`};
}
// Webhooks (api-py/webhooks.py): secret URLs other services call; every call is logged; a note in a chat and/or a handler automation
const EV_TAG = {handled: 'on', notified: 'on', received: '', queued: '', running: '', failed: 'bad', skipped: 'off'};
function webhooksBox() {
  if (!sessionBrain(st.wire?.brain)) return '';
  if (!st.hooks) return '<div class="box"><p class="muted">Loading…</p></div>';
  const dis = st.busy ? ' disabled' : '', t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'}) : '—';
  const agents = st.hookAgents || [], me = st.staff;
  const agentSel = (name, cur, attr = '') => `<select ${name ? `name="${name}"` : ''}${attr} style="width:auto"${dis}><option value="">Nobody</option>${agents.map(a => `<option value="${esc(a.id)}"${cur === a.id ? ' selected' : ''}>🔔 ${esc(a.name)}${a.id === me ? ' (this agent)' : ''}</option>`).join('')}</select>`;
  const rows = st.hooks.map(h => `<button class="chat" data-hook-open="${esc(h.id)}" style="width:100%;text-align:left;display:flex"${dis}><span class="grow"><b>${esc(h.name)}</b><br>
    <small class="muted">${h.events} event${h.events === 1 ? '' : 's'} · last ${esc(t(h.last_at))} · ${h.notify_agent ? '🔔 ' + esc(h.notify_agent_name) : 'no notes'} · ${h.handler ? '⚡ ' + esc(h.handler.agent_name) : 'no handler'}</small></span>
    <span class="tag ${h.enabled ? 'on' : 'off'}">${h.enabled ? 'On' : 'Off'}</span></button>`).join('');
  return `<div class="box"><p class="muted" style="margin-top:0">URLs other services (Stripe, GitHub, Shopify, forms, Zapier…) call when something happens. Every call is logged. Open one to choose which agent is told about each event and to see its handler and events.</p>
    ${rows || '<p class="muted">No webhooks yet.</p>'}
    <form data-hook-add style="margin-top:10px"><span class="sec">New webhook</span>
      <div class="row"><input class="grow" name="hookName" maxlength="60" placeholder="Name (e.g. Shopify orders)" required style="width:auto">${agentSel('hookAgent', me)}<button class="ok"${dis}>Create</button></div></form></div>`;
}
function hookPopup() {  // one webhook: its URL, who is told, who handles it, its events; over the Webhooks list
  const d = st.section === 'webhooks' && st.hookOpen && st.hookDetail; if (!d) return '';
  const dis = st.busy ? ' disabled' : '', t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'}) : '—';
  const agents = st.hookAgents || [], me = st.staff;
  const agentSel = (name, cur, attr = '') => `<select ${name ? `name="${name}"` : ''}${attr} style="width:auto"${dis}><option value="">Nobody</option>${agents.map(a => `<option value="${esc(a.id)}"${cur === a.id ? ' selected' : ''}>🔔 ${esc(a.name)}${a.id === me ? ' (this agent)' : ''}</option>`).join('')}</select>`;
  const fresh = st.hookUrl ? `<div class="note"><b>Webhook URL</b> (give it only to the service that should call it)<div class="row" style="margin-top:6px"><input class="grow" readonly value="${esc(st.hookUrl)}" style="width:auto"><button data-hook-copy="${esc(st.hookUrl)}">Copy</button></div></div>` : '';
  {
    const h = d.webhook, hd = h.handler;
    const evs = `<table class="hist">${d.events.map(e => `<tr><td style="white-space:nowrap">${esc(t(e.ts))}<br><small>${esc(e.method)} · ${e.size} B</small></td><td><span class="tag ${EV_TAG[e.status] ?? ''}">${esc(e.status)}</span></td>
        <td class="grow"><small>${esc(e.detail || e.preview || '')}</small></td><td><button data-hook-ev="${esc(e.id)}">${st.hookEvent?.id === e.id ? 'Hide' : 'Payload'}</button></td></tr>
        ${st.hookEvent?.id === e.id ? `<tr><td colspan="4"><pre>${esc(st.hookEvent.body || '(empty body)')}</pre>${Object.keys(st.hookEvent.query || {}).length ? `<small>Query: ${esc(JSON.stringify(st.hookEvent.query))}</small><br>` : ''}<small>Headers: ${esc(JSON.stringify(st.hookEvent.headers || {}))}</small></td></tr>` : ''}`).join('')
        || ''}</table>${d.events.length ? '' : (() => {  // nothing yet: a ready-to-run test call with this webhook's own URL
          const cmd = `curl -X POST -H "Content-Type: application/json" -d '{"test":true}' ${h.url || ''}`;
          return `<small class="muted" style="display:block">No calls yet. Test it from a terminal:</small><div class="row" style="margin-top:4px;align-items:flex-start"><pre class="grow" style="margin:0;white-space:pre-wrap;word-break:break-all">${esc(cmd)}</pre><button data-hook-copy="${esc(cmd)}">Copy</button></div>`;
        })()}`;
    return `<dialog class="pool-dialog conn-dialog box" aria-label="Webhook" style="width:min(640px,calc(100% - 32px))"><div class="row" style="margin-bottom:8px"><button data-back data-hook-back>← Back</button><b class="ttl grow">🪝 ${esc(h.name)}</b><span class="tag ${h.enabled ? 'on' : 'off'}">${h.enabled ? 'On' : 'Off'}</span></div>
      ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}${fresh}
      <div class="box"><span class="sec" style="margin-top:0">URL</span><div class="row"><input class="grow" readonly value="${esc(h.url || '')}" style="width:auto"><button data-hook-copy="${esc(h.url || '')}">Copy</button></div>
        <small class="muted" style="display:block">${h.events} event${h.events === 1 ? '' : 's'} · last ${esc(t(h.last_at))}. Anyone with the URL can send events.</small>
        <span class="sec">Notify</span><small class="muted" style="display:block">This agent posts a short note in its chat for each event.</small>${agentSel('', h.notify_agent || '', ` data-hook-agent="${esc(h.id)}"`)}
        <span class="sec">Handler</span><small class="muted" style="display:block">The agent that acts on each event: it runs your instruction with the event, in its chat, and reports there.</small>
        <form data-hook-handler="${esc(h.id)}"><div class="row">${agentSel('hdAgent', hd ? hd.agent : '')}${hd ? `<span class="tag ${hd.enabled ? 'on' : 'off'}">${hd.enabled ? 'Active' : 'Paused'}</span><small class="muted">${hd.runs} run${hd.runs === 1 ? '' : 's'}</small>` : ''}</div>
          <textarea name="hdPrompt" rows="3" maxlength="2000" placeholder="What should the agent do with each event? e.g. Summarize the event in one sentence and tell me.">${esc(hd ? hd.prompt : '')}</textarea>
          <div class="row"><button class="ok"${dis}>${hd ? 'Save handler' : 'Set handler'}</button>${hd ? `<button type="button" data-hook-hd-off="${esc(h.id)}"${dis}>Remove handler</button>` : ''}</div></form>
        ${hd?.last_status ? `<small class="muted" style="display:block">Last run: ${esc(hd.last_status)}</small>` : ''}
        <div class="row" style="margin-top:10px"><button data-hook-toggle="${esc(h.id)}"${dis}>${h.enabled ? '⏸ Switch off' : '▶ Switch on'}</button>
        ${st.confirm === 'hookrot:' + h.id ? `<button class="bad" data-hook-rot-yes="${esc(h.id)}"${dis}>New URL (old stops)</button><button data-confirm-no>Keep</button>` : `<button data-hook-rot="${esc(h.id)}"${dis}>↻ New URL</button>`}
        ${st.confirm === 'hook:' + h.id ? `<button class="bad" data-hook-del-yes="${esc(h.id)}"${dis}>Delete${hd ? ' with its handler' : ''}</button><button data-confirm-no>Keep</button>` : `<button data-hook-del="${esc(h.id)}"${dis}>🗑 Delete</button>`}</div></div>
      <div class="box"><span class="sec" style="margin-top:0">Events</span><small class="muted" style="display:block">Every call, kept 30 days.</small>${evs}</div></dialog>`;
  }
}
// Google Sheet watches (Tools → Google Drive → 👁 Watch; api-py/sheet_watch.py): Palverse checks a sheet and records each change
function watchPopup() {
  if (!st.watchPop) return '';
  const dis = st.busy ? ' disabled' : '', t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
  const every = [1, 2, 5, 10, 15, 30, 60], me = (st.watchAgents || []).find(a => a.id === st.staff)?.name || 'This agent';
  const how = w => w.handler ? '⚡ ' + esc(me) + ' acts on each change' : '🔔 ' + esc(me) + ' posts a note for each change';
  const howBox = (cur, ph) => `<label style="margin-top:6px"><small>How should ${esc(me)} handle each change? (empty: just post a short note in its chat)</small>
        <textarea name="hdPrompt" rows="2" maxlength="2000" placeholder="${esc(ph)}"${dis}>${esc(cur || '')}</textarea></label>`;
  const PH = 'e.g. Tell me in one sentence what changed and who changed it. If a row turns "paid", thank the customer by email.';
  const head = `<div class="row"><button data-back data-conn-cancel>← Back</button><b class="ttl grow">${st.watchOpen && st.watchDetail ? '📊 ' + esc(st.watchDetail.watch.watch?.name || st.watchDetail.watch.name) : '👁 Google Sheet watches'}</b></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}`;
  let body;
  if (st.watchOpen && st.watchDetail) {  // one watch: what it watches, how this agent handles each change, its changes
    const w = st.watchDetail.watch, x = w.watch || {}, hd = w.handler;
    const evs = (st.watchDetail.events || []).map(e => { let d = {}; try { d = JSON.parse(e.preview && e.preview.length < 200 ? e.preview : '{}'); } catch (err) {}
      return `<tr><td style="white-space:nowrap">${esc(t(e.ts))}</td><td><span class="tag ${EV_TAG[e.status] ?? ''}">${esc(e.status)}</span></td><td class="grow"><small>${esc(e.detail || e.preview || '')}</small></td>
        <td><button data-watch-ev="${esc(e.id)}">${st.hookEvent?.id === e.id ? 'Hide' : 'Changes'}</button></td></tr>${st.hookEvent?.id === e.id ? `<tr><td colspan="4"><pre>${esc(st.hookEvent.body)}</pre></td></tr>` : ''}`; }).join('');
    body = `<div class="box"><p style="margin:0"><a href="${esc(x.url || '#')}" target="_blank" rel="noopener"><b>${esc(x.name || w.name)}</b></a> · ${esc(x.range || '')} · every ${x.every_min} min</p>
      <small class="muted" style="display:block">Checked ${esc(t(x.checked_at))} · last change ${esc(t(x.changed_at))} · ${how(w)}</small>${x.error ? `<p class="error">${esc(x.error)}</p>` : ''}
      <form data-watch-how="${esc(w.id)}">${howBox(hd?.prompt, PH)}<button class="ok" style="margin-top:6px"${dis}>Save</button>${hd?.last_status ? `<small class="muted" style="margin-left:8px">Last run: ${esc(hd.last_status)}</small>` : ''}</form>
      <div class="row" style="margin-top:8px">${st.confirm === 'watch:' + w.id ? `<button class="bad" data-watch-del-yes="${esc(w.id)}"${dis}>Stop and delete</button><button data-confirm-no>Keep</button>` : `<button data-watch-del="${esc(w.id)}"${dis}>Stop watching</button>`}</div></div>
      <div class="box"><span class="sec" style="margin-top:0">Changes</span><table class="hist">${evs || '<tr><td><small>No changes yet. The first check keeps a copy; edits after that show here.</small></td></tr>'}</table></div>`;
  } else {
    const rows = (st.watches || []).map(w => { const x = w.watch || {};
      return `<button class="chat" data-watch-open="${esc(w.id)}" style="width:100%;text-align:left;display:flex"${dis}><span class="grow"><b>📊 ${esc(x.name || w.name)}</b> <small class="muted">${esc(x.range || '')}</small><br>
        <small class="muted">every ${x.every_min} min · ${w.events} change${w.events === 1 ? '' : 's'} · last ${esc(t(x.changed_at))} · ${w.handler ? '⚡ acts' : '🔔 note'}</small></span>${x.error ? '<span class="tag bad">Error</span>' : '<span class="tag on">On</span>'}</button>`; }).join('');
    const found = (st.sheetFound || []).map(f => `<button type="button" class="chat" data-sheet-pick="${esc(f.id)}" style="width:100%;text-align:left"><span class="grow">📊 ${esc(f.name)}</span><small class="muted">${esc(t(Date.parse(f.modified)))}</small></button>`).join('');
    body = `<div class="box"><small class="muted" style="display:block">Palverse checks a sheet in the connected Google Drive and records each change (cells old → new, rows added or removed, who changed it). ${esc(me)} handles each change the way you tell it.</small>
      ${rows || '<p class="muted">No sheets watched yet.</p>'}</div>
      <div class="box"><span class="sec" style="margin-top:0">Watch a sheet</span>
      <form data-sheet-find class="row"><input class="grow" name="sheetQ" placeholder="Find a sheet by name" style="width:auto"><button${dis}>Find</button></form>${found}
      <form data-watch-add style="margin-top:6px">
        <label><small>Sheet link or id</small><input name="sheet" value="${esc(st.sheetPick || '')}" placeholder="https://docs.google.com/spreadsheets/d/…" required></label>
        <div class="row"><label class="grow" style="margin:0"><small>Tab or range (empty: the first tab)</small><input name="range" placeholder="Sheet1 or Sheet1!A1:F200"></label>
        <label style="margin:0"><small>Check every</small><select name="every" style="width:auto">${every.map(m => `<option value="${m}"${m === 2 ? ' selected' : ''}>${m} min</option>`).join('')}</select></label></div>
        ${howBox('', PH)}
        <button class="ok" style="margin-top:8px"${dis}>Start watching</button></form></div>`;
  }
  return `<dialog class="pool-dialog conn-dialog box" aria-label="${st.watchOpen ? 'Sheet watch' : 'Google Sheet watches'}" style="width:min(640px,calc(100% - 32px))">${head}${body}</dialog>`;
}
async function loadWatches() { const r = await api('GET', P() + '/watches'); st.watches = r.watches; st.watchAgents = r.agents; }
async function loadWatch(id) { st.watchDetail = await api('GET', P() + '/watches/' + encodeURIComponent(id)); st.watchOpen = id; }
async function loadHooks() { const r = await api('GET', P() + '/webhooks'); st.hooks = r.webhooks; st.hookAgents = r.agents; }
async function loadHook(id) { st.hookDetail = await api('GET', P() + '/webhooks/' + encodeURIComponent(id)); st.hookOpen = id; }
// Computers (api-py/devices.py)
const SH_ADMIN = '  admin() { if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi; }';
function computerPairBox(pair) {
  if (!pair) return '';
  const linux = st.compSetup === 'linux' && pair.linux_download, asRoot = !!st.compRoot;
  const winCli = st.compSetup === 'windows-cli' && pair.apps?.windows_cli, background = !!st.compBackground;
  const winCommands = winCli ? [
    `$script = "$env:TEMP\\palverse-agent.ps1"`,
    `Invoke-WebRequest -UseBasicParsing '${pair.apps.windows_cli}' -OutFile $script`,
    `powershell -ExecutionPolicy Bypass -File $script install -Code ${pair.code}${pair.base && pair.base !== 'https://palverse.io' ? ` -Server '${pair.base}'` : ''}${background ? ' -Background' : ''}`,
    ...(background ? [] : ['& "$env:LOCALAPPDATA\\Palverse Agent CLI\\palverse-agent.cmd"']),
  ].join('\n') : '';
  // root: a systemd drop-in runs the service as root without its sandbox; the account files stay in /var/lib/palverse-agent
  const agent = asRoot ? 'env HOME=/var/lib/palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py'
    : 'runuser -u palverse-agent -- /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py';
  const commands = linux ? [
    '(',
    '  set -eu',
    SH_ADMIN,
    '  tmp=$(mktemp -d)',
    '  trap \'rm -rf -- "$tmp"\' EXIT',
    `  curl -fsSL '${pair.linux_download}' -o "$tmp/agent.tar.gz"`,
    '  tar -xzf "$tmp/agent.tar.gz" -C "$tmp"',
    `  admin sh "$tmp/linux/install_service.sh"${asRoot ? ' agent --root' : ''}`,
    `  admin ${agent} pair '${pair.code}'`,
    `  admin ${agent} mode auto`,
    '  admin systemctl enable palverse-desktop-agent.service',
    '  admin systemctl restart palverse-desktop-agent.service',
    ')',
  ].join('\n') : '';
  const rootWarn = '⚠ The agent then runs every command with full root access and without the service sandbox. A wrong or misunderstood command can delete data, break packages, or make the VPS unbootable. Turn this on only if you are the system administrator of this VPS and understand what the agent may do.';
  const rootBox = `<label style="display:flex;gap:8px;align-items:center;margin:8px 0"><input type="checkbox" data-comp-root style="width:auto"${asRoot ? ' checked' : ''}><b>Run the service as root</b></label>
      ${asRoot ? `<p class="error" role="alert">${rootWarn}</p>` : `<small class="muted" style="display:block;margin-bottom:8px">${rootWarn}</small>`}`;
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Add a computer" style="width:min(760px,calc(100% - 32px))">
    <div class="row" style="position:sticky;top:-12px;z-index:1;background:var(--pv-bg2);margin:-12px -12px 0;padding:12px"><b class="ttl grow">＋ Add a computer</b><button data-computer-dismiss data-comp-pair-close>Close</button></div>
    <p><b>Pairing code</b> <code>${esc(pair.code)}</code> · valid for ${pair.expires_in_min} minutes</p>
    <div class="pick"><button data-comp-setup="desktop"${linux || winCli ? '' : ' class="sel"'}>Windows or macOS</button>
    ${pair.apps?.windows_cli ? `<button data-comp-setup="windows-cli"${winCli ? ' class="sel"' : ''}>Windows PowerShell</button>` : ''}
    ${pair.linux_download ? `<button data-comp-setup="linux"${linux ? ' class="sel"' : ''}>Linux VPS service</button>` : ''}</div>
    ${linux ? `<p>Run these commands on a Linux VPS with systemd and Python 3.9+ (the installer finds it, or says how to install it). The service runs at boot as ${asRoot ? '<b>root</b>' : 'palverse-agent'} and allows command and file jobs without a local approval prompt.</p>
      ${rootBox}<pre>${esc(commands)}</pre><button data-hook-copy="${esc(commands)}">Copy Linux setup</button>`
    : winCli ? `<p>Run these commands in PowerShell on Windows 10 or 11 (64-bit), as the user whose files the agents should use. No administrator is needed. Agents can run commands and use files in the allowed folders; for screenshots, use the app. Both can run on the same PC, each paired with its own code.</p>
      <label style="display:flex;gap:8px;align-items:center;margin:8px 0"><input type="checkbox" data-comp-background style="width:auto"${background ? ' checked' : ''}><b>Run in the background, without asking</b></label>
      <small class="muted" style="display:block;margin-bottom:8px">${background ? '⚠ Allowed agents run commands on this PC without your approval. The agent runs hidden and starts when you sign in.' : 'The agent runs in the PowerShell window and asks there before each action. Closing the window stops it.'}</small>
      <pre>${esc(winCommands)}</pre><button data-hook-copy="${esc(winCommands)}">Copy PowerShell setup</button>`
    : `${appDownloads(pair.apps)}<p>Open Palverse Agent on the computer, enter this code in its Settings, then keep this popup open: it closes and the computer shows <b>Online</b> when it connects.</p>
      <button data-hook-copy="${esc(pair.code)}">Copy code</button>`}</dialog>`;
}
function linuxUninstall(c) {  // remove a Linux service from the VPS: unit, root drop-in, program, state, account
  const chrome = c.service === 'remote-chrome', unit = chrome ? 'palverse-remote-chrome' : 'palverse-desktop-agent';
  const dir = chrome ? 'palverse-remote-chrome' : 'palverse-agent', account = chrome ? 'palverse-chrome' : 'palverse-agent';
  const commands = [
    '(',
    '  set -eu',
    SH_ADMIN,
    `  admin systemctl disable --now ${unit}.service || true`,
    `  admin rm -rf /etc/systemd/system/${unit}.service /etc/systemd/system/${unit}.service.d`,
    '  admin systemctl daemon-reload',
    `  admin rm -rf /opt/${dir} /var/lib/${dir}`,
    `  if getent passwd ${account} >/dev/null; then admin userdel ${account}; fi`,
    `  if getent group ${account} >/dev/null; then admin groupdel ${account}; fi`,
    ')',
  ].join('\n');
  return `<div class="note" style="margin-top:6px"><b>Before you delete it: uninstall from the VPS</b>
    <p>Run these commands on the VPS to stop the service and remove it. This also deletes <code>/var/lib/${dir}</code>, including the files the agent kept there: copy anything you need first. Then press <b>Delete</b> above so its token no longer works.</p>
    <pre>${esc(commands)}</pre><button data-hook-copy="${esc(commands)}">Copy uninstall commands</button></div>`;
}
function windowsUninstall() {  // the background command-line agent (desktop-agent/windows/palverse-agent.ps1)
  const commands = '& "$env:LOCALAPPDATA\\Palverse Agent CLI\\palverse-agent.cmd" uninstall';
  return `<div class="note" style="margin-top:6px"><b>Before you delete it: uninstall from the PC</b>
    <p>Run this in PowerShell on the PC, as the same Windows user. Files in the Palverse folder and the Palverse Agent app stay. Then press <b>Delete</b> above.</p>
    <pre>${esc(commands)}</pre><button data-hook-copy="${esc(commands)}">Copy uninstall command</button></div>`;
}
function appDownloads(apps) {  // the native apps (devices.downloads): download, open, allow once
  if (!apps || !(apps.mac || apps.windows)) return '';
  const a = (url, label) => url ? `<a class="dl" href="${esc(url)}" download>${label}</a>` : '';
  return `<ol style="margin:8px 0;padding-left:20px;line-height:1.5">
    <li>Download Palverse Agent: <span style="display:inline-flex;gap:6px;flex-wrap:wrap;vertical-align:middle">${a(apps.mac, '⬇ macOS')}${a(apps.windows, '⬇ Windows')}${apps.windows_arm64 ? `<a href="${esc(apps.windows_arm64)}" download><small>Windows on ARM</small></a>` : ''}</span></li>
    ${apps.mac ? `<li><b>macOS</b> (13 or later): unzip, move <i>Palverse Agent</i> to Applications and open it. If macOS blocks it, open System Settings → Privacy &amp; Security → <i>Open Anyway</i>. The robot appears in the menu bar: click it → Settings….</li>` : ''}
    ${apps.windows ? `<li><b>Windows</b> (10 or 11): run the downloaded file. If Windows protects your PC, click <i>More info</i> → <i>Run anyway</i>. Palverse Agent opens its settings and stays in the tray.</li>` : ''}
    <li>Not connecting? Open Palverse Agent's settings: its <b>Connection</b> section says what blocks it and how to fix it (on Windows, <i>Fix it</i> allows it in the firewall).</li>
  </ol>`;
}
const onWindows = c => c.service === 'headless' && /^windows/i.test(c.os || '');  // the command-line agent in the background
function compDeleteDialog() {  // the 🗑 Delete confirmation, in its own popup; a Linux service also shows how to uninstall it first
  const c = st.confirm?.startsWith('comp:') && st.comps?.computers.find(x => 'comp:' + x.id === st.confirm); if (!c) return '';
  const winSvc = onWindows(c), linuxSvc = !winSvc && (c.service === 'headless' || c.service === 'remote-chrome'), dis = st.busy ? ' disabled' : '';
  return `<dialog class="pool-dialog conn-dialog box" aria-label="Delete computer" style="width:min(${linuxSvc || winSvc ? 760 : 480}px,calc(100% - 32px))">
    <div class="row" style="position:sticky;top:-12px;z-index:1;background:var(--pv-bg2);margin:-12px -12px 0;padding:12px"><b class="ttl grow">🗑 Delete ${esc(c.name)}?</b><button data-computer-dismiss data-confirm-no>Cancel</button><button class="bad" data-comp-del-yes="${esc(c.id)}"${dis}>🗑 Delete</button></div>
    <p>Its token stops working and no agent can use this computer any more. To use it again, pair it again.</p>
    ${winSvc ? windowsUninstall() : linuxSvc ? linuxUninstall(c) : ''}</dialog>`;
}
// Each computer's actions: an icon with one word under it. Screenshot, CLI and Desktop are the workspace owner's own (api-py/devices.owner_action)
const cic = k => ic(CIC_PATHS[k]);  // ic() is declared further down
const CIC_PATHS = {
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12z"/>',
  fire: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M16 11h6"/>',  // a person with a minus: Fire agent
  rename: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  shot: '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/><circle cx="12" cy="13" r="3"/>',
  cli: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m6 9 3 3-3 3M12 15h5"/>',
  desktop: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
  pause: '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  resume: '<path d="M7 4v16l13-8Z"/>',
  del: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
};
const compShell = c => /^windows/i.test(c.os || '') ? 'PowerShell' : /^(mac|darwin)/i.test(c.os || '') ? 'zsh' : 'sh';
const canShot = c => (c.service || 'desktop') === 'desktop' && /^(windows|mac|darwin)/i.test(c.os || '');
function compActions(c, linuxSvc) {
  const dis = st.busy ? ' disabled' : '', off = !c.online || c.paused || st.busy ? ' disabled' : '', desk = st.comps.can_view, cli = st.comps.can_cli;
  const b = (data, icon, word, title, attrs = '', cls = '') => `<button class="ico${cls}" ${data}="${esc(c.id)}" title="${esc(title)}" aria-label="${esc(title)}"${attrs}>${icon}<small>${word}</small></button>`;
  return [
    b('data-comp-rename', cic('rename'), 'Rename', 'Rename', dis),
    desk && canShot(c) ? b('data-comp-shot', cic('shot'), 'Screenshot', 'Take a screenshot', off) : '',
    cli && c.service !== 'remote-chrome' ? b('data-comp-cli', cic('cli'), 'CLI', `Run a command (${compShell(c)})`, off) : '',
    desk && !linuxSvc && /^(windows|mac|darwin)/i.test(c.os || '') ? b('data-comp-view', cic('desktop'), 'Desktop', 'Open desktop', off, ' ok') : '',
    b('data-comp-pause', c.paused ? cic('resume') : cic('pause'), c.paused ? 'Resume' : 'Pause', c.paused ? 'Resume' : 'Pause', dis),
    b('data-comp-del', cic('del'), 'Delete', 'Delete', dis),
  ].join('');
}
function compToolDialog() {  // 📷 Screenshot or ⌨ CLI on one computer, in its own popup
  const t = st.compTool, c = t && st.comps?.computers.find(x => x.id === t.id); if (!c) return '';
  const shot = t.kind === 'screenshot', r = t.result, wait = t.status === 'queued' ? 'Waiting for the computer…' : 'Running…';
  const asks = c.mode !== 'auto' ? '<small class="muted" style="display:block;margin-top:6px">This computer asks before each action: approve it there.</small>' : '';
  let body;
  if (shot) {
    const type = r?.data?.startsWith('/9j/') ? 'jpeg' : 'png', src = r?.data ? `data:image/${type};base64,${r.data}` : '';
    const name = `${c.name.replace(/[^\w.-]+/g, '-')}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.${type === 'jpeg' ? 'jpg' : 'png'}`;
    body = `${t.running ? `<p class="muted">📷 ${wait}</p>${asks}` : ''}
      ${src ? `<img class="cshot" alt="Screenshot of ${esc(c.name)}" src="${src}"><div class="row" style="margin-top:8px"><small class="muted grow">${r.width || '?'} × ${r.height || '?'}</small><a class="dl" href="${src}" download="${esc(name)}">⬇ Download</a></div>` : ''}`;
  } else return terminal(t, c, compShell(c), esc);
  return `<dialog class="pool-dialog conn-dialog box" aria-label="${shot ? 'Screenshot' : 'Command line'}" style="width:min(${shot ? 980 : 760}px,calc(100% - 32px))">
    <div class="row" style="position:sticky;top:-12px;z-index:1;background:var(--pv-bg2);margin:-12px -12px 8px;padding:12px"><b class="ttl grow">${shot ? '📷' : '⌨'} ${esc(c.name)} · ${shot ? 'Screenshot' : 'CLI'}</b>
      ${shot ? `<button data-comp-shot="${esc(c.id)}"${t.running || !c.online || c.paused ? ' disabled' : ''}>↻ Again</button>` : ''}<button data-computer-dismiss data-comp-tool-close>Close</button></div>
    ${t.error ? `<p class="error" role="alert">${esc(t.error)}</p>` : ''}${body}</dialog>`;
}
function releaseTerminal(t = st?.compTool) {
  if (t?.terminal && t.started && !t.closed) {
    t.closed = true;
    api('POST', '/_/computers/' + encodeURIComponent(t.id) + '/action',
        {kind:'run', command:'exit', terminal:t.terminal, close:true}).catch(() => {}); // idle expiry handles a lost connection
  }
}
async function compAction(id, kind, command = '', timeout = 120) {  // queue it, then poll until the computer answers (no request is held open)
  const started = performance.now();
  const t = st.compTool = {...(st.compTool?.id === id && st.compTool.kind === kind ? st.compTool : {}), id, kind, command, timeout, running: true, status: 'queued', error: '', result: null};
  render();
  const base = '/_/computers/' + encodeURIComponent(id) + '/action', live = () => st.compTool === t && root.style.display !== 'none';
  try {
    const context = t.terminal ? {terminal:t.terminal, resume:!!t.started} : {cwd:t.cwd || ''};
    let j = (await api('POST', base, kind === 'run' ? {kind, command, timeout, ...context} : {kind})).job;
    if (t.terminal) {
      t.started = true;
      if (!live()) { t.closed = false; releaseTerminal(t); return; }
    }
    while (j.status === 'queued' || j.status === 'running') {
      if (!live()) return;
      if (t.status !== j.status) { t.status = j.status; render(); }
      await new Promise(r => setTimeout(r, t.terminal ? 150 : 1200));
      if (!live()) return;
      j = (await api('GET', base + '/' + j.id)).job;
    }
    if (!live()) return;
    if (j.status === 'done') t.result = j.result || {};
    else t.error = j.error || (j.status === 'denied' ? 'Denied on the computer.' : 'It failed on the computer.');
  } catch (e) { if (live()) t.error = e.message; }
  if (!live()) return;
  if (kind === 'run') {
    t.history = [...(t.history || []), {command, cwd: t.cwd || t.result?.cwd, result: t.result, error: t.error, ms: Math.round(performance.now() - started)}].slice(-50);
    if (t.terminal && t.result?.closed) t.closed = true;
    t.cwd = t.result?.next_cwd || t.cwd || t.result?.cwd;
    t.draft = t.saved = '';
    t.index = undefined;
  }
  t.running = false; render();
  if (kind === 'run') root.querySelector('[name="compCmd"]')?.focus();
}
function computersBox() {
  const intro = st.compWs
    ? '<p class="muted" style="margin-top:0">The computers paired with this workspace. A new one is used by no agent until you allow it: Agent Settings → the agent → Computers.</p>'
    : st.wire?.brain
    ? '<p class="muted" style="margin-top:0">Pair Palverse Agent on Windows, macOS, or a Linux VPS. Windows and macOS can ask for approval on the device. The Linux service handles command and file jobs.</p>'
    : '<p class="muted" style="margin-top:0">Pair Palverse Agent, then add a Brain under Settings → Local execution on your Mac or Windows PC. Your agent can use it as soon as you sign in.</p>';
  if (!st.comps) return `<div class="box">${intro}<p class="muted">Loading…</p></div>`;
  const dis = st.busy ? ' disabled' : '', me = st.staff, t = ms => ms ? new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}) : '—';
  const pair = computerPairBox(st.pairCode);
  const rows = st.comps.computers.map(c => { const mine = (c.agents || []).includes(me), linuxSvc = c.service === 'headless' || c.service === 'remote-chrome';
    const desktopStatus = {console:'Console session',rdp:'Remote Desktop session',disconnected:'RDP disconnected'}[c.desktop_session];
    const title = st.compRename === c.id
      ? `<form class="row grow" data-comp-rename-form="${esc(c.id)}" style="margin:0"><input class="grow" name="compName" value="${esc(c.name)}" maxlength="60" required aria-label="Computer name" style="width:auto">
          <button class="ok"${dis}>Save</button><button type="button" data-comp-rename="">Cancel</button></form>`
      : `<b class="grow">💻 ${esc(c.name)}${c.ip ? `<small class="muted" style="font-weight:400;word-break:break-all;margin-left:10px">🌐 ${esc(c.ip)}</small>` : ''}</b>`;
    return `<div class="auto"><div class="row">${title}<small class="muted" title="Device ID and Palverse Agent version">${esc(c.id)} · v${esc(c.version || '?')}</small><span class="tag ${c.online ? 'on' : 'off'}">${c.online ? 'Online' : c.last_seen ? 'Offline' : 'Waiting for connection'}</span>${c.paused ? '<span class="tag bad">Paused</span>' : ''}</div>
      <small class="muted" style="display:flex;flex-wrap:wrap;gap:2px 12px"><span class="grow">${esc(onWindows(c) ? `${c.os} · command line` : c.service === 'headless' ? 'Linux service' : c.service === 'remote-chrome' ? 'Remote Chrome' : c.os || '')}${c.user ? ' · 👤 ' + esc(c.user) : ''}${c.local_chrome ? ' · Local Remote Chrome enabled' : ''}${c.local_brains?.length ? ` · ${c.local_brains.length} local Brain(s)` : ''}</span><span>${c.mode === 'auto' ? 'acts without asking' : 'asks before each action'} · <span title="Last seen">🕒</span> ${esc(t(c.last_seen))}</span></small>
      ${c.online && desktopStatus ? `<p style="margin:6px 0"><b>${esc(desktopStatus)}</b> ${c.desktop_session === 'console' ? '· No RDP client needed while Windows stays unlocked.' : '· In RDP, open Palverse Agent → Unattended VPS and move your desktop to the console before leaving.'}</p>` : ''}
      <div class="row" style="margin-top:6px">${st.compWs ? '' : `<label style="margin:0;display:flex;gap:6px;align-items:center"><input type="checkbox" data-comp-allow="${esc(c.id)}" style="width:auto"${mine ? ' checked' : ''}${dis}> This agent may use it</label>`}<span class="grow"></span>
      <span class="cacts">${compActions(c, linuxSvc)}</span></div></div>`; }).join('');
  const log = st.comps.log && st.comps.log.map(j => `<tr><td style="white-space:nowrap">${esc(t(j.created))}</td><td><span class="tag ${j.status === 'done' ? 'on' : j.status === 'denied' ? 'off' : j.status === 'failed' ? 'bad' : ''}">${esc(j.status)}</span></td>
    <td class="grow"><small>${esc(j.summary)}${j.error ? ' — ' + esc(j.error) : ''}</small></td></tr>`).join('');
  return `<div class="box">${intro}${rows || '<p class="muted">No computer added yet.</p>'}
    <div class="row" style="margin-top:8px"><button class="ok" data-comp-add${dis}>＋ Add a computer</button></div></div>${pair}${compDeleteDialog()}${compToolDialog()}
    ${st.comps.log && !st.compWs ? `<div class="box"><span class="sec" style="margin-top:0">What this agent did on computers</span><table class="hist">${log || '<tr><td><small>Nothing yet.</small></td></tr>'}</table></div>` : ''}`;
}
function computersViewKey(data) {
  return JSON.stringify(data && {...data, computers: data.computers.map(c => ({...c, last_seen: c.last_seen && Math.floor(c.last_seen / 60000)}))});
}
async function refreshComputers() {
  const state = st, previous = st.comps;
  if (state.compPolling || document.querySelector('#pv-desktop')) return;
  state.compPolling = true;
  try {
    const data = await api('GET', CPATH() + '/computers');
    if (st !== state || st.section !== 'computers' || root.style.display === 'none' || st.busy || st.comps !== previous) return;
    const paired = st.pairCode && data.computers.find(c => c.id === st.pairCode.device);
    const changed = computersViewKey(data) !== computersViewKey(previous);
    st.comps = data;
    if (paired) { st.pairCode = null; st.note = `${paired.name} paired.`; }
    if ((changed && !st.compRename && !st.pairCode && !st.confirm && !st.compTool) || paired) render();  // no redraw while a name is typed or a popup is open
  } finally { state.compPolling = false; }
}
// Public files (api-py/public_files.py): files the agent published from its workspace, each with a public link
function filesBox() {
  if (!sessionBrain(st.wire?.brain)) return '';
  const intro = `<p class="muted" style="margin-top:0">Files this agent made public, each with its own link that anyone can open (e.g. a video for Buffer, a PDF for a customer). Ask the agent in its chat to publish a file; remove one here and its link stops working.</p>`;
  if (!st.pubFiles) return `<div class="box">${intro}<p class="muted">Loading…</p></div>`;
  const mb = n => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB', dis = st.busy ? ' disabled' : '';
  const t = ms => new Date(ms).toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'});
  const rows = st.pubFiles.files.map(f => `<div class="chat" style="flex-wrap:wrap"><span class="grow"><a href="${esc(f.url)}" target="_blank" rel="noopener"><b>${esc(f.name)}</b></a><br>
    <small class="muted">${esc(mb(f.size))} · ${esc(t(f.created))} · ${f.downloads} open${f.downloads === 1 ? '' : 's'}${f.by ? ' · ' + esc(f.by) : ''}</small></span>
    <button data-hook-copy="${esc(f.url)}">Copy link</button>
    ${st.confirm === 'pf:' + f.id ? `<button class="bad" data-pf-del-yes="${esc(f.id)}"${dis}>Remove</button><button data-confirm-no>Keep</button>` : `<button data-pf-del="${esc(f.id)}"${dis}>🗑</button>`}</div>`).join('');
  return `<div class="box">${intro}${rows || '<p class="muted">No public files yet.</p>'}
    <small class="muted" style="display:block;margin-top:8px">Workspace: ${esc(mb(st.pubFiles.used || 0))} of ${esc(mb(st.pubFiles.limit))} used · up to ${esc(mb(st.pubFiles.file_max))} a file.</small></div>`;
}
function mcpPopup() {  // one MCP server's tools, or its new token; over the MCP list
  if (st.section !== 'mcp' || !st.mcp) return '';
  const tok = st.confirm.startsWith('mcptoken:') && st.mcp.find(m => 'mcptoken:' + m.id === st.confirm), m = tok || st.mcp.find(x => x.id === st.mcpOpen);
  if (!m) return ''; const dis = st.busy ? ' disabled' : '';
  const body = tok ? `<form class="box" data-mcp-token-form="${esc(m.id)}"><label><small>New token</small><input name="mcpToken" type="password" autocomplete="off" placeholder="New token"></label>
      <div class="row" style="margin-top:8px"><button class="ok"${dis}>Save</button><button type="button" data-confirm-no>Cancel</button></div></form>`
    : `<div class="box"><table class="hist">${m.tools.map(t => `<tr><td><code>${esc(t.name)}</code></td><td><small>${esc(t.description)}</small></td></tr>`).join('') || '<tr><td><small>No tools listed. Press Test.</small></td></tr>'}</table></div>`;
  return `<dialog class="pool-dialog conn-dialog box" aria-label="MCP server" style="width:min(640px,calc(100% - 32px))"><div class="row"><button data-back ${tok ? 'data-confirm-no' : 'data-mcp-tools=""'}>← Back</button><b class="ttl grow">🔌 ${esc(m.name)} · ${tok ? 'Change token' : 'Tools'}</b></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${body}</dialog>`;
}
// MCP: the workspace's remote MCP servers (api-py/mcp_pool.py); each agent switches on its own
const MCP_TAG = {ready: 'on', needs_auth: 'off', error: 'bad'}, MCP_STATUS = {ready: 'Connected', needs_auth: 'Needs sign-in', error: 'Error'};
const AUTH_LABEL = {oauth: 'OAuth', token: 'Token', none: 'No sign-in'};
function mcpBox() {
  if (!sessionBrain(st.wire?.brain)) return '';
  if (!st.mcp) return '<div class="box"><p class="muted">Loading…</p></div>';
  const saved = st.wire.brain.mcp || [], on = st.mcpDraft || saved, dis = st.busy ? ' disabled' : '', a = st.mcpAdd;
  const use = st.mcp.length ? st.mcp.map(m => `<label><input style="width:auto" type="checkbox" name="agentMcp" value="${esc(m.id)}"${on.includes(m.id) ? ' checked' : ''}${dis}>
    <b>${esc(m.name)}</b> <span class="tag ${MCP_TAG[m.status] || ''}">${esc(MCP_STATUS[m.status] || m.status)}</span> <small class="muted">${m.tools.length} tools · ${esc(m.url)}</small></label>`).join('')
    : '<p class="muted">No MCP servers in this workspace yet. Add one below.</p>';
  const list = st.mcp.map(m => {
    return `<div class="auto"><div class="row"><b class="grow">${esc(m.name)}</b><span class="tag">${esc(AUTH_LABEL[m.auth])}${m.hint ? ' ' + esc(m.hint) : ''}</span><span class="tag ${MCP_TAG[m.status] || ''}">${esc(MCP_STATUS[m.status] || m.status)}</span></div>
      <small style="display:block">${esc(m.url)} · ${m.tools.length} tools · used by ${m.agents.length ? esc(m.agents.join(', ')) : 'no agent'}</small>
      ${m.error ? `<small style="display:block;margin-top:4px">${esc(m.error)}</small>` : ''}
      <div class="row">${m.auth === 'oauth' ? `<button class="${m.status === 'ready' ? '' : 'ok'}" data-mcp-auth="${esc(m.id)}"${dis}>${m.signed_in ? 'Sign in again' : 'Sign in'}</button>` : ''}
      ${m.auth === 'token' ? `<button data-mcp-token="${esc(m.id)}"${dis}>Change token</button>` : ''}<button data-mcp-test="${esc(m.id)}"${dis}>Test</button>
      <button data-mcp-tools="${esc(m.id)}">Tools</button>
      ${st.confirm === 'mcp:' + m.id ? `<button class="bad" data-mcp-del-yes="${esc(m.id)}"${dis}>Delete</button><button data-confirm-no>Keep</button>` : `<button data-mcp-del="${esc(m.id)}"${dis}>🗑</button>`}</div>
</div>`;
  }).join('');
  const blocked = st.signInUrl ? `<p class="note">Your browser blocked the sign-in tab. <a href="${esc(st.signInUrl)}" target="_blank" rel="noopener">Open the sign-in page</a></p>` : '';
  return blocked + `<div class="box"><span class="sec" style="margin-top:0">This agent uses</span><small class="muted" style="display:block">Its tools appear as mcp__&lt;name&gt;__… Changes apply in its current conversations, and its chats get a notice.</small>${use}${st.mcp.length ? saveRow('mcp', saved) : ''}</div>
    <div class="box"><span class="sec" style="margin-top:0">Workspace MCP servers</span><small class="muted" style="display:block">Shared by the agents of this workspace; each agent uses only the ones ticked for it.</small>${list}
    <form data-mcp-add style="margin-top:10px"><span class="sec">Add an MCP server</span>
      <div class="row"><input name="mcpName" placeholder="name (e.g. kymo)" value="${esc(a.name)}" style="width:150px"><input class="grow" name="mcpUrl" placeholder="https://…/mcp" value="${esc(a.url)}" style="width:auto"></div>
      <label><small>Sign-in</small><select name="mcpAuth">${['oauth', 'token', 'none'].map(x => `<option value="${x}"${a.auth === x ? ' selected' : ''}>${AUTH_LABEL[x]}${x === 'oauth' ? ' (sign in with the server in your browser)' : x === 'token' ? ' (an API key or token)' : ''}</option>`).join('')}</select></label>
      ${a.auth === 'token' ? `<div class="row"><input name="mcpHeader" value="${esc(a.header)}" title="Header the token goes in (Authorization sends Bearer <token>)" style="width:150px"><input class="grow" name="mcpTokenNew" type="password" autocomplete="off" placeholder="Token" style="width:auto"></div>` : ''}
      <div class="row" style="margin-top:8px"><button class="ok"${dis}>${a.auth === 'oauth' ? 'Add and sign in' : 'Add and connect'}</button></div></form></div>`;
}
async function loadMcp() { st.mcp = (await api('GET', '/_/mcp')).servers; st.signInUrl = ''; }
function signIn(url) {  // a new tab; if the browser blocks it, show the link instead of leaving Palverse
  const w = window.open(url, '_blank');
  if (w) { try { w.opener = null; } catch (e) {} st.note = 'Finish signing in in the new tab; this list updates when you come back.'; }
  else st.signInUrl = url;
}
const TABS = [['pool', 'All brains', poolBox], ['instructions', 'Instructions', instructionsBox], ['automations', 'Automations', automationsBox],
  ['tools', 'Tools', agentToolsBox], ['mcp', 'MCPs', mcpBox], ['connections', 'Connections', connectionsBox], ['connectors', 'Connectors', connectorsBox], ['webhooks', 'Webhooks', webhooksBox], ['workspace', 'Workspace', () => workspaceBox(st.ws, st.staff, true)], ['files', 'Public files', filesBox], ['computers', 'Computers', computersBox]];  // rows of three
// Agent Settings sections, grouped; thin line icons (stroke follows the text colour)
// All brains and Instructions open from the Assigned brain box.
// Connections are inside Connectors (one place for every account an agent's tools use)
const GROUPS = [['Capabilities', ['tools', 'mcp']],  // Connectors: ☰ menu → Resources (openConnectors)
 ['Workflows', ['automations', 'webhooks']], ['Files & devices', ['workspace', 'files', 'computers']]];
const ic = d => `<svg class="sic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const SVG = {
  workspace: FOLDER,
  pool: ic('<path d="M12 5a3 3 0 0 0-5.99.13 4 4 0 0 0-2.53 5.77 4 4 0 0 0 .56 6.59A4 4 0 0 0 12 18Z"/><path d="M12 5a3 3 0 0 1 5.99.13 4 4 0 0 1 2.53 5.77 4 4 0 0 1-.56 6.59A4 4 0 0 1 12 18Z"/><path d="M12 5v13"/>'),
  instructions: ic('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 9h6M9 13h6M9 17h3"/>'),
  tools: ic('<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94z"/>'),
  mcp: ic('<path d="M9 2v6M15 2v6"/><path d="M6 8h12v3a6 6 0 0 1-12 0Z"/><path d="M12 17v5"/>'),
  connectors: ic('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M17.5 14v7M14 17.5h7"/>'),
  connections: ic('<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'),
  automations: ic('<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M5 3 2 6M22 6l-3-3"/>'),
  webhooks: ic('<path d="M18 16.98h-5.99c-1.1 0-1.95.94-2.48 1.9A4 4 0 0 1 2 17c.01-.7.2-1.4.57-2"/><path d="m6 17 3.13-5.78c.53-.97.1-2.18-.5-3.1a4 4 0 1 1 6.89-4.06"/><path d="m12 6 3.13 5.73C15.66 12.7 16.9 13 18 13a4 4 0 0 1 0 8"/>'),
  files: ic('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
  computers: ic('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M2 20h20"/>'),
};
const ICON = {workspace: '📁', tools: '🧰', mcp: '🔌', pool: '🧠', instructions: '📝', automations: '⏰', connections: '🔗', webhooks: '🪝', files: '🌐', computers: '💻'};
function sectionButtons() {  // each section opens in its own popup with a Back button
  const list = TABS.filter(([id, , f]) => (id !== 'computers' || st.meta?.computers !== 0) && f());  // no computer connected: no Computers tile (☰ menu → Computers adds one)
  const why = st.wire?.brain?.type && !sessionBrain(st.wire.brain) ? '<p class="muted">Assign a hosted brain from the pool to use tools and MCP servers.</p>' : '';
  if (!list.length) return why;
  const btn = ([id, label]) => `<button data-section="${id}">${SVG[id] || ''}<span>${esc(label)}</span></button>`;
  return GROUPS.map(([title, ids]) => { const items = list.filter(t => ids.includes(t[0]));
    return items.length ? `<div class="sgroup"><span class="sglabel">${esc(title)}</span><div class="sections">${items.map(btn).join('')}</div></div>` : ''; }).join('') + why;
}
function sectionDialog() {
  const t = TABS.find(x => x[0] === st.section); const body = t && t[2]();
  if (!body) return '';
  return `<dialog class="pool-dialog sec-dialog${st.section === 'computers' ? ' wide' : st.section === 'workspace' || st.section === 'connectors' ? ' files' : st.section === 'tools' ? ' fit' : ''}" aria-label="${esc(t[1])}"><div class="row dhead"><button data-sw-back>← Back</button><b class="ttl grow" style="display:flex;align-items:center;gap:8px">${SVG[t[0]] || ICON[t[0]]} ${esc(t[1])}</b></div>
    ${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}${body}${askBox()}${['connectors', 'tools'].includes(st.section) && st.busy ? '<div class="swblk" role="status" aria-live="polite"><span class="spin" aria-hidden="true"></span><span>Working…</span></div>' : ''}</dialog>`;
}
function askBox() {  // a confirmation before Disconnect / Sign out (Connectors, Tools)
  const q = st.ask; if (!q) return '';
  return `<div class="swask" role="alertdialog" aria-label="${esc(q.title)}"><div class="box"><b class="ttl">${esc(q.title)}</b><p class="muted" style="margin:8px 0 14px">${esc(q.text)}</p>
    <div class="row" style="justify-content:flex-end;gap:8px"><button data-ask-no>Cancel</button><button class="bad" data-ask-yes>${esc(q.yes)}</button></div></div></div>`;
}
async function loadConn() { st.conn = await api('GET', P() + '/connections'); }
async function loadTab() {
  if ((st.section === 'tools' || st.section === 'connections') && st.wire?.brain && 'tools' in (st.meta || {})) await loadConn();
  if (st.section === 'mcp' && sessionBrain(st.wire?.brain)) await loadMcp();
  if (st.section === 'connectors') await loadConnectors();
  if (st.section === 'tools' && st.wire?.brain && 'tools' in (st.meta || {})) loadConnectors().then(() => render());  // Tools → Connectors: the list fills in when it's here
  if (st.section === 'automations') st.autos = (await api('GET', P() + '/automations')).automations;
  if (st.section === 'webhooks') { st.hookUrl = ''; await loadHooks(); }
  if (st.section === 'workspace') await openFolder(wsHelp(), st.ws.path).catch(e => { if (st.ws.path) return openFolder(wsHelp(), ''); throw e; });  // the folder is gone: the top
  if (st.section === 'files') st.pubFiles = await api('GET', P() + '/files');
  if (st.section === 'computers') { st.pairCode = null; st.compSetup = 'desktop'; st.compRoot = false; st.compBackground = false; st.compRename = ''; st.compTool = null; st.comps = await api('GET', CPATH() + '/computers'); }
  if (st.section === 'instructions' && st.wire?.brain?.type) { st.instr = await api('GET', P() + '/instructions'); st.instrText = st.instr.text || ''; }
}
function agentOptions() {  // left column, under Linked chats: its options, then Fire agent (moved here from the office popup, 2026-12-16)
  const opt = typeof st.meta?.reply_footer === 'boolean' && st.wire?.channel?.type === 'telegram', kind = window.__pvFireKind?.(st.staff);  // its option is about Telegram replies
  if (!opt && !kind) return '';
  const fire = kind ? `<button class="firel" data-agent-fire="${esc(kind)}"${st.busy ? ' disabled' : ''} title="${esc(kind === 'sb' ? 'Turns the Website Builder off: your websites stay online' : kind === 'ins' ? 'Turns Customer Insights off: needs and evidence are kept' : 'You see what would be lost first')}">${cic('fire')}<span>Fire agent</span></button>` : '';
  return `<div class="box" data-agent-options><b>Agent options</b>
    ${opt ? `<label class="row" style="margin:8px 0 0;cursor:pointer;flex-wrap:nowrap"><input name="replyFooter" type="checkbox" style="width:auto;flex:none"${st.meta.reply_footer ? ' checked' : ''}${st.busy ? ' disabled' : ''}>
      <span>Show token usage in Telegram replies</span></label>` : ''}
    ${fire ? `<div style="margin-top:12px;padding-top:10px;border-top:1px solid #ffffff1a">${fire}</div>` : ''}</div>`;
}
// Header buttons: icon + word; on phones only the icon shows (the word stays as the accessible name).
const headBtn = (data, icon, word, title, cls = '') => `<button class="hb${cls ? ' ' + cls : ''}" ${data} title="${esc(title)}" aria-label="${esc(word)}">${cic(icon)}<span>${esc(word)}</span></button>`;
function wsHelp() { const mine = st; return {w: st.ws, api, path: P() + '/workspace', render: () => { if (st.section === 'workspace') render(); }, live: () => st === mine && root.style.display !== 'none'}; }
function render() {
  if (root.style.display === 'none') return;  // a pending request may finish after dismissal
  const s = st.meta?.staff.find(x => x.staff === st.staff), w = st.wire;
  const title = st.renaming && s
    ? `<form class="rn" data-rename-staff><span aria-hidden="true">⚙️</span><input name="staffName" maxlength="60" required aria-label="Agent name" value="${esc(s.name)}"><button class="ok"${st.busy ? ' disabled' : ''}>Save</button><button type="button" data-rn-cancel>Cancel</button></form>`
    : `<h2>⚙️ ${esc(s?.name || 'Staff')}${s?.role && s.role !== s.name ? ` <small style="font-weight:500">(${esc(s.role)})</small>` : ''}</h2>${s ? headBtn('data-agent-chat', 'chat', 'Chat', 'Chat with this agent', 'pri') + headBtn('data-rn', 'rename', 'Rename', 'Rename this agent') + (window.__pvFireKind?.(st.staff) ? headBtn('data-agent-del', 'del', 'Delete', 'Delete this agent') : '') : ''}`;  // the boss cannot be deleted: no Delete
  const tl = root.querySelector('.sec-dialog .tlist')?.scrollTop || 0, keep = ['.wtree', '.wlist'].map(q => root.querySelector(q)?.scrollTop || 0), shownPath = root.querySelector('[data-workspace] .sel')?.dataset.wsOpen;
  root.classList.toggle('cws', !!st.compWs);  // ☰ menu → Computers: only its popup shows
  root.innerHTML = `<div class="window"><div class="head">${title}${w && (w.channel || w.brain) ? (w.enabled ? headBtn('data-enabled', 'pause', 'Pause', 'Stop this agent from answering until you resume it') : headBtn('data-enabled', 'resume', 'Resume', 'Let this agent answer again')) : ''}<button data-x aria-label="Close">✕</button></div>
    ${staffPicker()}${st.error ? `<p class="error" role="alert">${esc(st.error)}</p>` : ''}${st.note ? `<p class="note">${esc(st.note)}</p>` : ''}
    ${!st.wire ? (st.meta && !(st.meta.staff || []).length ? '<p class="muted">This workspace has no agents yet. Add one with ＋ AI Agent, or switch to the workspace that has your team (top-left menu).</p>' : '<p class="muted">Loading…</p>') : `<div class="grid"><div>${channelBox()}${agentOptions()}</div><div>${brainBox()}${sectionButtons()}</div></div>`}</div>${sectionDialog()}${agentDelDialog()}${cmpPopup()}${autoHistPopup()}${autoEditPopup()}${hookPopup()}${instrViewPopup()}${mcpPopup()}${sheetLogPopup()}${connPopup()}${poolPopup()}${watchPopup()}`;
  const brainSelect = root.querySelector('[name="brainId"]');
  if (brainSelect) brainSelect.value = w?.brain?.id || '';
  const secDialog = root.querySelector('.sec-dialog');
  if (secDialog) {
    secDialog.showModal(); { const x = secDialog.querySelector('.tlist'); if (x) x.scrollTop = tl; } ['.wtree', '.wlist'].forEach((q, i) => { const x = root.querySelector(q); if (x && (i === 0 || shownPath === st.ws.path)) x.scrollTop = keep[i]; }); if (st.secScroll) secDialog.scrollTop = st.secScroll;
    secDialog.addEventListener('scroll', () => { st.secScroll = secDialog.scrollTop; });
    secDialog.addEventListener('cancel', e => { e.preventDefault(); if (!st.poolPanel && !st.connPop) secDialog.querySelector('[data-sw-back]').click(); });
  }
  for (const dialog of root.querySelectorAll('.pool-dialog:not(.sec-dialog)')) {  // a connect popup, and the pool popup above it
    dialog.showModal();
    const screen = dialog.querySelector('.terminal .screen');
    if (screen) screen.scrollTop = screen.scrollHeight;
    dialog.addEventListener('cancel', e => {
      e.preventDefault();
      dialog.querySelector(popupDismiss + ', [data-pool-close]').click();
    });
  }
}
async function load() {
  st.meta = await api('GET');
  if (!st.myWs) try { st.myWs = (await api('GET', '/_/brain-pool/workspaces')).workspaces; } catch (e) { st.myWs = []; }  // where brains may be shared
  if (!st.staff || !st.meta.staff.some(s => s.staff === st.staff)) st.staff = (st.meta.staff.find(s => s.wiring) || st.meta.staff[0] || {}).staff;
  st.wire = st.staff ? await api('GET', '/' + encodeURIComponent(st.staff)) : null;
}
async function act(fn, note = '') {
  if (st.busy) return;
  const session = wiringSession;
  st.busy = true; st.error = ''; st.note = ''; render();
  try { await fn(); if (session === wiringSession && note) st.note = note; }
  catch (e) { if (session === wiringSession) st.error = e.message; }
  if (session !== wiringSession) return;
  st.busy = false; render();
}
const P = () => '/' + encodeURIComponent(st.staff);
const CPATH = () => st.compWs ? '/_' : P();  // ☰ menu → Computers: the workspace's list, not one agent's
let wiringSession = 0;
function close() {
  releaseTerminal();
  ++wiringSession;
  clearInterval(tick);
  if (root) {
    // Hiding a modal's parent leaves the page inert. Release nested dialogs first.
    for (const dialog of [...root.querySelectorAll('dialog[open]')].reverse()) dialog.close();
    root.style.display = 'none';
    root.replaceChildren();
  }
  if (renamed) location.reload();
  else dispatchEvent(new Event('pv-wiring-closed'));  // onboarding.js refreshes the Getting started card
}

export async function openConnectors() {  // ☰ menu → Connectors: the workspace's accounts, shown for the boss (the agents that have a tool use them)
  let staff = '';
  try { const r = await fetch('./api/agentchat', {credentials: 'same-origin'}); const a = (r.ok ? (await r.json()).agents : null) || []; staff = (a.find(x => x.boss) || a[0] || {}).staff || ''; } catch (e) {}
  if (!staff) return alert('Add an AI agent first: Connectors are used by your agents.');
  return openWiring(staff, 'connectors', true);
}
export const openComputers = () => openWiring('', 'computers', true);  // ☰ menu → Computers: add, rename, pause, delete; which agent may use one stays in Agent Settings
export async function openWiring(staff, section, compWs = false, brType = '') {  // section: open straight at it; brType: pool-add with that brain chosen (Onboarding)
  const session = ++wiringSession;
  st = fresh(staff); st.compWs = compWs;
  if (!document.getElementById('swcss')) { const c = document.createElement('style'); c.id = 'swcss'; c.textContent = css + terminalCss + filesCss + `
    #swp .pool-dialog{width:min(480px,calc(100% - 32px));max-height:85vh;box-sizing:border-box;overflow:auto;margin:auto;color:inherit;background:var(--pv-bg2)}
    #swp .pool-dialog::backdrop{background:#0009}
    #swp .sec-dialog.fit[open]{display:flex;flex-direction:column;overflow:hidden;max-height:calc(100dvh - 32px)}
    #swp .sec-dialog.fit>.dhead,#swp .sec-dialog.fit>.error,#swp .sec-dialog.fit>.note{flex:none}
    #swp .sec-dialog.fit>.tbox{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;margin-bottom:0}
    #swp .tbox>*{flex:none}#swp .tbox>.tlist{flex:1 1 auto;min-height:0;overflow:auto;margin:6px -4px 0;padding:0 4px}
    #swp .tbox>.row:last-child{margin-top:8px!important;padding-top:8px;border-top:1px solid #ffffff1a}
    #swp .tgh{display:block;margin-top:8px}
    #swp .sec-dialog{position:relative}#swp .swblk,#swp .swask{position:fixed;inset:0;z-index:20;display:flex;align-items:center;justify-content:center}
    #swp .swblk{flex-direction:column;gap:12px;background:#070c1ccc;color:#e8ecf6;font:600 15px system-ui;cursor:wait}#swp .swask{background:#070c1caa}#swp .swask .box{width:min(440px,calc(100% - 40px));box-shadow:0 18px 50px #000a;background:#141c30;border:1px solid #ffffff2b;border-radius:14px;padding:18px 20px;margin:0}
    #swp .spin{width:36px;height:36px;border-radius:50%;border:4px solid #ffffff2b;border-top-color:#8fb6ff;animation:swspin .8s linear infinite}@keyframes swspin{to{transform:rotate(360deg)}}
    #swp details.adv{margin-top:8px}#swp details.adv>summary{cursor:pointer;color:#9fb0cc;font-size:13px;margin:4px 0}
    #swp .firel{background:none!important;border:0!important;padding:4px 0!important;color:#ff8f8f!important;display:inline-flex;align-items:center;gap:7px;font-weight:500;cursor:pointer}#swp .firel:hover{text-decoration:underline}#swp .firel svg{width:17px;height:17px}
    .dchh{display:block;margin:8px 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#8fa0c0}
    .dchk{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}.dchk li{display:flex;gap:9px;align-items:flex-start;line-height:1.4}
    .dchk .ic{flex:none;width:18px;height:18px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;margin-top:1px;background:#ff6b6b26;color:#ff8f8f}
    .dchk.keep .ic{background:#3ad07a26;color:#7fe3a5}
    ${BAR_CSS('#swp')}
    #swp.cws .window{visibility:hidden}#swp.cws .window dialog{visibility:visible}
    `; document.head.appendChild(c); }
  if (!root) {
    root = document.createElement('div'); root.id = 'swp'; document.body.appendChild(root);
    root.addEventListener('click', e => {
      const menu = root.querySelector('.bmenu[open]'); if (menu && !menu.contains(e.target)) menu.open = false;
      const b = e.target.closest('button'); if (!b) { if (e.target === root) close(); return; } const d = b.dataset;
      for (const o of root.querySelectorAll('.off.show')) if (o !== b) o.classList.remove('show');
      if (d.why !== undefined) { b.classList.toggle('show'); return; }
      if (d.x !== undefined) return close();
      if (d.rn !== undefined) { st.renaming = true; st.error = st.note = ''; render(); const i = root.querySelector('[name="staffName"]'); if (i) { i.focus(); i.select(); } return; }
      if (d.rnCancel !== undefined) { st.renaming = false; return render(); }
      if (d.agentNew !== undefined) { st.newAgent = true; st.error = st.note = ''; render(); root.querySelector('[name="agentName"]')?.focus(); return; }
      if (d.agentNewCancel !== undefined) { st.newAgent = false; return render(); }
      if (d.agentFire !== undefined && d.agentFire !== 'custom') {  // a tool agent: turn the tool off (main.js __pvFire)
        b.disabled = true; Promise.resolve(window.__pvFire?.(st.staff, d.agentFire)).catch(er => { st.error = er.message; render(); }).finally(() => { b.disabled = false; }); return;
      }
      if (d.agentDel !== undefined || d.agentFire !== undefined) {  // an own agent: Fire = Delete, with what would be lost first
        const id = st.staff; st.confirm = 'agentdel'; st.agentImpact = null; st.error = st.note = ''; render();
        staffApi('GET', id, '/impact').then(j => { if (st.confirm === 'agentdel' && st.staff === id) { st.agentImpact = j; render(); } })
          .catch(e => { if (st.confirm === 'agentdel' && st.staff === id) { st.agentImpact = {error: 'Could not load the details: ' + e.message}; render(); } });
        return;
      }
      if (d.agentDelYes !== undefined) {
        const s = st.meta.staff.find(x => x.staff === st.staff);
        return act(async () => { await staffApi('DELETE', st.staff); st.confirm = ''; st.agentImpact = null; renamed = true; st.staff = ''; await load(); },
          `Deleted ${s ? s.name : 'the agent'}. The office updates when you close Agent Settings.`);
      }
      if (d.staff) return act(async () => { st = {...fresh(d.staff), meta: st.meta, busy: true}; await load(); });
      if (d.section) { st.section = d.section; st.secScroll = 0; st.error = st.note = st.confirm = ''; render(); return act(loadTab); }
      if (d.swBack !== undefined) {
        if (st.compWs) return close();  // opened from the menu: Back leaves
        const fromComputers = st.section === 'computers', fromInstr = st.section === 'instructions';
        st.sheetLog = null; st.hookOpen = st.hookUrl = ''; st.hookDetail = st.hookEvent = null;
        st.section = st.confirm = st.error = st.note = st.connOpen = ''; st.toolsDraft = st.mcpDraft = st.appsDraft = st.connectDraft = null;
        if (fromInstr) { st.section = 'workspace'; st.instrView = null; return act(loadTab); }  // it was opened from AGENT.md there
        return fromComputers ? act(load) : render();
      }
      if (d.saveTools !== undefined) return act(async () => { const cn = st.ctr?.connect, cnWant = st.connectDraft;
        st.wire = await api('PUT', P() + '/tools', {tools: st.toolsDraft || st.wire?.brain?.tools || [], ...(st.appsDraft ? {apps: st.appsDraft} : {})}); st.toolsDraft = st.appsDraft = null;
        if (cn && cnWant != null) { const ids = (st.wire?.brain?.mcp || []).filter(x => x !== cn.id); st.wire = await api('PUT', P() + '/mcp', {ids: cnWant ? [...ids, cn.id] : ids}); } st.connectDraft = null; },
        'Tools saved. The agent uses them from its next message, and its chats get a notice.');
      if (d.saveMcp !== undefined) return act(async () => { st.wire = await api('PUT', P() + '/mcp', {ids: st.mcpDraft}); st.mcpDraft = null; await loadMcp(); },
        'MCP servers saved. The agent uses them from its next message, and its chats get a notice.');
      if (d.autoRun || d.autoRerun) return act(async () => { await api('POST', P() + '/automations/' + encodeURIComponent(d.autoRun || d.autoRerun) + '/run', {rerun: !!d.autoRerun}); await loadTab(); },
        'Queued: it starts within a minute (after the agent finishes what it is doing) and reports in its chat.');
      if (d.autoEdit) { const a = st.autos.find(x => x.id === d.autoEdit); if (a) { st.autoEdit = {...autoDraft(a), id: a.id}; st.error = st.note = ''; } return render(); }
      if (d.autoToggle) return act(async () => { const a = st.autos.find(x => x.id === d.autoToggle); await api('PUT', P() + '/automations/' + encodeURIComponent(d.autoToggle), {enabled: !a.enabled}); await loadTab(); });
      const H = id => P() + '/webhooks/' + encodeURIComponent(id);
      if (d.hookCopy) { navigator.clipboard.writeText(d.hookCopy).catch(() => {}); if (d.copyIcon !== undefined) { b.textContent = '✅'; setTimeout(() => { b.textContent = '📋'; }, 1500); } else b.textContent = 'Copied'; return; }
      if (d.hookOpen) return act(async () => { st.hookUrl = ''; st.hookEvent = null; await loadHook(d.hookOpen); });
      if (d.hookBack !== undefined) { st.hookOpen = st.hookUrl = st.confirm = ''; st.hookDetail = st.hookEvent = null; return act(loadHooks); }
      if (d.hookEv) {
        if (st.hookEvent?.id === d.hookEv) { st.hookEvent = null; return render(); }
        return act(async () => { st.hookEvent = (await api('GET', H(st.hookOpen) + '/events/' + encodeURIComponent(d.hookEv))).event; });
      }
      if (d.hookToggle) return act(async () => { await api('PUT', H(d.hookToggle), {enabled: !st.hookDetail.webhook.enabled}); await loadHook(d.hookToggle); });
      if (d.hookRot) { st.confirm = 'hookrot:' + d.hookRot; return render(); }
      if (d.hookRotYes) return act(async () => { await api('PUT', H(d.hookRotYes), {rotate: true}); st.confirm = ''; await loadHook(d.hookRotYes); },
        'New URL made: the old one no longer works. Put the new one in the service that calls it.');
      if (d.sheetPick) { st.sheetPick = 'https://docs.google.com/spreadsheets/d/' + d.sheetPick; st.sheetFound = null; return render(); }
      if (d.watchPop !== undefined) { st.watchPop = true; st.watchOpen = ''; st.watchDetail = st.hookEvent = st.sheetFound = null; st.sheetPick = st.error = st.note = ''; return act(loadWatches); }
      if (d.watchOpen) return act(async () => { st.hookEvent = null; await loadWatch(d.watchOpen); });
      if (d.watchEv) {
        if (st.hookEvent?.id === d.watchEv) { st.hookEvent = null; return render(); }
        return act(async () => { st.hookEvent = (await api('GET', P() + '/webhooks/' + encodeURIComponent(st.watchOpen) + '/events/' + encodeURIComponent(d.watchEv))).event; });
      }
      if (d.watchDel) { st.confirm = 'watch:' + d.watchDel; return render(); }
      if (d.watchDelYes) return act(async () => { await api('DELETE', P() + '/watches/' + encodeURIComponent(d.watchDelYes)); st.confirm = st.watchOpen = ''; st.watchDetail = null; await loadWatches(); }, 'Stopped watching the sheet.');
      if (d.hookHdOff) return act(async () => { await api('DELETE', H(d.hookHdOff) + '/handler'); await loadHook(d.hookHdOff); }, 'Handler removed.');
      const CP = id => CPATH() + '/computers/' + encodeURIComponent(id), reloadComps = async () => { st.comps = await api('GET', CPATH() + '/computers'); };
      if (d.compShot) return compAction(d.compShot, 'screenshot');
      if (d.termClear !== undefined) {
        const t = st.compTool;
        t.history = []; t.index = undefined; t.saved = t.command = t.error = ''; t.result = null;
        render(); root.querySelector('[name="compCmd"]')?.focus(); return;
      }
      if (d.compCli) {
        const live = st.comps.computers.find(c => c.id === d.compCli)?.terminal_sessions;
        st.compTool = {id:d.compCli, kind:'run', command:'', timeout:120,
          terminal:live ? crypto.randomUUID().replaceAll('-', '') : null};
        render(); root.querySelector('[name="compCmd"]')?.focus(); return;
      }
      if (d.compToolClose !== undefined) { releaseTerminal(); st.compTool = null; return render(); }
      if (d.compView) return openDesktop(st.comps.computers.find(c => c.id === d.compView), st.meta.workspace);
      if (d.compPairClose !== undefined) { st.pairCode = null; return render(); }
      if (d.compSetup) { st.compSetup = d.compSetup; return render(); }
      if (d.compRename !== undefined) { st.compRename = d.compRename; render(); root.querySelector('[name="compName"]')?.select(); return; }  // '' = Cancel
      if (d.compAdd !== undefined) return act(async () => { st.compRoot = false; st.compBackground = false; st.pairCode = await api('POST', CPATH() + '/computers', {}); });
      if (d.compPause) return act(async () => { const c = st.comps.computers.find(x => x.id === d.compPause); await api('PUT', CP(c.id), {paused: !c.paused}); await reloadComps(); });
      if (d.compDel) { st.confirm = 'comp:' + d.compDel; return render(); }
      if (d.compDelYes) return act(async () => { await api('DELETE', CP(d.compDelYes)); st.confirm = ''; await reloadComps(); }, 'Deleted: its token no longer works.');
      if (d.wsOpen !== undefined) {
        const f = root.querySelector('[data-ws-import-form]'); if (f) Object.assign(st.ws.imp, {path: d.wsOpen, overwrite: f.elements.wsMode.value === 'replace', error: ''});  // the open form follows the folder
        return act(() => openFolder(wsHelp(), d.wsOpen));
      }
      if (d.wsEdit !== undefined) return void openText(wsHelp(), d.wsEdit);  // a text file: open it in the editor
      if (d.wsEditClose !== undefined) {  // ← Back: to the folder it was opened from (asks first when there are unsaved changes)
        const e = st.ws.edit; if (e && e.text != null && e.text !== e.saved && !confirm('Leave without saving your changes?')) return;
        st.ws.edit = null; return render(); }
      if (d.wsRename !== undefined) { st.ws.ren = {path: d.wsRename, name: d.wsRename.split('/').pop()}; st.ws.err = ''; render(); root.querySelector('[data-ws-rename-form] input')?.select(); return; }
      if (d.wsRenameCancel !== undefined) { st.ws.ren = null; return render(); }
      if (d.wsDel !== undefined) { if (!confirm(`Delete ${d.wsDel}? It cannot be undone.`)) return; return void deleteEntry(wsHelp(), d.wsDel); }
      if (d.wsTwist !== undefined) { const o = st.ws.open; o.has(d.wsTwist) ? o.delete(d.wsTwist) : o.add(d.wsTwist); return render(); }
      if (d.wsRefresh !== undefined) return act(loadTab);
      if (d.wsImport !== undefined) { st.ws.imp = {step: 'form', path: st.ws.path}; return render(); }
      if (d.wsImportClose !== undefined || d.wsImportCancel !== undefined) { st.ws.imp = null; return render(); }
      if (d.pfDel) { st.confirm = 'pf:' + d.pfDel; return render(); }
      if (d.pfDelYes) return act(async () => { await api('DELETE', P() + '/files/' + encodeURIComponent(d.pfDelYes)); st.confirm = ''; st.pubFiles = await api('GET', P() + '/files'); }, 'Removed: its link no longer works.');
      if (d.hookDel) { st.confirm = 'hook:' + d.hookDel; return render(); }
      if (d.hookDelYes) return act(async () => { await api('DELETE', H(d.hookDelYes)); st.confirm = st.hookOpen = ''; st.hookDetail = st.hookEvent = null; await loadHooks(); }, 'Webhook deleted.');
      if (d.mcpAuth) return act(async () => { signIn((await api('POST', '/_/mcp/' + encodeURIComponent(d.mcpAuth) + '/auth', {})).authorize_url); });
      if (d.mcpTest) return act(async () => { await api('POST', '/_/mcp/' + encodeURIComponent(d.mcpTest) + '/test', {}); await loadMcp(); });
      if (d.mcpTools !== undefined) { st.mcpOpen = d.mcpTools; st.error = ''; return render(); }  // '' = Back to the list
      if (d.mcpToken) { st.confirm = 'mcptoken:' + d.mcpToken; return render(); }
      if (d.mcpDel) { st.confirm = 'mcp:' + d.mcpDel; return render(); }
      if (d.mcpDelYes) return act(async () => { await api('DELETE', '/_/mcp/' + encodeURIComponent(d.mcpDelYes)); st.confirm = ''; st.wire = await api('GET', P()); await loadMcp(); }, 'MCP server removed from the workspace and its agents.');
      if (d.autoHist !== undefined) { st.autoOpen = d.autoHist; st.note = st.error = ''; return render(); }  // '' = Back to the list
      if (d.autoDel) { st.confirm = 'auto:' + d.autoDel; return render(); }
      if (d.autoDelYes) return act(async () => { await api('DELETE', P() + '/automations/' + encodeURIComponent(d.autoDelYes)); st.confirm = ''; await loadTab(); }, 'Automation deleted.');
      if (d.agentChat !== undefined) { const who = st.staff; close(); return void openAgentChat(window.PV_ME, who); }  // Chat with this agent
      if (d.enabled !== undefined) return act(async () => { st.wire = await api('PUT', P(), {enabled: !st.wire.enabled}); st.meta = await api('GET'); });
      if (d.changeBot !== undefined) { st.changeBot = true; st.token = ''; return render(); }
      if (d.cancelBot !== undefined) { st.changeBot = false; st.token = ''; return render(); }
      if (d.removeChannel !== undefined) { st.confirm = 'channel'; return render(); }
      if (d.assignAll !== undefined) return act(async () => {  // api-py/onboarding.py: every agent without a brain gets this one
        const r = await fetch('./api/onboarding/assign', {method: 'POST', credentials: 'same-origin', headers: {'content-type': 'application/json'}, body: JSON.stringify({brain: d.assignAll})});
        const out = await r.json().catch(() => ({})); if (!r.ok) throw Error(out.error || 'Could not give the brain to the agents.');
        st.poolPanel = st.offerAssign = ''; st.meta = await api('GET');
        st.note = out.given_to?.length ? `${out.given_to.join(', ')} now use${out.given_to.length > 1 ? '' : 's'} this brain.` : 'Every agent already has a brain.';
      }, '');
      if (d.assignBrain !== undefined) return act(async () => {
        st.wire = await api('PUT', P() + '/brain', {id: d.assignBrain});
        st.poolPanel = st.offerAssign = ''; st.meta = await api('GET');
      }, `${staffLabel()} now uses this brain.`);
      if (d.connGo) { st.connPop = d.connGo; st.error = st.note = st.confirm = ''; render(); return st.conn ? undefined : act(loadConn); }
      if (d.sheetLog !== undefined) return act(async () => { st.sheetLog = (await api('GET', P() + '/sheet-changes')).changes; });
      if (d.sheetLogClose !== undefined) { st.sheetLog = null; return render(); }
      if (d.connOpen) { st.connPop = d.connOpen; st.confirm = st.error = st.note = ''; return render(); }  // its own popup over the list
      if (d.connCancel !== undefined && st.autoEdit) { st.autoEdit = null; st.error = ''; return act(loadTab); }  // back to the Automations list
      if (d.connCancel !== undefined && st.watchPop) {  // the watch popup: a watch -> the list -> closed
        if (st.watchOpen) { st.watchOpen = st.confirm = ''; st.watchDetail = st.hookEvent = null; return act(loadWatches); }
        st.watchPop = false; st.error = st.note = ''; return render();
      }
      if (d.connCancel !== undefined) { st.connOpen = st.connPop = st.error = ''; return render(); }
      if (d.connOff) { const app = (st.ctr?.groups || []).flatMap(g => g.apps).find(a => a.builtin === d.connOff), nm = d.connOff === 'composio' ? 'the Composio API key' : (app?.name || d.connOff);
        st.ask = { kind: 'conn', id: d.connOff, title: `Disconnect ${nm}?`, text: d.connOff === 'composio' ? 'Your agents lose the apps that come through the API key (Sign in with Composio is not affected). You can add a key again later.' : `Your agents can no longer use ${nm} until you connect it again.`, yes: 'Disconnect' }; return render(); }
      if (d.askNo !== undefined) { st.ask = null; return render(); }
      if (d.askYes !== undefined && st.ask) { const q = st.ask; st.ask = null;
        if (q.kind === 'conn') return act(async () => { const r = await api('DELETE', P() + '/connections/' + encodeURIComponent(q.id)); st.conn = {...st.conn, ...r}; st.meta = await api('GET'); await loadConnectors(); st.note = r.note || 'Disconnected.'; });
        if (q.kind === 'cmp') return act(async () => { const r = await api('DELETE', P() + '/connections/composio/apps/' + encodeURIComponent(q.id)); if (st.cmp) st.cmp.apps = r.apps; await loadConnectors(); st.note = r.note || 'App disconnected.'; });
        if (q.kind === 'signout') return act(async () => { const r = await api('DELETE', P() + '/connections/composio/signin'); await loadConnectors(); st.note = r.note || 'Signed out of Composio.'; });
      }
      if (d.cmpOpen !== undefined) { st.cmp = {apps: null, list: null, q: ''}; st.error = st.note = st.confirm = ''; return act(() => loadCmp()); }
      if (d.cmpClose !== undefined) { st.cmp = null; st.error = st.note = st.confirm = ''; return render(); }
      if (d.cmpRefresh !== undefined) return act(() => loadCmp(true, false));
      if (d.ctrRefresh !== undefined) return act(loadConnectors);
      if (d.cmpSignin !== undefined) {  // Sign in with Composio: a new tab; Connectors reloads when you come back
        const tab = window.open('', '_blank');
        return act(async () => { try { const r = await api('POST', P() + '/connections/composio/signin', {}); if (tab) tab.location = r.url; else location.assign(r.url); } catch (e) { if (tab) tab.close(); throw e; } });
      }
      if (d.cmpSignout !== undefined) { st.ask = { kind: 'signout', title: 'Sign out of Composio?', text: 'Your agents lose the apps in your Composio account until you sign in again. Your apps stay connected in Composio.', yes: 'Sign out' }; return render(); }
      if (d.cmpLink) {
        if (st.section === 'tools') (st.picks ||= new Set()).add(d.cmpLink);  // ticked once its sign-in is done (autoPick)
        const tab = window.open('', '_blank');  // opened now (a click), filled when Composio answers: popup blockers allow it
        return act(async () => {
          try { const r = await api('POST', P() + '/connections/composio/link', {toolkit: d.cmpLink}); if (tab) tab.location = r.url; else location.assign(r.url); }
          catch (e) { if (tab) tab.close(); throw e; }
        }, 'Finish signing in in the new tab, then press ↻ Refresh.');
      }
      if (d.cmpDel) { const app = (st.ctr?.groups || []).flatMap(g => g.apps).find(a => a.account === d.cmpDel), nm = app?.name || 'this app';
        st.ask = { kind: 'cmp', id: d.cmpDel, title: `Disconnect ${nm}?`, text: `Your agents can no longer use ${nm}. Connect it again any time.`, yes: 'Disconnect' }; return render(); }
      if (d.cmpDelYes) return act(async () => { const r = await api('DELETE', P() + '/connections/composio/apps/' + encodeURIComponent(d.cmpDelYes)); st.confirm = ''; if (st.cmp) st.cmp.apps = r.apps; if (st.section === 'connectors') await loadConnectors(); }, 'App disconnected.');
      if (d.connOffYes) return act(async () => { const r = await api('DELETE', P() + '/connections/' + encodeURIComponent(d.connOffYes)); st.conn = {...st.conn, ...r}; st.confirm = ''; st.meta = await api('GET'); if (st.section === 'connectors') await loadConnectors(); }, 'Disconnected.');
      if (d.mailOauth) {
        const f = b.closest('form');
        return act(async () => { signIn((await api('POST', P() + '/connections/email/oauth', {provider: d.mailOauth, name: f.elements.name.value, send_mode: f.elements.send_mode.value})).authorize_url); });
      }
      if (d.driveOauth !== undefined) return act(async () => { signIn((await api('POST', P() + '/connections/drive/oauth', {})).authorize_url); });
      if (d.llmAdd !== undefined) { st.poolPanel = 'addllm'; st.llmProv = d.llmAdd || ''; st.error = st.note = ''; return render(); }  // Connectors → AI: that provider
      if (d.llmDel) { st.confirm = 'llm:' + d.llmDel; return render(); }
      if (d.llmDelYes) return act(async () => { const r = await api('DELETE', '/_/llm/' + encodeURIComponent(d.llmDelYes)); st.meta.llm = r.keys; if (st.conn) st.conn.llm = r.keys; st.confirm = ''; }, 'AI key deleted.');
      if (d.poolContinue !== undefined && !st.busy) { st.poolPanel = st.offerAssign = st.confirm = st.error = st.note = ''; st.browserLogin = null; return render(); }
      if (d.poolClose !== undefined && !st.busy) { st.poolPanel = st.offerAssign = st.confirm = st.error = st.note = ''; st.browserLogin = null; return render(); }
      if (d.shareSave) {
        const picked = [...root.querySelectorAll('[name="shareWs"]:checked')].map(x => x.value);  // read before act() re-renders (that resets the ticks)
        return act(async () => {
          const r = await api('PUT', '/_/brain-pool/' + encodeURIComponent(d.shareSave) + '/share', {workspaces: picked});
          st.meta = await api('GET'); st.confirm = '';
          const names = r.shared_with.map(id => (st.myWs || []).find(w => w.id === id)?.name || id);
          st.note = (names.length ? 'Shared with ' + names.join(', ') + '.' : 'Not shared with any other workspace.')
            + (r.unassigned ? ` ${r.unassigned} agent${r.unassigned === 1 ? '' : 's'} in other workspaces lost this brain.` : '');
        });
      }
      if (d.poolMove) return act(async () => {
        const ids = (st.meta.pool || []).map(b => b.id), i = ids.indexOf(d.poolMove), j = i + Number(d.dir);
        if (i < 0 || j < 0 || j >= ids.length) return;
        [ids[i], ids[j]] = [ids[j], ids[i]];
        await api('PUT', '/_/brain-rotation', {order: ids}); st.meta = await api('GET');
      });
      if (d.poolOpen || d.poolEdit || d.poolDelete || d.poolShare) {
        st.poolPanel = d.poolOpen || d.poolEdit || d.poolDelete || d.poolShare;
        st.confirm = d.poolEdit ? 'edit' : d.poolDelete ? 'delete' : d.poolShare ? 'share' : '';
        st.error = st.note = st.reconnectAuth = ''; st.browserLogin = null;
        return render();
      }
      if (d.browserLogin !== undefined) return act(() => updateBrowserLogin(st.poolPanel, 'POST'));
      if (d.reconnect !== undefined) {
        const auth = st.meta.pool.find(b => b.id === st.poolPanel).auth;
        st.reconnectAuth = keyOnly(st.meta.pool.find(b => b.id === st.poolPanel).type) ? 'token' : canKeys() && authLabels[auth] ? auth : 'login';  // Fireworks AI: a new key
        st.error = st.note = '';
        return render();
      }
      if (d.reconnectCancel !== undefined) { st.reconnectAuth = ''; st.error = ''; return render(); }
      if (d.deleteInstance) return act(async () => {
        const r = await api('DELETE', '/_/brain-pool/' + encodeURIComponent(d.deleteInstance), {detach: true});  // the popup listed the agents it is taken from
        st.poolPanel = st.confirm = ''; st.meta = await api('GET');
        if (st.staff && st.wire?.brain?.id === d.deleteInstance) st.wire = await api('GET', P());
        st.note = r.detached ? `Brain deleted. ${r.detached} agent${r.detached === 1 ? '' : 's'} now ha${r.detached === 1 ? 's' : 've'} no brain.` : 'Brain deleted.';
      });
      if (d.unlink) { st.confirm = 'chat:' + d.unlink; return render(); }
      if (d.confirmNo !== undefined) { st.confirm = ''; return render(); }
      if (d.removeChannelYes !== undefined) return act(async () => { st.wire = await api('DELETE', P() + '/channel'); st.confirm = ''; st.meta = await api('GET'); }, 'Bot removed and its chats unlinked.');
      if (d.detachBrain !== undefined) return act(async () => {
        st.wire = await api('DELETE', P() + '/brain');
        st.meta = await api('GET');
      }, 'Brain detached.');
      if (d.unlinkYes) return act(async () => { st.wire = await api('DELETE', P() + '/chats/' + encodeURIComponent(d.unlinkYes)); st.confirm = ''; }, 'Chat unlinked.');
      if (d.instrLoad !== undefined) return act(async () => { st.instr = await api('GET', P() + '/instructions'); st.instrText = st.instr.text || ''; });
      if (d.instrSave !== undefined) return act(async () => { st.instr = await api('PUT', P() + '/instructions', {text: st.instrText}); st.instrText = st.instr.text; st.instrView = null; }, 'Instructions saved. The agent follows them from its next message.');
      if (d.instrView) return act(async () => { st.instrView = await api('GET', P() + '/instructions/' + encodeURIComponent(d.instrView)); });
      if (d.instrClose !== undefined) { st.instrView = null; return render(); }
      if (d.instrRestore !== undefined) return act(async () => { st.instr = await api('PUT', P() + '/instructions', {text: st.instrView.text}); st.instrText = st.instr.text; st.instrView = null; }, 'Earlier version restored.');
      if (d.pair !== undefined) return act(async () => { st.wire = await api('POST', P() + '/pair', {}); }, 'Link code created: open the link in Telegram within 30 minutes.');
    });
    root.addEventListener('keydown', e => {
      if (e.target.name === 'compCmd') commandKey(e, st.compTool);
    });
    root.addEventListener('input', e => {
      if (e.target.name === 'wsText' && st.ws?.edit) { st.ws.edit.text = e.target.value; const x = root.querySelector('[data-ws-state]'); if (x) x.textContent = st.ws.edit.text !== st.ws.edit.saved ? 'Not saved yet' : 'Saved'; }  // kept across redraws
      if (e.target.name === 'wsName' && st.ws?.ren) st.ws.ren.name = e.target.value;
      const n = e.target.name;
      if (n === 'toolQuery') {  // Tools: keyword filter; the box keeps focus and caret over the re-render
        const v = e.target.value, at = e.target.selectionStart; st.toolQuery = v; render();
        const x = root.querySelector('[name="toolQuery"]'); if (x) { x.focus(); x.setSelectionRange(at, at); } return;
      }
      if (n === 'compCmd') { st.compTool.draft = e.target.value; st.compTool.index = undefined; }
      if (['token', 'brainName', 'instrText'].includes(n)) st[n] = e.target.value;
      if (n === 'mcpName') st.mcpAdd.name = e.target.value; if (n === 'mcpUrl') st.mcpAdd.url = e.target.value; if (n === 'mcpHeader') st.mcpAdd.header = e.target.value;
    });
    bindModelHints(root);  // the line under a Fireworks model picker: what the chosen model is best at, its price
    root.addEventListener('change', e => {
      if (e.target.name === 'compTimeout') st.compTool.timeout = +e.target.value;
      const n = e.target.name, value = e.target.value;
      if (n === 'toolGroup') { st.toolGroup = value; render(); const y = root.querySelector('.sec-dialog .tlist'); if (y) y.scrollTop = 0; return; }  // Tools: group dropdown
      if (n === 'toolQuery') return;
      if (n === 'replyFooter') {
        const enabled = e.target.checked;
        return act(async () => {
          const saved = await api('PUT', '/_/reply-footer', {enabled});
          st.meta.reply_footer = saved.reply_footer;
        }, enabled ? 'On for all agents: Telegram replies end with the brain, time and tokens used.' : 'Off for all agents: Telegram replies no longer show token usage.');
      }
      if (n === 'poolRotate') {
        const enabled = e.target.checked;
        return act(async () => { st.meta.rotation = await api('PUT', '/_/brain-rotation', {enabled}); },
          enabled ? 'Auto-rotate is on: agents move to the next working brain when theirs fails.' : 'Auto-rotate is off.');
      }
      if (n === 'apiProvider') { st.apiProvider = value; st.model = ''; return render(); }  // its models follow the provider
      if (['chType', 'model'].includes(n)) st[n] = value;
      if (n === 'mcpAuth') { st.mcpAdd.auth = value; return render(); }
      if (e.target.dataset.compBackground !== undefined) { st.compBackground = e.target.checked; return render(); }
      if (e.target.dataset.compRoot !== undefined) { st.compRoot = e.target.checked; return render(); }
      if (e.target.dataset.compAllow) { const id = e.target.dataset.compAllow, on = e.target.checked;
        return act(async () => { await api('PUT', CPATH() + '/computers/' + encodeURIComponent(id), {allow: on}); st.comps = await api('GET', CPATH() + '/computers'); }); }
      if (e.target.dataset.hookAgent) {  // which agent posts a note for each event ('' = nobody)
        const id = e.target.dataset.hookAgent;
        return act(async () => { await api('PUT', P() + '/webhooks/' + encodeURIComponent(id), {notify_agent: value}); await loadHook(id); });
      }
      if (n === 'mailProvider') { st.mailProvider = value; return render(); }
      if (n === 'aeMode' && st.autoEdit) { autoGrab(e.target.form); return render(); }
      if (n === 'agentMcp') { st.mcpDraft = [...root.querySelectorAll('[name="agentMcp"]:checked')].map(field => field.value); st.note = ''; return render(); }
      if (n === 'agentConnect') { st.connectDraft = e.target.checked; st.note = ''; return render(); }
      if (n === 'agentApp') {  // its Composio apps: the same as agentTool, for the apps shown
        const shown = [...root.querySelectorAll('[name="agentApp"]')].map(f => f.value);
        st.appsDraft = [...(st.appsDraft || appsSaved()).filter(id => !shown.includes(id)), ...[...root.querySelectorAll('[name="agentApp"]:checked')].map(f => f.value)];
        st.note = ''; return render();
      }
      if (n === 'agentTool') {  // ticks of the tools shown; those a group filter hides keep their state
        const shown = [...root.querySelectorAll('[name="agentTool"]')].map(f => f.value);
        st.toolsDraft = [...(st.toolsDraft || st.wire?.brain?.tools || []).filter(id => !shown.includes(id)), ...[...root.querySelectorAll('[name="agentTool"]:checked')].map(f => f.value)];
        st.note = ''; return render();
      }
      if (n === 'brainId' && value) return act(async () => {
        st.wire = await api('PUT', P() + '/brain', {id: value});
        st.meta = await api('GET');
      }, 'Brain assigned.');
      if (n === 'reconnectAuth') { st.reconnectAuth = value; render(); }
      if (n === 'brType') { st.brType = value; st.model = brainDef(value)?.default_model || ''; st.auth = keyOnly(value) ? 'token' : 'login'; render(); }
      if (n === 'auth') { st.auth = value; render(); }
    });
    root.addEventListener('submit', e => {
      e.preventDefault(); const f = e.target;
      if (f.matches('[data-sheet-find]')) {
        const q = f.elements.sheetQ.value.trim();
        return act(async () => { st.sheetFound = (await api('POST', P() + '/webhooks/sheets', {q})).sheets; if (!st.sheetFound.length) st.note = 'No sheet found with that name.'; });
      }
      if (f.matches('[data-watch-add]')) {
        const e = f.elements, body = {sheet: e.sheet.value.trim(), range: e.range.value.trim(), every_min: +e.every.value, prompt: e.hdPrompt.value.trim()};  // read before act() re-renders
        return act(async () => { const r = await api('POST', P() + '/watches', body); st.sheetFound = null; st.sheetPick = ''; await loadWatches(); await loadWatch(r.watch.id); },
          'Watching the sheet. The first check keeps a copy; each change after that shows here.');
      }
      if (f.matches('[data-auto-save]')) {
        autoGrab(f); const d = st.autoEdit, body = autoBody(d);  // read before act() re-renders
        if (typeof body === 'string') { st.error = body; return render(); }
        return act(async () => { await api('PUT', P() + '/automations/' + encodeURIComponent(d.id), body); st.autoEdit = null; await loadTab(); }, 'Automation saved.');
      }
      if (f.matches('[data-watch-how]')) {
        const id = f.dataset.watchHow, prompt = f.elements.hdPrompt.value.trim();  // read before act() re-renders
        return act(async () => { await api('PUT', P() + '/watches/' + encodeURIComponent(id), {prompt}); await loadWatch(id); },
          prompt ? 'Saved: the agent acts on the next change as you wrote.' : 'Saved: the agent posts a short note for each change.');
      }
      if (f.matches('[data-hook-handler]')) {
        const id = f.dataset.hookHandler, agent = f.elements.hdAgent.value, prompt = f.elements.hdPrompt.value.trim();  // read before act() re-renders
        if (agent && !prompt) { st.error = 'Write what the agent should do with each event.'; return render(); }
        return act(async () => {
          await api(agent ? 'PUT' : 'DELETE', P() + '/webhooks/' + encodeURIComponent(id) + '/handler', agent ? {agent, prompt} : undefined);
          await loadHook(id);
        }, agent ? 'Handler saved: the agent acts on the next event.' : 'Handler removed.');
      }
      if (f.matches('[data-hook-add]')) {
        const name = f.elements.hookName.value.trim(), agent = f.elements.hookAgent?.value || '';  // read before act() re-renders
        return act(async () => {
          const r = await api('POST', P() + '/webhooks', {name, notify_agent: agent});
          await loadHook(r.webhook.id); st.hookUrl = r.webhook.url;
        }, 'Webhook created. Copy its URL into the service that should call it.');
      }
      if (f.matches('[data-cmp-search]')) { st.cmp.q = f.elements.q.value.trim(); st.cmp.list = null; return act(() => loadCmp(false, true)); }
      if (f.matches('[data-new-agent]')) {
        const name = f.elements.agentName.value.trim();
        if (name.length < 2) { st.error = 'Enter a name of at least 2 characters.'; return render(); }
        return act(async () => { const j = await staffApi('POST', '', '', {name}); st.newAgent = false; renamed = true; st.staff = j.bot.id; await load(); },
          `Created ${name}. Connect a channel and a brain below; the office shows it when you close Agent Settings.`);
      }
      if (f.matches('[data-rename-staff]')) {
        const name = f.elements.staffName.value.trim();
        if (name.length < 2) { st.error = 'Enter a name of at least 2 characters.'; return render(); }
        return act(async () => { await renameStaff(st.staff, name); st.renaming = false; renamed = true; st.meta = await api('GET'); },
          'Renamed. The office shows the new name when you close Agent Settings.');
      }
      if (f.matches('[data-channel]')) return act(async () => { st.wire = await api('PUT', P() + '/channel', {type: st.chType, token: st.token.trim()}); st.token = ''; st.changeBot = false; st.meta = await api('GET'); },
        'Bot connected. Open the link code below in Telegram to link your chat.');
      if (f.matches('[data-edit-brain]')) {
        const body = {name: f.elements.name.value, ...(f.elements.model.disabled ? {} : {model: f.elements.model.value})};
        return act(async () => {
          await api('PUT', '/_/brain-pool/' + encodeURIComponent(f.dataset.editBrain), body);
          st.confirm = st.poolPanel = '';
          await load();
        }, 'Brain saved. A new model is used from the next message.');
      }
      if (f.matches('[data-verify-instance]')) {
        if (f.elements.loginCode) {
          const code = f.elements.loginCode.value.trim();
          return act(() => updateBrowserLogin(f.dataset.verifyInstance, 'PUT', {code}));
        }
        const connection = {credential: f.elements.credential?.value || '', token: f.elements.brainToken?.value || ''};
        if (st.reconnectAuth) connection.auth = st.reconnectAuth;
        return act(() => verifyInstance(f.dataset.verifyInstance, connection), 'Connection verified.');
      }
      if (f.matches('[data-ws-edit-form]')) return void saveText(wsHelp(), f.elements.wsText.value);
      if (f.matches('[data-ws-rename-form]')) return void renameEntry(wsHelp(), f.elements.wsName.value);
      if (f.matches('[data-ws-import-form]')) return void runImport(wsHelp(), f.elements.wsZip.files[0], f.elements.wsMode.value === 'replace');
      if (f.matches('[data-pool]')) {
        const credential = f.elements.credential?.value || '';
        const token = f.elements.brainToken?.value || '';
        return act(async () => {
          const apiProv = f.elements.apiProvider?.value;  // AI API (direct)
          const instance = await api('POST', '/_/brain-pool', apiProv ? {name: st.brainName, type: st.brType, provider: apiProv, model: f.elements.model?.value || '', auth: 'token', token}
            : {name: st.brainName, type: st.brType, model: st.model, auth: st.auth, token});
          st.brainName = '';
          st.meta.pool.push({...instance, assigned_count: 0}); st.poolPanel = st.offerAssign = instance.id;
          if (instance.auth === 'login') await updateBrowserLogin(instance.id, 'POST');
          else {
            await verifyInstance(instance.id, {credential});
            st.note = 'Brain added and verified.';
          }
        });
      }
      if (f.matches('[data-conn]')) {
        const body = Object.fromEntries([...new FormData(f)].filter(([k]) => k !== 'mailProvider'));
        if (f.dataset.conn === 'email') body.provider = st.mailProvider;
        return act(async () => { const r = await api('PUT', P() + '/connections/' + encodeURIComponent(f.dataset.conn), body); st.conn = {...st.conn, ...r}; st.connOpen = st.connPop = ''; st.note = r.note; if (st.section === 'connectors') await loadConnectors();
          const sk = BUILTIN_SKILL[f.dataset.conn];  // connected from Tools: this agent uses it (ticked and saved)
          if (st.section === 'tools' && sk && st.conn?.tools?.[f.dataset.conn]?.state === 'connected' && !(st.wire?.brain?.tools || []).includes(sk)) {
            st.wire = await api('PUT', P() + '/tools', {tools: [...(st.wire?.brain?.tools || []), sk]}); if (st.toolsDraft) st.toolsDraft = [...new Set([...st.toolsDraft, sk])]; st.note = 'Connected and ticked for ' + staffLabel() + '.'; }
          st.meta = await api('GET'); });
      }
      if (f.matches('[data-conn-settings]')) {
        const body = Object.fromEntries(new FormData(f));
        return act(async () => { const r = await api('PUT', P() + '/connections/email/settings', body); st.conn = {...st.conn, ...r}; st.connOpen = st.connPop = ''; st.note = r.note; });
      }
      if (f.matches('[data-llm-form]')) {
        const body = Object.fromEntries(new FormData(f));
        return act(async () => { const r = await api('POST', '/_/llm', body); st.meta.llm = r.keys; if (st.conn) st.conn.llm = r.keys; st.poolPanel = ''; st.note = `${r.key.name} added to your AI keys.`; });
      }
      if (f.matches('[data-mcp-add]')) {
        const a = st.mcpAdd, token = f.elements.mcpTokenNew?.value || '';
        return act(async () => {
          const r = await api('POST', '/_/mcp', {name: a.name.trim(), url: a.url.trim(), auth: a.auth, header: a.header.trim(), token});
          st.mcpAdd = {name: '', url: '', auth: a.auth, header: 'Authorization', token: ''}; await loadMcp();
          if (r.authorize_url) signIn(r.authorize_url);
          else st.note = r.server.status === 'ready' ? `${r.server.name} connected: ${r.server.tools.length} tools. Tick it above to give it to this agent.` : `${r.server.name} added, but: ${r.server.error}`;
        });
      }
      if (f.matches('[data-comp-cli-form]')) { const command = f.elements.compCmd.value; if (command.trim() && !f.querySelector('button.run').disabled && !st.compTool?.running) compAction(f.dataset.compCliForm, 'run', command, +f.elements.compTimeout.value); return; }
      if (f.matches('[data-comp-rename-form]')) return act(async () => {
        const name = f.elements.compName.value.trim(); if (!name) return;
        await api('PUT', CPATH() + '/computers/' + encodeURIComponent(f.dataset.compRenameForm), {name}); st.compRename = ''; st.comps = await api('GET', CPATH() + '/computers');
      }, 'Computer renamed.');
      if (f.matches('[data-mcp-token-form]')) return act(async () => {
        const r = await api('PUT', '/_/mcp/' + encodeURIComponent(f.dataset.mcpTokenForm), {token: f.elements.mcpToken.value}); st.confirm = ''; await loadMcp();
        st.note = r.server.status === 'ready' ? 'Token saved and connected.' : 'Token saved, but: ' + r.server.error;
      });
    });
    const back = () => { if (root.style.display !== 'none' && !st.busy) { if (st.section === 'mcp') act(loadMcp); if ((st.section === 'connectors' || st.section === 'tools') && !st.connPop) act(loadConnectors); if (st.section === 'connections' || st.connPop) act(async () => { const open = st.connPop || st.connOpen; await loadConn(); st.meta = await api('GET'); /* the Tools list too: a newly connected tool can be ticked */ if (open && st.conn.tools[open]?.state === 'connected') st.connOpen = st.connPop = ''; }); } };  // after an OAuth sign-in in another tab
    addEventListener('storage', e => { if (['pv-mcp-auth', 'pv-mail-auth', 'pv-drive-auth'].includes(e.key)) back(); });
    addEventListener('focus', back);
    addEventListener('keydown', e => { if (e.key === 'Escape' && !document.querySelector('#pv-desktop') && root.style.display !== 'none') { e.preventDefault(); e.stopImmediatePropagation(); if (st.ws?.edit) { root.querySelector('[data-ws-edit-close]')?.click(); return; } const menu = root.querySelector('.bmenu[open]'); if (menu) { menu.open = false; menu.querySelector('summary').focus(); } else if (st.poolPanel) root.querySelector('[data-pool-close]')?.click(); else if ([...root.querySelectorAll('.conn-dialog')].length) [...root.querySelectorAll('.conn-dialog')].pop().querySelector(popupDismiss)?.click(); else if (st.section) root.querySelector('[data-sw-back]')?.click(); else close(); } }, true);
  }
  root.style.display = 'block'; render();
  st.busy = false; await act(load);
  if (session !== wiringSession) return;
  if (section === 'pool-add') {  // Getting started: open the Brain Pool's Add brain (the same form)
    st.poolPanel = 'add';
    if (brType && (st.meta?.brains || []).some(b => b.type === brType && b.allowed)) { st.brType = brType; st.auth = 'login'; st.model = ''; }
    if (!st.brType && st.meta?.agent_host === false && st.meta.brains.some(b => b.type === 'api' && b.allowed)) { st.brType = 'api'; st.auth = 'token'; st.model = ''; }
    render(); return;
  }  // Getting started: open the Brain Pool's Add brain
  if (section && st.staff) { st.section = section; render(); await act(loadTab); }
  if (session !== wiringSession) return;
  clearInterval(tick); tick = setInterval(async () => {  // keep linked chats / busy state fresh while open
    if (!root || root.style.display === 'none' || st.busy || !st.staff) return;
    if (st.poolPanel || st.connPop || st.watchPop || st.autoEdit || st.section === 'workspace' || root.querySelector('.bmenu[open]')) return;
    if (st.section === 'computers') { try { await refreshComputers(); } catch (e) {} return; }
    if (st.section === 'webhooks' && st.hookOpen && !st.confirm && !st.hookEvent) try {  // new calls show up while the events are open
      const d = await api('GET', P() + '/webhooks/' + encodeURIComponent(st.hookOpen));
      if (JSON.stringify(d.events) !== JSON.stringify(st.hookDetail?.events) && st.section === 'webhooks') { st.hookDetail = d; render(); }
    } catch (e) {}
    if (st.section === 'automations' && !st.confirm) try { const a = (await api('GET', P() + '/automations')).automations; if (JSON.stringify(a) !== JSON.stringify(st.autos)) { st.autos = a; render(); } } catch (e) {}
    try {
      const state = st, staff = P(), w = await api('GET', staff);
      if (st !== state || staff !== P() || st.busy || root.style.display === 'none') return;
      if (w.brain?.id !== st.wire?.brain?.id) {
        const meta = await api('GET');
        if (st !== state || staff !== P() || st.busy || root.style.display === 'none') return;
        st.meta = meta;
      }
      if (JSON.stringify(w.brain) !== JSON.stringify(st.wire?.brain) ||
          JSON.stringify(w.chats) !== JSON.stringify(st.wire?.chats) || w.pair_code !== st.wire?.pair_code) {
        st.wire = w;
        if (st.section === 'connections' && !w.brain) st.section = '';
        render();
      }
    } catch (e) {}
  }, 5000);
}
document.addEventListener('click', e => { const b = e.target.closest('[data-swopen]'); if (b) { e.preventDefault(); openWiring(b.dataset.swopen); } });
