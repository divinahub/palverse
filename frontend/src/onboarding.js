// Onboarding (api-py/onboarding.py guide): four steps, one at a time, for a workspace's owner or admin:
// 1 your character (the boss's name) → 2 its first brain → 3 a tool (Google Drive first, through Composio) → 4 a first task done in Chat.
// Until they are done, a twinkling button sits in the bottom-right corner and the top-right chips are hidden.
// ☰ menu → Settings → Onboarding opens it any time. Everything shown is escaped.
import { openWiring, openConnectors } from './staffwire.js';
import { openAgentChat } from './agentchat.js';
import { groupedModelSelect, bindModelHints } from './model-groups.mjs';
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = async (method, path, body) => {
  const r = await fetch('./api/onboarding' + path, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Something went wrong'); return d;
};
const wapi = async (method, path, body) => {  // the Brain Pool's own routes (Agent Settings), used here without opening Agent Settings
  const r = await fetch('./api/wiring' + path, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || 'Something went wrong'); return d;
};
const ICON = { character: '👤', brain: '🧠', tools: '🧰', task: '🎯' };
const css = `#pvobf{position:fixed;right:18px;bottom:18px;z-index:60;display:flex;align-items:center;gap:8px;padding:11px 16px;border:0;border-radius:999px;
background:linear-gradient(135deg,#3d7bff,#8a5cff);color:#fff;font:700 14px system-ui;cursor:pointer;box-shadow:0 8px 28px #3d7bff66;animation:pvobglow 2.4s ease-in-out infinite}
#pvobf .sp{position:relative;display:inline-block;animation:pvobtw 1.6s ease-in-out infinite}#pvobf small{font-weight:600;opacity:.85}
@keyframes pvobtw{0%,100%{transform:scale(1) rotate(0);filter:drop-shadow(0 0 0 #fff0)}50%{transform:scale(1.25) rotate(15deg);filter:drop-shadow(0 0 6px #fff)}}
@keyframes pvobglow{0%,100%{box-shadow:0 8px 28px #3d7bff55}50%{box-shadow:0 8px 34px #b38bffaa,0 0 0 6px #8a5cff22}}
@media (prefers-reduced-motion:reduce){#pvobf,#pvobf .sp{animation:none}}
body.pv-ob #feedChip,body.pv-ob #chatChip,body.pv-ob #issChip{display:none!important}body.pvt.pv-ob>#chatChip.pvfab{display:none!important}
#pvob{position:fixed;inset:0;z-index:96;background:#000a;display:flex;align-items:center;justify-content:center;font:14px/1.45 system-ui;color:#e8ecf6}
#pvob .w{width:min(640px,calc(100vw - 28px));max-height:calc(100vh - 28px);overflow:auto;background:var(--pv-bg2,#121a2c);border:1px solid #ffffff26;border-radius:16px;box-shadow:0 20px 60px #000b;padding:20px 22px;box-sizing:border-box}
#pvob .hd{display:flex;align-items:center;gap:10px}#pvob .hd h3{flex:1;margin:0;font-size:18px}#pvob .x{background:none;border:0;color:#cfd8ea;font-size:20px;cursor:pointer}
#pvob .steps{display:flex;margin:18px 4px 20px}#pvob .obs{flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;text-align:center;font-size:13px;color:#9aa6c2}
#pvob .obs:not(:last-child):after{content:'';position:absolute;top:44px;left:calc(50% + 18px);right:calc(-50% + 18px);height:3px;background:#ffffff1f;border-radius:2px}
#pvob .obs.done:not(:last-child):after{background:#3fa1d6}#pvob .obs .ic{font-size:20px;height:22px}
#pvob .obs .c{width:32px;height:32px;border-radius:50%;display:flex;align-items:center;justify-content:center;border:2px solid #ffffff33;font-weight:700;color:#cfd8ea;background:#0b1020;box-sizing:border-box}
#pvob .obs.done .c{background:#3fa1d6;border-color:#3fa1d6;color:#fff}#pvob .obs.open .c{border-color:#3d7bff;color:#fff;box-shadow:0 0 0 4px #3d7bff33}#pvob .obs.open{color:#fff;font-weight:600}
#pvob .bd{border-top:1px solid #ffffff1a;padding-top:16px}#pvob .bd h4{margin:0 0 6px;font-size:16px}#pvob .muted{color:#9aa6c2}
#pvob input,#pvob textarea{width:100%;box-sizing:border-box;margin-top:6px;padding:9px 10px;border-radius:9px;border:1px solid #ffffff33;background:#0b1020;color:#fff;font:inherit}
#pvob textarea{min-height:84px;resize:vertical}#pvob label{display:block;margin-top:12px;color:#cfd8ea}
#pvob .pick{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}#pvob .pick button{flex:1;min-width:130px;padding:12px;border-radius:12px;border:1px solid #ffffff2b;background:#ffffff0d;color:#e8ecf6;font:600 14px system-ui;cursor:pointer;text-align:left}
#pvob .pick button.on{border-color:#3d7bff;background:#3d7bff26}#pvob .pick small{display:block;font-weight:400;color:#9aa6c2;margin-top:2px}
#pvob .bcards{display:flex;flex-wrap:wrap;gap:14px;margin-top:14px}#pvob .bcard{position:relative;flex:1 1 190px;min-width:0;display:flex;align-items:center;gap:14px;padding:18px 16px;border-radius:16px;border:2px solid #ffffff22;background:linear-gradient(160deg,#ffffff0d,#ffffff05);color:#e8ecf6;cursor:pointer;text-align:left}
#pvob .bcard.on{border-color:#b38bff;box-shadow:0 0 0 3px #8a5cff33;background:linear-gradient(160deg,#8a5cff1f,#ff8a4f12)}#pvob .bcard:disabled{opacity:.45;cursor:default}
#pvob .bcard .rec{position:absolute;top:-11px;right:14px;padding:3px 10px;border-radius:999px;background:#8a5cff;color:#fff;font:700 12px system-ui}
#pvob .bic{flex:none;width:52px;height:52px;border-radius:14px;background:#0b1020;display:flex;align-items:center;justify-content:center;font-size:28px;font-weight:700}
#pvob .bt{flex:1;min-width:0}#pvob .bt b{display:block;font-size:17px}#pvob .bt small{display:block;color:#aab5cf;margin-top:3px}
#pvob .rad{flex:none;width:18px;height:18px;border-radius:50%;border:2px solid #ffffff66}#pvob .bcard.on .rad{border-color:#fff;background:radial-gradient(circle,#3d7bff 0 45%,#fff 50% 100%)}
#pvob .how{display:flex;align-items:flex-start;gap:8px;margin-top:16px}#pvob .how>div{flex:1;min-width:0}#pvob .how i{font-style:normal;display:inline-flex;width:30px;height:30px;border-radius:50%;background:#ffffff14;align-items:center;justify-content:center;margin-bottom:4px}
#pvob .how b{display:block;font-size:13.5px}#pvob .how small{display:block;color:#9aa6c2;font-size:12.5px}#pvob .how .ar{color:#6f8bd6;padding-top:6px}
#pvob .ready{margin-top:12px;padding:12px;border-radius:12px;border:1px solid #3fa1d655;background:#3fa1d614}#pvob .ready b{display:block;margin-bottom:6px}#pvob .rb{display:flex;align-items:center;gap:8px;margin:4px 0;color:#e8ecf6}#pvob .rb input{width:auto;margin:0}#pvob .rb small{color:#9aa6c2}
#pvob .ready .btn{margin-top:8px}#pvob .okl{color:#8fe3a8;margin:8px 0 0}#pvob .btn.big{padding:11px 26px}
#pvob .sign{margin-top:14px;padding:14px;border-radius:12px;border:1px solid #ffffff24;background:#0b1020aa}#pvob .sign>b{display:block;margin-bottom:6px}#pvob .sign a{color:#8fb6ff}
#pvob .otc{display:inline-block;padding:4px 10px;border-radius:8px;background:#ffffff1a;font:700 18px ui-monospace,monospace;letter-spacing:2px}#pvob select{width:100%;margin-top:6px;padding:9px;border-radius:9px;border:1px solid #ffffff33;background:#0b1020;color:#fff;font:inherit}
#pvob .tgs{margin:6px 0 0;padding-left:20px;display:flex;flex-direction:column;gap:10px}#pvob .tgs li{line-height:1.5}#pvob .tgs li.dn{color:#8fe3a8}#pvob .tgs .btn{display:inline-block;margin-top:6px;text-decoration:none}#pvob .tgs small{display:block;color:#9aa6c2;margin-top:4px}
#pvob code{background:#ffffff1a;padding:1px 6px;border-radius:5px}
#pvob .w{position:relative}#pvob .blk{position:absolute;inset:0;z-index:5;border-radius:16px;background:#070c1ccc;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:#e8ecf6;font:600 15px system-ui;cursor:wait}
#pvob .spin{width:38px;height:38px;border-radius:50%;border:4px solid #ffffff2b;border-top-color:#8fb6ff;animation:pvobspin .8s linear infinite}@keyframes pvobspin{to{transform:rotate(360deg)}}
#pvob .aps{max-height:46vh;overflow:auto;margin-top:6px;padding-right:4px}#pvob .apg{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px;margin:4px 0 8px}
#pvob .ap{display:flex;align-items:center;gap:9px;padding:9px 11px;border-radius:12px;border:1px solid #ffffff1f;background:#ffffff08}#pvob .ap b{flex:1;min-width:0;font-weight:600}#pvob .ap.on{cursor:pointer;border-color:#3fa1d655}
#pvob .ap.sel{border-color:#3d7bff;background:#3d7bff22;box-shadow:0 0 0 2px #3d7bff44}#pvob .ap .rad{width:16px;height:16px;flex:none;border-radius:50%;border:2px solid #ffffff66}#pvob .ap .rad.on{border-color:#fff;background:radial-gradient(circle,#3d7bff 0 45%,#fff 50% 100%)}
#pvob .tag{font:600 12px system-ui;padding:2px 8px;border-radius:999px}#pvob .tag.on{color:#8fe3a8;background:#3ad07a22;border:1px solid #3ad07a55}#pvob .btn.sm{padding:6px 11px;font-size:13px}
#pvob details.adv{margin-top:14px}#pvob details.adv>summary{cursor:pointer;color:#9fb0cc;font-size:13px}
#pvob .nsh{display:flex;align-items:center;gap:8px;margin:16px 0 0;padding-top:12px;border-top:1px solid #ffffff14;color:#9aa6c2;font-size:13px;cursor:pointer}#pvob .nsh input{width:auto;margin:0}
#pvob .row{display:flex;gap:8px;justify-content:flex-end;margin-top:18px;flex-wrap:wrap}#pvob .row .l{margin-right:auto}
#pvob .btn{padding:9px 16px;border:0;border-radius:9px;background:#3d7bff;color:#fff;font:600 14px system-ui;cursor:pointer}#pvob .btn.sec{background:#ffffff1a}#pvob .btn:disabled{opacity:.55;cursor:default}
#pvob .err{color:#ff8f8f;margin-top:10px}#pvob .done-all{text-align:center;padding:10px 0}#pvob .done-all b{font-size:30px;display:block}`;

let G = null, me0 = null, busy = false, err = '', pickTool = null, poll = null, view = null, busyMsg = '', obName = null, obOwner = null, AP = null, apPick = null, apLinks = new Set(), pair = null, tgTimer = null, pickType = 'claude_code', pickBrain = null, SI = null, keyForm = false, signTimer = null, pickModel = null, waiting = null, appTimer = null;  // waiting: an app whose sign-in tab is open (the step goes on once it is connected)  // pickModel: the open-source model chosen in step 2  // SI: a sign-in in progress {id, type, status, url, code}  // view: a step opened with Back

const staffOf = () => (G && G.boss) || '';
async function load() { try { const s = await api('GET', ''); G = s.guide || null; } catch (e) { G = null; } return G; }

function css0() { if (!document.getElementById('pvob-css')) { const s = document.createElement('style'); s.id = 'pvob-css'; s.textContent = css; document.head.appendChild(s); } }

function fab() {  // the twinkling button, and the hidden chips, while the guide is not finished
  css0(); let b = document.getElementById('pvobf');
  const show = G && !G.done;
  document.body.classList.toggle('pv-ob', !!show);
  if (!show) { if (b) b.remove(); return; }
  const n = G.steps.filter(s => s.done).length;
  if (!b) { b = document.createElement('button'); b.id = 'pvobf'; b.type = 'button'; b.onclick = () => openOnboarding(me0); document.body.appendChild(b); }
  b.innerHTML = `<span class="sp" aria-hidden="true">✨</span>Get started <small>${n}/${G.steps.length}</small>`;
  b.setAttribute('aria-label', `Get started: ${n} of ${G.steps.length} steps done`);
}

export async function initOnboarding(me) {
  me0 = me;
  const role = (me && me.tenant && me.tenant.role) || '';
  if (!['owner', 'admin'].includes(role) && !(me && me.platform_owner)) return;
  await load(); fab();
  if (G && G.task_sent && !G.done) watch();
  if (G && G.done && !G.celebrated) congrats();  // the first task was answered: once
  else if (G && !G.done && !G.hidden && !document.getElementById('pvob')) openOnboarding(me);  // not finished: the guide opens on each visit, unless "Don't show this next time"
}

function congrats() {  // 🎉 and the next step: the boss in Telegram, guided one step at a time
  css0(); let root = document.getElementById('pvob');
  if (!root) { root = document.createElement('div'); root.id = 'pvob'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-label', 'Congratulations'); document.body.appendChild(root); bind(root); }
  root.dataset.congrats = '1'; drawCongrats();
}

function drawCongrats() {
  const root = document.getElementById('pvob'); if (!root || !G) return;
  const n = esc(G.name), tg = G.telegram, dis = busy ? ' disabled' : '';
  const link = tg && pair ? `${tg.link}?start=${pair}` : '';
  const steps = tg && tg.linked ? `<p class="okl">✓ ${n} is in Telegram: <a href="${esc(tg.link)}" target="_blank" rel="noopener noreferrer">@${esc(tg.bot)}</a>. Message ${n} there any time.</p>`
    : tg ? `<ol class="tgs"><li class="dn">Bot connected: <b>@${esc(tg.bot)}</b></li>
        <li><b>Link your Telegram.</b> ${link ? `<a class="btn" href="${esc(link)}" target="_blank" rel="noopener noreferrer">Open @${esc(tg.bot)} in Telegram ↗</a><small>Press <b>Start</b> there. The link works for 30 minutes.</small>` : `<button class="btn" data-tg-pair${dis}>Get my link</button>`}</li></ol>
        ${link ? `<p class="muted">Waiting for you to press Start in Telegram…</p>` : ''}`
    : `<ol class="tgs"><li><b>Open <a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer">@BotFather</a> in Telegram</b> and send <code>/newbot</code>.</li>
        <li><b>Name your bot</b> (for example “${n}”), then pick a username that ends in <code>bot</code>.</li>
        <li><b>Copy the token</b> BotFather sends you (it looks like <code>123456789:AA…</code>) and paste it here:
          <input data-tg-token type="password" autocomplete="off" maxlength="200" placeholder="123456789:AA…"><button class="btn" data-tg-connect${dis}>Connect bot</button></li>
        <li><b>Link your Telegram:</b> after connecting, press Start in the bot.</li></ol>`;
  root.innerHTML = `<div class="w"><div class="hd"><h3>🎉 Congratulations!</h3><button class="x" data-cg-close aria-label="Close">✕</button></div>
    ${stepper()}<div class="bd"><h4>${n} finished the first task</h4><p class="muted">Your AI team works. Keep talking to ${n} in Chat, or reach ${n} from your phone in Telegram.</p>
    <div class="sign"><b>📱 Talk to ${n} in Telegram</b>${steps}</div>
    ${err ? `<p class="err" role="alert">${esc(err)}</p>` : ''}
    <div class="row"><button class="btn" data-cg-chat>Continue in Chat</button></div></div>${cover()}</div>`;
}
window.__pvOnboarding = () => openOnboarding(me0);

function watch() {  // step 4: done once the agent answers in Chat; then the congratulations
  clearInterval(poll); poll = setInterval(async () => { await load(); fab(); if (document.getElementById('pvob') && !busy && !document.getElementById('pvob').dataset.congrats) draw();
    if (!G || G.done) { clearInterval(poll); if (G && !G.celebrated) congrats(); } }, 8000);
}
const seen = () => { if (G && !G.celebrated) { G.celebrated = true; api('POST', '/celebrated', {}).catch(() => {}); } clearInterval(tgTimer); };

export async function openOnboarding(me) {
  if (me) me0 = me; css0();
  let root = document.getElementById('pvob');
  if (!root) { root = document.createElement('div'); root.id = 'pvob'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-label', 'Onboarding'); document.body.appendChild(root); bind(root); }
  delete root.dataset.congrats; root.innerHTML = '<div class="w"><p class="muted">Loading…</p></div>';
  await load(); fab();
  if (!G) { root.innerHTML = '<div class="w"><p class="muted">Onboarding is not available here.</p><div class="row"><button class="btn sec" data-close>Close</button></div></div>'; return; }
  pickTool = G.tool || G.suggest || 'browser'; err = ''; obName = null;
  const b = !G.steps[1].done && !SI && ((G.brains || []).find(x => BR[x.type]) || (G.existing || []).find(x => x.status === 'failed') || (G.existing || [])[0]);  // a brain set up already (e.g. before a reload or a reset): show it
  if (b) { const ok = b.status === 'working' || (G.brains || []).some(x => x.id === b.id); SI = { id: b.id, type: b.type, name: b.name, status: ok ? 'verified' : 'existing', failed: b.status === 'failed' }; pickType = b.type; }
  draw();
}

const cover = () => busy ? `<div class="blk" role="status" aria-live="polite"><span class="spin" aria-hidden="true"></span><span>${esc(busyMsg || 'Working…')}</span></div>` : '';

function stepper() {
  return `<div class="steps">${G.steps.map((s, i) => `<div class="obs${s.done ? ' done' : ''}${s.open ? ' open' : ''}"><span class="ic" aria-hidden="true">${ICON[s.id]}</span>
    <span class="c">${s.done ? '✓' : i + 1}</span><span>${esc(s.title)}</span></div>`).join('')}</div>`;
}

const ORDER = ['character', 'brain', 'tools', 'task'];
const backBtn = id => ORDER.indexOf(id) > 0 ? `<button class="btn sec l" data-back-to="${ORDER[ORDER.indexOf(id) - 1]}">← Back</button>` : '';
const BR = { claude_code: ['Claude Code', 'Advanced reasoning, coding and complex problem solving.', '✳', '#e07a4f'], codex: ['Codex', 'Fast and versatile for coding, planning and automation.', '◎', '#cfd8ea'],
  fireworks: ['Open-source models', 'DeepSeek, Qwen, MiniMax or GLM on Fireworks AI. Pay per token with your own key.', '◈', '#7fd1b9'] };
const KEY_ONLY = t => t === 'fireworks';  // a key, no sign-in with a plan
const brainLabel = t => t === 'fireworks' ? 'Fireworks AI' : BR[t] ? BR[t][0] : 'Direct API';

function waitApp(id) {  // after its sign-in link: checked every 4 s; once Composio says it is connected, it is given to the boss and the task step opens
  waiting = id; clearInterval(appTimer);
  appTimer = setInterval(async () => {
    if (!document.getElementById('pvob') || waiting !== id) { clearInterval(appTimer); return; }
    if (busy) return;
    await load(); const t = G && G.tools.find(x => x.id === id);
    if (!t || !t.ready) { draw(); return; }
    clearInterval(appTimer); waiting = null; busy = true; busyMsg = `${t.name} is connected. Giving it to ${G.name}…`; err = ''; draw();
    try { await api('POST', '/tool', { tool: id }); view = null; } catch (e) { err = e.message; }
    await load(); busy = false; fab(); draw();
  }, 4000);
}
const toolIcon = t => t.id === 'browser' ? '🌐' : t.name === 'Google Drive' ? '📁' : t.kind === 'app' ? '🧩' : '🔌';
const toolNote = t => t.id === 'browser' ? 'Open websites, read them, take screenshots'
  : t.name === 'Google Drive' ? (waiting === t.id ? 'Waiting for the Google sign-in…' : t.ready ? (t.kind === 'mcp' ? 'Through your Composio sign-in' : 'Connected') : t.needs === 'composio' ? 'Connect Composio, then sign in with Google' : 'Sign in with Google when you continue')
  : 'Connected';

function appPicker(dis) {  // Tools → Connect another app: connect one, select it, Submit (the guide's own picker, not Agent Settings → Connectors)
  const n = esc(G.name);
  if (AP.loading) return `<h4>Connect an app for ${n}</h4><p class="muted">Loading the apps…</p>`;
  if (AP.error) return `<h4>Connect an app for ${n}</h4><p class="err">${esc(AP.error)}</p><div class="row"><button class="btn sec" data-ap-cancel>Cancel</button></div>`;
  if (!AP.composio && AP.connect?.signed_in) { apPick = 'composio-connect';  // Sign in with Composio: all the apps in their Composio account
    return `<h4>Connect an app for ${n}</h4><p class="okl">✓ Signed in with Composio.</p><p class="muted">${n} can use the apps in your Composio account. Connect apps at <a href="https://app.composio.dev" target="_blank" rel="noopener noreferrer">composio.dev</a> (Gmail, Slack, Notion…), or ask ${n} to connect one in Chat.</p>
    <div class="row"><button class="btn sec" data-ap-cancel>Cancel</button><button class="btn" data-ap-submit${dis}>Submit</button></div>`; }
  if (!AP.composio) return `<h4>Connect an app for ${n}</h4><p class="muted">Apps like Gmail, Slack, Notion and GitHub come through Composio. Sign in once (a free account is made if you have none), then come back here.</p>
    <div class="row" style="justify-content:flex-start"><button class="btn big" data-ap-signin${dis}>Sign in with Composio</button></div>
    <details class="adv"><summary>Advanced: use a Composio API key instead</summary><label>Composio API key<input data-ap-key type="password" autocomplete="off" maxlength="200"></label>
    <div class="row" style="justify-content:flex-start"><button class="btn sec" data-ap-key-go${dis}>Connect with the key</button></div></details>
    <div class="row"><button class="btn sec" data-ap-cancel>Cancel</button></div>`;
  const tile = a => { const on = a.status === 'ACTIVE', sel = apPick === a.slug;
    const logo = a.logo ? `<img src="${esc(a.logo)}" alt="" width="22" height="22" loading="lazy" referrerpolicy="no-referrer">` : '<span aria-hidden="true">🧩</span>';
    const act = on ? '<span class="tag on">Connected</span>' : a.status === 'INITIATED' || apLinks.has(a.slug) ? `<button class="btn sec sm" data-ap-link="${esc(a.slug)}"${dis}>Finish sign-in</button>` : `<button class="btn sec sm" data-ap-link="${esc(a.slug)}"${dis}>Connect</button>`;
    return `<div class="ap${on ? ' on' : ''}${sel ? ' sel' : ''}"${on ? ` data-ap-pick="${esc(a.slug)}" role="radio" aria-checked="${sel}" tabindex="0"` : ''}>${on ? `<span class="rad${sel ? ' on' : ''}" aria-hidden="true"></span>` : ''}${logo}<b>${esc(a.name)}</b>${act}</div>`; };
  const groups = AP.groups.map(g => [g.group, g.apps.filter(a => !a.builtin && a.slug)]).filter(([, l]) => l.length);
  return `<h4>Connect an app for ${n}</h4><p class="muted">Connect an app (a sign-in opens in a new tab), then select it for ${n}'s first task and press Submit.</p>
    <div class="aps">${groups.map(([g, l]) => `<small class="muted tgh">${esc(g)}</small><div class="apg">${l.map(tile).join('')}</div>`).join('')}</div>
    <div class="row"><button class="btn sec sm l" data-ap-refresh${dis}>↻ Refresh</button><button class="btn sec" data-ap-cancel>Cancel</button><button class="btn" data-ap-submit${apPick && dis === '' ? '' : ' disabled'}>Submit</button></div>`;
}
async function loadApps() {  // the boss's Connectors catalog (its own route), in the guide
  try { const c = await wapi('GET', '/' + encodeURIComponent(staffOf()) + '/connections/composio/catalog'); AP = { groups: c.groups || [], composio: c.composio, connect: c.connect || null }; }
  catch (e) { AP = { error: e.message }; }
  if (AP.groups) { const live = AP.groups.flatMap(g => g.apps).filter(a => a.status === 'ACTIVE').map(a => a.slug);
    if (!apPick) { const fresh = [...apLinks].find(x => live.includes(x)); if (fresh) apPick = fresh; } }  // the one just connected is selected
  draw();
}

function brainStep(dis) {
  const n = esc(G.name), ready = G.brains || [], host = G.agent_host !== false;
  if (!pickBrain || !ready.some(b => b.id === pickBrain)) pickBrain = ready[0]?.id || null;
  const card = k => { const [t, d, ic, col] = BR[k];
    const off = !host || SI || (k === 'fireworks' && !G.open_models?.allowed);
    return `<button type="button" class="bcard${pickType === k ? ' on' : ''}" data-btype="${k}"${off ? ' disabled' : ''}>${k === 'claude_code' ? '<span class="rec">★ Recommended</span>' : ''}
      <span class="bic" style="color:${col}" aria-hidden="true">${ic}</span><span class="bt"><b>${t}</b><small>${d}</small></span><span class="rad" aria-hidden="true"></span></button>`; };
  const have = ready.length ? `<div class="ready"><b>Ready to use</b>${ready.map(b => `<label class="rb"><input type="radio" name="obBrain" value="${esc(b.id)}"${b.id === pickBrain ? ' checked' : ''}> ${esc(b.name)} <small>${esc(brainLabel(b.type))}</small></label>`).join('')}
    <button class="btn" data-use-brain${dis}>Confirm: ${n} uses it</button></div>` : '';
  return `<h4>Connect ${n}'s first brain</h4><p class="muted">Choose Claude Code or Codex to give ${n} a powerful brain for coding, research and everyday tasks: you sign in with your own plan. Or pick an open-source model and pay per token.</p>
    ${G.brain_name ? `<p class="okl">✓ ${n} uses <b>${esc(G.brain_name)}</b>.</p>` : ''}
    <div class="bcards">${card('claude_code')}${card('codex')}${card('fireworks')}</div>
    ${host ? '' : '<p class="muted">Claude Code, Codex and open-source models need the agent host. Use a Direct API key (OpenAI or Anthropic) instead.</p>'}
    ${host && !G.open_models?.allowed ? '<p class="muted">Open-source models are not open to this workspace yet.</p>' : ''}
    ${SI ? signPanel(dis) : keyForm ? keyPanel(dis) : `<div class="row">${backBtn('brain')}${KEY_ONLY(pickType) ? '' : `<button class="btn sec" data-brain-api${dis}>Use an API key</button>`}${G.steps[1].done ? `<button class="btn sec" data-next${dis}>Continue</button>` : ''}${
      KEY_ONLY(pickType) ? `<button class="btn big" data-brain-api${host && G.open_models?.allowed ? '' : ' disabled'}${dis}>Add your Fireworks key</button>`
      : `<button class="btn big" data-brain${host ? '' : ' disabled'}${dis}>Add ${BR[pickType][0]}</button>`}</div>`}`;
}

function signPanel(dis) {  // the sign-in, inside the guide
  const n = esc(G.name), t = BR[SI.type][0], claudeLink = SI.type === 'claude_code' && /^https:\/\/claude\.(ai|com)\//.test(SI.url || '');
  let inner;
  if (SI.status === 'verified') inner = `<p class="okl">✓ ${esc(SI.name || t)} is connected and tested.</p><div class="row"><button class="btn big" data-si-confirm${dis}>Confirm: ${n} uses it</button></div>`;
  else if (SI.status === 'existing') inner = `<p>${SI.failed ? `<b>${esc(SI.name || t)}</b> could not connect.` : `You set up <b>${esc(SI.name || t)}</b> already, but it is not connected.`} Sign in again with your plan, or remove it and choose another brain.</p>
    <div class="row"><button class="btn sec l" data-si-remove${dis}>Remove it</button><button class="btn" data-si-resume${dis}>Sign in again</button></div>`;
  else if (claudeLink) inner = `<p>1. <a href="${esc(SI.url)}" target="_blank" rel="noopener noreferrer">Open Claude sign-in ↗</a> and sign in with your plan.</p>
    <label>2. Paste the code Claude shows you<input data-si-code type="password" autocomplete="off" maxlength="2048"></label>
    <div class="row"><button class="btn sec l" data-si-cancel>Cancel</button><button class="btn" data-si-finish${dis}>Finish sign-in</button></div>`;
  else if (SI.code) inner = `<p>1. <a href="https://auth.openai.com/codex/device" target="_blank" rel="noopener noreferrer">Open OpenAI sign-in ↗</a></p><p>2. Enter this one-time code: <code class="otc">${esc(SI.code)}</code></p>
    <p class="muted">Waiting for you to finish signing in…</p><div class="row"><button class="btn sec l" data-si-cancel>Cancel</button></div>`;
  else inner = `<p class="muted">Getting the sign-in ready…</p><div class="row"><button class="btn sec l" data-si-cancel>Cancel</button></div>`;
  return `<div class="sign"><b>${SI.status === 'verified' || SI.status === 'existing' ? `${n}'s brain` : `Sign in to ${esc(t)}`}</b>${inner}</div>`;
}

function keyPanel(dis) {  // an API key for the chosen brain (Claude Code: Anthropic, Codex: OpenAI, open-source models: Fireworks AI); tested, then Confirm
  if (KEY_ONLY(pickType)) { const om = G.open_models || {};
    return `<div class="sign"><b>Open-source models on Fireworks AI</b><label>Model${groupedModelSelect(om.model_groups, pickModel || om.default_model)}</label>
    <label>Fireworks API key<input data-key-val type="password" autocomplete="off" maxlength="1024" placeholder="fw_…"></label>
    <small class="muted" style="display:block">Get a key at <a href="${esc(om.key_url)}" target="_blank" rel="noopener noreferrer">fireworks.ai ↗</a>. Usage is billed by Fireworks; you can switch the model later in Agent Settings.</small>
    <div class="row"><button class="btn sec l" data-key-cancel>Cancel</button><button class="btn" data-key-go${dis}>Test the key</button></div></div>`; }
  const prov = pickType === 'codex' ? 'OpenAI' : 'Anthropic';
  return `<div class="sign"><b>${BR[pickType][0]} with an API key</b><label>${prov} API key<input data-key-val type="password" autocomplete="off" maxlength="1024" placeholder="${pickType === 'codex' ? 'sk-…' : 'sk-ant-…'}"></label>
    <div class="row"><button class="btn sec l" data-key-cancel>Cancel</button><button class="btn" data-key-go${dis}>Test the key</button></div></div>`;
}

function body() {
  const s = (view && G.steps.find(x => x.id === view)) || G.steps.find(x => x.open), dis = busy ? ' disabled' : '';
  if (!s) return `<div class="done-all"><b>🎉</b><h4>You're all set</h4><p class="muted">${esc(G.name)} has a brain, a tool and a first task done. Keep going in Chat, or give ${esc(G.name)} more tools in Agent Settings → Tools.</p></div>
    <div class="row"><button class="btn sec" data-rerun title="Go through the steps again: rename the boss, pick another tool and try another first task">↺ Run again</button><button class="btn" data-close>Close</button></div>`;
  const team = G.choose_owner, pick = team && (team.find(x => x.id === obOwner) || team.find(x => x.id === G.boss) || team[0]);
  if (s.id === 'character' && team) return `<h4>Choose your AI boss</h4><p class="muted">This workspace has no Business Owner yet. The Business Owner runs your AI team: choose the agent for it, then its name.</p>
    <label>Business Owner<select data-owner>${team.map(x => `<option value="${esc(x.id)}"${x === pick ? ' selected' : ''}>${esc(x.name)}${x.role && x.role !== x.name ? ' · ' + esc(x.role) : ''}</option>`).join('')}</select></label>
    <label>Name<input data-name maxlength="40" value="${esc(obName ?? pick?.name ?? 'Alex')}" autocomplete="off"></label>
    <div class="row"><button class="btn" data-character${dis}>Save and continue</button></div>`;
  if (s.id === 'character') return `<h4>Meet your AI boss</h4><p class="muted">The Business Owner runs your AI team. Choose a name for your AI boss.</p>
    <label>Name<input data-name maxlength="40" value="${esc(obName ?? G.name ?? 'Alex')}" autocomplete="off"></label>
    <div class="row"><button class="btn" data-character${dis}>Save and continue</button></div>`;
  if (s.id === 'brain') return brainStep(dis);
  if (s.id === 'tools' && AP) return appPicker(dis);
  if (s.id === 'tools') return `<h4>Your first tool</h4><p class="muted">${esc(G.name)} will use it for the first task: ${G.suggest === 'browser' ? `${esc(G.name)} opens a website, takes a screenshot and tells you what it found.` : `${esc(G.name)} lists your 5 most recent Google Drive files.`}</p>
    <div class="pick">${G.tools.filter(t => t.id === G.suggest || t.id === G.tool).map(t => `<button type="button" data-tool="${esc(t.id)}" class="${pickTool === t.id ? 'on' : ''}">${toolIcon(t)} ${esc(t.name)}<small>${esc(toolNote(t))}</small></button>`).join('')}</div>
    ${waiting && waiting === pickTool ? `<p class="muted">Finish the sign-in in the new tab. This step goes on by itself once it is connected. <button class="btn sec sm" data-tool-go${dis}>Open the sign-in again</button></p>` : ''}
    <div class="row">${backBtn('tools')}<button class="btn sec" data-connect${dis}>Connect another app</button><button class="btn" data-tool-go${G.tools.some(t => t.id === pickTool) ? dis : ' disabled'}>Continue</button></div>`;
  return `<h4>Get your first task done</h4><p class="muted">A simple task for ${esc(G.name)} with ${esc(G.tool_name)}. Change it if you like, then send it: the answer comes in Chat.</p>
    <textarea data-task maxlength="1000">${esc(G.task)}</textarea>
    ${G.task_sent ? `<p class="muted">Sent. Waiting for ${esc(G.name)}'s answer in Chat… <button class="btn sec" data-open-chat>Open Chat</button></p>` : ''}
    <div class="row">${backBtn('task')}<button class="btn" data-task-go${dis}>${G.task_sent ? 'Send again' : `Send to ${esc(G.name)}`}</button></div>`;
}

function draw() {
  const root = document.getElementById('pvob'); if (!root || !G) return;
  const n = G.steps.filter(s => s.done).length;
  root.innerHTML = `<div class="w"><div class="hd"><h3>🚀 Onboarding</h3><span class="muted">${n} of ${G.steps.length} done</span><button class="x" data-close aria-label="Close">✕</button></div>
    ${stepper()}<div class="bd">${body()}${err ? `<p class="err" role="alert">${esc(err)}</p>` : ''}</div>
    ${G.done ? '' : `<label class="nsh"><input type="checkbox" data-hide${G.hidden ? ' checked' : ''}> Don't show this next time</label>`}${cover()}</div>`;
}

async function signStep(method = 'GET', body, again = false) {  // the sign-in's state; connected -> checked; waiting -> asked again in 3 s
  if (!SI) return;
  const r = again ? { status: 'connected' } : await wapi(method, '/_/brain-pool/' + encodeURIComponent(SI.id) + '/browser-login', body);
  if (!SI) return;
  Object.assign(SI, { status: r.status, url: r.url || SI.url, code: r.code || SI.code });
  if (r.status === 'connected' && !busy) { busy = true; busyMsg = 'Signed in. Testing the brain…'; draw();
    try { return await signStep('GET', undefined, true); } finally { busy = false; draw(); } }
  if (r.status === 'connected') { const v = await wapi('POST', '/_/brain-pool/' + encodeURIComponent(SI.id) + '/verify', {}).catch(e => ({ status: 'failed', error: e.message }));
    if (v && v.status && v.status !== 'working') { Object.assign(SI, { status: 'existing', failed: true, code: null, url: null }); throw Error('Signed in, but the test failed: ' + (v.error || 'no answer')); }
    SI.status = 'verified'; await load(); }
  else if (r.status === 'failed') { Object.assign(SI, { status: 'existing', failed: true, code: null, url: null }); throw Error(r.error || 'The sign-in did not finish.'); }  // the brain stays: Sign in again
  else { clearTimeout(signTimer); signTimer = setTimeout(() => signStep().then(draw).catch(e => { err = e.message; draw(); }), 3000); }
  draw();
}

async function getPair() {  // a link code; then wait until they press Start in the bot
  const w = await wapi('POST', '/' + encodeURIComponent(staffOf()) + '/pair', {}); pair = w.pair_code || null;
  clearInterval(tgTimer); tgTimer = setInterval(async () => { await load(); if (!document.getElementById('pvob')) { clearInterval(tgTimer); return; } drawCongrats(); if (G && G.telegram && G.telegram.linked) clearInterval(tgTimer); }, 4000);
}
async function actC(fn, msg) { if (busy) return; busy = true; busyMsg = msg || 'Connecting…'; err = ''; drawCongrats(); try { await fn(); } catch (e) { err = e.message; } busy = false; drawCongrats(); }

function bind(root) {
  const act = async (fn, msg) => { if (busy) return; busy = true; busyMsg = msg || 'Working…'; err = ''; draw();
    try { await fn(); } catch (e) { err = e.message; }
    await load(); busy = false; fab(); draw(); };  // the cover stays until the new state is here
  const away = () => { root.remove(); addEventListener('pv-wiring-closed', () => openOnboarding(me0), { once: true }); };  // back here when Agent Settings closes
  addEventListener('focus', () => { if (AP && AP.groups && document.getElementById('pvob') && !busy) loadApps(); });  // back from a sign-in tab: fresh states
  bindModelHints(root);  // open-source models: the line under the model picker follows the choice
  root.addEventListener('change', e => { if (e.target.matches('.sign select[name="model"]')) { pickModel = e.target.value; return; } if (e.target.matches('[data-owner]')) { obOwner = e.target.value; obName = null; return draw(); } if (!e.target.matches('[data-hide]')) return; G.hidden = e.target.checked; api('POST', '/hide', { hidden: G.hidden }).catch(() => {}); });  // kept on the server
  root.addEventListener('input', e => { if (e.target.matches('[data-name]')) obName = e.target.value; });
  root.addEventListener('click', e => {
    const pk = e.target.closest('[data-ap-pick]'); if (pk && !busy && !e.target.closest('button')) { apPick = pk.dataset.apPick; draw(); return; }
    if (e.target === root) { if (root.dataset.congrats) seen(); root.remove(); return; }
    const t = e.target.closest('button'); if (!t) return; const d = t.dataset;
    if (d.close != null) { root.remove(); return; }
    if (d.cgClose != null) { seen(); root.remove(); return; }
    if (d.cgChat != null) { seen(); root.remove(); openAgentChat(me0, staffOf()); return; }
    if (d.tgConnect != null) { const token = root.querySelector('[data-tg-token]').value.trim(); if (!token) { err = 'Paste the token from BotFather first.'; drawCongrats(); return; }
      return actC(async () => { await wapi('PUT', '/' + encodeURIComponent(staffOf()) + '/channel', { type: 'telegram_bot', token }); await load(); await getPair(); }, 'Connecting the bot…'); }
    if (d.tgPair != null) return actC(getPair);
    if (d.tool) { pickTool = d.tool; if (waiting && waiting !== d.tool) { waiting = null; clearInterval(appTimer); } draw(); return; }
    if (d.character != null) { const name = root.querySelector('[data-name]').value, agent = root.querySelector('[data-owner]')?.value; return act(() => api('POST', '/character', { name, ...(agent ? { agent } : {}) }).then(() => { view = null; })); }
    if (d.btype) { pickType = d.btype; draw(); return; }
    if (d.backTo) { view = d.backTo; err = ''; draw(); return; }
    if (d.next != null) { view = null; draw(); return; }
    if (d.brain != null) return act(async () => {  // a new brain in the Brain Pool, signed in here
      const inst = await wapi('POST', '/_/brain-pool', { name: `${BR[pickType][0]} · ${G.name}`, type: pickType, model: '', auth: 'login' });
      SI = { id: inst.id, type: pickType, status: 'starting' }; await signStep('POST');
    }, `Connecting to ${BR[pickType][0]}…`);
    if (d.siFinish != null) { const code = root.querySelector('[data-si-code]').value.trim(); if (!code) { err = 'Paste the code first.'; draw(); return; } return act(() => signStep('PUT', { code }), 'Finishing the sign-in and testing the brain…'); }
    if (d.siCancel != null) { const id = SI && SI.id; SI = null; clearTimeout(signTimer); if (id) wapi('DELETE', '/_/brain-pool/' + encodeURIComponent(id)).catch(() => {}); draw(); return; }
    if (d.siResume != null) { SI.failed = false; SI.status = 'starting'; return act(() => signStep('POST'), 'Connecting…'); }
    if (d.siRemove != null) { const id = SI.id; return act(async () => { await wapi('DELETE', '/_/brain-pool/' + encodeURIComponent(id)); SI = null; }); }
    if (d.siConfirm != null) { const id = SI.id; return act(() => api('POST', '/brain/use', { brain: id }).then(() => { SI = null; view = null; }), `Giving the brain to ${G.name}…`); }
    if (d.brainApi != null) { keyForm = true; draw(); root.querySelector('[data-key-val]')?.focus(); return; }
    if (d.keyCancel != null) { keyForm = false; draw(); return; }
    if (d.keyGo != null) { const token = root.querySelector('[data-key-val]').value.trim(); if (!token) { err = 'Paste the API key first.'; draw(); return; }
      return act(async () => {  // the chosen brain with this key, in the Brain Pool; a key that fails is not kept
        const type = pickType, model = KEY_ONLY(type) ? pickModel || G.open_models?.default_model || '' : '';
        const inst = await wapi('POST', '/_/brain-pool', { name: `${brainLabel(type)} · ${G.name}`, type, model, auth: 'token', token });
        try { const v = await wapi('POST', '/_/brain-pool/' + encodeURIComponent(inst.id) + '/verify', { credential: '' }); if (v && v.status && v.status !== 'working') throw Error(v.error || 'it did not answer'); }
        catch (e) { await wapi('DELETE', '/_/brain-pool/' + encodeURIComponent(inst.id)).catch(() => {}); throw Error('The key did not work: ' + e.message); }
        keyForm = false; SI = { id: inst.id, type, status: 'verified' };
      }, 'Testing the key…'); }
    if (d.useBrain != null) { const r = root.querySelector('[name="obBrain"]:checked'); return act(() => api('POST', '/brain/use', { brain: r ? r.value : pickBrain }).then(() => { view = null; })); }
    if (d.connect != null) { AP = { loading: true }; apPick = null; draw(); loadApps(); return; }
    if (d.apCancel != null) { AP = null; apPick = null; draw(); return; }
    if (d.apRefresh != null) return act(loadApps, 'Checking your apps…');
    if (d.apSignin != null) { const tab = window.open('', '_blank');  // Composio's sign-in in a new tab; back here, the picker reloads (focus)
      return act(async () => { try { const r = await wapi('POST', '/' + encodeURIComponent(staffOf()) + '/connections/composio/signin', {}); if (tab) tab.location = r.url; else location.assign(r.url); } catch (e) { if (tab) tab.close(); throw e; } }, 'Opening Composio…'); }
    if (d.apKeyGo != null) { const key = root.querySelector('[data-ap-key]').value.trim(); if (!key) { err = 'Paste the Composio API key first.'; draw(); return; }
      return act(async () => { await wapi('PUT', '/' + encodeURIComponent(staffOf()) + '/connections/composio', { key }); await loadApps(); }, 'Connecting Composio…'); }
    if (d.apLink) { const tab = window.open('', '_blank'); apLinks.add(d.apLink);
      return act(async () => { try { const r = await wapi('POST', '/' + encodeURIComponent(staffOf()) + '/connections/composio/link', { toolkit: d.apLink }); if (tab) tab.location = r.url; else location.assign(r.url); } catch (e) { if (tab) tab.close(); throw e; } }, 'Opening the sign-in…'); }
    if (d.apSubmit != null && apPick) return act(async () => { await load(); pickTool = apPick; AP = null; }, 'Adding the app…');  // back to the list, with it selected
    if (d.toolGo != null) { const t = G.tools.find(x => x.id === pickTool);
      if (t && !t.ready && t.needs === 'composio') { AP = { loading: true }; apPick = null; draw(); loadApps(); return; }  // Composio first (sign in, or its API key)
      const tab = t && !t.ready ? window.open('', '_blank') : null;  // the app's sign-in: a new tab, opened now (a later one is blocked)
      return act(async () => { try { const r = await api('POST', '/tool', { tool: pickTool });
        if (r.link) { if (tab) tab.location = r.link; else window.open(r.link, '_blank', 'noopener'); waitApp(pickTool); return; }
        if (tab) tab.close(); view = null; } catch (e) { if (tab) tab.close(); throw e; } }, t && !t.ready ? `Opening the ${t.name} sign-in…` : undefined); }
    if (d.backTool != null) return act(() => api('POST', '/tool/reset', {}));
    if (d.rerun != null) return act(async () => { await api('POST', '/rerun', {}); pickTool = null; view = null; obName = null; }, 'Starting again…');
    if (d.openChat != null) { root.remove(); openAgentChat(me0, staffOf()); return; }
    if (d.taskGo != null) {
      const text = root.querySelector('[data-task]').value.trim(); if (!text) { err = 'Write the task first.'; draw(); return; }
      return act(async () => {
        await api('POST', '/task', {});
        const r = await fetch('./api/agentchat/' + encodeURIComponent(staffOf()), { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text }) });
        if (!r.ok) { const j = await r.json().catch(() => ({})); throw Error(j.error || 'Could not send the task.'); }
        watch(); setTimeout(() => { root.remove(); openAgentChat(me0, staffOf()); }, 300);  // watch the answer come in Chat
      });
    }
  });
}
