import { askPop, paidOnly } from './upgrade.js';
import { openAgentChat } from './agentchat.js';  // Agents → Chat
import { openRemoteAgents } from './remoteagents.js';  // Agents → Sessions (this workspace's)  // v229
import { initKeyMetrics } from './keymetrics.js';
import { workVisible } from './work-menu.mjs';
import { byGroup, filterBarHTML, matches, BAR_CSS } from './tool-groups.mjs';
import { canReset } from './reset.mjs';
import { openReset } from './reset.js';
import { MAILBOX, loadMailboxes, openMail } from './mail.js';
import { openComputers, openConnectors } from './staffwire.js';
import { openCalendar } from './calendar.js';
import { openConsole } from './console.js';  // platform console (Palverse master workspace)
import { youtubeQuota } from './agentstatus.js';
// v134: all tenants (v133 was palverse only); metrics row + build-queue tile removed from the menu - compact one-row top bar (logo, Staffs, Claude usage, Chrome sessions, Issues)
// and everything else moved into a game-style menu opened from the robot logo. Hides the Claude popup and the mini map.
// Original buttons stay in the DOM (hidden) and menu tiles click them, so every existing handler keeps working.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = `body.pvt #agst{display:none!important}#spHire{display:none!important}#pvm .t .hb{position:relative;display:inline-block}#pvm .t .hb b{position:absolute;right:-7px;bottom:-4px;font:800 11px system-ui;color:#fff;background:var(--pv-accent);border-radius:50%;width:14px;height:14px;line-height:14px;text-align:center}#pvm .t small.sub{font:500 10px system-ui;color:#9ab;margin-top:-2px}
body.pvt .bar{flex-wrap:nowrap!important;overflow:visible;gap:5px!important;align-items:center}
body.pvt .bar{min-height:60px;box-sizing:border-box;padding:10px 12px!important;gap:10px!important}
body.pvt .bar>#pvlogo{width:40px!important;height:40px!important;margin-right:4px!important;border-radius:10px}
body.pvt .bar>.mchip{height:40px;min-width:48px;box-sizing:border-box;justify-content:center;padding:8px 10px;border-radius:8px;gap:6px}
body.pvt .bar>.mchip svg{width:22px;height:22px}body.pvt .bar>.mchip.mlb{flex-direction:column;gap:1px;padding:2px 6px;min-width:54px}body.pvt .bar>.mchip.mlb svg{width:19px;height:19px}.mchip .mlbl{font:600 10px/11px system-ui;white-space:nowrap}
@media(max-width:700px){body.pvt .bar>.mchip.mlb{min-width:36px;padding:7px}.mchip .mlbl{display:none}}
body.pvt .bar>.mchip b{margin-right:0;font-size:15px}
@media(max-width:700px){body.pvt .bar{min-height:56px;padding:8px 6px!important;gap:4px!important}body.pvt .bar>#pvlogo{width:36px!important;height:36px!important;margin-right:0!important}body.pvt .bar>.mchip{height:36px;min-width:36px;padding:7px;gap:4px;flex:none}body.pvt .bar>.mchip svg{width:22px;height:22px}body.pvt #pvq{gap:3px}body.pvt #pvq .q{padding:6px 5px;font-size:12px;gap:3px;min-height:32px}}
body.pvt .bar>*:not(#pvlogo):not(#pvq):not(#pvkm):not(#issChip):not(#feedChip):not(#chatChip):not(#msnChip):not(#pvcol):not(#pvexp):not(style){display:none!important}
#pvcol,#pvexp{flex:none;width:30px;height:30px;display:flex;align-items:center;justify-content:center;padding:0;background:transparent;border:1px solid #fff3;border-radius:8px;color:#dfe8ff;cursor:pointer}
#pvcol:hover,#pvexp:hover{background:#ffffff1a;color:#fff}#pvcol svg,#pvexp svg{width:18px;height:18px}#pvcol{margin-left:auto}body.pvt #feedChip~#pvcol{margin-left:4px}
body.pvt.pvbc .bar{right:auto;border-radius:0 0 14px 0}body.pvt.pvbc .bar>#pvkm,body.pvt.pvbc .bar>#pvcol{display:none!important}body.pvt.pvbc #pvexp{order:1}
body.pvt:not(.pvbc) .bar>#pvexp{display:none!important}
body.pvt #pvlogo{cursor:pointer;border-radius:8px;box-shadow:0 0 0 2px var(--pv-accent)}
body.pvt #feedChip,body.pvt #chatChip{flex:none}@media(max-width:700px){body.pvt>#chatChip.pvfab{position:fixed!important;right:calc(14px + env(safe-area-inset-right,0px));bottom:calc(18px + env(safe-area-inset-bottom,0px));left:auto;top:auto;z-index:8;width:54px!important;height:54px!important;min-width:0;border-radius:50%!important;display:flex!important;align-items:center;justify-content:center;background:#011953!important;border:1px solid #fff4!important;box-shadow:0 4px 16px #0006;margin:0!important;padding:0!important}body.pvt>#chatChip.pvfab svg{width:24px;height:24px}body.pvt>#chatChip.pvfab[aria-expanded=true]{display:none!important}body.pvt>#chatChip.pvfab .ibd{position:absolute;top:-2px;right:-2px}}body.pvt #spBtn{flex:none}body.pvt #issChip{flex:none;position:relative}body.pvt #feedChip{margin-left:auto}
/* Temporarily hide Chat in the toolbar and as a mobile floating button. */
body.pvt #chatChip,body.pvt>#chatChip.pvfab{display:none!important}
#pvq{display:flex;gap:5px;min-width:0;flex:0 1 auto;overflow:hidden}
#pvq .q{display:flex;align-items:center;gap:4px;white-space:nowrap;background:rgba(255,255,255,.1);border:1px solid #fff2;border-radius:9px;padding:3px 7px;font:600 12px system-ui;color:#dfe8ff}
#pvq .q small{font:500 10px system-ui;color:#9ab}#pvq .q b{color:#fff}#pvq .q.mid{border-color:#f2c14e;background:#f2c14e22}#pvq .q.mid b{color:#f2c14e}#pvq .q.lo{border-color:#e5383b;background:#e5383b2a}#pvq .q.lo b{color:#ff8a8c}
body.pvt .bar>#pvq{flex:1 1 auto;gap:3px;align-items:center}
body.pvt .bar>#pvq>.q{flex:0 0 64px;width:64px;min-width:0;min-height:32px;box-sizing:border-box;overflow:hidden;flex-direction:column;align-items:stretch;justify-content:center;gap:0;padding:3px 4px;font:700 12px system-ui,-apple-system,sans-serif;color:#fff;border-radius:9px}
body.pvt .bar>#pvq>.q small{font:500 9px system-ui,-apple-system,sans-serif;color:#fff;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body.pvt .bar>#pvq>.usage-profile{flex:0 1 152px;width:152px;max-width:none}
body.pvt .bar>#pvq>.chrome-running,body.pvt .bar>#pvq>.youtube-quota{flex:0 0 59px;width:59px}
#pvq .usage-heading{display:flex;align-items:center;justify-content:space-between;gap:3px;min-width:0}
#pvq .q small img{width:11px;height:11px;vertical-align:-1px}
#pvq .usage-heading button{background:none;border:0;color:inherit;padding:0 3px;font:inherit;cursor:pointer;min-height:16px}
#pvq .usage-profile .qv{gap:6px;font-size:9px}
#pvq .qv{display:flex;align-items:center;justify-content:flex-start;gap:4px;min-width:0;width:100%}#pvq .qi{font-style:normal;font-size:12px;flex:none}body.pvt .bar>#pvq .qv b{font:inherit;margin:0;min-width:0;overflow:hidden;text-overflow:ellipsis}
@media(max-width:700px){body.pvt .bar>#pvq>.q{min-height:36px;padding:4px 2px;font-size:11px;font-weight:600;letter-spacing:-.3px;font-variant-numeric:tabular-nums}#pvq .qv{gap:3px}#pvq .qi{font-size:10px;letter-spacing:0}body.pvt .bar>#pvq>.q small{margin-bottom:2px}}
#pvm{position:fixed;inset:0;z-index:80;background:#0009;display:none;align-items:flex-start;justify-content:flex-start;padding:calc(8px + env(safe-area-inset-top,0px)) 8px 8px;box-sizing:border-box}
#pvm.open{display:flex}#pvm .w{width:min(420px,100%);max-height:calc(var(--vh,1vh)*100 - 20px);overflow:auto;background:var(--pv-bg2,#011953);color:#eef;border:1px solid var(--pv-accent);border-radius:16px;box-shadow:0 10px 40px #000a;font:13px system-ui}
#pvm .hd{display:flex;align-items:flex-start;position:relative;gap:10px;padding:12px 12px 8px;border-bottom:1px solid #fff1}#pvm .hd img{width:40px;height:40px;border-radius:10px}#pvm .hd div{flex:1;min-width:0}#pvm .hd b{font-size:16px;display:block}#pvm .hd small{color:#9ab;display:block;margin-top:2px;overflow:hidden;text-overflow:ellipsis}
#pvm .tsw{font:600 12px/1.4 system-ui;display:inline-flex;align-items:center;gap:6px;background:rgba(255,255,255,.08);border:1px solid #fff2;border-radius:8px;color:#fff;padding:3px 8px;cursor:pointer;max-width:100%}#pvm .hd .tsw b{font:inherit;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#pvm .tsw span{color:#7fb3ff}#pvm .tsl{display:none;flex-direction:column;gap:4px;position:absolute;left:0;top:calc(100% + 4px);z-index:5;width:220px;min-width:0;max-width:70vw;max-height:50vh;overflow-y:auto;overflow-x:hidden;box-sizing:border-box;background:#0b1530;border:1px solid #fff3;border-radius:10px;padding:6px;box-shadow:0 8px 24px #0009}
#pvm .hd .x{flex:none;align-self:flex-start}#pvm .hd .un{display:flex;align-items:center;gap:6px;min-width:0;flex-wrap:nowrap}#pvm .hd .un .nm{display:inline;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;max-width:45%}#pvm .hd .un .tn{display:inline;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#pvm .tsr{position:relative;min-width:0;display:inline-flex}#pvm .ed{background:none;border:0;color:#7fb3ff;cursor:pointer;padding:0 2px;font-size:14px;flex:none}#pvm .sep{color:#9ab;flex:none}#pfP .pf{display:flex;flex-direction:column;gap:10px;color:#eef;font:14px system-ui}#pfP label{display:flex;flex-direction:column;gap:6px;font-weight:600}#pfP input{background:#ffffff12;color:#fff;border:1px solid #fff4;border-radius:8px;padding:9px 10px;font:15px system-ui}#pfP small{color:#9ab}#pfP .pfr{display:flex;align-items:center;gap:10px;color:#9ab}#pfP .pfa{width:36px;height:36px;border-radius:50%;background:var(--pv-accent,#2b7cff);display:grid;place-items:center;color:#fff;font-weight:700}#pfP button{align-self:flex-start;background:var(--pv-accent,#2b7cff);color:#fff;border:0;border-radius:8px;padding:8px 16px;font:600 14px system-ui;cursor:pointer}#pvm .tsl.open{display:flex}#pvm .tsl button{display:block;width:100%;min-width:0;box-sizing:border-box;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:none;text-align:left;background:rgba(255,255,255,.07);border:1px solid #fff1;border-radius:8px;color:#eef;padding:8px 10px;font:600 12px/1.4 system-ui;cursor:pointer}#pvm .tsl button.on{border-color:var(--pv-accent)}
body.pvt #mp,body.pvt #wsP,body.pvt #stP,body.pvt #rf{left:8px!important;right:auto!important;top:calc(8px + env(safe-area-inset-top,0px))!important;transform:none!important;z-index:81!important;background:var(--pv-bg2,#011953)!important;border:1px solid var(--pv-accent)!important;border-radius:16px!important;box-shadow:0 10px 40px #000a;box-sizing:border-box;max-width:calc(100vw - 16px)}
body.pvt #mp{width:min(420px,calc(100vw - 16px))!important;max-height:calc(var(--vh,1vh)*100 - 20px)!important;padding:12px!important}
body.pvt .pvback{background:none!important;border:0!important;color:#7fb3ff!important;font:600 13px system-ui!important;padding:2px 0 8px!important;cursor:pointer;text-align:left}
#pvm .hd small.em{display:flex;gap:4px;white-space:nowrap}#pvm .hd small.em span{overflow:hidden;text-overflow:ellipsis;min-width:0}#pvm .hd small.em a{color:#5ec8f2;flex:none}
#pvm .x{background:none;border:0;color:#fff;font-size:22px;cursor:pointer;padding:4px 8px}
#pvm h4{margin:10px 12px 6px;font:700 11px system-ui;letter-spacing:.6px;text-transform:uppercase;color:#7fb3ff}
${BAR_CSS('#pvm')}#pvm .tgbar{padding:4px 12px 4px;margin:0}#pvm .tgbar select,#pvm .tgbar input{background:#ffffff14;color:inherit;border:1px solid #ffffff26;border-radius:8px;padding:6px 9px;font:13px system-ui}#pvm .tgbar option{color:#000}#pvm .tgnone{padding:8px 12px;opacity:.7;margin:0}
#pvm .g{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;padding:0 12px}
#pvm .t{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;min-height:62px;padding:6px 4px;background:rgba(255,255,255,.07);border:1px solid #fff1;border-radius:12px;color:#eef;cursor:pointer;font:600 11px system-ui;text-align:center}
#pvm .t:active{background:var(--pv-accent)}#pvm .t.on{border-color:var(--pv-accent);background:rgba(11,111,224,.3)}#pvm .t i{font-style:normal;font-size:20px;line-height:1}#pvm .t svg{width:20px;height:20px}#pvm .t b{font-size:13px;color:#fff}
#pvm .mt{padding:0 12px}#pvm .mt #metrics{display:flex;flex-wrap:wrap!important;gap:6px;overflow:visible}#pvm .ft{padding:10px 12px 12px;color:#9ab;font-size:11px}
#pvm:not(.pane):not(.tools) .w{display:flex;flex-direction:column}#pvm.pane .sys,#pvm.tools .sys{display:none}
#pvm .sys{margin-top:auto;position:sticky;bottom:0;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 18px;padding:12px 16px;border-top:1px solid #fff2;background:var(--pv-bg2,#011953);font:13px system-ui;color:#b9c4dc}
#pvm .sys .pv{font-size:15px;color:#c9d3e6}#pvm .sys .ver{font:600 12px system-ui;color:#b9c4dc;background:#ffffff14;border-radius:6px;padding:3px 7px}
#pvm .sys .sp{width:1px;align-self:stretch;background:#fff2}#pvm .sys button{background:none;border:0;color:inherit;font:inherit;font-size:15px;cursor:pointer;padding:4px 2px;display:flex;align-items:center}
#pvm .sys .dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#8893a8;margin-right:6px}#pvm .sys .dot.ok{background:#3ad07a}#pvm .sys .dot.bad{background:#ff6b6b}
#pvm .sys .ok{color:#7fe3a5}#pvm .sys .bad{color:#ff8f8f}#pvm .sys .rs{grid-column:1/-1;justify-content:center;margin-top:6px;font-size:13px!important;border:1px solid #7fb3ff88!important;border-radius:10px;padding:7px 12px!important;color:#eef!important;font-weight:600!important}
#pvm .sys .rs:disabled{opacity:.5;cursor:default}#pvm .sysw{position:relative}#pvm .sysd{position:absolute;right:0;bottom:calc(100% + 10px);z-index:5;display:grid;grid-template-columns:auto auto;gap:5px 16px;white-space:nowrap;font-size:12px;padding:12px 14px;border-radius:10px;background:#0b1430;border:1px solid #ffffff2b;box-shadow:0 10px 30px #000a}#pvm .sysd:after{content:'';position:absolute;right:18px;top:100%;border:7px solid transparent;border-top-color:#0b1430}#pvm .sysd b{color:#8fa0c0;font-weight:600}
#pvm .w{position:relative}#pvm.pane .hd,#pvm.pane .g,#pvm.pane h4,#pvm.pane .ft,#pvm.pane .tsl{display:none!important}/* .g is the menu tile grid; a panel list inside this pane must not use class g or it disappears */
#pvm .pbar{display:none;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid #fff1;position:sticky;top:0;z-index:2;background:var(--pv-bg2,#011953)}#pvm.pane .pbar{display:flex}#pvm.tools .pbar{display:flex}#pvm.tools .hd,#pvm.tools .ft,#pvm.tools .tsl{display:none!important}
#pvm .pbar .bk{background:none;border:0;color:#7fb3ff;font:700 14px system-ui;cursor:pointer;padding:4px 2px}#pvm .pbar b{flex:1;text-align:center;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#pvm .pane{display:none;padding:14px 16px 16px;box-sizing:border-box}#pvm .pane *,#pvm .pane *::before,#pvm .pane *::after{box-sizing:border-box}#pvm .pane input,#pvm .pane select,#pvm .pane textarea{max-width:100%;min-width:0}#pvm .pane img,#pvm .pane table,#pvm .pane pre{max-width:100%}#pvm.pane .pane{display:block}
#pvm .pane>*{position:static!important;inset:auto!important;transform:none!important;width:auto!important;min-width:0!important;max-width:none!important;height:auto!important;max-height:none!important;background:transparent!important;border:0!important;box-shadow:none!important;padding:0!important;margin:0!important;z-index:auto!important;overflow:visible!important}
#pvm .pane>*>.w,#pvm .pane>*>.fr{position:static!important;inset:auto!important;transform:none!important;width:100%!important;max-width:none!important;height:auto!important;max-height:none!important;left:auto!important;top:auto!important;margin:0!important;border:0!important;box-shadow:none!important;background:transparent!important;padding:0!important;box-sizing:border-box}
#pvm .pane [data-back]{display:none!important}#pvm .pane #vlt .x,#pvm .pane [data-mkx],#pvm .pane>*>.w>.hd>[data-x],#pvm .pane #mp [data-mx]{display:none!important}#pvm .pane #eaP .m>[data-x]{display:none!important}#pvm .pane>#mp,#pvm .pane>#eaP{width:auto!important;max-width:100%!important;padding:0!important;border:0!important;background:transparent!important;position:static!important;max-height:none!important;box-sizing:border-box!important}#pvm .pane .m{min-width:0;flex-wrap:wrap}#pvm .pane .m input{min-width:0;flex:1 1 120px}
#pvm .pane #vlt .bd{flex-direction:column}#pvm .pane #vlt .nv{width:auto;flex-direction:row;overflow-x:auto}
#pvm .w{width:100%!important;height:calc(var(--vh,1vh)*100 - 20px - env(safe-area-inset-top,0px));box-sizing:border-box}@media(min-width:800px){#pvm .w{width:min(820px,calc(100vw - 16px))!important;height:min(860px,calc(var(--vh,1vh)*100 - 20px))}}`;
let on = false;
let agentStatus, profiles = [];
const profileUsage = new Map();
let selectedProfile = 'server';
try { selectedProfile = localStorage.getItem('pv-usage-profile') || selectedProfile; } catch {}
const usagePercent = value => Number.isFinite(value) ? Math.round(value) + '%' : '—';
const compactCount = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

function bar() {
  const q = document.getElementById('pvq');
  const profile = profiles.find(p => p.id === selectedProfile) || profiles[0];
  const usage = { ...agentStatus?.claude?.usage?.[profile?.id], ...profileUsage.get(profile?.id) };
  const grid = agentStatus?.grid;
  const chrome = grid?.ok ? grid.running ?? Math.max(0, grid.total - grid.free) : null;
  const chromeSlots = Number.isFinite(chrome) && Number.isFinite(grid.total) ? `${chrome}/${grid.total}` : '—';
  const remaining = youtubeQuota?.exhausted ? 0 : youtubeQuota?.remaining;
  const youtubeUnits = Number.isFinite(remaining) ? compactCount.format(remaining) : '—';
  const label = profile?.name || 'Claude';
  q.innerHTML = `<span class="q usage-profile" title="${esc(label)} · usage consumed">
    <span class="usage-heading"><small><img src="./assets/claude.svg" alt=""> ${esc(label)}</small>${profiles.length > 1 ? '<button type="button" data-next-profile title="Next Claude profile" aria-label="Next Claude profile">↻</button>' : ''}</span>
    <span class="qv">${profile?.auth === 'token' ? '<b>API key</b>' : `<span>Session <b>${usagePercent(usage.five_hour)}</b></span><span>Week <b>${usagePercent(usage.seven_day)}</b></span>`}</span>
  </span><span class="q chrome-running" title="Running Chrome sessions / total slots"><small><img src="./assets/chrome.svg" alt=""> Chrome</small><span class="qv"><b>${chromeSlots}</b></span></span>
  <span class="q youtube-quota${youtubeQuota?.exhausted ? ' lo' : ''}" title="${Number.isFinite(remaining) ? `YouTube API units left today: ${remaining.toLocaleString('en')}` : 'YouTube API quota unavailable'}"><small><img src="./assets/youtube.svg" alt=""> YouTube</small><span class="qv"><b>${youtubeUnits}</b></span></span>`;
}

async function loadAgentUsage() {
  const read = path => fetch(path, { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  const [status, wiring] = await Promise.all([read('./api/ra'), read('./api/wiring')]);
  agentStatus = status?.configured ? status : null;
  if (wiring) profiles = [{ id: 'server', name: 'Server profile' }, ...(wiring.pool || []).filter(p => p.type === 'claude_code')];
  bar();
  await refreshSelectedUsage();
}

async function refreshSelectedUsage() {
  const profile = profiles.find(p => p.id === selectedProfile) || profiles[0];
  if (!profile || profile.auth === 'token') return;
  try {
    const response = await fetch(`./api/ra/usage/${encodeURIComponent(profile.id)}`, { credentials: 'same-origin', cache: 'no-store' });
    if (response.ok) {
      profileUsage.set(profile.id, (await response.json()).usage);
      bar();
    }
  } catch {}
}

const click = sel => () => { const b = document.querySelector(sel); if (b) b.click(); };
const T = (ic, label, fn, x = '') => ({ ic, label, fn, x });
// v134: WORK tiles come from this list; add an entry when a new AI staff feature ships (shown only if its opener exists for this user)
const SHOW_DISPLAY = false; // v142: Display section (Roof & walls, Office style, Character style) hidden for now; set true to bring it back
// v213: a tile shows only while its AI staff is hired (me.hired from /api/me).
// Vault stays when Website Builder or Customer Insights is hired — Iris's product name, website and description are edited there.
const WORK_TEAMS = [
  ['Growth Team', [['🌐', 'Website Builder', '#admP [data-sbo]', 'sitebuilder', 'Marketing'], ['🎬', 'Video Maker', '#admP [data-vmo]', 'videomaker', 'Content']]],
  ['Foundation Team', [['🗄️', 'Vault', '#admP [data-vlt]', 'vault', 'Productivity'], ['🔎', 'Customer Insights', '#admP [data-ins]', 'insights', 'Marketing'], ['📝', 'Video Transcriber', '#admP [data-tro]', 'transcripts', 'Content']]],
];
let TOOLS = false;  // the menu shows the Tools tiles (all hired work apps) instead of the groups
let TOOLS_G = '', TOOLS_Q = '';  // the Tools view's group dropdown ('' = All) and keyword filter (tool-groups.mjs)
function reopen(me) { draw(me); document.getElementById('pvm').classList.add('open'); }
function groups(me) { const $ = s => document.querySelector(s), has = s => !!$(s), t = (ic, l, sel) => has(sel) && T(ic, l, click(sel)), G = [];
  const disp = id => $('#' + id);
  const SELF = me?.edition == 'self', lead = ['owner', 'admin'].includes(me?.tenant?.role) || me?.platform_owner;  // the self-hosted edition (api-py/app.py PV_EDITION): no hiring, departments, administration, billing or usage
  const free = me && me.plan == 'free', lock = (x, what) => { if (x && free) { x.fn = () => paidOnly(what); x.sub = '🔒 Paid plans'; } return x; };  // v229
  const tools = WORK_TEAMS.flatMap(([, ws]) => ws).filter(w => workVisible(me && me.hired, w[3])).map(([ic, l, sel, , grp]) => { const x = t(ic, l, sel); return x && { ...x, grp }; }).filter(Boolean);  // every hired work app, in one Tools view, by group
  if (me?.tenant?.role == 'owner' && MAILBOX.size) tools.push({ ...T('✉️', 'Mailbox', openMail), grp: 'Sales', sub: MAILBOX.size + (MAILBOX.size == 1 ? ' mailbox' : ' mailboxes') });  // the server allows only the owner too
  if (['owner', 'admin'].includes(me?.tenant?.role) || me?.platform_owner) tools.unshift({ ...T('📅', 'Calendar', openCalendar), grp: 'Productivity', sub: 'All agents' });  // same people as Agent Settings → Automations
  if (TOOLS) {  // all tools by group; the chips show All or one group
    // its header is the page bar (← Back · Tools · ✕), as for Members
    if (!tools.length) return [['', [{ ...T('🧰', 'No tools yet', null), sub: 'Tools this workspace adds appear here' }]]];
    const byG = byGroup(tools, x => x.grp), cur = byG.some(([g]) => g == TOOLS_G) ? TOOLS_G : '';
    const shown = byG.filter(([g]) => !cur || g == cur).map(([g, l]) => [g, l.filter(x => matches(TOOLS_Q, x.label, x.sub, g))]).filter(([, l]) => l.length);
    return [['', [], false, filterBarHTML(byG.map(([g]) => g), cur, TOOLS_Q, 'tgf', esc) + (shown.length ? '' : '<p class="tgnone">No tools match this filter.</p>')], ...shown];
  }
  TOOLS = false;
  G.push(['Workspace', [(() => { const x = t('🧠', 'AI Agents', '#admP [data-swo]'); if (x) { const n = document.querySelectorAll('#sp .r').length; x.sub = n + (n == 1 ? ' agent' : ' agents'); } return x; })(),  // opens Agent Settings (＋ AI Agent, Delete agent are there)
    lead && T('💬', 'Chat', () => openAgentChat(me)), lead && T('🗂', 'Sessions', () => openRemoteAgents({ workspace: true })),  // talk to an agent; its sessions
    !SELF && me && me.platform_owner && t('<span class="hb">🤖<b>＋</b></span>', 'Hire', '#admP [data-mk]')].filter(Boolean)]);
  G.push(['Resources', [T('🧰', 'Tools', () => { TOOLS = true; reopen(me); if (me?.tenant?.role == 'owner') loadMailboxes().then(() => { if (TOOLS && document.getElementById('pvm').classList.contains('open')) draw(me); }); }),
    has('#admP [data-swo]') && T('💻', 'Computers', () => openComputers()), lead && T('🔌', 'Connectors', () => openConnectors())].filter(Boolean)]);  // Connectors: the workspace's accounts and apps (Composio, AI keys, mailboxes…)  // everyone sees Tools; empty until the workspace adds one
  if (!SELF && !free) G.push(['Organization', [!SELF && lock(window.__pvDepartments && T('🏢', 'Departments', window.__pvDepartments), 'Departments'), lock(t('🧑‍🤝‍🧑', 'Members', '#admP [data-mb]'), 'Members')].filter(Boolean)]);
  if (SHOW_DISPLAY) G.push(['Display', [disp('rfBtn') !== null || has('#dispP') ? null : null, ...[...document.querySelectorAll('#dispP>button')].map(b => { const id = b.id || (b.title == 'Roof & walls transparency' ? 'rf' : ''); const lab = b.title == 'Workspace' ? 'Office style' : b.title == 'Style' ? 'Character style' : 'Roof & walls'; const ic = b.textContent.trim().split(' ')[0].replace('▾', ''); return T(ic, lab, () => b.click()); })].filter(Boolean)]);
  G.push(['Settings', [canReset(me) && window.__pvOnboarding && T('🚀', 'Onboarding', () => window.__pvOnboarding()), canReset(me) && T('♻️', 'Reset settings', () => openReset(me))].filter(Boolean)]);  // Onboarding: the step-by-step guide (onboarding.js)
  if (!SELF && me && me.platform_owner) G.push(['Administration', [me.tenant && me.tenant.id == me.admin_tenant && T('🏢', 'Workspaces', () => openConsole()), window.__pvOpenBackups && T('💾', 'Backups', () => window.__pvOpenBackups()), window.__pvOpenSystemSettings && T('🎛️', 'System Settings', () => window.__pvOpenSystemSettings()), t('📝', 'Early access', '#admP [data-ea]'), t('🖥', 'Remote Agents', '#admP [data-rag]'),has('#admP [data-gd]') && T('🐞', 'Debug: ' + (localStorage.getItem('pv-griddbg') == '1' ? 'ON' : 'OFF'), click('#admP [data-gd]'))].filter(Boolean)]);
  G.push(['Account', [T('👤', SELF ? 'My Profile' : 'Update profile', () => openProfile(document.getElementById('pvm')._me)), !SELF && t('💳', 'Billing & Plans', '#admP [data-bil]'), !SELF && window.__pvOpenUsage && T('📊', 'Usage', () => window.__pvOpenUsage()), has('#admP [data-lo]') && T('🚪', 'Log out', click('#admP [data-lo]'))].filter(Boolean)]);
  return G; }
const tlogo = me => me.tenant.logo_url || ({ palverse: './assets/logos/palverse.png' })[me.tenant.id] || document.getElementById('pvlogo').src;
export const dname = me => { return (me && me.name) || ((me && me.email) || '').split('@')[0] || 'Me'; }; window.__pvDname = () => dname(document.getElementById('pvm') && document.getElementById('pvm')._me);
// Work tools (Vault, Website Builder, Customer Insights, Video Maker, Facebook Post Writer) open as their own overlays, like Billing. They are not adopted into this menu.
const PANES = { depP: 'Departments', sp: 'AI Staffs', mk: 'Hire', usgp: 'Usage', rf: 'Roof & walls', wsP: 'Office style', stP: 'Character style', mp: 'Members', eaP: 'Early access', pfP: 'Profile', bkp: 'Backups', ssp: 'System Settings' }, WIDE = { mk: 1, usgp: 1, bkp: 1 };
let CUR = null, QUIET = 0; const vis = e => e && e.style.display != 'none' && getComputedStyle(e).display != 'none';
function ensurePane(m) { const w = m.querySelector('.w'); if (!w || w.querySelector('.pane')) return;
  w.insertAdjacentHTML('afterbegin', '<div class="pbar"><button class="bk" data-pbk>← Back</button><b></b><button class="x" data-x aria-label="Close">✕</button></div>');
  const pn = document.createElement('div'); pn.className = 'pane'; w.appendChild(pn); if (CUR) { const e = document.getElementById(CUR); if (e) pn.appendChild(e); w.querySelector('.pbar b').textContent = PANES[CUR]; } }
function hidePanel(id) { const e = document.getElementById(id); if (!e) return; QUIET = Date.now(); e.style.display = 'none'; ['spBtn', 'wsBtn', 'stBtn', 'rfBtn'].forEach(b => { const x = document.getElementById(b); if (x) x.classList.remove('on'); }); if (id == 'rf' && window.closeRoof) window.closeRoof(); }
function adopt(id) { const m = document.getElementById('pvm'), e = document.getElementById(id); if (!m || !e) return; if (!m.querySelector('.pane')) { if (!m._me) return; draw(m._me); }
  if (CUR && CUR != id) { const o = document.getElementById(CUR); if (o && vis(o)) hidePanel(CUR); } CUR = id; const pn = m.querySelector('.pane'); [...pn.children].forEach(c => c !== e && document.body.appendChild(c)); pn.appendChild(e); m.querySelector('.pbar b').textContent = PANES[id];
  m.classList.add('open', 'pane'); m.classList.toggle('wide', !!WIDE[id]); m.querySelector('.w').scrollTop = 0; }
function toGrid() { const m = document.getElementById('pvm'); if (CUR) hidePanel(CUR); CUR = null; m.classList.remove('pane', 'wide'); draw(m._me); m.classList.add('open'); }
function closeAll() { const m = document.getElementById('pvm'); if (CUR) hidePanel(CUR); CUR = null; m.classList.remove('open', 'pane', 'wide'); }
function watch(e) { if (!e || !PANES[e.id] || e._pvw) return; e._pvw = 1; new MutationObserver(() => { const v = vis(e);
    if (v && CUR != e.id) adopt(e.id); else if (!v && CUR == e.id && Date.now() - QUIET > 400) closeAll(); }).observe(e, { attributes: true, attributeFilter: ['style', 'class'] }); if (vis(e)) adopt(e.id); }
// System status (the menu's bottom bar, owner/admin): version, the agent host ("gateway") and this workspace's running sessions,
// GET /api/system; Restart Gateway when the agent runs in this install's bundle (api-py remote_agents.system_api).
const SYS_SHOWN = me => ['owner', 'admin'].includes(me?.tenant?.role) || me?.platform_owner;
let SYS = null, SYS_OPEN = false, SYS_BUSY = false;
function sysBar() {  // the menu's footer: Palverse · version on the left, one status on the right; clicking the status shows the details
  const s = SYS, g = s?.gateway;
  const st = !s ? ['', 'Checking…'] : s.database === false ? ['bad', 'Database not answering'] : !g?.configured ? ['', 'No agent host'] : g.running ? ['ok', 'Operational'] : ['bad', 'Agent host not answering'];
  const rows = s ? [['Version', s.version], ['Edition', s.edition === 'self' ? 'Self-hosted' : 'Palverse cloud'], ['Gateway', g?.configured ? (g.running ? 'the agent host answers' : (g.error || 'does not answer')) : 'no agent host: Claude Code and Codex brains need one'],
    ['Claude Code', g?.claude_installed == null ? '—' : g.claude_installed ? 'installed' : 'missing'], ...(g?.max_running ? [['Slots', `${g.running_total ?? 0} of ${g.max_running} busy (whole host)`]] : []),  // no limit (the bundle): no row
    ['Active sessions', String(s.sessions ?? 0)], ['Database', s.database ? 'connected' : 'not answering']] : [];
  const restart = s?.restartable ? `<button class="rs" data-sys-restart${SYS_BUSY ? ' disabled' : ''}>↻ ${SYS_BUSY ? 'Restarting…' : 'Restart Gateway'}</button>` : '';
  return `<span class="pv">Palverse · v${esc(s?.version || '…')}</span><span class="sysw"><button data-sys-open aria-expanded="${SYS_OPEN}" aria-controls="pv-sysd" title="System details"><i class="dot ${st[0]}"></i>${esc(st[1])}</button>${SYS_OPEN && s ? `<div class="sysd" id="pv-sysd" role="tooltip">${rows.map(([k, v]) => `<b>${esc(k)}</b><span>${esc(v)}</span>`).join('')}${restart}</div>` : ''}</span>`;
}
async function loadSys(m) {
  try { const r = await fetch('./api/system', { credentials: 'same-origin', cache: 'no-store' }); if (r.ok) SYS = await r.json(); } catch {}
  const el = m.querySelector('[data-sys]'); if (el) el.innerHTML = sysBar();
}
function draw(me) { { const op = document.querySelector('#pvm .pane'); if (op) [...op.children].forEach(c => document.body.appendChild(c)); } const m = document.getElementById('pvm'), G = groups(me), mt = document.getElementById('metrics');
  m.innerHTML = `<div class="w"><div class="hd"><img src="${esc(tlogo(me))}" alt="" onerror="this.src=document.getElementById('pvlogo').src"><div><div class="un"><b class="nm">${esc(dname(me))}</b><span class="sep">·</span>${(me.tenants || []).length > 1 ? `<span class="tsr"><button class="tsw" data-tsw title="Switch workspace"><b>${esc(me.tenant.name || 'Palverse')}</b><span>▾</span></button><div class="tsl">${me.tenants.map(t => `<button data-tsn="${esc(t.id)}" title="${esc(t.name)}" class="${t.id == me.tenant.id ? 'on' : ''}">${t.id == me.tenant.id ? '✓ ' : ''}${esc(t.name)}</button>`).join('')}</div></span>` : `<b class="tn">${esc(me.tenant.name || 'Palverse')}</b>`}</div><small class="em"><span>${esc(me.email || '')}</span></small></div><button class="x" data-x aria-label="Close">✕</button></div>`
    + G.map(([h, ts, extra, html], gi) => ts.length || extra || html ? `${h ? `<h4>${esc(h)}</h4>` : ''}${extra ? '<div class="mt" data-mt></div>' : ''}${html || ''}<div class="g">${ts.map((t, i) => `<button class="t ${t.x}" data-g="${gi}" data-i="${i}"${t.fn ? '' : ' disabled style="cursor:default"'}><i>${t.ic}</i><span>${esc(t.label)}</span>${t.sub ? `<small class="sub">${esc(t.sub)}</small>` : ''}</button>`).join('')}</div>` : '').join('')
    + (SYS_SHOWN(me) ? `<div class="sys" data-sys>${sysBar()}</div>` : '') + '</div>';
  ensurePane(m); if (SYS_SHOWN(me)) loadSys(m);
  m.classList.toggle('tools', TOOLS); if (TOOLS) { m.classList.remove('pane'); m.querySelector('.pbar b').textContent = 'Tools'; }  // the Tools page: page bar like Members
    m._G = G; }
// v148 profile: display name saved per workspace via PUT /api/me/profile; the workspace's name (owner/admin) via POST /api/tenant/settings.
// One Save for both: only what changed is sent, both checked first.
function openProfile(me) { let P = document.getElementById('pfP'); if (!P) { P = document.createElement('div'); P.id = 'pfP'; P.style.display = 'none'; document.body.appendChild(P); }
  const ws = ['owner', 'admin'].includes(me.tenant?.role);
  P.innerHTML = `<div class="pf"><label>Display name<input data-pfn maxlength="40" value="${esc(dname(me))}" placeholder="${esc((me.email || '').split('@')[0])}"></label><small>Shown on your chat messages in this workspace.</small><div class="pfr"><span class="pfa">${esc(dname(me).slice(0, 1).toUpperCase())}</span><span>${esc(me.email || '')}</span></div></div>`
    + (ws ? `<div class="pf" style="margin-top:14px"><label>Workspace name<input data-wsn maxlength="60" value="${esc(me.tenant?.name || '')}"></label><small>Shown on the office's sign and in the menus, for everyone in this workspace.</small></div>` : '')
    + `<div class="pf" style="margin-top:14px"><button data-pfs>Save</button> <small data-pfm></small></div>`;
  const send = async (method, url, body) => { const r = await fetch(url, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status); return j; };
  P.onclick = async e => {
    const sb = e.target.closest('[data-pfs]'); if (!sb) return; const msg = P.querySelector('[data-pfm]');
    const name = P.querySelector('[data-pfn]').value.trim(), wsName = ws ? P.querySelector('[data-wsn]').value.trim() : '';
    if (name.length < 1 || name.length > 40) { msg.textContent = 'Display name must be 1-40 characters'; return; }
    if (ws && (!wsName || wsName.length > 60)) { msg.textContent = 'Workspace name must be 1-60 characters'; return; }
    sb.disabled = true; msg.textContent = '';
    try {
      if (name !== dname(me)) { const j = await send('PUT', './api/me/profile', { name }); me.name = j.name;
        const h = document.querySelector('#pvm .hd .nm'); if (h) h.textContent = j.name; dispatchEvent(new Event('pv-dname')); }
      if (ws && wsName !== (me.tenant.name || '')) { const j = await send('POST', './api/tenant/settings', { name: wsName }); me.tenant.name = j.name;
        (me.tenants || []).forEach(t => { if (t.id === me.tenant.id) t.name = j.name; }); window.__pvRoomName && window.__pvRoomName(j.name); }
      msg.textContent = '✓ Saved';
    } catch (er) { msg.textContent = '⚠ ' + er.message; }
    sb.disabled = false; };
  watch(P); P.style.display = 'block'; }
export function initTopMenu(me) {
  if (on || !me || !me.tenant || false) return; on = true;
  const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); document.body.classList.add('pvt');
  const barEl = document.querySelector('.bar'), logo = document.getElementById('pvlogo');
  const q = document.createElement('span'); q.id = 'pvq'; const sp = document.getElementById('spBtn'); barEl.insertBefore(q, sp ? sp.nextSibling : logo.nextSibling);
  const mob = matchMedia('(max-width:700px)');  // v156: on phones Chat becomes a floating button (moved to <body>: .bar's backdrop-filter would trap position:fixed)
  const iss = () => { let after = q; for (const id of ['feedChip', 'chatChip', 'issChip', 'msnChip']) { const c = document.getElementById(id); if (!c) continue;
    if (id === 'chatChip') { if (mob.matches) { c.classList.add('pvfab'); if (c.parentElement !== document.body) document.body.appendChild(c); continue; } c.classList.remove('pvfab'); }
    if (c.previousElementSibling !== after) after.after(c); after = c; } };
  iss(); setInterval(iss, 1500); mob.addEventListener ? mob.addEventListener('change', iss) : mob.addListener(iss);
  // Collapsed: only the metrics are hidden (the logo, Feeds, Chat and Missions stay). Kept per browser.
  const chev = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  const col = document.createElement('button'); col.id = 'pvcol'; col.type = 'button'; col.title = col.ariaLabel = 'Collapse the top bar'; col.innerHTML = chev('M15 6l-6 6 6 6');
  const exp = document.createElement('button'); exp.id = 'pvexp'; exp.type = 'button'; exp.title = exp.ariaLabel = 'Expand the top bar'; exp.innerHTML = chev('M9 6l6 6-6 6');
  barEl.appendChild(col); logo.after(exp);
  const fold = v => { document.body.classList.toggle('pvbc', v); try { localStorage.setItem('pv-bar-collapsed', v ? '1' : '0'); } catch {} };
  col.addEventListener('click', e => { e.stopPropagation(); fold(true); }); exp.addEventListener('click', e => { e.stopPropagation(); fold(false); });
  try { if (localStorage.getItem('pv-bar-collapsed') == '1') document.body.classList.add('pvbc'); } catch {}
  initKeyMetrics(me);
  if (me.tenant.role == 'owner') loadMailboxes();
  const m = document.createElement('div'); m.id = 'pvm'; document.body.appendChild(m);
  const close = () => closeAll(); m._me = me; window.__pvMenuClose = closeAll;  // v226: Billing opens as its own popup and closes the menu
  window.__pvSetHired = (k, on) => { me.hired = { ...(me.hired || {}), [k]: !!on }; if (m.classList.contains('open') && !m.classList.contains('pane')) draw(me); };  // v213: hire/fire updates WORK
  logo.title = 'Menu'; logo.addEventListener('click', e => { e.stopPropagation(); if (m.classList.contains('open')) return close(); window.__pvMenu(); });
  m.addEventListener('click', async e => {  // the System status bar
    if (e.target.closest('[data-sys-open]')) { e.stopPropagation(); SYS_OPEN = !SYS_OPEN; const el = m.querySelector('[data-sys]'); if (el) el.innerHTML = sysBar(); return; }
    if (SYS_OPEN && !e.target.closest('.sysd')) { SYS_OPEN = false; const el = m.querySelector('[data-sys]'); if (el) el.innerHTML = sysBar(); }  // a click elsewhere closes the details
    if (!e.target.closest('[data-sys-restart]') || SYS_BUSY) return; e.stopPropagation();
    if (!confirm('Restart the gateway (the agent host)? Running agent answers stop; they can be sent again.')) return;
    SYS_BUSY = true; const el = m.querySelector('[data-sys]'); if (el) el.innerHTML = sysBar();
    try { const r = await fetch('./api/system/restart-gateway', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: '{}' });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'HTTP ' + r.status);
      for (let i = 0; i < 30; i++) { await new Promise(r => setTimeout(r, 2000)); await loadSys(m); if (SYS?.gateway?.running && i > 1) break; }
    } catch (er) { alert('Could not restart the gateway: ' + er.message); }
    SYS_BUSY = false; await loadSys(m); }, true);
  m.addEventListener('click', e => { if (e.target.closest('[data-pbk]')) { e.stopPropagation(); if (TOOLS) { TOOLS = false; TOOLS_G = TOOLS_Q = ''; return reopen(me); } return back(); }
    if (e.target === m || e.target.closest('.pbar [data-x], .hd [data-x]')) { TOOLS = false; TOOLS_G = TOOLS_Q = ''; m.classList.remove('tools'); return close(); }
    if (m.classList.contains('pane')) return; if (e.target.closest('[data-so]')) { e.preventDefault(); e.stopPropagation(); const o = document.querySelector('#admP [data-lo]'); if (o) o.click(); return; }
    if (e.target.closest('[data-pfe]')) { e.stopPropagation(); return openProfile(me); }
    if (e.target.closest('[data-tsw]')) { e.stopPropagation(); m.querySelector('.tsl').classList.toggle('open'); return; }
    const tn = e.target.closest('[data-tsn]'); if (tn) { e.stopPropagation(); if (tn.dataset.tsn == me.tenant.id) return close(); const o = document.querySelector('#admP [data-tn="' + CSS.escape(tn.dataset.tsn) + '"]'); if (o) { tn.disabled = true; o.click(); } return; }
    const t = e.target.closest('.t[data-g]'); if (!t) return;
    const x = m._G[+t.dataset.g][1][+t.dataset.i]; if (!x || !x.fn) return; e.stopPropagation(); m.classList.remove('open'); setTimeout(x.fn, 0); });
  m.addEventListener('pointerdown', e => { if (e.target.closest('.pbar')) QUIET = Date.now() + 600; }, true);
  m.addEventListener('change', e => { if (e.target.name == 'tgfGroup') { TOOLS_G = e.target.value; reopen(me); } });  // Tools: group dropdown
  m.addEventListener('input', e => { if (e.target.name != 'tgfQuery') return; const at = e.target.selectionStart; TOOLS_Q = e.target.value; reopen(me);  // keyword: keeps focus
    const x = m.querySelector('[name="tgfQuery"]'); if (x) { x.focus(); x.setSelectionRange(at, at); } });
  // one level back: use a visible in-panel back link first (e.g. '‹ Chats'), else return to the tile grid
  const back = () => { const pn = m.querySelector('.pane'); const l = pn && [...pn.querySelectorAll('a,button')].find(a => /^\s*[‹←]/.test(a.textContent) && !a.hasAttribute('data-back') && a.offsetParent); if (l) { QUIET = Date.now(); l.click(); return; } toGrid(); };
  Object.keys(PANES).forEach(id => watch(document.getElementById(id)));
  new MutationObserver(ms => ms.forEach(r => r.addedNodes.forEach(n => n.nodeType == 1 && watch(n)))).observe(document.body, { childList: true });
  const open = () => { if (CUR) return adopt(CUR); TOOLS = false; draw(me); m.classList.add('open'); }; window.__pvMenu = open;
  // v134: Members/Bots panel opens in the menu's style with a back arrow to the menu
  const mp = document.getElementById('mp'); if (mp) { const fix = () => { if (!mp.querySelector(':scope > [data-back]')) { const b = document.createElement('button'); b.className = 'pvback'; b.dataset.back = 'menu'; b.textContent = '‹ Menu'; mp.insertBefore(b, mp.firstChild); } }; new MutationObserver(fix).observe(mp, { childList: true }); fix(); }
  if (me.platform_owner && me.edition != 'self') {  // the platform's status bar (Chrome slots, YouTube quota, Claude usage)
    addEventListener('pv-youtube-quota', bar);
    q.addEventListener('click', e => {
      if (!e.target.closest('[data-next-profile]')) return;
      const current = profiles.findIndex(p => p.id === selectedProfile);
      selectedProfile = profiles[(Math.max(0, current) + 1) % profiles.length].id;
      try { localStorage.setItem('pv-usage-profile', selectedProfile); } catch {}
      bar();
      q.querySelector('[data-next-profile]')?.focus();
      refreshSelectedUsage();
    });
    bar();
    loadAgentUsage();
    setInterval(() => { if (!document.hidden) loadAgentUsage(); }, 30000);
  }
}
