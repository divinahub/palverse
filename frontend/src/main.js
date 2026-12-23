// v92: --vh = real visible height (iPhone Safari toolbars), used by popups
{ const sv = () => { const h = (window.visualViewport && visualViewport.height) || innerHeight; const de = document.documentElement, vv = window.visualViewport; de.style.setProperty('--vh', h / 100 + 'px'); de.style.setProperty('--vvt', (vv ? Math.max(0, vv.offsetTop) : 0) + 'px'); de.classList.toggle('kb', !!vv && innerHeight - vv.height > 120); }; sv(); addEventListener('resize', sv); window.visualViewport && (visualViewport.addEventListener('resize', sv), visualViewport.addEventListener('scroll', sv));
  const c = document.createElement('style'); c.textContent = '#hirePop,#mk,#mcP{transform:translateY(var(--vvt,0px))}html.kb #hirePop,html.kb #mcP{align-items:flex-start!important}@media (pointer:coarse){input,select,textarea{font-size:16px!important}}'; document.head.appendChild(c); addEventListener('orientationchange', () => setTimeout(sv, 300)); }
import { initUpgrade } from './upgrade.js';
initUpgrade();  // v212: upgrade popup for plan limits
import { openRemoteAgents } from './remoteagents.js';
import { openWiring, loadWiring, wireBtn } from './staffwire.js';
import { DOT, dotOf, doingHTML, recentHTML, openIssuesHTML, isOpenIssue } from './staff-pop.mjs';
import { openAgentChat } from './agentchat.js';  // the agent popup's Chat button
import { openSystemSettings } from './systemsettings.js';
window.__pvOpenSystemSettings = openSystemSettings;  // v418: ⚙ menu → Administration → System Settings (platform owner)
import './clamp.js';
import { initAgentStatus } from './agentstatus.js';
import { initDepartments } from './departments.js';
import { departmentRooms } from './department-layout.js';
import { initTopMenu } from './topmenu.js';
import { initOnboarding } from './onboarding.js';
import { applyManager, bindOwnerEditor, clientLabel, membersCSS, ownerCSS, renderMembers, staffOwnerLine } from './staff-owner.mjs';  // v238
import * as MB from './metricsbar.js';
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { createBreaks } from './office-breaks.mjs';
import { furnishOffice } from './office-decor.mjs';
import { robotLayout, robotOverview, paintWall, officeOwnerFor, ROOM_HALF } from './robot-office.mjs';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js';
import { clone as skClone } from 'three/examples/jsm/utils/SkeletonUtils.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
const SKIN = ['#f1c9a5', '#e0ac69', '#c68642', '#8d5524', '#f6d7b8', '#a8714a', '#ffdbac', '#7a4a2a', '#d9a066', '#b97a56'];
const THL = [['cozy', 'Cozy Studio', 'room'], ['modern', 'Modern Open Office', 'office'], ['executive', 'Executive Suite', 'office'], ['cyber', 'Cyber Lab', 'office'], ['zen', 'Zen Garden', 'room'], ['beach', 'Beach Pavilion', 'resort']];
const THN = Object.fromEntries(THL.map(([k, n, w]) => [k, [n, w]])), OLD2TH = { resort: 'beach', office: 'modern', room: 'cozy' };
const STN = { cartoon: '⛏ Blocky', realistic: '📷 Realistic' }; let STYLE = null, STYLE_SET = false; { const m = /style=(\w+)/.exec(location.hash); if (m && STN[m[1]]) STYLE = m[1]; }
try { if (!STYLE) STYLE = localStorage.getItem('pv-style'); STYLE_SET = !!STN[STYLE]; if (STYLE) localStorage.setItem('pv-style', STYLE); } catch (e) {} if (!STN[STYLE]) STYLE = 'cartoon';
function notice(t) { const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:20;background:#c0392bee;color:#fff;padding:8px 14px;border-radius:10px;font:14px system-ui'; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 7000); }
function preload() { const ov = document.createElement('div'); ov.style.cssText = 'position:fixed;inset:0;z-index:30;display:flex;align-items:center;justify-content:center;background:var(--pv-bg);color:#fff;font:600 16px system-ui;flex-direction:column;gap:10px';
  ov.innerHTML = '<div>Loading realistic style…</div><div style="width:220px;height:8px;background:#ffffff22;border-radius:4px"><div id="pgb" style="height:100%;width:0;background:var(--pv-accent);border-radius:4px"></div></div><div id="pgt">0%</div>'; document.body.appendChild(ov);
  const mg = new THREE.LoadingManager(); const sizes = {}; const tot = 3.6e6; const upd = () => { const d = Object.values(sizes).reduce((a, c) => a + c, 0); const pc = Math.min(99, d / tot * 100 | 0); ov.querySelector('#pgb').style.width = pc + '%'; ov.querySelector('#pgt').textContent = pc + '%'; };
  const prog = k => e => { sizes[k] = e.loaded; upd(); };
  const gl = new GLTFLoader(mg).setMeshoptDecoder(MeshoptDecoder), tl = new THREE.TextureLoader(mg); const A = {};
  const p = (k, fn) => new Promise((res, rej) => fn(v => { A[k] = v; res(); }, prog(k), rej));
  const all = Promise.all([fetch('./api/models', { credentials: 'same-origin' }).then(r => r.json()).then(md => { A.models = md.models; A.assign = md.assign || {}; return Promise.all(md.models.flatMap(m => [p('mdl_' + m.id, (a, b, c) => gl.load(m.url, a, b, c)), p('anm_' + m.id, (a, b, c) => gl.load(m.anim, a, b, c))])); }), p('hdr', (a, b, c) => new RGBELoader(mg).load('./assets/textures/studio_1k.hdr', a, b, c)),
    ...['wood', 'concrete', 'plaster', 'fabric'].map(n => p(n, (a, b, c) => tl.load('./assets/textures/' + n + '.jpg', a, b, c)))]);
  const to = new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 45000));
  return Promise.race([all, to]).then(() => { ov.remove(); return A; }, e => { ov.remove(); throw e; }); }
if (!CanvasRenderingContext2D.prototype.roundRect) CanvasRenderingContext2D.prototype.roundRect = function (x, y, w, h, r) { this.moveTo(x + r, y); this.arcTo(x + w, y, x + w, y + h, r); this.arcTo(x + w, y + h, x, y + h, r); this.arcTo(x, y + h, x, y, r); this.arcTo(x, y, x + w, y, r); this.closePath(); };
function fail(msg) { const d = document.createElement('div'); d.style.cssText = 'position:fixed;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:30px;background:#8fd3f4;color:#123;font-size:16px;z-index:1'; d.innerHTML = '🏖<br><b>3D view could not start on this device.</b><br>' + msg; document.body.appendChild(d); }
const esc = x => String(x == null ? '' : x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const hhmm = ts => new Date(ts).toLocaleTimeString('en-GB', { timeZone: 'Asia/Saigon', hour: '2-digit', minute: '2-digit' });
const load = () => fetch('./api/activity', { cache: 'no-store', credentials: 'same-origin' }).then(r => { if (r.status == 401) { location.href = '/login'; throw new Error('login required'); } return r.json(); });

const MI = { happiness: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
  active_users: '<circle cx="9" cy="8" r="3"/><path d="M3 19c0-3.3 2.7-5 6-5s6 1.7 6 5"/><path d="M16 5.5a3 3 0 0 1 0 5.5M18 14c2 .6 3 2.2 3 5"/>',
  creations: '<path d="M14 4l6 6-3 3-6-6z"/><path d="M12 9l-8 8 3 3 8-8"/>',
  bugs: '<rect x="8" y="7" width="8" height="12" rx="4"/><path d="M12 7V5M9 4l1.5 2M15 4l-1.5 2M8 11H4M8 15H4M16 11h4M16 15h4"/>',
  success: '<path d="M2 13l4 4L14 8M10 15l2 2 9-9"/>',
  cost: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h14a2 2 0 0 1 0 4h-2a2 2 0 0 1 0-4"/><path d="M6 6l9-3 1 3"/>' };
const MN = { happiness: ['Happiness', '%', ''], active_users: ['Active users', '', ''], creations: ['Creations', '', ''], bugs: ['Open bugs', '', ''], success: ['Success', '%', ''], cost: ['Cost (month)', '', '$'] };
function fillMetrics(m) { // v93: builtin metrics feed the customizable bar (metricsbar.js)
  const TH = { happiness: { g: 90, a: 75, dir: 'up' }, bugs: { g: 0, a: 2, dir: 'down' }, success: { g: 98, a: 95, dir: 'up' } };
  MB.setBuiltin(Object.keys(MI).map(k => { const x = m && m[k] || {}; const [name, suf, pre] = MN[k]; return { id: k, label: name + (m && m.period_days && k != 'bugs' && k != 'cost' ? ` (last ${m.period_days} days)` : ''), icon: MI[k], value: x.value != null ? Number(x.value) : null, unit: suf, pre, th: TH[k], target: TH[k] ? TH[k].g : undefined }; })); }
MB.onRender(() => { if (document.body.classList.contains('pvt')) return; const el = document.getElementById('metrics'); const ic = document.getElementById('issChip'); if (ic) el.insertBefore(ic, el.querySelector('[data-mcfg]')); else try { addIssChip(); const c = document.getElementById('issChip'); if (c) el.insertBefore(c, el.querySelector('[data-mcfg]')); } catch (e) {} });
setTimeout(() => (window.PV_MEP || Promise.resolve()).then(me => { const t = (me && me.tenant) || (window.PV_ME0 && window.PV_ME0.tenant); if (t) MB.setTenant(t.id || t.slug || t.name, t.settings && t.settings.metrics); }).catch(() => {}));

// ---- v51: right-side top-bar group (Display, Admin) ----
const rbar = () => { let r = document.getElementById('rbar'); if (!r) { r = document.createElement('span'); r.id = 'rbar'; document.querySelector('.bar').appendChild(r);
    const c = document.createElement('style'); c.textContent = `#rbar{margin-left:auto;display:flex;gap:6px;align-items:center}#dispBtn{order:1}#admBtn{order:2}.pvpop{position:fixed;top:var(--hb,60px);right:10px;z-index:62;background:#0f1a24f2;border:1px solid #fff4;border-radius:12px;padding:6px;display:none;flex-direction:column;gap:6px;min-width:190px;max-width:calc(100vw - 20px);box-sizing:border-box}.pvpop>button,.pvpop>select{font:600 14px system-ui;text-align:left;padding:8px 12px;border-radius:8px;border:0;background:#ffffff14;color:#fff;cursor:pointer;-webkit-appearance:none;appearance:none}.pvpop small{color:#9ab;padding:0 4px}`; document.head.appendChild(c);
    const sb = () => document.documentElement.style.setProperty('--hb', document.querySelector('.bar').getBoundingClientRect().bottom + 6 + 'px'); sb(); addEventListener('resize', sb); new ResizeObserver(sb).observe(document.querySelector('.bar')); } return r; };
const BK = k => `<button class="pvback" data-back="${k}">← Back</button>`;
document.addEventListener('click', e => { const b = e.target.closest('[data-back]'); if (!b || b.closest('dialog, #swp, #rap, #agc')) return; e.stopPropagation();  // the office's display panels only: Agent Settings, Sessions and Chat handle their own Back / Cancel
 const pn = b.parentElement; pn.style.display = 'none'; if (pn.id == 'rf' && window.closeRoof) window.closeRoof(); ['wsBtn', 'stBtn', 'rfBtn'].forEach(id => { const x = document.getElementById(id); if (x) x.classList.remove('on'); }); if (document.body.classList.contains('pvt') && window.__pvMenu) { setTimeout(window.__pvMenu, 0); return; } const c = document.getElementById(b.dataset.back == 'adm' ? 'admBtn' : 'dispBtn'); if (c) setTimeout(() => c.click(), 0); }, true);
{ const bc = document.createElement('style'); bc.textContent = `.pvback{display:block;width:100%;text-align:left;background:#ffffff14!important;color:#cfe3f5!important;border:0;border-radius:8px;padding:7px 10px;margin:0 0 6px;font-size:13px;cursor:pointer}#rf{flex-wrap:wrap}#rf .pvback{flex-basis:100%}.pvback:hover{background:#ffffff26!important}
.tdd{position:relative}.tdd>button.tcur{display:flex;width:100%;justify-content:space-between;align-items:center;gap:8px}.tdd>button.tcur::after{content:'▾';opacity:.8}.tdd.open>button.tcur::after{content:'▴'}.tdd .tl{display:none;flex-direction:column;gap:4px;margin-top:4px;padding:4px;border:1px solid #fff3;border-radius:8px;background:#0b141c}.tdd.open .tl{display:flex}.tdd .tl button.on{background:var(--pv-accent)}`; document.head.appendChild(bc); }
const pvPop = (btn, pop) => { const close = () => { pop.style.display = 'none'; btn.classList.remove('on'); };
  btn.onclick = e => { e.stopPropagation(); if (pop.style.display == 'flex') return close(); document.querySelectorAll('.pvpop').forEach(x => x.style.display = 'none'); pop.style.display = 'flex'; btn.classList.add('on'); };
  document.addEventListener('pointerdown', e => { if (pop.style.display == 'flex' && !pop.contains(e.target) && !btn.contains(e.target)) close(); });
  addEventListener('keydown', e => { if (e.key == 'Escape') close(); }); return close; };
addEventListener('keydown', e => { if (e.key != 'Escape') return; ['wsP', 'stP', 'mp'].forEach(id => { const x = document.getElementById(id); if (x) x.style.display = 'none'; }); window.closeRoof && closeRoof(); });
// ---- Issues tracker panel (v34; v132: titles/description/history linkified via shared .pvlk) ----
let IBOTS = []; const ISS_ICON = '<path d="M9 4h6v3H9z"/><path d="M8 5.5H6.5A1.5 1.5 0 0 0 5 7v12.5A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V7a1.5 1.5 0 0 0-1.5-1.5H16"/><path d="M8.5 12h7M8.5 16h5"/>';
const IS = { list: [], versions: [], ver: 'all', sgs: ['pending', 'approved', 'open', 'done'], sgOpen: false, types: ['feature', 'bug'], tyOpen: false, open: null, n: null };
const ISTL = { proposed: 'Pending approval', approved: 'Approved', open: 'Open', done: 'Done · awaiting review', closed: 'Closed', released: 'Released', rejected: 'Rejected', in_progress: 'Open' };
const icss = document.createElement('style'); icss.textContent = `#ip{position:fixed;left:10px;top:var(--hb,60px);z-index:7;width:min(420px,calc(100vw - 20px));min-height:min(420px,calc(100vh - var(--hb,60px) - 20px));max-height:calc(100vh - var(--hb,60px) - 20px);overflow:auto;background:rgba(1,25,83,.95);color:#eef;border:1px solid #fff3;border-radius:10px;padding:10px;font:13px system-ui;display:none;box-sizing:border-box}
#ip .issues-title{display:flex;align-items:center;gap:8px}#ip .issues-title svg{width:18px;height:18px;flex:none}#ip h4{margin:10px 0 4px;font-size:12px;color:#9cd;text-transform:uppercase;letter-spacing:.04em}#ip .it{background:#ffffff10;border-radius:8px;padding:7px 8px;margin:4px 0;cursor:pointer}#ip .it small{color:#9ab}
#ip .tg{display:inline-block;font-size:10px;padding:1px 5px;border-radius:5px;margin-right:4px;background:#ffffff22}#ip .tg.bug{background:#e76f51aa}#ip .tg.feature{background:#2a9d8faa}#ip .tg.high{background:#d62828cc}
#ip .ac{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px;align-items:center}#ip select{-webkit-appearance:none;appearance:none;background:var(--pv-panel);color:#eef;border:1px solid #fff4;border-radius:6px;padding:3px;font-size:12px;max-width:120px}
#ip button.ok{background:var(--pv-accent)}#ip button.no{background:#9d2a2a}#ip .hd select{min-width:0;flex:1 1 0;max-width:110px;font-size:12px;padding:3px 2px}#ip .hd b{flex:0 1 auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}#ip .hd{display:flex;flex-wrap:wrap;align-items:center;gap:6px;position:sticky;top:-10px;background:rgba(1,25,83,.98);margin:-10px -10px 4px;padding:8px 10px}#ip .hd b{flex:1}
#issChip.iss-o{border-color:#f4a261!important;box-shadow:0 0 0 1px #f4a261}#issChip.iss-r{border-color:#e5383b!important;box-shadow:0 0 0 1px #e5383b}#issChip .ibd{position:absolute;top:-6px;right:-6px;min-width:16px;height:16px;padding:0 4px;box-sizing:border-box;border-radius:8px;background:#e5383b;color:#fff;font:700 10px/16px system-ui;text-align:center;font-style:normal;display:none;box-shadow:0 0 0 2px #0a192d;pointer-events:none}#ip .asg{display:flex;gap:6px;align-items:center;margin:6px 0}#ip .asg button{font-size:12px;padding:3px 10px}#ip .ith{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}#ip .ith img{width:84px;height:64px;object-fit:cover;border-radius:6px;border:1px solid #fff3;cursor:zoom-in;background:var(--pv-panel)}#ip .atl{background:var(--pv-muted);color:#fff;border-radius:6px;padding:4px 9px;font-size:12px;cursor:pointer}#lbx{position:fixed;inset:0;z-index:90;background:#000c;display:none;align-items:center;justify-content:center;cursor:zoom-out}#lbx img{max-width:94vw;max-height:90vh;border-radius:8px;box-shadow:0 8px 40px #000}#ip .hs{border-left:2px solid #fff3;padding:3px 0 3px 8px;margin:4px 0;font-size:12px}#ip textarea{width:100%;box-sizing:border-box;background:var(--pv-panel);color:#eef;border:1px solid #fff4;border-radius:6px;font:12px system-ui}`;
document.head.appendChild(icss);
const ip = document.createElement('div'); ip.id = 'ip'; document.body.appendChild(ip);
function positionMenuPopup(panel, chipId) {
  const chip = document.getElementById(chipId); if (!chip || !panel.getClientRects().length) return;
  const fab = chip.classList.contains('pvfab'), rect = fab ? { left: innerWidth, bottom: 0 } : chip.getBoundingClientRect(), width = panel.getBoundingClientRect().width;  // v156: mobile chat FAB -> panel under the bar, right-aligned
  const left = Math.max(10, Math.min(rect.left, innerWidth - width - 10));
  panel.style.setProperty('left', left + 'px', 'important');
  panel.style.setProperty('right', 'auto', 'important');
  const barBottom = document.querySelector('.bar')?.getBoundingClientRect().bottom ?? rect.bottom;
  panel.style.setProperty('top', Math.max(rect.bottom, barBottom) + 8 + 'px', 'important');
}
const positionMenuPopups = () => { for (const [id, chip] of [['ip', 'issChip'], ['feed', 'feedChip'], ['chatp', 'chatChip']]) { const panel = document.getElementById(id); if (panel && getComputedStyle(panel).display != 'none') positionMenuPopup(panel, chip); } };
addEventListener('resize', positionMenuPopups);
new ResizeObserver(positionMenuPopups).observe(document.querySelector('.bar'));

let IARCH = []; const botName = id => id == 'captain' || id == 'owner' ? 'Captain' : (IBOTS.find(b => b.id == id) || {}).name || ((IARCH.find(b => b.id == id) || {}).name ? IARCH.find(b => b.id == id).name + ' (removed)' : '') || id || '—';
const dt = ts => new Date(ts).toLocaleString('en-GB', { timeZone: 'Asia/Saigon', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
const iapi = (m, u, b) => fetch(u, { method: m, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: b ? JSON.stringify(b) : undefined }).then(async r => { const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || r.status); return j; });
async function loadIssues() { try { const [a, v] = await Promise.all([iapi('GET', './api/issues'), iapi('GET', './api/versions')]); IS.list = a.issues; IS.versions = v.versions; IS.n = IS.list.filter(x => x.status == 'proposed').length; IS.tot = IS.list.filter(x => !['closed', 'rejected', 'released'].includes(x.status)).length; } catch (e) { IS.n = null; IS.tot = null; }
  issChipUpd();
  if (window.__pvRobotBoard) window.__pvRobotBoard();  // the Robot room's board follows the Issues
  if (ip.style.display == 'block') renderIP(); }
const opts = (arr, sel, none) => (none ? `<option value="">${none}</option>` : '') + arr.map(([v, l]) => `<option value="${esc(v)}"${v == sel ? ' selected' : ''}>${esc(l)}</option>`).join('');
const botOpts = sel => opts(IBOTS.map(b => [b.id, b.name]), sel, 'assignee…');
const verOpts = sel => opts(IS.versions.filter(v => v.status != 'released').map(v => [v.name, v.name + ' (' + v.status + ')']), sel || (IS.versions.find(v => v.status == 'current') || {}).name);
function renderIP() {
  if (IS.open != null) { const d = IS.list.find(x => x.id == IS.open); if (!d) { IS.open = null; return renderIP(); }
    ip.innerHTML = `<div class="hd"><button data-issue-back title="Back to issues" aria-label="Back to issues">◀</button><b>#${d.id} <span class="pvlk">${esc(d.title)}</span></b><button data-x>✕</button></div>
      <div><span class="tg ${d.type}">${d.type}</span><span class="tg ${d.priority}">${d.priority}</span><span class="tg">${esc(ISTL[d.status] || d.status)}</span><span class="tg">v${esc(d.target_version || '—')}</span></div>
      <p class="pvlk" style="white-space:pre-wrap;margin:8px 0">${esc(d.description || '(no description)')}</p>${thumbs(d, d.images)}${fchips(d, d.files)}
      <small>Raised by ${esc(botName(d.raised_by))} · Assignee ${esc(botName(d.assignee))} · ${dt(d.created)}</small>
      ${IS.own && ['approved', 'open', 'done'].includes(d.status) ? `<div class="asg" data-asg="${d.id}"><small>Assignee</small><select data-ra>${opts(IBOTS.map(b => [b.id, b.name]), d.assignee || 'brain')}</select><button class="ok" data-rs>Change</button></div>` : ''}
      ${d.status == 'proposed' ? actHTML(d) : ''}
      ${IS.adm && d.status != 'closed' ? `<div class="ac"><button class="no" data-fcl="${d.id}">Close issue</button></div>` : ''}
      <h4>History</h4>${d.history.slice().reverse().map(h => `<div class="hs"><small>${dt(h.ts)} · ${esc(botName(h.by))}</small><br>${h.kind == 'status' ? `→ <b>${esc(ISTL[h.to] || h.to)}</b> ` : h.kind == 'edit' ? '✎ ' : '💬 '}<span class="pvlk">${esc(h.text || '')}</span>${h.assignee ? ' · assignee ' + esc(botName(h.assignee)) : ''}${h.target_version ? ' · v' + esc(h.target_version) : ''}${thumbs(d, h.images)}${fchips(d, h.files)}</div>`).join('')}
      <textarea rows="2" placeholder="Add a comment"></textarea><div class="ac"><button data-cm>Comment</button><label class="atl">📎 Attach<input type="file" data-fi accept="image/png,image/jpeg,image/webp,image/gif,.txt,.md,text/plain,text/markdown" multiple hidden></label><small data-fn></small></div>`;
  } else {
    const SG = { pending: ['proposed'], approved: ['approved'], open: ['open'], done: ['done'], closed: ['closed', 'released'], rejected: ['rejected'] };
    const L = IS.list.filter(x => IS.types.includes(x.type) && IS.sgs.some(k => SG[k].includes(x.status)) && (!IS.asg || x.assignee == IS.asg));
    ip.innerHTML = `<div class="hd"><b class="issues-title"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ISS_ICON}</svg>Issues</b><button data-x>✕</button></div><small class="pvdesc">Track work for your team and AI agents.</small><div class="ifilters"><div class="ifilter"><span>Types</span><details class="sgd" data-tyd ${IS.tyOpen ? 'open' : ''}><summary>${IS.types.length == 1 ? (IS.types[0] == 'feature' ? 'Feature' : 'Bug') : IS.types.length + ' types'} ▾</summary><div>${[['feature', 'Feature'], ['bug', 'Bug']].map(([k, l]) => `<label><input type="checkbox" data-ty="${k}" ${IS.types.includes(k) ? 'checked' : ''}> ${l}</label>`).join('')}</div></details></div><div class="ifilter"><span>Statuses</span><details class="sgd" data-sgd ${IS.sgOpen ? 'open' : ''}><summary>${IS.sgs.length == 6 ? 'All statuses' : IS.sgs.length == 1 ? [['pending', 'Pending'], ['approved', 'Approved'], ['open', 'Open'], ['done', 'Done'], ['closed', 'Closed'], ['rejected', 'Rejected']].find(a => a[0] == IS.sgs[0])[1] : IS.sgs.length + ' statuses'} ▾</summary><div>${[['pending', 'Pending'], ['approved', 'Approved'], ['open', 'Open'], ['done', 'Done'], ['closed', 'Closed'], ['rejected', 'Rejected']].map(([k, l]) => `<label><input type="checkbox" data-sgc="${k}" ${IS.sgs.includes(k) ? 'checked' : ''}> ${l}</label>`).join('')}</div></details></div>${IS.asg ? `<div class="ifilter"><span>Assignee</span><button class="asgf" data-asgx title="Show every assignee">${esc(botName(IS.asg))} ✕</button></div>` : ''}</div>` +
      (L.length ? Object.keys(ISTL).map(st => { const g = L.filter(x => x.status == st); return g.length ? `<h4>${ISTL[st]} (${g.length})</h4>` + g.map(d => `<div class="it" data-id="${d.id}"><span class="tg ${d.type}">${d.type}</span><span class="tg ${d.priority}">${d.priority}</span><b>#${d.id} <span class="pvlk">${esc(d.title)}</span></b><br><small>by ${esc(botName(d.raised_by))}${d.assignee ? ' · → ' + esc(botName(d.assignee)) : ''} · v${esc(d.target_version || '—')}</small>${st == 'proposed' ? actHTML(d) : st == 'done' ? `<div class="ac" data-act="${d.id}"><button class="ok" data-cl>Close</button><button class="no" data-ro>Reopen</button></div>` : ''}</div>`).join('') : ''; }).join('') : '<p><small>No issues yet.</small></p>');
  } }
const fsz = n => n < 1024 ? n + ' B' : (n / 1024).toFixed(n < 10240 ? 1 : 0) + ' KB';
const fchips = (d, fs) => fs && fs.length ? `<div class="ifl">${fs.map(x => `<button class="fch" data-tf="${esc(x.id)}" data-iss="${d.id}" data-fname="${esc(x.name)}" title="Preview ${esc(x.name)}">📄 ${esc(x.name)} <small>${fsz(x.size || 0)}</small></button>`).join('')}</div>` : '';
{ const fc = document.createElement('style'); fc.textContent = `.ifl{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.fch{background:#ffffff1a!important;color:#e8f1fa!important;border:1px solid #ffffff33!important;border-radius:14px!important;padding:4px 10px!important;font-size:12px;cursor:pointer}.fch small{opacity:.7}#ip .ifilters{display:flex;flex-wrap:wrap;gap:12px;margin:12px 0 16px}#ip .ifilter{flex:1;min-width:130px;display:flex;flex-direction:column;gap:6px}#ip .ifilter>span{font-size:12px;color:#9cd;font-weight:600}#ip .asgf{background:#ffffff14;border:1px solid var(--pv-accent);border-radius:8px;padding:6px 10px;color:#fff;font-size:13px;cursor:pointer;text-align:left}#ip .ifilter .sgd>div{left:0;right:auto}.sgd{position:relative}.sgd>summary{list-style:none;cursor:pointer;background:#ffffff14;border:1px solid #ffffff33;border-radius:8px;padding:6px 10px;white-space:nowrap;color:#fff;font-size:13px}.sgd>summary::-webkit-details-marker{display:none}.sgd>div{position:absolute;right:0;top:calc(100% + 4px);z-index:5;background:var(--pv-bg2,#011953);border:1px solid var(--pv-accent);border-radius:10px;padding:6px;min-width:150px;box-shadow:0 8px 24px #000a}.sgd label{display:flex;align-items:center;gap:8px;padding:8px;font-size:14px;color:#eef;cursor:pointer}.sgd input{width:18px;height:18px;margin:0}
#lbx .tpv{background:#101820;color:#e8f1fa;border-radius:12px;width:min(820px,94vw);max-height:86vh;display:flex;flex-direction:column;box-shadow:0 10px 40px #0008;text-align:left}#lbx .tpv .hd{display:flex;gap:8px;align-items:center;padding:10px 14px;border-bottom:1px solid #ffffff22}#lbx .tpv .hd b{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#lbx .tpv a,#lbx .tpv button{color:#fff;background:var(--pv-accent);border:0;border-radius:8px;padding:6px 10px;text-decoration:none;font-size:13px;cursor:pointer}#lbx .tpv pre{margin:0;padding:14px;overflow:auto;white-space:pre-wrap;word-break:break-word;font:13px/1.5 ui-monospace,Menlo,monospace}`; document.head.appendChild(fc); }
const thumbs = (d, ims) => ims && ims.length ? `<div class="ith">${ims.map(x => `<img src="./api/issues/${d.id}/images/${esc(x.id)}" alt="${esc(x.name)}" title="${esc(x.name)} · ${x.w}×${x.h}" data-big loading="lazy">`).join('')}</div>` : '';
const lbx = document.createElement('div'); lbx.id = 'lbx'; document.body.appendChild(lbx); lbx.onclick = () => { lbx.style.display = 'none'; lbx.innerHTML = ''; };
addEventListener('keydown', e => { if (e.key == 'Escape' && lbx.style.display == 'flex') lbx.onclick(); });
// text file preview (issue files and chat attachments): always fetched and shown as plain text, never rendered
const prevFile = async (iss, fid, name) => { const u = `./api/issues/${encodeURIComponent(iss)}/files/${encodeURIComponent(fid)}`;
  lbx.innerHTML = `<div class="tpv"><div class="hd"><b>📄 ${esc(name)}</b><a href="${u}" download="${esc(name)}">⬇ Download</a><button data-lx>✕</button></div><pre>Loading…</pre></div>`; lbx.style.display = 'flex';
  const box = lbx.querySelector('.tpv'); box.onclick = ev => { if (!ev.target.closest('[data-lx]')) ev.stopPropagation(); };
  try { const r = await fetch(u + '?view=1', { credentials: 'same-origin' }); if (!r.ok) throw new Error('HTTP ' + r.status); box.querySelector('pre').textContent = await r.text(); } catch (er) { box.querySelector('pre').textContent = 'Could not load: ' + er.message; } };
const f2b = f => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result).split(',')[1]); r.onerror = rej; r.readAsDataURL(f); });
const actHTML = d => `<div class="ac" data-act="${d.id}"><select data-as>${botOpts(d.assignee || 'brain')}</select><select data-tv>${verOpts(d.target_version)}</select><button class="ok" data-ap>Approve</button><button class="no" data-rj>Reject</button></div>`;
document.addEventListener('pointerdown', e => {
  for (const [selector, state] of [['[data-tyd]', 'tyOpen'], ['[data-sgd]', 'sgOpen']]) {
    const dropdown = ip.querySelector(selector);
    if (dropdown && !dropdown.contains(e.target)) { dropdown.open = false; IS[state] = false; }
  }
});
ip.addEventListener('toggle', e => { if (!e.target.matches) return; if (e.target.matches('[data-sgd]')) IS.sgOpen = e.target.open; if (e.target.matches('[data-tyd]')) IS.tyOpen = e.target.open; }, true);
ip.addEventListener('click', async e => { const t = e.target; if (t.closest('select,textarea,[data-sgd],[data-tyd]')) return;
  if (t.dataset.x != null) { ip.style.display = 'none'; return; } if (t.closest('[data-issue-back]')) { IS.open = null; return renderIP(); }
  if (t.closest('[data-asgx]')) { e.stopPropagation(); IS.asg = null; return renderIP(); }
  const ac = t.closest('[data-act]');
  if (ac && (t.dataset.ap != null || t.dataset.rj != null)) { e.stopPropagation(); const id = ac.dataset.act; t.disabled = true;
    try { await iapi('POST', `./api/issues/${id}/${t.dataset.ap != null ? 'approve' : 'reject'}`, t.dataset.ap != null ? { assignee: ac.querySelector('[data-as]').value || undefined, target_version: ac.querySelector('[data-tv]').value || undefined } : {}); } catch (er) { alert(er.message); }
    return loadIssues(); }
  if (ac && (t.dataset.cl != null || t.dataset.ro != null)) { e.stopPropagation(); const id = ac.dataset.act; const ro = t.dataset.ro != null; let note = ''; if (ro) { note = (prompt('Why reopen? (required)') || '').trim(); if (!note) return; }
    t.disabled = true; try { await iapi('POST', `./api/issues/${id}/${ro ? 'reopen' : 'close'}`, { note }); } catch (er) { alert(er.message); } return loadIssues(); }
  if (t.dataset.rs != null) { const w = t.closest('[data-asg]'); const to = w.querySelector('[data-ra]').value; const d = IS.list.find(x => x.id == w.dataset.asg); if (!to || (d && d.assignee == to)) return; t.disabled = true;
    try { await iapi('POST', `./api/issues/${w.dataset.asg}/assign`, { assignee: to }); } catch (er) { alert(er.message); } return loadIssues(); }
  const fch = t.closest('[data-tf]'); if (fch) { e.stopPropagation(); return prevFile(fch.dataset.iss, fch.dataset.tf, fch.dataset.fname); }
  if (t.dataset.big != null) { e.stopPropagation(); lbx.innerHTML = `<img src="${t.src}">`; lbx.style.display = 'flex'; return; }
  if (t.dataset.cm != null) { const v = ip.querySelector('textarea').value.trim(); const fs = [...(ip.querySelector('[data-fi]').files || [])]; if (!v && !fs.length) return; const isTxt = f => /\.(txt|md)$/i.test(f.name), tf = fs.filter(isTxt), imf = fs.filter(f => !isTxt(f));
    if (imf.length > 3) return alert('Max 3 images'); if (tf.length > 3) return alert('Max 3 text files'); if (tf.some(f => f.size > 200 * 1024)) return alert('Text files must be 200KB or smaller');
    t.disabled = true; try { const enc = l => Promise.all(l.map(async f => ({ name: f.name, data: await f2b(f) }))); const images = await enc(imf), files = await enc(tf); await iapi('POST', `./api/issues/${IS.open}/comment`, { comment: v, ...(images.length ? { images } : {}), ...(files.length ? { files } : {}) }); } catch (er) { alert(er.message); } return loadIssues(); }
  const it = t.closest('.it'); if (it && !ac) { IS.open = +it.dataset.id; renderIP(); } });
window.__pvOpenIssue = id => { IS.open = id; ip.style.display = 'block'; positionMenuPopup(ip, 'issChip'); loadIssues(); };
// staff popup "N open issues →": the Issues list filtered to that assignee and its open statuses
window.__pvOpenIssuesFor = bid => { IS.asg = bid; IS.open = null; IS.sgs = ['pending', 'approved', 'open', 'done']; IS.types = ['feature', 'bug']; ip.style.display = 'block'; positionMenuPopup(ip, 'issChip'); loadIssues(); };
ip.addEventListener('change', e => { if (e.target.dataset.fi != null) { const n = e.target.files.length; ip.querySelector('[data-fn]').textContent = n ? [...e.target.files].map(f => f.name).join(', ') : ''; return; } if (e.target.dataset.ver != null) { IS.ver = e.target.value; renderIP(); } else if (e.target.dataset.ty != null) { const k = e.target.dataset.ty; IS.types = e.target.checked ? [...new Set([...IS.types, k])] : IS.types.filter(x => x != k); IS.tyOpen = true; renderIP(); } else if (e.target.dataset.sgc != null) { const k = e.target.dataset.sgc; IS.sgs = e.target.checked ? [...new Set([...IS.sgs, k])] : IS.sgs.filter(x => x != k); IS.sgOpen = true; renderIP(); } });
document.addEventListener('pointerdown', e => { if (ip.style.display == 'block' && !ip.contains(e.target) && !e.target.closest('#issChip,#lbx')) ip.style.display = 'none'; });
function issChipUpd() { const c = document.getElementById('issChip'); if (!c) return; const bd = c.querySelector('.ibd'); bd.textContent = IS.tot > 99 ? '99+' : IS.tot; bd.style.display = IS.tot > 0 ? 'block' : 'none';
  const t = IS.tot == null ? 'Issues unavailable' : `Issues not closed: ${IS.tot}`; c.title = t; c.dataset.tip = t; c.setAttribute('aria-label', t); }
window.PV_MEP = fetch('./api/me', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).catch(() => null); window.PV_MEP.then(m => { IS.own = !!(m && m.tenant && m.tenant.role == 'owner'); IS.adm = !!(m && m.tenant && ['owner', 'admin'].includes(m.tenant.role)); window.PV_ROLE = (m && m.tenant && m.tenant.role) || ''; if (window.PV_ROLE == 'owner' && m.edition != 'self') iapi('GET', './api/members').then(j => { window.PV_MEM = (j.members || []).filter(x => x.status != 'removed').map(x => x.email); }).catch(() => {}); if (ip.style.display == 'block') renderIP(); window.__pvHireVis && window.__pvHireVis(); window.__pvAddVis && window.__pvAddVis(); window.__pvPaintOwners && window.__pvPaintOwners(); }).catch(() => {});
function openIssuesList() { try { hb(); } catch (er) {} ip.style.display = 'block'; IS.open = null; renderIP(); positionMenuPopup(ip, 'issChip'); loadIssues(); }
function addIssChip() { const el = document.getElementById('metrics'); if (!el || document.getElementById('issChip')) return; const c = document.createElement('span'); c.id = 'issChip'; c.className = 'chip mchip'; c.style.cursor = 'pointer'; c.tabIndex = 0;
  c.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ISS_ICON}</svg><i class="ibd"></i>`; c.style.position = 'relative';
  c.onclick = e => { e.stopPropagation(); const o = ip.style.display != 'block'; if (o) openIssuesList(); else ip.style.display = 'none'; c.blur(); };
  el.appendChild(c); issChipUpd(); }
loadIssues(); setInterval(loadIssues, 60000);
const loadMetrics = () => fetch('./api/metrics', { cache: 'no-store', credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).catch(() => null).then(m => { fillMetrics(m); MB.setPushed(m && m.pushed); addIssChip(); });
loadMetrics(); setInterval(loadMetrics, 5 * 60 * 1000);
// v109: the YouTube API units line lives in the Claude agent card (agentstatus.js)
const hooks = { activity: null, event: null, chat: null };
let lastIL = 0; function fillUI(data) { IBOTS = data.bots; IARCH = data.archived || []; if (Date.now() - lastIL > 3000) { lastIL = Date.now(); setTimeout(loadIssues, 300); } const T = data.totals; const byId = Object.fromEntries(data.bots.map(b => [b.id, b]));
  const stEl = document.getElementById('stats'); if (stEl) stEl.innerHTML = `<span class="chip">Bots ${data.bots.length}</span> <span class="chip">Tasks today ${T.tasksToday}</span> <span class="chip">Msgs today ${T.messagesToday}</span> <span class="chip">Alerts ${T.alerts}</span>`;
  document.getElementById('items').innerHTML = data.feed.length ? data.feed.map(f => `<div class="item pvlk"><i>${hhmm(f.ts)}</i> <b style="color:${byId[f.bot]?.color}">${esc(byId[f.bot]?.name || f.bot)}</b> <i>${esc(f.type)}</i><br>${esc(f.text)}</div>`).join('') : '<div class="item"><i>No bot events yet. Events appear here live when bots report them.</i></div>'; }
load().then(async data => { fillUI(data); window.__pvSplashOk && window.__pvSplashOk('data'); let A = null; try { window.PV_ME0 = await Promise.race([window.PV_MEP, new Promise(r => setTimeout(r, 4000))]); } catch (e) {}
  STYLE = 'cartoon';  // Robot Office uses the animated robot rig in every edition.
  try { init(data, A); } catch (e) { console.error(e); fail(String(e && e.message || e)); }
  const es = new EventSource('./api/stream');
  const layoutKey = d => d.bots.map(b => [b.id, !!b.default, !!b.office_owner, !!b.staffList?.length].join(':')).sort().join(',');
  const ids0 = layoutKey(data); let rl = null;
  es.addEventListener('metrics', () => { loadMetrics(); window.__pvKM && window.__pvKM(); });
  es.addEventListener('activity', e => { const d = JSON.parse(e.data); if (layoutKey(d) != ids0 && !rl) { rl = setTimeout(() => location.reload(), 600); } fillUI(d); hooks.activity && hooks.activity(d); });
  es.addEventListener('issues', () => loadIssues());
  es.addEventListener('chat', e => { window.__pvChatMsg && window.__pvChatMsg(JSON.parse(e.data)); }); es.addEventListener('chat_del', e => { window.__pvChatDel && window.__pvChatDel(JSON.parse(e.data).id); }); es.addEventListener('presence', e => { window.__pvChatOnline && window.__pvChatOnline(JSON.parse(e.data).online); });
  es.addEventListener('event', e => { hooks.event && hooks.event(JSON.parse(e.data)); window.__pvFeedNew && window.__pvFeedNew(); });
}).catch(e => { console.error(e); fail('Could not load data: ' + e.message); });
function init(data, A) {
const REAL = !!A;
const ROBOT_ROOM = true;
const THEME = 'night', THPV = false;
THN.night = ['Robot Office', 'office'];
const officeBots = ROBOT_ROOM ? data.bots.filter(b => b.staffList?.length) : [];
const officeOwner = officeOwnerFor(officeBots);
const layout = ROBOT_ROOM ? robotLayout(officeBots.length - Number(!!officeOwner)) : null;
function clampRoom() {
  ctl.target.x = THREE.MathUtils.clamp(ctl.target.x,-(ROOM_HALF-.5),ROOM_HALF-.5);
  ctl.target.z = THREE.MathUtils.clamp(ctl.target.z,-8,layout.front);
  cam.position.y = Math.max(cam.position.y,2.4);
}
const WS = THN[THEME][1], RS = WS == 'resort';
const THP = { cozy: { fl: '#b07a4b', wl: '#7a4a2a', ce: '#6e4a2e' }, modern: { fl: '#f1f0ed', wl: '#7d838b', ce: '#fbfbfa' }, executive: { fl: '#4a3021', wl: '#6a4428', ce: '#3a2b20' }, cyber: { fl: '#16131e', wl: '#3c4258', ce: '#171329' }, zen: { fl: '#d2b48c', wl: '#eee6d3', ce: '#f4efe4' }, beach: { fl: '#eadfc8', wl: '#fbf8f1', ce: '#f4f4f0' }, night: { fl: '#3b2a22', wl: '#1d2747', ce: '#141b33' } }[THEME];
const mobile = Math.min(innerWidth, innerHeight) < 700;
const app = document.getElementById('app');
const R = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'default' }); const ANI = Math.min(8, R.capabilities.getMaxAnisotropy());
const PRS = [2, 1.5, 1.25].concat(mobile ? [] : [1]).filter(x => x < Math.min(devicePixelRatio, 2)); PRS.unshift(Math.min(devicePixelRatio, 2)); let prI = 0; R.setPixelRatio(PRS[0]); R.setSize(innerWidth, innerHeight);
R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap; if (REAL) { R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = 1.0; } app.appendChild(R.domElement);
const S = new THREE.Scene(); S.background = new THREE.Color('#8fd3f4'); S.fog = new THREE.Fog('#bfe6f7', 90, 200);
const cam = new THREE.PerspectiveCamera(ROBOT_ROOM && !mobile ? 26 : 50, innerWidth / innerHeight, 0.1, 900);
const ctl = new OrbitControls(cam, R.domElement); ctl.enableDamping = true; ctl.maxPolarAngle = 1.32; ctl.minDistance = 8; ctl.maxDistance = 110; ctl.enablePan = true;
if (ROBOT_ROOM) { ctl.minDistance = 4; ctl.maxPolarAngle = Math.PI / 2; }
const HEMI = new THREE.HemisphereLight('#fff6e0', '#e8c890', 1.1); S.add(HEMI);
if (ROBOT_ROOM) { HEMI.intensity = 2.45; HEMI.groundColor.set('#ced8ff');
  const key = new THREE.DirectionalLight('#fffaff',1.45); key.position.set(-6,8,4); S.add(key); HEMI.color.set('#c9d6ff'); }  // cooler night light
const sun = new THREE.DirectionalLight('#fff1d0', 2.2); sun.position.set(25, 40, 15); sun.castShadow = true;
{ const ms = REAL ? (mobile ? 512 : 1024) : mobile ? 1024 : 2048; sun.shadow.mapSize.set(ms, ms); } Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40 }); S.add(sun);
const M = c => new THREE.MeshStandardMaterial({ color: c, roughness: .85 });
const TEXMAP = { '#c9a77c': ['wood', 5], '#a8713f': ['wood', 6], '#b98457': ['wood', 3], '#9a6a3f': ['wood', 3], '#d9d6cf': ['concrete', 24], '#efe6d8': ['plaster', 3], '#e8e5de': ['plaster', 6], '#5c6b8a': ['fabric', 2], '#4a5875': ['fabric', 2], '#a8763f': ['wood', 2] };
const mats = {}; const mat = c => mats[c] || (mats[c] = (() => { if (REAL && TEXMAP[c]) { const [n, r] = TEXMAP[c]; const t = A[n].clone(); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(r, r); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = ANI; t.needsUpdate = true; return new THREE.MeshStandardMaterial({ map: t, roughness: n == 'concrete' ? .6 : n == 'wood' ? .5 : .9 }); }
  const m = M(c); if (REAL) { m.roughness = .6; } else if (TEXMAP[c]) { m.map = TEXMAP[c][0] == 'wood' ? TX.wood : TX.plain; m.roughness = 1; } return m; })());
if (REAL) { const pm = new THREE.PMREMGenerator(R); S.environment = pm.fromEquirectangular(A.hdr).texture; S.environmentIntensity = .6; A.hdr.dispose(); pm.dispose(); }
function pxUV(G, w, h, d, U = 1) { const uv = G.attributes.uv, D = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]]; for (let f = 0; f < 6; f++) for (let i = 0; i < 4; i++) uv.setXY(f * 4 + i, uv.getX(f * 4 + i) * Math.max(D[f][0] / U, .25), uv.getY(f * 4 + i) * Math.max(D[f][1] / U, .25)); return G; }
function box(w, h, d, c, x, y, z, p = S) { const G = new THREE.BoxGeometry(w, h, d); if (!REAL && TEXMAP[c]) pxUV(G, w, h, d); const m = new THREE.Mesh(G, mat(c)); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; p.add(m); return m; }
function cyl(rt, rb, h, c, x, y, z, p = S, seg = 8) { const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), mat(c)); m.position.set(x, y, z); m.castShadow = true; p.add(m); return m; }
// ---- v63: blocky voxel style (original procedural pixel art, used whenever the realistic style is off) ----
const BLK = !REAL; const PXU = 1.8 / 32; // one skin pixel in world units (character = 32 px tall)
const prand = (a => () => (a = Math.imul(a ^ a >>> 15, a | 1) ^ a + Math.imul(a ^ a >>> 7, a | 61), ((a ^ a >>> 14) >>> 0) / 4294967296)); const RNDB = prand(63063);
function pxTex(n, draw) { const c = document.createElement('canvas'); c.width = c.height = n; const g = c.getContext('2d'); draw(g, n); const t = new THREE.CanvasTexture(c); t.magFilter = THREE.NearestFilter; t.minFilter = THREE.NearestMipmapLinearFilter; t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; }
const shade = (hex, k) => { const c = new THREE.Color(hex); c.offsetHSL(0, 0, k); return '#' + c.getHexString(); };
const noisePx = (g, n, base, amt, rnd = RNDB) => { for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { g.fillStyle = shade(base, (rnd() - .5) * amt); g.fillRect(x, y, 1, 1); } };
const TX = BLK ? {
  grass: pxTex(16, (g, n) => { noisePx(g, n, '#5fae3c', .12); for (let i = 0; i < 18; i++) { g.fillStyle = RNDB() < .5 ? '#79c94a' : '#4a9330'; g.fillRect(RNDB() * n | 0, RNDB() * n | 0, 1, 1); } }),
  side: pxTex(16, (g, n) => { noisePx(g, n, '#8a5a35', .14); for (let x = 0; x < n; x++) { const d = 3 + (RNDB() * 3 | 0); for (let y = 0; y < d; y++) { g.fillStyle = shade('#5fae3c', (RNDB() - .5) * .12); g.fillRect(x, y, 1, 1); } } }),
  dirt: pxTex(16, (g, n) => noisePx(g, n, '#8a5a35', .14)),
  sand: pxTex(16, (g, n) => noisePx(g, n, '#e8d397', .08)),
  stone: pxTex(16, (g, n) => { noisePx(g, n, '#8f8f8f', .16); g.fillStyle = '#6f6f6f'; for (let i = 0; i < 6; i++) g.fillRect(RNDB() * 14 | 0, RNDB() * 15 | 0, 2 + (RNDB() * 2 | 0), 1); }),
  wood: pxTex(16, (g, n) => { for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { g.fillStyle = shade('#d8d8d8', (y % 4 == 3 ? -.18 : 0) + (RNDB() - .5) * .1 + (x == (y >> 2) * 5 % 16 && y % 4 != 3 ? -.12 : 0)); g.fillRect(x, y, 1, 1); } }),
  leaf: pxTex(8, (g, n) => { noisePx(g, n, '#d0d0d0', .3); }),
  bark: pxTex(8, (g, n) => { for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { g.fillStyle = shade('#6b4a2b', (x % 3 == 0 ? -.07 : 0) + (RNDB() - .5) * .1); g.fillRect(x, y, 1, 1); } }),
  plain: pxTex(8, (g, n) => noisePx(g, n, '#dcdcdc', .07)) } : {};
const grassBlockMats = BLK ? (() => { const sd = new THREE.MeshStandardMaterial({ map: TX.side, roughness: 1 }), tp = new THREE.MeshStandardMaterial({ map: TX.grass, roughness: 1 }), bt = new THREE.MeshStandardMaterial({ map: TX.dirt, roughness: 1 }); return [sd, sd, tp, bt, sd, sd]; })() : null;
// skin layout (our own, 64x64): head 8x8x8 @0,0 · body 8x12x4 @16,16 · arm 4x12x4 @40,16 · leg 4x12x4 @0,16
function skinBox(w, h, d, u, v) { const G = new THREE.BoxGeometry(w * PXU, h * PXU, d * PXU), uv = G.attributes.uv; const r = (x, y, ww, hh) => [x / 64, 1 - y / 64, (x + ww) / 64, 1 - (y + hh) / 64];
  const F = [r(u + d + w, v + d, d, h) /* +x = left side */, r(u, v + d, d, h) /* -x = right side */, r(u + d, v, w, d), r(u + d + w, v, w, d), r(u + d, v + d, w, h) /* front */, r(u + d + w + d, v + d, w, h) /* back */];
  F.forEach(([u0, v0, u1, v1], f) => { uv.setXY(f * 4, u0, v0); uv.setXY(f * 4 + 1, u1, v0); uv.setXY(f * 4 + 2, u0, v1); uv.setXY(f * 4 + 3, u1, v1); }); return G; }
const SKG = { head: skinBox(8, 8, 8, 0, 0), body: skinBox(8, 12, 4, 16, 16), arm: skinBox(4, 12, 4, 40, 16), leg: skinBox(4, 12, 4, 0, 16) }; // v89: always built (wizard preview needs it)
const SKINS = ['#f1c79e', '#e0ac7e', '#c68b5e', '#8d5a3b', '#f6d7b8', '#a86b45'], HAIRS = ['#2b1d14', '#4a2f1c', '#5b4a3a', '#c9a050', '#1b1b1b', '#6e6e6e', '#d9d2c5', '#3b2a4a'];
const PANTS = ['#2f3e64', '#3a3a3a', '#4d3b2a', '#2e4a3a', '#5a5f6b'], EYES = ['#3b6fb6', '#4b8a3c', '#5a3a22', '#2a2a2a'];
// gender: 'female' long hair, no beard; 'male' short hair (Onboarding → Your character)
function skinTex(seed, shirt, grey, hairOv, gender) { const rnd = prand(seed | 1); const pk = a => a[rnd() * a.length | 0]; let sk = pk(SKINS), hr = pk(HAIRS); if (hairOv) hr = hairOv; let pn = pk(PANTS), ey = pk(EYES), sh = shirt, shoe = '#3a2a20';
  { const hs = {}; new THREE.Color(shirt).getHSL(hs); if (hs.h > .42 && hs.h < .58) { hr = pk(['#e0b84a', '#d9d2c5', '#e0b84a']); pn = pk(['#3a3a3a', '#4d3b2a', '#5a5f6b']); } } // keep clear of any famous default skin look
  if (grey) { sk = '#a8a8a8'; hr = '#6e6e6e'; pn = '#7b7b7b'; ey = '#4a4a4a'; sh = '#8c8c8c'; shoe = '#5a5a5a'; } const r1 = rnd(), r2 = rnd(), longH = gender == 'female' ? true : gender == 'male' ? false : r1 < .4, beard = !grey && gender != 'female' && r2 < .2, sleeve = rnd() < .5 ? 4 : 12;
  const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'); const P = (x, y, col, j = .06) => { g.fillStyle = shade(col, (rnd() - .5) * j); g.fillRect(x, y, 1, 1); }; const RC = (x, y, w, h, col, j) => { for (let i = 0; i < w; i++) for (let k = 0; k < h; k++) P(x + i, y + k, col, j); };
  RC(0, 0, 32, 16, sk, .05); RC(8, 0, 8, 8, hr, .14); RC(16, 0, 8, 8, sk); // top hair, bottom chin
  RC(0, 8, 8, longH ? 6 : 3, hr, .14); RC(16, 8, 8, longH ? 6 : 3, hr, .14); RC(24, 8, 8, longH ? 8 : 6, hr, .14); RC(8, 8, 8, 2, hr, .14); if (rnd() < .6) RC(8, 10, 2 + (rnd() * 3 | 0), 1, hr, .1); // sides, back, fringe
  const ex = [9, 13]; ex.forEach(x => { P(x, 12, '#ffffff', 0); P(x + 1, 12, ey, .05); }); P(10, 11, shade(hr, -.05), .02); P(13, 11, shade(hr, -.05), .02);
  P(11, 13, shade(sk, -.08), 0); P(12, 13, shade(sk, -.08), 0); if (beard) RC(9, 14, 6, 2, hr, .1); RC(11, 14, 2, 1, '#8a4a3a', .05);
  RC(16, 16, 24, 16, sh, .08); RC(20, 20, 8, 1, shade(sh, -.12), .03); if (rnd() < .5) { RC(23, 20, 2, 5, shade(sh, .18), .04); }  // collar + placket
  RC(40, 16, 16, 16, sk, .05); RC(40, 16, 16, 4, sh, .08); RC(40, 20, 16, sleeve, sh, .08); RC(44, 16, 4, 4, sh, .08);  // arm: sleeve + skin hand
  RC(0, 16, 16, 16, pn, .08); RC(0, 29, 16, 3, shoe, .08); RC(8, 16, 4, 4, shoe, .08); RC(4, 16, 4, 4, pn, .08);  // leg: pants + shoes
  if (gender == 'female' && !grey) {  // our own female outfit: cap with a band, long hair over the shoulders, shirt and vest, belt, jeans and boots
    if (!hairOv) hr = '#6b4128';  // brown, unless the agent's hair is set
    RC(8, 0, 8, 8, hr, .14); RC(0, 8, 32, 8, sk, .05);  // repaint the head under the cap, then the face again
    RC(0, 8, 8, 6, hr, .14); RC(16, 8, 8, 6, hr, .14); RC(24, 8, 8, 8, hr, .14);
    const ex = [9, 13]; ex.forEach(x => { P(x, 12, '#ffffff', 0); P(x + 1, 12, ey, .05); }); P(11, 13, shade(sk, -.08), 0); P(12, 13, shade(sk, -.08), 0); RC(11, 14, 2, 1, '#8a4a3a', .05);
    const hat = '#d9473f', band = '#5fc9d0', vest = '#7a4a2a', shirtL = '#dde4ee', belt = '#3b2414', jeans = '#4a8fd6', boot = '#8a4a2a';
    RC(8, 0, 8, 8, hat, .08); RC(0, 8, 32, 2, hat, .08); RC(0, 10, 32, 1, band, .05);  // cap: top and brim all round
    RC(0, 11, 8, 5, hr, .14); RC(16, 11, 8, 5, hr, .14); RC(24, 11, 8, 5, hr, .14); RC(8, 11, 1, 5, hr, .14); RC(15, 11, 1, 5, hr, .14);  // long hair framing the face
    RC(16, 16, 24, 16, shirtL, .06); RC(20, 20, 2, 12, vest, .08); RC(26, 20, 2, 12, vest, .08); RC(16, 20, 4, 12, vest, .08); RC(28, 20, 4, 12, vest, .08); RC(32, 20, 8, 12, vest, .08);  // shirt, open vest
    RC(20, 20, 1, 6, hr, .12); RC(27, 20, 1, 6, hr, .12); RC(32, 20, 8, 7, hr, .12);  // hair over the shoulders and down the back
    RC(20, 27, 8, 1, belt, .05); P(23, 27, '#e0a530', 0); P(24, 27, '#e0a530', 0);  // belt and buckle
    RC(40, 16, 16, 4, shirtL, .06); RC(40, 20, 16, 7, shirtL, .06); RC(40, 27, 16, 2, vest, .08);  // sleeves and cuffs (the hand stays skin)
    RC(0, 16, 16, 10, jeans, .08); RC(4, 16, 4, 4, jeans, .08); RC(0, 26, 16, 6, boot, .08); RC(8, 16, 4, 4, boot, .08); }  // jeans and boots
  const t = new THREE.CanvasTexture(c); t.magFilter = THREE.NearestFilter; t.minFilter = THREE.NearestFilter; t.generateMipmaps = false; t.colorSpace = THREE.SRGBColorSpace; return t; }
function personBlock(color, st, grey, seed) { const g = new THREE.Group(); const sd = typeof seed == 'number' ? seed : hsh(seed.name + seed.k); const m = new THREE.MeshStandardMaterial({ map: skinTex(sd, color, grey, typeof seed == 'object' && seed.hair, typeof seed == 'object' && (window.PV_GENDER || {})[seed.name]), roughness: .95 });
  const rig = new THREE.Group(); g.add(rig); const part = (geo, x, y, z, pv) => { const pg = new THREE.Group(); pg.position.set(x * PXU, y * PXU, z * PXU); const ms = new THREE.Mesh(geo, m); ms.position.y = pv * PXU; ms.castShadow = true; pg.add(ms); rig.add(pg); return pg; };
  const ll = part(SKG.leg, 2, 12, 0, -6), rl = part(SKG.leg, -2, 12, 0, -6), body = part(SKG.body, 0, 12, 0, 6), la = part(SKG.arm, 6, 24, 0, -5), ra = part(SKG.arm, -6, 24, 0, -5), head = part(SKG.head, 0, 24, 0, 4);
  la.children[0].position.y = -5 * PXU; ra.children[0].position.y = -5 * PXU; la.position.y = ra.position.y = 23 * PXU; // shoulder pivot 1px below top
  g.userData.blk = { rig, ll, rl, la, ra, head, ph: 0, sit: 0, w: 0 };
  const dot = new THREE.Mesh(new THREE.BoxGeometry(.16, .16, .16), new THREE.MeshBasicMaterial({ color: statusCol[st] || '#fff' })); dot.position.y = 1.98; g.add(dot); S.add(g); return g; }
window.__pvPB = personBlock; // v89: wizard preview
// Robot Office: robot characters in the night office, same rig and animations as Blocky.
let ROBO = null; function roboParts() { if (ROBO) return ROBO; const bx = (w, h, d) => new RoundedBoxGeometry(w * PXU, h * PXU, d * PXU, 3, Math.min(w,h,d) * .4 * PXU);
  return ROBO = { mat: { white: new THREE.MeshStandardMaterial({ color: '#f3f7fc', roughness: .4, metalness: .05 }), grey: new THREE.MeshStandardMaterial({ color: '#d7e0ea', roughness: .5 }),
      dark: new THREE.MeshStandardMaterial({ color: '#0b1222', roughness: .3, metalness: .2 }), eye: new THREE.MeshBasicMaterial({ color: '#7fe9ff' }), chest: new THREE.MeshBasicMaterial({ color: '#4fb3ff' }),
      ownerRing: new THREE.MeshStandardMaterial({ color: '#a34bff', emissive: '#8425ed', emissiveIntensity: .8, roughness: .3 }),
      ring: new THREE.MeshStandardMaterial({ color: '#2f7cff', emissive: '#1a5ce6', emissiveIntensity: .8, roughness: .3 }) },
    geo: { leg: bx(4, 12, 4), body: bx(8, 12, 4), arm: bx(4, 12, 4), head: bx(12, 10, 8), foot: bx(4, 2, 4.2), visor: bx(9.6, 6, 1.8), eye: bx(1.15, 1.8, .55), smile: bx(2.2, .35, .15), chest: bx(2.2, 1.2, .2),
      ring: new THREE.TorusGeometry(2.3 * PXU, .45 * PXU, 8, 20) } }; }
function personRobot(color, st, grey, seed) { const R = roboParts(), M = R.mat, G = R.geo; const g = new THREE.Group(); const rig = new THREE.Group(); g.add(rig);
  const part = (geo, mat, x, y, z, pv) => { const pg = new THREE.Group(); pg.position.set(x * PXU, y * PXU, z * PXU); const ms = new THREE.Mesh(geo, mat); ms.position.y = pv * PXU; ms.castShadow = true; pg.add(ms); rig.add(pg); return pg; };
  const ll = part(G.leg, M.grey, 2, 12, 0, -6), rl = part(G.leg, M.grey, -2, 12, 0, -6), body = part(G.body, M.white, 0, 12, 0, 6), la = part(G.arm, M.white, 6, 24, 0, -5), ra = part(G.arm, M.white, -6, 24, 0, -5), head = part(G.head, M.white, 0, 24, 0, 4);
  la.children[0].position.y = -5 * PXU; ra.children[0].position.y = -5 * PXU; la.position.y = ra.position.y = 23 * PXU;
  const add = (pg, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x * PXU, y * PXU, z * PXU); pg.add(m); return m; };
  add(ll, G.foot, M.dark, 0, -11, .1); add(rl, G.foot, M.dark, 0, -11, .1);                       // feet
  add(body, G.chest, M.chest, 0, 7.2, 2.1);                                                      // chest light
  add(head, G.visor, M.dark, 0, 4.3, 3.65); add(head, G.eye, M.eye, -2.4, 4.6, 4.6); add(head, G.eye, M.eye, 2.4, 4.6, 4.6); add(head, G.smile, M.eye, 0, 3, 4.6); // visor, eyes, smile
  head.scale.setScalar(1.2);
  add(head, G.smile, M.ring, 0, 9.8, 0).rotation.z = Math.PI / 2;
  const antenna = add(head, new THREE.SphereGeometry(.052, 12, 8), new THREE.MeshBasicMaterial({color: statusCol[st] || '#66ddff'}), 0, 11, 0);
  [-6, 6].forEach(x => { const r = new THREE.Mesh(G.ring, seed?.owner ? M.ownerRing : M.ring); r.rotation.y = Math.PI / 2; r.position.set(x * PXU, 4 * PXU, 0); head.add(r); });  // headphone rings
  g.userData.blk = { rig, ll, rl, la, ra, head, ph: 0, sit: 0, w: 0 };
  const cup = add(ra,new THREE.CylinderGeometry(.105,.085,.22,12),M.white,0,-11,0);
  cup.rotation.x = Math.PI/2;
  cup.visible = false;
  g.userData.blk.cup = cup;
  g.userData.statusLight = antenna; S.add(g); return g; }
window.__pvPersonRobot = personRobot;
function blkAnim(o, t, dt) { const k = o.g.userData.blk; if (!k || !o.g.visible) return; const walking = !!o.trip?.step || (!!o.target && !o.swim);
  const sitting = o.mode === 'chess' || o.mode === 'tv' || (!walking && !o.target && !o.swim && o.seated !== false && Math.hypot(o.g.position.x - o.home.x, o.g.position.z - o.home.z) < .3 && (!o.mode || o.mode == 'desk') && o.desk !== false);
  k.w += ((walking ? 1 : 0) - k.w) * Math.min(1, dt * 8); k.sit += ((sitting ? 1 : 0) - k.sit) * Math.min(1, dt * 5); if (walking) k.ph += dt * 9; const sw = Math.sin(k.ph) * .8 * k.w;
  const typ = k.sit * (o.b?.work?.state == 'working' && o.real ? 1 : 0), tp = Math.sin(t * 14 + o.phase) * .12 * typ;
  k.ll.rotation.x = sw * (1 - k.sit) - 1.45 * k.sit; k.rl.rotation.x = -sw * (1 - k.sit) - 1.45 * k.sit;
  k.la.rotation.x = -sw * (1 - k.sit) - 1.15 * k.sit + tp + Math.sin(t * 1.7 + o.phase) * .04 * (1 - k.w); k.ra.rotation.x = sw * (1 - k.sit) - 1.15 * k.sit - tp - Math.sin(t * 1.7 + o.phase) * .04 * (1 - k.w);
  k.la.rotation.z = .04 + .03 * Math.sin(t * 1.3 + o.phase) * (1 - k.w); k.ra.rotation.z = -k.la.rotation.z;
  k.head.rotation.x = .12 * k.sit + Math.sin(t * .9 + o.phase) * .04; k.head.rotation.y = Math.sin(t * .4 + o.phase * 2) * .25 * (1 - k.w) * (1 - typ * .7);
  if (o.mode === 'coffee') {
    k.ra.rotation.x = -1.25 - .8*Math.max(0,Math.sin(t*1.5+o.phase));
  } else if (o.mode === 'chess') {
    const reach = Math.max(0,Math.sin(t*1.3+o.phase))**6;
    k.head.rotation.x += .28;
    k.ra.rotation.x -= .48*reach;
    k.rig.rotation.x = .15*reach;
  } else if (o.mode === 'foosball') {
    k.la.rotation.x = -.88 + .055*Math.sin(t*6);
    k.ra.rotation.x = -.88 - .055*Math.sin(t*6);
    k.la.rotation.z = k.ra.rotation.z = 0;
  } else if (o.mode === 'tv') k.head.rotation.x -= .44;
  if (o.mode !== 'chess') k.rig.rotation.x = 0;
  if (k.cup) k.cup.visible = o.mode === 'coffee';
  k.rig.position.y = -.12 * k.sit + Math.abs(Math.sin(k.ph)) * .04 * k.w; k.rig.position.z = -.12 * k.sit; }
const ENV0 = S.children.length; // v86: outdoor beach/jungle environment starts here (replaced for non-beach styles)
// sky dome
const skyC = document.createElement('canvas'); skyC.width = 4; skyC.height = 256; { const g = skyC.getContext('2d'); const gr = g.createLinearGradient(0, 0, 0, 256); if (BLK) { gr.addColorStop(0, '#2f7ff0'); gr.addColorStop(.45, '#7fc3ff'); gr.addColorStop(.52, '#bfe3ff'); gr.addColorStop(1, '#9fd06a'); } else { gr.addColorStop(0, '#3d8fd6'); gr.addColorStop(.42, '#8fd0f2'); gr.addColorStop(.5, '#fde9c4'); gr.addColorStop(1, '#f1d9a0'); } g.fillStyle = gr; g.fillRect(0, 0, 4, 256); }
const skyT = new THREE.CanvasTexture(skyC); skyT.colorSpace = THREE.SRGBColorSpace;
const sky = new THREE.Mesh(new THREE.SphereGeometry(400, 24, 16), new THREE.MeshBasicMaterial({ map: skyT, side: THREE.BackSide, fog: false, depthWrite: false })); S.add(sky);
S.background = new THREE.Color('#fde9c4'); S.fog = new THREE.Fog('#d8eef6', 120, 380); if (BLK) { S.background.set('#9fd3ff'); S.fog = new THREE.Fog('#b9e0ff', 140, 420); }
if (ROBOT_ROOM) { const nc = document.createElement('canvas'); nc.width = 4; nc.height = 256; const ng = nc.getContext('2d'); const gg = ng.createLinearGradient(0, 0, 0, 256); gg.addColorStop(0, '#070b1f'); gg.addColorStop(.5, '#16235a'); gg.addColorStop(1, '#2a1f4f'); ng.fillStyle = gg; ng.fillRect(0, 0, 4, 256);
  const nt = new THREE.CanvasTexture(nc); nt.colorSpace = THREE.SRGBColorSpace; sky.material.map = nt; sky.material.needsUpdate = true; S.background.set('#101a40'); S.fog = new THREE.Fog('#1a2350', 22, 58); }  // the empty ground beyond the room fades into the night  // a compact night office: the empty ground fades out early
const sunM = new THREE.Mesh(BLK ? new THREE.BoxGeometry(22, 22, 1) : new THREE.SphereGeometry(12, 16, 12), new THREE.MeshBasicMaterial({ color: '#fff4c2', fog: false })); sunM.position.set(150, 110, 330); S.add(sunM);
const cloudM = new THREE.MeshLambertMaterial({ color: '#fff', transparent: true, opacity: .9, fog: false });
for (let i = 0; i < (mobile ? 6 : 12); i++) { const g = new THREE.Group(); const a = i / 12 * Math.PI * 2 + Math.random();
  for (let k = 0; k < 4; k++) { const c = BLK ? new THREE.Mesh(new THREE.BoxGeometry(14 + Math.random() * 10, 3, 10 + Math.random() * 8), cloudM) : new THREE.Mesh(new THREE.SphereGeometry(6 + Math.random() * 5, 8, 6), cloudM); c.position.set(k * 7 - 10, Math.random() * 3, Math.random() * 4); if (!BLK) c.scale.y = .5; g.add(c); }
  g.position.set(Math.cos(a) * 280, 70 + Math.random() * 40, Math.sin(a) * 280); if (BLK) g.rotation.y = 0; else g.lookAt(0, g.position.y, 0); S.add(g); }
// procedural sand texture
function sandTex() { const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  g.fillStyle = '#ecd29a'; g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 6000; i++) { const v = Math.random(); g.fillStyle = v < .5 ? 'rgba(180,140,80,.25)' : 'rgba(255,250,230,.35)'; g.fillRect(Math.random() * 256, Math.random() * 256, 1.5, 1.5); }
  g.strokeStyle = 'rgba(190,150,90,.18)'; g.lineWidth = 2; for (let y = 0; y < 256; y += 16) { g.beginPath(); for (let x = 0; x <= 256; x += 8) g.lineTo(x, y + Math.sin(x / 256 * Math.PI * 4 + y) * 4); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = ANI; return t; }
const st = sandTex(); st.repeat.set(60, 40);
const sand = new THREE.Mesh(new THREE.PlaneGeometry(600, 400), new THREE.MeshStandardMaterial({ map: st, roughness: 1 })); sand.rotation.x = -Math.PI / 2; sand.position.z = -176; const jf = new THREE.Mesh(new THREE.PlaneGeometry(600, 200), new THREE.MeshStandardMaterial({ color: '#4a7a35', roughness: 1 })); jf.rotation.x = -Math.PI / 2; jf.position.set(0, .02, -140); S.add(jf); sand.receiveShadow = true; S.add(sand);
if (BLK) { const gt = TX.grass.clone(); gt.repeat.set(300, 200); gt.needsUpdate = true; sand.material = new THREE.MeshStandardMaterial({ map: gt, roughness: 1 }); jf.material = sand.material; }
const wet = new THREE.Mesh(new THREE.PlaneGeometry(600, 5), new THREE.MeshStandardMaterial({ color: '#b89a62', roughness: .4 })); wet.rotation.x = -Math.PI / 2; wet.position.set(0, .01, 23.5); wet.material.color.set('#c9b48a'); S.add(wet); if (BLK) { const tt = TX.sand.clone(); tt.repeat.set(300, 2.5); tt.needsUpdate = true; wet.material = new THREE.MeshStandardMaterial({ map: tt, roughness: 1 }); wet.scale.y = 1; }
// ocean with depth gradient via vertex colors
const wg = new THREE.PlaneGeometry(800, 420, mobile ? 60 : 120, mobile ? 30 : 60); { const cols = []; const p = wg.attributes.position; const A = new THREE.Color('#5fe0d6'), B = new THREE.Color('#0d5f74'), c = new THREE.Color();
  for (let i = 0; i < p.count; i++) { const d = THREE.MathUtils.clamp((210 - p.getY(i)) / 120, 0, 1); c.copy(A).lerp(B, d); cols.push(c.r, c.g, c.b); } wg.setAttribute('color', new THREE.Float32BufferAttribute(cols, 3)); }
const water = new THREE.Mesh(wg, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .15, metalness: .2 }));
water.rotation.x = -Math.PI / 2; water.position.set(0, -.15, 235); S.add(water);
const foam = new THREE.Mesh(new THREE.PlaneGeometry(600, 1.5), new THREE.MeshBasicMaterial({ color: '#fff', transparent: true, opacity: .6 })); foam.rotation.x = -Math.PI / 2; foam.position.set(0, .03, 25.5); S.add(foam);
// jungle hills
const hillM = new THREE.MeshStandardMaterial({ color: '#2f6b2f', roughness: 1, flatShading: true });
function hill(x, z, r, h) { const g = new THREE.IcosahedronGeometry(r, 2); const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const k = 1 + (Math.sin(p.getX(i) * .3) + Math.cos(p.getZ(i) * .25)) * .06; p.setXYZ(i, p.getX(i) * k, Math.max(p.getY(i), -2) * h, p.getZ(i) * k); } g.computeVertexNormals(); const m = new THREE.Mesh(g, hillM); m.position.set(x, -2, z); S.add(m); return m; }
const hills = [[-120, -110, 70, .55], [-20, -130, 80, .7], [90, -120, 75, .6], [190, -60, 70, .5], [-200, -50, 70, .45], [200, 60, 50, .4], [210, 150, 45, .35]];
hills.forEach(h => hill(...h));
if (BLK) { S.updateMatrixWorld(); const hm = S.children.filter(c => c.material === hillM); hm.forEach(m => m.visible = false); const dq = new THREE.Object3D(), rc = new THREE.Raycaster(), C = mobile ? 6 : 4, cols = [];
  for (let x = -280; x <= 280; x += C) for (let z = -260; z <= 200; z += C) { if (z > -40 && x > -70 && x < 160 && z < 60) continue; rc.set(new THREE.Vector3(x, 200, z), new THREE.Vector3(0, -1, 0)); const h = rc.intersectObjects(hm)[0]; if (h && h.point.y > .5) cols.push([x, z, Math.round(h.point.y / C) * C]); }
  const cg = new THREE.BoxGeometry(C, C, C); pxUV(cg, C, C, C, C); const top = new THREE.InstancedMesh(cg, grassBlockMats, cols.length); let nd = 0; cols.forEach(([, , y]) => nd += Math.max(0, Math.min(3, y / C - 1)));
  const dirtM = new THREE.MeshStandardMaterial({ map: TX.dirt, roughness: 1 }), dirt = new THREE.InstancedMesh(cg, dirtM, Math.max(1, nd)); let di = 0;
  cols.forEach(([x, z, y], i) => { dq.position.set(x, y - C / 2, z); dq.rotation.set(0, 0, 0); dq.scale.set(1, 1, 1); dq.updateMatrix(); top.setMatrixAt(i, dq.matrix); for (let k = 1; k <= Math.min(3, y / C - 1); k++) { dq.position.y = y - C / 2 - k * C; dq.updateMatrix(); dirt.setMatrixAt(di++, dq.matrix); } });
  dirt.count = di; top.receiveShadow = true; S.add(top, dirt); }
const nT = mobile ? 350 : 900, ray0 = new THREE.Raycaster(), hm0 = S.children.filter(c => c.material === hillM); S.updateMatrixWorld();
const crown = new THREE.InstancedMesh(BLK ? new THREE.BoxGeometry(1.2, 1.2, 1.2) : new THREE.IcosahedronGeometry(1, 0), BLK ? new THREE.MeshStandardMaterial({ map: TX.leaf, roughness: 1 }) : new THREE.MeshStandardMaterial({ color: '#3e8a37', flatShading: true }), nT);
var dm = new THREE.Object3D(); let ti = 0;
for (let i = 0; i < nT * 3 && ti < nT; i++) { const x = -260 + Math.random() * 520, z = -200 + Math.random() * 380; if (z > -40 && x > -70 && x < 160) continue;
  ray0.set(new THREE.Vector3(x, 200, z), new THREE.Vector3(0, -1, 0)); const hit = ray0.intersectObjects(hm0)[0]; if (!hit) continue;
  const sc = 3 + Math.random() * 4; dm.position.copy(hit.point); dm.position.y += sc * .5; dm.scale.set(sc, sc * (.8 + Math.random() * .5), sc); if (BLK) { dm.position.y += 1.5; dm.scale.set(sc, sc, sc); dm.rotation.set(0, 0, 0); } else dm.rotation.set(Math.random(), Math.random() * 6, 0); dm.updateMatrix(); crown.setMatrixAt(ti++, dm.matrix);
  const c = BLK ? (Math.random() < .12 ? new THREE.Color().setHSL(.93, .7, .78) : new THREE.Color().setHSL(.29 + Math.random() * .05, .65, .35 + Math.random() * .1)) : new THREE.Color().setHSL(.28 + Math.random() * .07, .5, .25 + Math.random() * .12); crown.setColorAt(ti - 1, c); }
crown.count = ti; S.add(crown);
// distant curving beach with tiny villas
const bc = new THREE.Mesh(new THREE.TorusGeometry(150, 4, 4, 40, 1.4), mat('#f6ecd6')); bc.rotation.x = -Math.PI / 2; bc.rotation.z = -.2; bc.scale.z = .05; bc.position.set(60, 0, 40); S.add(bc);
for (let i = 0; i < 14; i++) { const a = -.2 + i / 14 * 1.4, x = 60 + Math.cos(a) * 160, z = 40 - Math.sin(a) * 160; box(3, 2, 3, '#8a5a32', x, 1, z); const r = new THREE.Mesh(new THREE.ConeGeometry(2.6, 2, 4), mat('#6e5a40')); r.position.set(x, 3, z); r.rotation.y = .78; S.add(r); }
// granite boulders (instanced)
const rg = new THREE.IcosahedronGeometry(1, 2); { const p = rg.attributes.position; for (let i = 0; i < p.count; i++) { const v = new THREE.Vector3().fromBufferAttribute(p, i); v.multiplyScalar(1 + Math.sin(v.x * 3 + v.y * 2) * .08 + Math.cos(v.z * 4) * .06); p.setXYZ(i, v.x, v.y, v.z); } rg.computeVertexNormals(); }
const rocks = []; const addRock = (x, z, s, h = .7) => rocks.push([x, z, s, h]);
for (let x = -46; x <= 46; x += 2.5 + Math.random() * 2) { if (x > -14 && x < 6) continue; addRock(x, 25 + Math.random() * 4, 1.5 + Math.random() * 3); }
for (let i = 0; i < 25; i++) addRock(-60 + Math.random() * 120, 30 + Math.random() * 18, 1 + Math.random() * 3.5, .8);
[[-37, -12], [-22, -12], [-7.5, -12], [7.5, -12], [22, -12], [37, -12], [-38, 3], [38, 3], [-8, 8], [8, 6], [23, 5]].forEach(([x, z]) => addRock(x + Math.random() * 2, z + Math.random() * 2, 1.4 + Math.random() * 1.4, .8));
[[13, 16], [19, 16.5], [12, 9], [20, 9.5]].forEach(([x, z]) => addRock(x, z, 2.2, .55));
[-50, -54, 50, 54].forEach(x => { for (let z = -30; z < 25; z += 5) addRock(x + Math.random() * 3, z, 2 + Math.random() * 3, .9); });
if (!RS) { const keep = rocks.filter(([x, z]) => !(Math.abs(x) < 46 && z < 24)); rocks.length = 0; rocks.push(...keep); }
const rockI = new THREE.InstancedMesh(BLK ? new THREE.BoxGeometry(1.5, 1.5, 1.5) : rg, BLK ? new THREE.MeshStandardMaterial({ map: TX.stone, roughness: 1 }) : new THREE.MeshStandardMaterial({ color: '#d4d0c8', roughness: .9, flatShading: true }), rocks.length);
rocks.forEach(([x, z, sc, h], i) => { dm.position.set(x, sc * h * .35, z); dm.scale.set(sc * (1 + Math.random() * .4), sc * h, sc); dm.rotation.set(0, BLK ? (Math.random() * 4 | 0) * Math.PI / 2 : Math.random() * 6, BLK ? 0 : Math.random() * .3); if (BLK) { const q = Math.max(1, Math.round(sc * .6)) / 1.5; dm.scale.set(q * (1 + (Math.random() * 2 | 0) * .5), q * Math.max(.5, Math.round(h * 2) / 2), q); dm.position.y = dm.scale.y * .75 - .05; } dm.updateMatrix(); rockI.setMatrixAt(i, dm.matrix); rockI.setColorAt(i, new THREE.Color().setHSL(.1, .04, .86 + Math.random() * .1)); });
rockI.castShadow = rockI.receiveShadow = true; S.add(rockI);
// boardwalks
if (RS) { // v97: same layout for every tenant
 box(70, .3, 3, '#a8713f', 0, .15, 0); box(3, .3, 44, '#a8713f', 0, .15, -4); }
function palm(x, z, h = 6) { const g = new THREE.Group(); g.position.set(x, 0, z); S.add(g);
  for (let i = 0; i < 6; i++) cyl(.22 - i * .02, .25 - i * .02, h / 6, '#8b5a2b', i * .08, h / 12 + i * h / 6, 0, g, 6);
  for (let i = 0; i < 7; i++) { const l = box(3, .08, .7, '#2f9e44', 0, 0, 0, g); l.position.set(.5 + Math.cos(i) * 1.3, h, Math.sin(i * 0.9) * 1.3); l.rotation.y = i * 0.9; l.rotation.z = -.35; } }
if (RS && !BLK) [[-40, -20], [40, -18], [0, -30], [-22, -30], [22, -30], [-44, 10], [44, 14]].forEach(p => palm(p[0], p[1], 5 + Math.random() * 2));
if (BLK) { const TP = RS ? [[-40, -20], [40, -18], [0, -30], [-22, -30], [22, -30], [-44, 10], [44, 14]] : []; const far = RS ? 46 : WS == 'office' ? 30 : 14;
  for (let i = 0; i < (mobile ? 22 : 40); i++) { const x = (RNDB() < .5 ? -1 : 1) * (far + 12 + RNDB() * 40), z = -45 + RNDB() * 65; TP.push([x, z]); }
  const trunkG = new THREE.BoxGeometry(.9, 1, .9); pxUV(trunkG, .9, 1, .9, .9); const trunks = new THREE.InstancedMesh(trunkG, new THREE.MeshStandardMaterial({ map: TX.bark, roughness: 1 }), TP.length);
  const LV = []; TP.forEach(([x, z], i) => { const h = 4 + (RNDB() * 3 | 0), pink = RNDB() < .3; dm.rotation.set(0, 0, 0); dm.scale.set(1, h, 1); dm.position.set(x, h / 2, z); dm.updateMatrix(); trunks.setMatrixAt(i, dm.matrix);
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (let c = 0; c < 2; c++) { if (c == 1 && Math.abs(a) + Math.abs(b) == 2) continue; if (RNDB() < .12) continue; LV.push([x + a * .9 * 1.2, h - .2 + c * 1.1, z + b * .9 * 1.2, pink]); }
    LV.push([x, h + 2, z, pink]); });
  const lg = new THREE.BoxGeometry(1.1, 1.1, 1.1), leaves = new THREE.InstancedMesh(lg, new THREE.MeshStandardMaterial({ map: TX.leaf, roughness: 1 }), LV.length);
  LV.forEach(([x, y, z, pk], i) => { dm.scale.set(1, 1, 1); dm.position.set(x, y, z); dm.updateMatrix(); leaves.setMatrixAt(i, dm.matrix); leaves.setColorAt(i, pk ? new THREE.Color().setHSL(.92 + RNDB() * .03, .75, .8 + RNDB() * .06) : new THREE.Color().setHSL(.28 + RNDB() * .06, .7, .4 + RNDB() * .1)); });
  trunks.castShadow = leaves.castShadow = true; S.add(trunks, leaves);
  const FL = []; for (let i = 0; i < (mobile ? 140 : 300); i++) { const x = -90 + RNDB() * 180, z = -60 + RNDB() * 82; if (RS ? (Math.abs(x) < 47 && z > -26) : (Math.abs(x) < (WS == 'office' ? 34 : 16) && Math.abs(z) < (WS == 'office' ? 30 : 14))) continue; FL.push([x, z]); }
  const stem = new THREE.InstancedMesh(new THREE.BoxGeometry(.08, .45, .08), new THREE.MeshStandardMaterial({ color: '#2f8f2f' }), FL.length), bloom = new THREE.InstancedMesh(new THREE.BoxGeometry(.24, .24, .24), new THREE.MeshStandardMaterial({ roughness: .8 }), FL.length);
  const FC = ['#ff4d4d', '#ffd23f', '#ffffff', '#ff8fd6', '#6fa8ff', '#ff9f1c']; FL.forEach(([x, z], i) => { dm.position.set(x, .22, z); dm.updateMatrix(); stem.setMatrixAt(i, dm.matrix); dm.position.y = .52; dm.updateMatrix(); bloom.setMatrixAt(i, dm.matrix); bloom.setColorAt(i, new THREE.Color(FC[RNDB() * FC.length | 0])); }); S.add(stem, bloom); }
const ENV1 = S.children.length;
const labels = []; const crisp = t => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = ANI; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; return t; };
function label(text, x, y, z, col = '#123') { const c = document.createElement('canvas'); c.width = 1024; c.height = 192; const g = c.getContext('2d'); g.scale(2, 2);
  const draw = t => { g.clearRect(0, 0, 512, 96); g.fillStyle = 'rgba(255,248,230,.92)'; g.beginPath(); g.roundRect(4, 4, 504, 88, 20); g.fill(); g.fillStyle = col; g.textAlign = 'center';
    let fs = 44; g.font = `bold ${fs}px system-ui`; while (g.measureText(t).width > 470 && fs > 22) g.font = `bold ${fs -= 2}px system-ui`;  // a long name gets a smaller font
    g.fillText(t, 256, 48 + fs * .36); };
  draw(text);
  const tex = crisp(new THREE.CanvasTexture(c)), s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthWrite: false })); s.scale.set(6, 1.1, 1); s.position.set(x, y, z); S.add(s);
  s.userData.setText = t => { draw(t); tex.needsUpdate = true; };  // e.g. the room label shows the workspace's name
  return s; }
const roofs = [];
function pavilion(x, z, w, d, roof, thatch = true) { const g = new THREE.Group(); g.position.set(x, 0, z); S.add(g);
  box(w + 2, .3, d + 2, '#9a6a3f', 0, .15, 0, g); box(w, .3, d, '#b98457', 0, .35, 0, g);
  for (let k = -w / 2; k <= w / 2; k += .5) { box(.08, 1, .08, '#7a4f2a', k, .9, -d / 2, g); }
  box(w, .1, .1, '#7a4f2a', 0, 1.4, -d / 2, g); [-1, 1].forEach(sx => { for (let k = -d / 2; k <= d / 2; k += .5) box(.08, 1, .08, '#7a4f2a', sx * w / 2, .9, k, g); box(.1, .1, d, '#7a4f2a', sx * w / 2, 1.4, 0, g); });
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([a, b]) => cyl(.15, .15, 3.4, '#a8763f', a * (w / 2 - .3), 1.8, b * (d / 2 - .3), g, 6));
  const r = new THREE.Mesh(new THREE.ConeGeometry(Math.max(w, d) * .78, 1.8, 4), mat(roof)); r.rotation.y = Math.PI / 4; r.scale.set(w / Math.max(w, d), 1, d / Math.max(w, d)); r.position.y = 4.4; r.material = r.material.clone(); r.material.flatShading = true; r.castShadow = true; g.add(r); roofs.push(r);
  return g; }
// departments
const statusCol = { online: '#2ecc71', busy: '#f39c12', idle: '#95a5a6', alert: '#e74c3c', inactive: '#6b6b6b', offline: '#888', unknown: '#b9a3dd', queued: '#6fa8ff', waiting: '#ffd166' };
const stL = st => ({ inactive: 'Not connected', busy: 'Working', alert: 'Failed', offline: 'Offline', unknown: 'Unknown', queued: 'Queued', waiting: 'Waiting', idle: 'Idle' }[st] || 'Unknown');
const workText = b => { const w = b.work; if (!w) return 'Unknown'; const task = w.task; const context = task?.text || ''; return w.label + (context ? ' · ' + context : '') + (w.active_count > 1 ? ` · ${w.active_count} active tasks` : '') + (w.stale_count ? ` · ${w.stale_count} unverified` : '') + (w.state == 'unknown' && w.last_update ? ' · last update ' + hhmm(w.last_update) : ''); };
const cnBtn = b => wireBtn(b);  // 2026-12-16: the popup shows only ⚙️ Agent Settings; Website Builder and Customer Insights open from ☰ → Tools, Fire is in Agent Settings
loadWiring();
const slots = [[-30, -18], [-15, -18], [15, -18], [30, -18], [-30, -6], [-15, -6], [15, -6], [30, -6]];
const BEACH_IDS = ['astro', 'astro-coder', 'astro-meta']; const inBeach = b => false; /* v97: no per-tenant/bot beach-camp layout; every tenant uses the standard office */ const MAIN = data.bots.filter(b => !inBeach(b)), BEACHB = data.bots.filter(inBeach), ASTRO = BEACHB[0]; const BEACH = !MAIN.length && BEACHB.length > 0; const shortN = b => String(b.name).split(/[·•]/).pop().trim();
const ROOMS = departmentRooms(MAIN);
let issuesBoard, tickBreaks;
let dummyN = 0; const staff = []; const pickables = []; const depts = [];
const grokTex = new THREE.TextureLoader().load('./assets/grok-logo.png'); grokTex.colorSpace = THREE.SRGBColorSpace; grokTex.anisotropy = ANI;
const grokMat = new THREE.SpriteMaterial({ map: grokTex, transparent: true, depthWrite: false });
const SHIRT = { grok: '#111111', hub: '#1e88e5', brain: '#8e24aa', growth: '#2e7d32', product: '#00acc1', quality: '#e53935', it: '#fb8c00', claura: '#00897b', astro: '#3949ab', 'astro-coder': '#118ab2', 'astro-meta': '#9b5de5' };
const ICON = { grok: 'G', hub: 'HB', brain: 'AI', growth: 'GR', product: 'PD', quality: 'QA', it: 'IT', claura: 'DH', astro: 'TA' };
const logoTex = {}; function deptLogo(b) { if (logoTex[b.id]) return logoTex[b.id]; const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d'); g.scale(2, 2);
  const col = SHIRT[b.id] || b.color; g.fillStyle = '#fff'; g.beginPath(); g.arc(64, 64, 62, 0, 7); g.fill(); g.fillStyle = col; g.beginPath(); g.arc(64, 64, 54, 0, 7); g.fill();
  g.fillStyle = b.color; g.beginPath(); g.arc(64, 64, 44, 0, 7); g.lineWidth = 6; g.strokeStyle = b.color; g.stroke();
  const t = ICON[b.id] || (b.name || b.id).slice(0, 2).toUpperCase(); g.fillStyle = '#fff'; g.font = `bold ${t.length > 1 ? 48 : 64}px system-ui`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(t, 64, 68);
  const tx = crisp(new THREE.CanvasTexture(c)); return logoTex[b.id] = tx; }
const nameMats = {}; function nameTag(name, col) { const c = document.createElement('canvas'); c.width = 512; c.height = 128; const g = c.getContext('2d'); g.scale(2, 2);
  g.font = 'bold 30px system-ui'; let f = 30; while (g.measureText(name).width > 220 && f > 16) { f -= 2; g.font = `bold ${f}px system-ui`; }
  const tw = Math.min(236, g.measureText(name).width + 28), x0 = 128 - tw / 2;
  g.fillStyle = ROBOT_ROOM ? '#112449ed' : 'rgba(12,14,18,.9)'; g.beginPath(); g.roundRect(x0, 6, tw, 52, ROBOT_ROOM ? 13 : 26); g.fill();
  g.fillStyle = '#fff'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(name, 128, 33);
  const tx = crisp(new THREE.CanvasTexture(c)); const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tx, transparent: true, depthWrite: false, depthTest: false })); s.scale.set(1.3, .325, 1); s.renderOrder = 3; tagSpr.push([s, 1.3, .325, 34]); return s; }
const tagSpr = []; const TAGPX = ROBOT_ROOM ? Math.min(38, innerWidth/34) : 24; // on-screen px height of a name tag (text ~13px)
const cleanName = n => String(n || '').replace(/\s*\(example\)\s*/i, '').trim();
const logoMats = {}; const logoMat = b => logoMats[b.id] || (logoMats[b.id] = new THREE.MeshBasicMaterial({ map: deptLogo(b), transparent: true }), logoMats[b.id].userData.dept = b, logoMats[b.id]);
const skMats = {}; const skMat = (m, key, fn) => { const k = m.name + '|' + key; if (skMats[k]) return skMats[k]; const n = m.clone(); fn(n); return skMats[k] = n; };
const hsh = x => { let h = 2166136261; for (const c of String(x)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
const pplInfo = {}; function pplPrep(n) { if (pplInfo[n]) return pplInfo[n]; const sc = A[n].scene; sc.updateMatrixWorld(true); const bb = new THREE.Box3().setFromObject(sc); const s = 1.78 / (bb.max.y - bb.min.y); let hip = 0; sc.traverse(o => { if (o.isBone && o.name == 'UpperLegL') hip = o.getWorldPosition(new THREE.Vector3()).y - bb.min.y; }); return pplInfo[n] = { s, y0: -bb.min.y * s, hip: hip * s }; }
function personReal(color, st, grey, seed) { const g = new THREE.Group(); const sd = typeof seed == 'number' ? seed : hsh(seed.name + seed.k); const md = (typeof seed == 'number' ? A.models[seed % A.models.length] : A.models.find(x => x.id == A.assign[seed.name])) || A.models[(seed.k || 0) % A.models.length]; const n = 'mdl_' + md.id, top = md.top; const inf = pplPrep(n); const m = skClone(A[n].scene); m.rotation.y = md.forwardOffset || 0; m.scale.setScalar(inf.s); m.position.y = inf.y0; // Quaternius models face +Z (group convention)
  const skin = SKIN[(sd >>> 4) % SKIN.length];
  m.traverse(o => { if (o.isMesh) { o.castShadow = false; o.frustumCulled = false; const mn = o.material.name, body = /_Body(_\d+)?$/.test(o.name) || /_Body$/.test(o.parent && o.parent.name);
    if (grey) o.material = skMat(o.material, 'grey', q => { q.map = null; q.color.set(/Eye$/.test(mn) ? '#555' : '#9a9a9a'); q.metalness = 0; q.roughness = .85; });
    else if (body && mn == top) o.material = skMat(o.material, 'top' + color, q => { q.color.set(color).lerp(new THREE.Color('#ffffff'), .15); });
    else if (typeof seed == 'object' && seed.hair && /^Hair|^Eyebrows/.test(mn)) o.material = skMat(o.material, 'hair' + seed.hair, q => { q.color.set(seed.hair); q.map = null; });
    else if (mn == 'Skin') o.material = skMat(o.material, 'skin' + skin, q => q.color.set(skin)); } }); g.add(m);
  const bones = {}; m.traverse(o => { if (o.isBone) bones[o.name] = o; });
  const clips = A['anm_' + md.id].animations; const mixer = new THREE.AnimationMixer(m); const cl = k => mixer.clipAction(clips.find(a => a.name == k)); const idle = cl(md.animations.idle), walk = cl(md.animations.walk); idle.play(); idle.time = Math.random() * 3; walk.play(); walk.weight = 0; walk.enabled = true;
  g.userData.mx = { mixer, idle, walk, w: 0, bones, m, inf, model: n, sit: 0 };
  const dot = new THREE.Mesh(new THREE.SphereGeometry(.1, 8, 6), new THREE.MeshBasicMaterial({ color: statusCol[st] || '#fff' })); dot.position.y = 2.0; g.add(dot); S.add(g); return g; }
function person(color, st, grey, seed) { if (REAL) return personReal(color, st, grey, seed); if (BLK) return (ROBOT_ROOM && typeof personRobot == 'function') ? personRobot(color, st, grey, seed) : personBlock(color, st, grey, seed); const g = new THREE.Group();
  cyl(.28, .32, .9, color, 0, .75, 0, g); const h = new THREE.Mesh(new THREE.SphereGeometry(.24, 12, 10), mat(grey ? '#9a9a9a' : '#f1c27d')); h.position.y = 1.45; h.castShadow = true; g.add(h); if (typeof seed == 'object' && seed && seed.hair) { const hc = new THREE.Mesh(new THREE.SphereGeometry(.26, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(seed.hair)); hc.position.y = 1.47; g.add(hc); }
  cyl(.1, .1, .5, grey ? '#7d7d7d' : '#333', -.12, .25, 0, g, 5); cyl(.1, .1, .5, grey ? '#7d7d7d' : '#333', .12, .25, 0, g, 5);
  const dot = new THREE.Mesh(new THREE.SphereGeometry(.1, 8, 6), new THREE.MeshBasicMaterial({ color: statusCol[st] || '#fff' })); dot.position.y = 1.9; g.add(dot); S.add(g); return g; }
let rebuildDepartmentRooms = null, departmentNodes = [];
const buildDepartmentScene = build => {
  const before = new Set(S.children); build();
  departmentNodes = S.children.filter(n => !before.has(n));
};
if (RS) { rebuildDepartmentRooms = () => ROOMS.forEach((b, i) => { const [x, z] = slots[i] || [-30 + (i % 4) * 20, -18 - Math.floor(i / 4) * 12]; b.pos3 = [x, z]; b.staffList.forEach(s => { if (s._bot) s._bot.pos3 = [x, z]; }); const g = pavilion(x, z, 11, Math.max(9, Math.ceil(b.staffList.length / 3) * 2.4 + 3), '#a88355');
  box(11, .06, .3, b.color, 0, 3.5, 4.5, g); box(11, .06, .3, b.color, 0, 3.5, -4.5, g);
  depts.push({ b, x, z }); { const sg = new THREE.Mesh(new THREE.CircleGeometry(.55, 24), logoMat(b)); sg.position.set(-4.6, 4.1, 4.62); g.add(sg); const sb = new THREE.Mesh(new THREE.CircleGeometry(.55, 24), logoMat(b)); sb.position.set(4.6, 4.1, -4.62); sb.rotation.y = Math.PI; g.add(sb); }
  const n = b.staffList.length; b.staffList.forEach((s, k) => { const room = b; b = s._bot || room; const dx = x - 4 + (k % 3) * 3.6 + .8, dz = z - 1.8 + Math.floor(k / 3) * 2.4;
    const FY = .5; // v64: pavilion deck top is 0.5, furniture sits on it
    box(1.8, .08, .9, '#e6d2b0', dx, .95 + FY, dz); [-.8, .8].forEach(o => cyl(.05, .05, .85, '#8b5a2b', dx + o, .5 + FY, dz, S, 4));
    box(.8, .5, .05, '#222', dx, 1.3 + FY, dz - .3); box(.75, .44, .02, '#5ec8f2', dx, 1.3 + FY, dz - .27);
    box(.6, .1, .6, '#7a5230', dx, .55 + FY, dz + .8);
    const real = s._real ?? (k == 0); const p = person(real && b.status != 'inactive' ? (SHIRT[b.id] || b.color) : '#8c8c8c', b.status, !real || b.status == 'inactive', { name: cleanName(s.name), k }); const dot0 = p.userData.statusLight || p.children[p.children.length - 1]; if (!real) { dot0.visible = false; dummyN++; }
    if (real) {    /* chest badge removed v28 */
    const nt = nameTag(cleanName(s.name), b.color); nt.center.set(.5, .06); nt.position.y = REAL ? 2.02 : 2.1; p.add(nt);
    if (b.id == 'grok') { const lg = new THREE.Sprite(grokMat.clone()); lg.scale.set(.5, .5, 1); lg.position.y = 3.05; lg.renderOrder = 2; p.add(lg); tagSpr.push([lg, .5, .5, 30]); } } p.position.set(dx, 0, dz + .8); p.rotation.y = Math.PI;
    const o = { s, b, real, label: real ? cleanName(s.name) : 'Staff #' + dummyN, g: p, dot: dot0, home: new THREE.Vector3(dx, 0, dz + .8), target: null, t: Math.random() * 20 + 8, phase: Math.random() * 6 }; staff.push(o); p.traverse(m => m.userData.o = o); pickables.push(p); b = room; }); }); buildDepartmentScene(rebuildDepartmentRooms); }
var LX, LZ, fx, fz, fire, fl, lounge = [], meets = [];
if (RS && !BEACH) {
// lounge (left beach front)
var LX = -22, LZ = 12;
box(30, .5, 13, '#a8713f', LX + 2, .25, LZ + 2.5); const pool = box(12, .1, 5, '#2fd0d8', LX + 6, .52, LZ + 5.5); pool.material = new THREE.MeshStandardMaterial({ color: '#3fd8df', roughness: .05, metalness: .1 });
box(12.4, .45, .3, '#f4f1ea', LX + 6, .3, LZ + 8.1); box(12.4, .55, .2, '#f4f1ea', LX + 6, .55, LZ + 2.9);
for (let k = 0; k < 4; k++) { const l = box(.8, .2, 2, '#ffffff', LX + 14, .65, LZ - 2 + k * 1.3); l.rotation.y = 1.57; }
box(4, 1.1, 1.2, '#8b5a2b', LX - 6, .55, LZ - 2); box(4.4, .1, 1.6, '#e9c46a', LX - 6, 1.15, LZ - 2); const tr = new THREE.Mesh(new THREE.ConeGeometry(3.4, 1.5, 8), mat('#c9a15b')); tr.position.set(LX - 6, 3.6, LZ - 2); S.add(tr); [-1.8, 1.8].forEach(o => cyl(.1, .1, 2.6, '#8b5a2b', LX - 6 + o, 2.2, LZ - 2.4));

[[0, 0], [4, 1], [8, 0]].forEach(([a, b], i) => { const x = LX + a, z = LZ + b; cyl(.06, .06, 3, '#ddd', x, 1.5, z); const u = new THREE.Mesh(new THREE.ConeGeometry(1.8, .8, 10), mat(['#ef476f', '#ffd166', '#06d6a0'][i])); u.position.set(x, 3.1, z); u.castShadow = true; S.add(u);
  [-.9, .9].forEach(o => { const c = box(.7, .1, 1.8, '#fff', x + o, .4, z + 1.2); c.rotation.x = -.15; c.material = mat(['#ff8fab', '#90e0ef', '#fff'][i]); }); });
// hammock between palms
palm(LX - 2, LZ + 6, 5); palm(LX + 4, LZ + 6, 5); const hm = new THREE.Mesh(new THREE.CylinderGeometry(.6, .6, 6, 10, 1, true, 0, Math.PI), mat('#f4a261')); hm.material.side = THREE.DoubleSide; hm.rotation.z = Math.PI / 2; hm.position.set(LX + 1, 1.4, LZ + 6); S.add(hm);
// bonfire
var fx = LX - 9, fz = LZ + 5; for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2; box(.5, .4, .5, '#888', fx + Math.cos(a) * 1.1, .2, fz + Math.sin(a) * 1.1); }
var fire = new THREE.Mesh(new THREE.ConeGeometry(.6, 1.4, 7), new THREE.MeshBasicMaterial({ color: '#ff7b00' })); fire.position.set(fx, .8, fz); S.add(fire);
var fl = new THREE.PointLight('#ff9a3c', 8, 10); fl.position.set(fx, 1.5, fz); S.add(fl);
[0, 2, 4].forEach(a => { const l = box(2, .4, .5, '#8b5a2b', fx + Math.cos(a) * 2.6, .2, fz + Math.sin(a) * 2.6); l.rotation.y = -a + Math.PI / 2; });
// ping pong
box(3, .1, 1.6, '#1d7a4f', LX + 3, .9, LZ - 3); box(.05, .2, 1.6, '#fff', LX + 3, 1.05, LZ - 3); cyl(.1, .1, .85, '#444', LX + 3, .45, LZ - 3);
var lounge = [[LX, LZ + 1.5], [LX + 4, LZ + 2.5], [LX + 8, LZ + 1.5], [fx + 2, fz], [fx - 2, fz], [LX - 6, LZ - .5]];
// meeting cabanas (right)
var meets = [];
[[16, 12, 'Rock Gazebo'], [30, 12, 'Meeting Villa']].forEach(([x, z, n], i) => { label('📋 ' + n, x, 6, z, '#1d4e89');
  if (i == 0) { const g = pavilion(x, z, 9, 7, '#7d7466'); g.position.y = 1.2; [-1, 1].forEach(s => { const c = box(.1, 3, 7, '#fff', s * 4.5, 1.8, 0, g); c.material = new THREE.MeshStandardMaterial({ color: '#fff', transparent: true, opacity: .55 }); }); }
  else { box(9, .25, 7, '#c8955f', x, .12, z); const gm = new THREE.MeshStandardMaterial({ color: '#bfe9ff', transparent: true, opacity: .3, roughness: .05 });
    [[0, -3.5, 9, .08], [0, 3.5, 9, .08], [-4.5, 0, .08, 7], [4.5, 0, .08, 7]].forEach(([a, b, w, d]) => { const m = box(w, 3, d, '#fff', x + a, 1.75, z + b); m.material = gm; m.castShadow = false; });
    roofs.push(box(9.3, .2, 7.3, '#a8763f', x, 3.3, z)); }
  const yo = i == 0 ? 1.2 : 0; box(5, .12, 2, '#f5f0e6', x, 1 + yo, z); cyl(.15, .2, .9, '#8b5a2b', x, .5 + yo, z);
  for (let k = 0; k < 6; k++) { const cx = x - 2 + (k % 3) * 2, cz = z + (k < 3 ? -1.6 : 1.6); box(.6, .5, .6, '#264653', cx, .45 + yo, cz); meets.push([cx, cz]); } }); }
// ===== indoor workspaces =====
var idleSpots = {}; let roomSeats = [], roomSofa = [];
var officeRooms = [];
// ---- v64: walk navigation (obstacle grid + A*), ground height, crowd separation ----
const NAV = { x0: -75, z0: -55, cs: .5, W: 300, H: 236, built: false };
function navBuild() { const { x0, z0, cs, W, H } = NAV; const hg = new Float32Array(W * H), bk = new Uint8Array(W * H); const ex = new Set(); staff.forEach(o => o.g.traverse(m => ex.add(m)));
  const tb = new THREE.Box3(), mtx = new THREE.Matrix4(); S.updateMatrixWorld(true);
  const mark = b => { const sx = b.max.x - b.min.x, sz = b.max.z - b.min.z; if (sx > 100 || sz > 100 || b.max.x < x0 || b.max.z < z0 || b.min.x > x0 + W * cs || b.min.z > z0 + H * cs) return;
    const floor = b.max.y <= .65 && b.max.y > -.3 && sx * sz >= 4; const obs = !floor && b.min.y < 1.7 && b.max.y > .15 && !(Math.max(sx, sz) < .3 && b.max.y < .7); if (!floor && !obs) return; const pd = obs ? .15 : 0;
    const i0 = Math.max(0, Math.floor((b.min.x - pd - x0) / cs)), i1 = Math.min(W - 1, Math.floor((b.max.x + pd - x0) / cs)), j0 = Math.max(0, Math.floor((b.min.z - pd - z0) / cs)), j1 = Math.min(H - 1, Math.floor((b.max.z + pd - z0) / cs));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) { const k = j * W + i; if (floor) hg[k] = Math.max(hg[k], b.max.y); else bk[k] = 1; } };
  const fill = (b, pd, f) => { const i0 = Math.max(0, Math.floor((b.min.x - pd - x0) / cs)), i1 = Math.min(W - 1, Math.floor((b.max.x + pd - x0) / cs)), j0 = Math.max(0, Math.floor((b.min.z - pd - z0) / cs)), j1 = Math.min(H - 1, Math.floor((b.max.z + pd - z0) / cs)); for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) f(j * W + i); };
  const markO = b => fill(b, .15, k => bk[k] = 1), markF = b => fill(b, 0, k => hg[k] = Math.max(hg[k], b.max.y));
  S.traverse(m => { if (!m.isMesh || ex.has(m) || !m.geometry) return; if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
    if (m.isInstancedMesh) { if (m.count > 3000) return; for (let i = 0; i < m.count; i++) { m.getMatrixAt(i, mtx); mtx.premultiply(m.matrixWorld); tb.copy(m.geometry.boundingBox).applyMatrix4(mtx); mark(tb); } }
    else { tb.copy(m.geometry.boundingBox).applyMatrix4(m.matrixWorld); const sx = tb.max.x - tb.min.x, sz = tb.max.z - tb.min.z, pa = m.geometry.attributes.position;
      if (sx * sz > 6 && tb.min.y < 1.7 && tb.max.y > .65 && pa && pa.count < 300000 && !m.isSkinnedMesh) { // v65: big mesh -> per-triangle footprints instead of whole bounds
        const ix = m.geometry.index, nt = ix ? ix.count / 3 : pa.count / 3, A = new THREE.Vector3(), Bv = new THREE.Vector3(), C = new THREE.Vector3();
        for (let t = 0; t < nt; t++) { const a = ix ? ix.getX(t * 3) : t * 3, b2 = ix ? ix.getX(t * 3 + 1) : t * 3 + 1, c = ix ? ix.getX(t * 3 + 2) : t * 3 + 2;
          A.fromBufferAttribute(pa, a).applyMatrix4(m.matrixWorld); Bv.fromBufferAttribute(pa, b2).applyMatrix4(m.matrixWorld); C.fromBufferAttribute(pa, c).applyMatrix4(m.matrixWorld);
          tb.makeEmpty(); tb.expandByPoint(A); tb.expandByPoint(Bv); tb.expandByPoint(C); if (tb.max.y - tb.min.y < .05) { if (tb.max.y <= .65 && tb.max.y > -.3) { const fb = tb.clone(); fb.max.x += .01; fb.max.z += .01; markF(fb); } continue; } if (tb.min.y < 1.7 && tb.max.y > .15) markO(tb); } }
      else mark(tb); } });
  staff.forEach(o => { if (!o.home) return; for (let dz = -.5; dz <= .5; dz += .25) for (let dx = -.5; dx <= .5; dx += .25) { if (Math.hypot(dx, dz) > .55) continue; const k = navK(o.home.x + dx, o.home.z + dz); if (k >= 0) bk[k] = 0; } }); // seat cell is reachable (chair), approached from the open side
  NAV.h = hg; NAV.b = bk; NAV.g = new Float32Array(W * H); NAV.f = new Int32Array(W * H); NAV.st = new Uint32Array(W * H); NAV.run = 0; NAV.built = true; }
const navK = (x, z) => { const i = Math.floor((x - NAV.x0) / NAV.cs), j = Math.floor((z - NAV.z0) / NAV.cs); return i < 0 || j < 0 || i >= NAV.W || j >= NAV.H ? -1 : j * NAV.W + i; };
// v99: water test - characters only swim/sink inside the resort pool basin (LX=-22, LZ=12) or the sea; elsewhere they stand on navH (decks, boardwalks)
const inWater = (x, z) => RS && ((x > -21.6 && x < -10.4 && z > 15.4 && z < 19.6) || z > 49);
const navH = (x, z) => { if (!NAV.built) return 0; const k = navK(x, z); return k < 0 ? 0 : NAV.h[k]; };
const navBlk = (x, z) => { if (!NAV.built) return false; const k = navK(x, z); return k >= 0 && NAV.b[k] > 0; };
function navLOS(a, b, sa, sb) { const d = Math.hypot(b.x - a.x, b.z - a.z), n = Math.ceil(d / .1); for (let s = 1; s < n; s++) { const x = a.x + (b.x - a.x) * s / n, z = a.z + (b.z - a.z) * s / n; if ((navBlk(x, z) || navBlk(x + .15, z + .15) || navBlk(x - .15, z - .15) || navBlk(x + .15, z - .15) || navBlk(x - .15, z + .15)) && !(navBlk(sa.x, sa.z) && Math.hypot(x - sa.x, z - sa.z) < .8) && !(navBlk(sb.x, sb.z) && Math.hypot(x - sb.x, z - sb.z) < .8)) return false; } return true; }
function navPath(from, to) { if (!NAV.built) return null; const { W, H, cs, x0, z0 } = NAV; const s = navK(from.x, from.z), e = navK(to.x, to.z); if (s < 0 || e < 0) return null;
  const run = ++NAV.run, G = NAV.g, F = NAV.f, ST = NAV.st, B = NAV.b, ex = e % W, ez = e / W | 0; const hp = [], hv = [];
  const push = (k, f) => { hp.push(k); hv.push(f); let i = hp.length - 1; while (i > 0) { const p = (i - 1) >> 1; if (hv[p] <= hv[i]) break; [hp[p], hp[i]] = [hp[i], hp[p]]; [hv[p], hv[i]] = [hv[i], hv[p]]; i = p; } };
  const pop = () => { const k = hp[0], lk = hp.pop(), lv = hv.pop(); if (hp.length) { hp[0] = lk; hv[0] = lv; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < hp.length && hv[l] < hv[m]) m = l; if (r < hp.length && hv[r] < hv[m]) m = r; if (m == i) break; [hp[m], hp[i]] = [hp[i], hp[m]]; [hv[m], hv[i]] = [hv[i], hv[m]]; i = m; } } return k; };
  const hh = k => Math.abs(k % W - ex) + Math.abs((k / W | 0) - ez);
  G[s] = 0; ST[s] = run * 2; F[s] = -1; push(s, hh(s)); let it = 0, found = false;
  while (hp.length && it++ < 90000) { const k = pop(); if (ST[k] == run * 2 + 1) continue; ST[k] = run * 2 + 1; if (k == e) { found = true; break; } const kx = k % W, kz = k / W | 0;
    for (let dd = 0; dd < 4; dd++) { const dx = dd == 0 ? 1 : dd == 1 ? -1 : 0, dz = dd == 2 ? 1 : dd == 3 ? -1 : 0; /* v66: 4-connected grid */ const nx = kx + dx, nz = kz + dz; if (nx < 0 || nz < 0 || nx >= W || nz >= H) continue; const n = nz * W + nx;
      if (dx && dz && (B[kz * W + nx] || B[nz * W + kx]) && !B[k]) continue; // no corner cutting
      const c = G[k] + 1 + (B[n] == 3 ? 400 : B[n] ? 40 : 0); if (ST[n] >= run * 2 && ST[n] - run * 2 <= 1 && G[n] <= c) continue; G[n] = c; F[n] = k; ST[n] = run * 2; push(n, c + hh(n)); } }
  if (!found) return null; const cells = []; for (let k = e; k != -1; k = F[k]) cells.push(k); cells.reverse();
  const pts = cells.map(k => new THREE.Vector3(x0 + (k % W + .5) * cs, 0, z0 + ((k / W | 0) + .5) * cs)); pts[pts.length - 1] = to.clone(); pts.forEach(p => p.y = 0); if (pts.length > 1 && Math.hypot(from.x - pts[0].x, from.z - pts[0].z) < .1) pts.shift(); NAV.pk = cells; return pts; }
const GDB = { on: false, mesh: null, cv: null, base: null, tx: null, t: 0 }; // v66: admin debug overlay for the walk grid
function gridDbg(on) { GDB.on = on; try { localStorage.setItem('pv-griddbg', on ? '1' : '0'); if (on) localStorage.setItem('pv-dbgset', String((+localStorage.getItem('pv-dbgset') || 0) + 1)); } catch (e) {} window.dispatchEvent(new Event('pvdebug')); if (GDB.mesh) GDB.mesh.visible = on; if (on && NAV.built && !GDB.mesh) gridDbgBuild(); }
function gridDbgBuild() { const { W, H, cs, x0, z0 } = NAV, P = 4, cv = document.createElement('canvas'); cv.width = W * P; cv.height = H * P; const c = cv.getContext('2d');
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const b = NAV.b[j * W + i]; c.fillStyle = b == 1 ? 'rgba(230,40,40,.55)' : 'rgba(60,220,90,.16)'; c.fillRect(i * P, j * P, P, P); c.fillStyle = 'rgba(255,255,255,.35)'; c.fillRect(i * P, j * P, P, 1); c.fillRect(i * P, j * P, 1, P); }
  GDB.cv = cv; GDB.base = c.getImageData(0, 0, cv.width, cv.height); GDB.tx = new THREE.CanvasTexture(cv); GDB.tx.magFilter = THREE.NearestFilter; GDB.tx.minFilter = THREE.LinearFilter;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(W * cs, H * cs), new THREE.MeshBasicMaterial({ map: GDB.tx, transparent: true, depthTest: false, depthWrite: false })); m.rotation.x = -Math.PI / 2; m.position.set(x0 + W * cs / 2, .6, z0 + H * cs / 2); m.renderOrder = 50; m.raycast = () => {}; S.add(m); GDB.mesh = m; }
function gridDbgTick(t) { if (!GDB.on || !GDB.mesh || t - GDB.t < .25) return; GDB.t = t; const { W } = NAV, P = 4, c = GDB.cv.getContext('2d'); c.putImageData(GDB.base, 0, 0);
  const cell = (k, col) => { c.fillStyle = col; c.fillRect((k % W) * P + 1, (k / W | 0) * P + 1, P - 1, P - 1); };
  staff.forEach(o => { if (isGhost(o) || !o.g.visible) return; if (o.target) [o.target].concat(o.path || []).forEach(q => { const k = navK(q.x, q.z); if (k >= 0) cell(k, 'rgba(40,140,255,.9)'); }); });
  if (NAV.occ) for (let k = 0; k < NAV.occ.length; k++) if (NAV.occ[k]) cell(k, 'rgba(255,210,0,.95)'); GDB.tx.needsUpdate = true; }
window.__pvGridDbg = gridDbg;
window.__pvgrid = (a, b, c, d) => { let s = ""; for (let z = c; z < d; z += .5) { for (let x = a; x < b; x += .5) s += navBlk(x, z) ? "#" : navH(x, z) > .3 ? "^" : "."; s += "\n"; } return s; }; // diagnostics (read-only)
window.__pvnav = () => ({ built: NAV.built, blocked: NAV.b ? NAV.b.reduce((a, b) => a + b, 0) : 0, staff: staff.filter(o => o.g.visible).map(o => ({ n: o.label, x: +o.g.position.x.toFixed(2), z: +o.g.position.z.toFixed(2), y: +o.g.position.y.toFixed(2), h: navH(o.g.position.x, o.g.position.z), blk: navBlk(o.g.position.x, o.g.position.z), walk: !!o.target, swim: !!o.swim, ghost: isGhost(o), mode: o.mode || '' })) }); // diagnostics (read-only)
function navFree(p) { if (!NAV.built || !navBlk(p.x, p.z)) return p; for (let r = .25; r < 4; r += .25) for (let a = 0; a < 16; a++) { const x = p.x + Math.cos(a * .3927) * r, z = p.z + Math.sin(a * .3927) * r; if (!navBlk(x, z)) return new THREE.Vector3(x, 0, z); } return p; }
function navReroute(o) { const fin = o.dest || (o.path && o.path.length ? o.path[o.path.length - 1] : o.target); if (!fin) return; const p = o.g.position;
  if (Math.hypot(fin.x - p.x, fin.z - p.z) < 1) { o.target = null; o.path = null; o.t = 4 + Math.random() * 6; return; } // close enough (spot taken by someone) -> settle here
  o.rr = (o.rr || 0) + 1; const tmp = []; for (const q of staff) { if (q === o || isGhost(q)) continue; for (const k of [q.kc, q.kn]) if (k >= 0 && k != o.kc && NAV.b[k] == 0) { NAV.b[k] = 3; tmp.push(k); } } // occupied/reserved cells = hard-ish obstacles
  let goal = fin; if (o.rr > 2) { const a = Math.random() * 6.28, r = 1.5 + Math.random() * 2; goal = navFree(new THREE.Vector3(p.x + Math.cos(a) * r, 0, p.z + Math.sin(a) * r)); o.rr = 0; }
  let np = navPath(p, goal); tmp.forEach(k => NAV.b[k] = 0);
  if (!np || !np.length) { const a = Math.random() * 6.28; goal = navFree(new THREE.Vector3(p.x + Math.cos(a) * 2, 0, p.z + Math.sin(a) * 2)); np = navPath(p, goal); }
  if (np && np.length) { const sd = new THREE.Vector3(np[0].x - p.x, 0, np[0].z - p.z), ax = Math.abs(sd.x) > Math.abs(sd.z), sg = Math.random() < .5 ? 1 : -1, sx = p.x + (ax ? 0 : NAV.cs * sg), sz = p.z + (ax ? NAV.cs * sg : 0); // small random sidestep breaks face-to-face deadlocks
    if (o.rr > 1 && !navBlk(sx, sz) && !NAV.occ[navK(sx, sz)]) np.unshift(new THREE.Vector3(sx, 0, sz)); o.target = np.shift(); o.path = np; if (goal !== fin) o.dest = goal; } }
function ghostLook(o, on) { o.gl = on; o.g.traverse(m => { if (!(m.isMesh || m.isSprite) || m === o.dot) return; if (on) { if (!m.userData.om) m.userData.om = m.material; const f = mt => { const c = mt.clone(); c.transparent = true; c.opacity = (mt.opacity ?? 1) * .3; c.depthWrite = false; return c; }; m.material = Array.isArray(m.userData.om) ? m.userData.om.map(f) : f(m.userData.om); }
  else if (m.userData.om) { m.material = m.userData.om; m.userData.om = null; } }); } // v67: grey staff 70% see-through
const isGhost = o => !o.real || o.b.status == 'inactive'; // v65: grey people = cheap ghosts (no A*, no avoidance)
function setDest(o, to) { if (isGhost(o)) { if (Math.hypot(to.x - o.home.x, to.z - o.home.z) < .6) { o.target = o.home.clone(); o.path = null; return; } const a = Math.random() * 6.28, r = Math.random() * 1.2; o.target = new THREE.Vector3(o.home.x + Math.cos(a) * r, 0, o.home.z + Math.sin(a) * r); o.path = null; return; } to = navFree(to); o.stk = 0; const np = navPath(o.g.position, to); if (np && np.length) { o.target = np.shift(); o.path = np; o.dest = to; return; } setDestOld(o, to); }
function setDestOld(o, to) { if (WS != 'office' || !officeRooms.length) { o.target = to; o.path = null; return; }
  const rOf = p => officeRooms.find(r => Math.abs(p.x - r.x) < 6 && Math.abs(p.z - r.z) < 4.5); const from = o.g.position, ra = rOf(from), rb = rOf(to);
  const P = (x, z) => new THREE.Vector3(x, 0, z), side = x => x < 0 ? -26.8 : 26.8, inn = r => P(r.x, r.z + 3.6), out = r => P(r.x, r.z + 5.3); let pts = [];
  if (ra !== rb) { if (ra && rb && ra.row == 0 && rb.row == 0) pts = [inn(ra), out(ra), out(rb), inn(rb)];
    else { if (ra) { pts.push(inn(ra), out(ra)); if (ra.row == 0) pts.push(P(side(ra.x), -11.5), P(side(ra.x), .8)); }
      if (rb) { if (rb.row == 0) pts.push(P(side(rb.x), .8), P(side(rb.x), -11.5)); pts.push(out(rb), inn(rb)); } } }
  pts.push(to); o.target = pts.shift(); o.path = pts; }
function mkStaff(b, s, k, real, hx, hz) { const p = person(real && b.status != 'inactive' ? (SHIRT[b.id] || b.color) : '#8c8c8c', b.status, !real || b.status == 'inactive', { name: cleanName(s.name), k, owner: b === officeOwner }); const dot0 = p.userData.statusLight || p.children[p.children.length - 1]; if (!real) { dot0.visible = false; dummyN++; }
  if (real) { /* chest badge removed v28 */
    const nt = nameTag(cleanName(s.name), b.color); nt.center.set(.5, .06); nt.position.y = ROBOT_ROOM ? 2.22 : REAL ? 2.02 : 2.1; p.add(nt);
    if (b.id == 'grok') { const lg = new THREE.Sprite(grokMat.clone()); lg.scale.set(.5, .5, 1); lg.position.y = 3.05; lg.renderOrder = 2; p.add(lg); tagSpr.push([lg, .5, .5, 30]); } }
  p.position.set(hx, 0, hz); p.rotation.y = ROBOT_ROOM ? 0 : Math.PI;
  const o = { s, b, real, label: real ? cleanName(s.name) : 'Staff #' + dummyN, g: p, dot: dot0, home: new THREE.Vector3(hx, 0, hz), target: null, t: Math.random() * 20 + 8, phase: Math.random() * 6 }; staff.push(o); p.traverse(m => m.userData.o = o); pickables.push(p); return o; }
function desk(dx, dz) { box(1.8, .08, .9, '#f2f2f2', dx, .95, dz); [-.8, .8].forEach(o => cyl(.05, .05, .85, '#555', dx + o, .5, dz, S, 4));
  box(.8, .5, .05, '#222', dx, 1.3, dz - .3); box(.75, .44, .02, '#5ec8f2', dx, 1.3, dz - .27); box(.6, .1, .6, '#333', dx, .55, dz + .8); }
const glassM = new THREE.MeshStandardMaterial({ color: '#cfefff', transparent: true, opacity: .25, roughness: .05, depthWrite: false });
function glass(w, h, d, x, y, z) { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), glassM); m.position.set(x, y, z); S.add(m); return m; }
function ceiling(w, d, x, z, y = 3.2) { const c = box(w, .15, d, THP.ce, x, y, z); c.material = new THREE.MeshStandardMaterial({ color: THP.ce, roughness: .9 }); roofs.push(c); return c; }
function plant(x, z) { cyl(.3, .25, .5, '#c1693c', x, .3, z); const l = new THREE.Mesh(new THREE.IcosahedronGeometry(.55, 0), mat('#2f9e44')); l.position.set(x, 1, z); l.castShadow = true; S.add(l); }
function sofa(x, z, w, ry = 0) { const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; S.add(g); box(w, .45, .9, '#5c6b8a', 0, .3, 0, g); box(w, .6, .25, '#4a5875', 0, .7, -.35, g); }
if (BEACH) {} else if (WS == 'room') {
  box(14, .1, 10, THP.fl, 0, .05, 0); // floor
  box(14, 3.2, .2, THP.wl, -0, 1.6, -5.1).visible = true; box(.2, 3.2, 10, THP.wl, -7.1, 1.6, 0); box(.2, 3.2, 10, THP.wl, 7.1, 1.6, 0);
  glass(5, 1.6, .05, 0, 1.9, -4.98); box(5.2, .1, .1, '#fff', 0, 1.05, -4.95); // window
  glass(14, 3, .06, 0, 1.55, 5.05); ceiling(14.4, 10.4, 0, 0, 3.3);
  for (let k = 0; k < 5; k++) { const dx = -5.2 + k * 2.6; desk(dx, -3.4); roomSeats.push([dx, -2.6]); }
  box(.1, 1.3, 2.6, '#fff', -6.95, 1.7, 0); box(.12, 1.4, 2.7, '#888', -7, 1.7, 0); // whiteboard
  sofa(4.5, 3.9, 3.2, Math.PI); sofa(6.4, 2, 2.4, -Math.PI / 2); box(1.4, .35, .8, '#7a5230', 4.5, .2, 2.4);
  plant(-6.3, 4.2); plant(6.4, -4.3); plant(-6.3, -4.3); box(3, .02, 2, '#d98c5f', 4.5, .11, 2.4);
  { const rl = label('🏠 Working Room', 0, 4.4, -4.5, '#1d4e89');  // the workspace's name once known (owners/admins rename it in their Profile)
    window.__pvRoomName = n => { if (n) rl.userData.setText('🏠 ' + n); };
    (window.PV_MEP || Promise.resolve(null)).then(m => window.__pvRoomName(m?.tenant?.name)); }
  roomSofa = [[3.6, 3.4], [4.6, 3.4], [5.6, 3.4], [5.9, 1.4], [5.9, 2.4], [-5.5, 0], [-5.5, 1.2], [-1, 2], [1, 3]];
  idleSpots = { chilling: roomSofa.slice(0, 5), meeting: [[-5.6, -.5], [-5.6, .8]], chatting: [[-1, 2], [0, 2.8], [1, 2]], coffee: [[2, 4]], walk: [[-4, 1], [2, 0], [-2, 3.5], [3, -.5]] };
  const reals = []; ROOMS.flatMap(r => [...new Set(r.staffList.map(s => s._bot))]).forEach((b, i) => { b.pos3 = null; depts.push({ b, x: -4 + (i % 4) * 2.7, z: -2 }); const s = b.staffList[0]; if (s) reals.push(mkStaff(b, s, 0, true, 0, 0)); });
  window.assignSeats = () => { const pr = { alert: 0, busy: 1, online: 2, idle: 3 }; const ord = reals.slice().sort((a, c) => { const ad = a.b.department?.id, cd = c.b.department?.id; return ad || cd ? String(ad || a.b.id).localeCompare(String(cd || c.b.id)) : (pr[a.b.status] ?? 3) - (pr[c.b.status] ?? 3); });
    ord.forEach((o, i) => { const p = i < 5 ? roomSeats[i] : roomSofa[(i - 5) % roomSofa.length]; const nh = new THREE.Vector3(p[0], 0, p[1]); const ch = !o.home.equals(nh); o.home = nh; o.seated = i < 5; if (ch && !o.placed) o.g.position.copy(nh); if (ch && o.placed) o.target = nh.clone(); o.placed = true; }); };
  assignSeats();
} else if (WS == 'office' && ROBOT_ROOM) {
  S.fog = null;
  const depth = layout.front + 8;
  const center = depth/2 - 8;
  box(ROOM_HALF*2,.4,depth,'#929ac2',0,-.1,center);
  sun.intensity = .85;
  HEMI.intensity = 1.75;
  S.background = new THREE.Color('#102044');
  document.body.classList.add('robot-office');
  const style = document.createElement('style');
  style.textContent = `
    body.robot-office.pvt .bar{background:#07183c!important;border-bottom:1px solid #6888cf66;color:white}
    body.robot-office.pvt .bar>.mchip,body.robot-office #pvkm>button{background:#20345b;color:white;border-radius:14px}
    @media(min-width:1050px){
      body.robot-office.pvt .bar>#robotBrand{display:block!important;font:14px system-ui;white-space:nowrap;padding-right:20px;border-right:1px solid #37517b}
      #robotBrand b{font-size:21px}
      body.robot-office.pvt .bar>#pvkm{gap:10px}
      body.robot-office #pvkm button:not(.add){flex-basis:100px;min-height:46px}
    }
  `;
  document.head.appendChild(style);
  document.getElementById('pvlogo')?.insertAdjacentHTML('afterend','<span id="robotBrand" style="display:none"><b>Palverse</b><br>AI Team Office</span>');
  const soft = (parent, w, h, d, color, x, y, z, radius = .06) => {
    const mesh = new THREE.Mesh(new RoundedBoxGeometry(w,h,d,2,radius), mat(color));
    mesh.position.set(x,y,z); mesh.castShadow = mesh.receiveShadow = true; parent.add(mesh); return mesh;
  };
  const robotDesk = (x,z,executive=false) => {
    const desk = new THREE.Group(); S.add(desk); desk.position.set(x,0,z);
    if (executive) {
      desk.scale.x = 1.25;
      soft(desk,4.9,.045,4.25,'#ffca72',0,.12,.15);
      soft(desk,4.79,.045,4.14,'#384f91',0,.13,.15);
      for (const side of [-1,1]) {
        soft(desk,.12,.88,3.9,'#586aa2',side*2.4,.55,.15);
        soft(desk,.14,.06,3.9,'#ffc676',side*2.4,1,.15);
      }
    } else soft(desk,4.2,.045,3.1,'#d2dcff',0,.12,.35);
    soft(desk,2.95,.88,.8,'#565878',0,.55,.86);
    soft(desk,3.25,.13,1.05,'#ffc491',0,1.04,.83);
    soft(desk,.94,.98,.22,'#39466c',0,.84,-.43,.1);
    soft(desk,.9,.14,.8,'#45547c',0,.56,0);
    soft(desk,.91,.04,.52,'#8999be',.32,1.13,.76);
    soft(desk,.91,.56,.055,'#354b80',.32,1.41,1.04).rotation.x = .18;
    soft(desk,.12,.12,.03,'#6ddeff',.32,1.42,1.08);
    cyl(.14,.11,.24,'#edf2ff',-1,1.22,.8,desk,16);
    [-1,0,1].forEach(i => { soft(desk,.1,.33,.11,'#76ba37',-1+i*.09,1.43,.8).rotation.z = -i*.65; });
  };
  // The owner sits with their back to the logo at z = -8. Furniture stays
  // in place when the team changes or a department is regrouped.
  const {owner: ownerSeat, seats: staffSeats} = layout;
  robotDesk(...ownerSeat,true);
  staffSeats.forEach(([x,z]) => robotDesk(x,z));
  rebuildDepartmentRooms = () => {
    tickBreaks = createBreaks(layout);
    let next = 0;
    ROOMS.forEach((b,i) => {
      let first = true;
      b.staffList.forEach((s,k) => {
        if (!s._real) return;
        const seat = s._bot === officeOwner ? ownerSeat : staffSeats[next++];
        if (!seat) return;
        const [x,z] = seat;
        s._bot.pos3 = seat;
        if (first) {
          b.pos3 = seat;
          officeRooms.push({x,z,row:i}); depts.push({b,x,z});
          first = false;
        }
        const robot = mkStaff(s._bot,s,k,true,x,z);
        robot.trip = null;
        robot.mode = 'desk';
        robot.g.position.y = .14;
      });
    });
  };
  buildDepartmentScene(rebuildDepartmentRooms);
  // The overview looks over the desks through an open front.
  const fill = new THREE.PointLight('#ffeacc',4,12);
  fill.position.set(0,6,-5); S.add(fill);
  // decoration, as in the picture: city window, progress board, sign, bookshelves, lamp, rug, sofa, plants
  const cv = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
  const screen = (w, h, x, y, z, rotY, tex) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex, transparent: true })); m.position.set(x, y, z); m.rotation.y = rotY; S.add(m); return m; };
  furnishOffice({S,box,cyl,soft,screen,cv,front:layout.front});
  screen(ROOM_HALF*2,9,0,4.5,-8,0,cv(Math.round(ROOM_HALF*2*150),1350,paintWall));
  soft(S,7.7,.14,.56,'#f8bf90',9.1,3.12,-7.68);
  for (const start of [6,8.4]) {
    for (let i=0;i<5;i++) {
      soft(S,.19,.76,.32,i%2?'#a9b8eb':'#eef1ff',start+i*.23,3.57,-7.6,.02).rotation.z=i===4?-.24:0;
    }
  }
  cyl(.3,.23,.42,'#faf6ff',11.6,3.4,-7.55,S,20);
  for (let i=0;i<15;i++) {
    const a=i*2.4;
    const leaf=soft(S,.23,.58,.19,i%2?'#7cc940':'#408722',11.6+.42*Math.cos(a),3.75-.035*i,-7.45+.25*Math.sin(a),.09);
    leaf.rotation.z=a;
  }
  const city = cv(2048,832,(g,w,h) => {
    const sky = g.createLinearGradient(0,0,0,h);
    sky.addColorStop(0,'#103fa4'); sky.addColorStop(.62,'#397bea'); sky.addColorStop(1,'#749aff');
    g.fillStyle = sky; g.fillRect(0,0,w,h);
    for (let layer=0;layer<2;layer++) {
      for(let x=0;x<w;) {
        const width=65+Math.random()*95, top=h*(.27+Math.random()*.44+layer*.09);
        g.fillStyle=layer?'#193e87':'#2858ab'; g.fillRect(x,top,width,h-top);
        for(let y=top+18;y<h;y+=36) for(let u=x+12;u<x+width-22;u+=30) {
          g.fillStyle=Math.random()<.12?'#ffcf93':Math.random()<.45?'#4277ce':'#224992';
          g.fillRect(u,y,18,12);
        }
        x+=width+7;
      }
    }
    const haze=g.createLinearGradient(0,h*.55,0,h); haze.addColorStop(0,'#5886e000'); haze.addColorStop(1,'#5886e0bb');
    g.fillStyle=haze; g.fillRect(0,0,w,h);
  });
  const windows = new THREE.Group();
  S.add(windows);
  windows.add(screen(depth,8,-ROOM_HALF+.05,4,center,Math.PI/2,city));
  const panes = Math.ceil(depth/4);
  for (let i=0;i<=panes;i++) box(.18,8,.18,'#182d61',-ROOM_HALF+.14,4,-8+i*depth/panes,windows);
  for (const y of [.35,7.9]) box(.2,.17,depth,'#182d61',-ROOM_HALF+.14,y,center,windows);

  // Keep the right wall opaque independently of the glass opacity control.
  const navy = cv(16,900,(g,w,h) => {
    const shade = g.createLinearGradient(0,0,0,h);
    shade.addColorStop(0,'#0e1a39');
    shade.addColorStop(.35,'#182957');
    shade.addColorStop(1,'#293f7b');
    g.fillStyle = shade;
    g.fillRect(0,0,w,h);
    g.shadowColor = '#ff9c45';
    g.shadowBlur = 32;
    g.fillStyle = '#ffebc6';
    g.fillRect(-64,40,w+128,6);
  });
  const edge = new THREE.MeshBasicMaterial({color:'#14244b'});
  const inner = new THREE.MeshBasicMaterial({map:navy});
  const rightWall = new THREE.Mesh(new THREE.BoxGeometry(.5,9,depth), [edge,inner,edge,edge,edge,edge]);
  rightWall.position.set(ROOM_HALF+.25,4.5,center);
  S.add(rightWall);
  // Hide the entire slab, including its edges, from outside the room.
  const innerX = rightWall.position.x - rightWall.geometry.parameters.width / 2;
  const syncWall = () => {
    rightWall.visible = cam.position.x < innerX;
    windows.visible = cam.position.x > -ROOM_HALF+.14;
  };
  ctl.addEventListener("change", syncWall);
  syncWall();
  // the board shows the workspace's 5 most recent Issues (live: redrawn when the Issues load)
  const bc = document.createElement('canvas'); bc.width = 512; bc.height = 300; const bt = new THREE.CanvasTexture(bc); bt.colorSpace = THREE.SRGBColorSpace;
  issuesBoard = screen(9.6,5.62,-10.6,5.08,-7.92,0,bt);
  const drawBoard = () => {
    const g = bc.getContext('2d'), recent = (IS.list || []).slice(0,5);
    const done = d => ['approved','closed'].includes(d.status);
    const progress = recent.length ? recent.filter(done).length/recent.length : 0;
    g.clearRect(0,0,512,300); g.beginPath(); g.roundRect(5,5,502,290,22);
    g.fillStyle='#102449'; g.fill(); g.strokeStyle='#55adff'; g.lineWidth=6; g.stroke();
    g.fillStyle='#56ff91'; g.font='bold 32px system-ui'; g.fillText('✓',26,49);
    g.fillStyle='white'; g.fillText('Recent Issues',68,49);
    g.fillStyle='#38527e'; g.fillRect(28,65,456,2);
    g.font='23px system-ui';
    if (!recent.length) g.fillText('No issues yet',28,112);
    recent.forEach((d,i) => {
      const y=99+i*34;
      g.fillStyle=done(d)?'#56ff91':d.status==='rejected'?'#ff8499':'#81cfff';
      g.fillText(done(d)?'✓':'•',28,y);
      g.fillStyle = d.status === 'approved' ? '#56ff91' : d.status === 'rejected' ? '#ff8499' : '#fff';
      g.fillText(ISTL[d.status] || d.status || '',365,y,120);
      g.fillStyle = '#fff';
      const title = '#'+d.id+' '+(d.title || '').slice(0,32);
      g.fillText(title,56,y,295);
      if (d.status === 'closed') g.fillRect(56,y-8,Math.min(295,g.measureText(title).width),2);
    });
    if (recent.length) {
      g.fillStyle='#375181'; g.fillRect(28,260,376,13);
      g.fillStyle='#56ff91'; g.fillRect(28,260,376*progress,13);
      g.fillStyle='white'; g.fillText(Math.round(progress*100)+'%',420,275);
    }
    bt.needsUpdate=true;
  };
  window.__pvRobotBoard = drawBoard; drawBoard();
  // the neon logo on the left wall (robot head, Palverse, AI Team Office), glowing
  // the neon sign on the left wall: our real logo above the glowing text
  const neonCv = document.createElement('canvas'); neonCv.width = 768; neonCv.height = 300; const neonTex = new THREE.CanvasTexture(neonCv); neonTex.colorSpace = THREE.SRGBColorSpace;
  { const g = neonCv.getContext('2d'); g.shadowColor = '#4fd0ff'; g.shadowBlur = 30; g.textAlign = 'center'; g.fillStyle = '#d4f5ff'; g.font = 'bold 84px system-ui'; g.fillText('Palverse', 384, 230); g.fillStyle = '#5fd0ff'; g.font = '44px system-ui'; g.fillText('AI Team Office', 384, 292); neonTex.needsUpdate = true; }
  { const logo = new Image(); logo.onload = () => { const g = neonCv.getContext('2d'); g.shadowColor = '#4fd0ff'; g.shadowBlur = 24; g.drawImage(logo, 384 - 70, 8, 140, 140); neonTex.needsUpdate = true; }; logo.src = './brand/palverse-logo-512.webp'; }
  screen(9,3.8,-2,5.03,-7.91,0,neonTex).material.depthWrite = false;
  [[14.4,-6.55],[-(ROOM_HALF-.85),layout.front-.55],[ROOM_HALF-.85,layout.front-.55]].forEach(([x,z]) => {
    cyl(.36,.28,.65,'#eff1ff',x,.42,z,S,24);
    for(let i=0;i<10;i++) {
      const a=i*2.4, r=.24+(i%3)*.11;
      const leaf=new THREE.Mesh(new THREE.SphereGeometry(1,10,8),mat(i%2?'#44942b':'#79bd32'));
      leaf.scale.set(.17,.74,.052); leaf.position.set(x+r*Math.sin(a),1.16+i%3*.13,z+r*Math.cos(a)); S.add(leaf);
      leaf.rotation.set(.6,a,0,'YXZ');
    }
  });
} else if (WS == 'office') {
  box(56, .1, 40, THP.fl, 0, .05, -2); // floor
  box(56.4, 3.4, .3, THP.wl, 0, 1.7, -22.1); box(.3, 3.4, 40, THP.wl, -28.1, 1.7, -2); box(.3, 3.4, 40, THP.wl, 28.1, 1.7, -2);
  const RW = 12, RD = 9; const cxs = [-19.5, -6.5, 6.5, 19.5], czs = [-16.5, -6.5];
  const SEA = { it: -19.5, claura: -6.5 }; rebuildDepartmentRooms = () => ROOMS.forEach((b, i) => { const x = SEA[b.id] ?? cxs[i % 4], z = SEA[b.id] != null ? 12.5 : (czs[i / 4 | 0] ?? (-16.5 - Math.floor(i / 4) * 10)); b.pos3 = [x, z]; b.staffList.forEach(s => { if (s._bot) s._bot.pos3 = [x, z]; }); officeRooms.push({ x, z, row: i / 4 | 0 }); depts.push({ b, x, z });
    const cp = box(RW - .6, .02, RD - .6, '#fff', x, .11, z); cp.material = new THREE.MeshStandardMaterial({ color: new THREE.Color(b.color).lerp(new THREE.Color('#ffffff'), .55), roughness: 1 });
    [[0, -RD / 2, RW, .06], [0, RD / 2, RW, .06], [-RW / 2, 0, .06, RD], [RW / 2, 0, .06, RD]].forEach(([a, c, w, d], j) => { if (j == 1) { glass(RW / 2 - 1, 3, .06, x - RW / 4 - .5, 1.6, z + c); glass(RW / 2 - 1, 3, .06, x + RW / 4 + .5, 1.6, z + c); } else glass(w, 3, d, x + a, 1.6, z + c); });
    const st = box(RW, .12, .12, '#fff', x, 3.05, z + RD / 2); st.material = mat(b.color);
    const sg = new THREE.Mesh(new THREE.CircleGeometry(.5, 24), logoMat(b)); sg.position.set(x - RW / 2 + 1, 2.4, z + RD / 2 + .05); S.add(sg);
    ceiling(RW, RD, x, z);
    const seats = []; for (let k = 0; k < 5; k++) { const dx = x - 3.6 + (k % 3) * 3.6 + (k < 3 ? 0 : 1.8), dz = z + (k < 3 ? -2.8 : .6); desk(dx, dz); seats.push([dx, dz + .8]); }
    plant(x + RW / 2 - .8, z + RD / 2 - .8);
    b.staffList.forEach((s, k) => { const seat = seats[k % seats.length]; mkStaff(s._bot || b, s, k, s._real ?? (k == 0), seat[0] + Math.floor(k / seats.length) * .7, seat[1]); }); }); buildDepartmentScene(rebuildDepartmentRooms);
  // kitchen
  const KX = 3, KZ = 9; box(9, 1, 1, '#ffffff', KX, .5, KZ - 3.5); box(9, .06, 1.1, '#333', KX, 1.03, KZ - 3.5); box(1.3, 2.3, 1.1, '#c0c6cc', KX + 5.2, 1.15, KZ - 3.5);
  box(.4, .5, .4, '#222', KX - 2, 1.3, KZ - 3.5); box(.3, .15, .3, '#a0522d', KX - 2, 1.12, KZ - 3.2); box(4, .1, 1.8, '#a8763f', KX, .95, KZ + .5); [-1.5, 0, 1.5].forEach(o => [-1.3, 2.3].forEach(c => box(.5, .5, .5, '#444', KX + o, .3, KZ + c - .5)));
   plant(KX - 5, KZ + 3);
  // lounge + billiards
  const BX = 12, BZ = 9; box(4.2, .2, 2.4, '#5a3a1e', BX, .85, BZ); box(3.8, .05, 2, '#1f7a3a', BX, .97, BZ); [[-1.8, -1], [1.8, -1], [-1.8, 1], [1.8, 1]].forEach(([a, c]) => cyl(.12, .12, .8, '#5a3a1e', BX + a, .4, BZ + c));
  for (let i = 0; i < 6; i++) { const ball = new THREE.Mesh(new THREE.SphereGeometry(.07, 8, 6), mat(['#fff', '#e63946', '#ffd166', '#118ab2', '#222', '#06d6a0'][i])); ball.position.set(BX - .8 + i * .3, 1.06, BZ + (i % 2) * .3); S.add(ball); }
  sofa(BX + 7, BZ, 3.4, -Math.PI / 2); sofa(BX + 4.5, BZ + 4, 3, Math.PI); box(1.4, .35, .8, '#7a5230', BX + 5, .2, BZ + 1.5);
   plant(BX - 4, BZ + 4); plant(BX + 8, BZ - 4);
  idleSpots = { coffee: [[KX - 2, KZ - 2.6], [KX + 1, KZ - 2.6], [KX + 4.4, KZ - 2.6]], eating: [[KX - 1.5, KZ - .8], [KX, KZ + 1.8], [KX + 1.5, KZ - .8]], billiards: [[BX - 2.6, BZ], [BX + 2.6, BZ], [BX, BZ - 1.7], [BX, BZ + 1.7]],
    chilling: [[BX + 6.4, BZ - 1], [BX + 6.4, BZ + 1], [BX + 4, BZ + 3.4], [BX + 5, BZ + 3.4]], chatting: [[0, 6], [1, 7], [-1, 7.5], [3, 2], [-4, 2]], walk: [[-20, 2], [20, 2], [0, 0], [0, 12], [2, 15]] };
}

// ===== v85: workspace style decor (palette, light, signature props). Props sit along walls / outside so the walk grid stays usable =====
function themeDeco() { const T = THEME, G = new THREE.Group(); G.name = 'themeDeco'; S.add(G);
  const em = (w, h, d, c, x, y, z, k = 1.6) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color: c, emissive: c, emissiveIntensity: k, roughness: .6 })); m.position.set(x, y, z); G.add(m); return m; };
  const pl = (c, i, d, x, y, z) => { const l = new THREE.PointLight(c, i, d); l.position.set(x, y, z); G.add(l); return l; };
  const sky = (bg, fg, n, f) => { S.background = new THREE.Color(bg); S.fog = new THREE.Fog(fg, n, f); };
  const lit = (hs, hg, hi, sc, si) => { HEMI.color.set(hs); HEMI.groundColor.set(hg); HEMI.intensity = hi; sun.color.set(sc); sun.intensity = si; };
  const hideSky = () => S.traverse(o => { if (o.material && o.material.fog === false && o !== S) o.visible = false; });
  const shelf = (x, z, w, rot = 0, glow) => { const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = rot; G.add(g); const wd = '#6b4428';
    [0, 1, 2].forEach(r => { const y = 2 + r * .45; box(w, .05, .32, wd, 0, y, 0, g); for (let i = 0; i < w * 5 | 0; i++) { const h = .22 + ((i * 7 + r) % 5) * .03; box(.12, h, .24, ['#c0392b', '#2e86ab', '#f2c14e', '#3b7d4f', '#8e6c8a', '#e8e0d0'][(i + r) % 6], -w / 2 + .15 + i * .19, y + .03 + h / 2, 0, g); } });
    if (glow) { const b = em(w, 1.4, .02, glow, 0, 0, 0, .8); b.position.set(0, 2.5, -.17); g.add(b); } return g; };
  const tree = (x, z, h, c = '#2f5d3a') => { cyl(.12, .16, h * .35, '#5a3d24', x, h * .17, z, G, 5); const k = new THREE.Mesh(new THREE.ConeGeometry(h * .28, h * .75, 7), mat(c)); k.position.set(x, h * .65, z); k.castShadow = true; G.add(k); };
  const palmT = (x, z, h = 5) => { for (let i = 0; i < 6; i++) { const s = cyl(.16 - i * .015, .18 - i * .015, h / 6, '#a07850', x + Math.sin(i * .4) * .15 * i / 2, h / 12 + i * h / 6, z, G, 6); } for (let i = 0; i < 6; i++) { const f = new THREE.Mesh(new THREE.ConeGeometry(.35, 2.6, 4), mat('#3f9b4a')); f.position.set(x + Math.cos(i) * 1.1, h + .1, z + Math.sin(i) * 1.1); f.rotation.set(Math.PI / 2.3, 0, -i - Math.PI / 2); f.rotation.order = 'YXZ'; f.rotation.y = -i + Math.PI / 2; G.add(f); } };

  // v86: each non-beach style gets its own surroundings - drop the shared beach / ocean / jungle / blocky grass
  if (T != 'beach') { S.children.slice(ENV0, ENV1).forEach(o => { if (!o.isLight) S.remove(o); });
    if (ROBOT_ROOM) return;
    const ctex = (n, draw, rep) => { const c = document.createElement('canvas'); c.width = c.height = n; const g = c.getContext('2d'); draw(g, n); const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep, rep); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = ANI; return t; };
    const GT = { cozy: ctex(64, (g, n) => { g.fillStyle = '#3a2819'; g.fillRect(0, 0, n, n); for (let i = 0; i < 300; i++) { g.fillStyle = Math.random() < .5 ? '#2f2014' : '#45301e'; g.fillRect(Math.random() * n, Math.random() * n, 2, 2); } }, 120),
      modern: ctex(64, (g, n) => { g.fillStyle = '#8e9297'; g.fillRect(0, 0, n, n); g.strokeStyle = '#767a80'; g.lineWidth = 2; g.strokeRect(0, 0, n, n); g.beginPath(); g.moveTo(n / 2, 0); g.lineTo(n / 2, n); g.stroke(); }, 200),
      executive: ctex(64, (g, n) => { g.fillStyle = '#141318'; g.fillRect(0, 0, n, n); g.strokeStyle = '#0c0c10'; g.lineWidth = 2; g.strokeRect(0, 0, n, n); }, 150),
      cyber: ctex(64, (g, n) => { g.fillStyle = '#07060f'; g.fillRect(0, 0, n, n); g.strokeStyle = '#1fb8e0'; g.globalAlpha = .55; g.lineWidth = 2; g.strokeRect(0, 0, n, n); }, 150),
      zen: ctex(64, (g, n) => { g.fillStyle = '#5c7745'; g.fillRect(0, 0, n, n); for (let i = 0; i < 500; i++) { g.fillStyle = Math.random() < .5 ? '#4e6a3b' : '#6c8a52'; g.fillRect(Math.random() * n, Math.random() * n, 2, 2); } }, 150) }[T];
    const gm = new THREE.MeshStandardMaterial({ map: GT, roughness: .95 }); if (T == 'cyber') { gm.emissive = new THREE.Color('#ffffff'); gm.emissiveMap = GT; gm.emissiveIntensity = .35; }
    const gr = new THREE.Mesh(new THREE.PlaneGeometry(600, 600), gm); gr.rotation.x = -Math.PI / 2; gr.position.y = -.01; gr.receiveShadow = true; G.add(gr);
    const BX = WS == 'office' ? [-28.3, 28.3, -22.3, 18] : [-7.3, 7.3, -5.3, 5.3];
    const ring = (n, r0, r1, f) => { for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2 + Math.random() * .2, r = r0 + Math.random() * (r1 - r0); f(Math.cos(a) * r, Math.sin(a) * r - 2, i); } };
    const wm = mat(THP.wl);
    if (T == 'cozy') { wm.roughness = .8; ring(mobile ? 14 : 26, WS == 'office' ? 40 : 13, WS == 'office' ? 70 : 30, (x, z, i) => { const k = new THREE.Mesh(new THREE.IcosahedronGeometry(1 + (i % 3) * .5, 0), mat('#2c3a22')); k.position.set(x, .6, z); G.add(k); if (i % 4 == 0) { cyl(.05, .05, 1.4, '#2a1d12', x + 1.6, .7, z, G, 5); em(.3, .3, .3, '#ffb35c', x + 1.6, 1.5, z, 2); } });
      em(.6, .9, .05, '#ffcf8a', BX[0] + 2, 2, BX[2] - .02, 1.3); em(.6, .9, .05, '#ffcf8a', BX[1] - 2, 2, BX[2] - .02, 1.3); }
    if (T == 'modern') { wm.roughness = .6;
      const pk = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mat('#7fb069')); [[BX[0] - 14, -2, 18, 34], [BX[1] + 14, -2, 18, 34], [0, BX[2] - 12, 60, 14]].forEach(([x, z, w, d]) => { const p = pk.clone(); p.scale.set(w, d, 1); p.rotation.x = -Math.PI / 2; p.position.set(x, .01, z); G.add(p); });
      [[BX[0] - 10, -14], [BX[0] - 18, 2], [BX[0] - 12, 12], [BX[1] + 10, -12], [BX[1] + 17, 4], [BX[1] + 12, 13], [-20, BX[2] - 10], [0, BX[2] - 14], [20, BX[2] - 9]].forEach(([x, z]) => { cyl(.18, .22, 2, '#6b4f3a', x, 1, z, G, 6); const c = new THREE.Mesh(new THREE.IcosahedronGeometry(1.7, 1), mat('#4f8f45')); c.position.set(x, 3, z); c.castShadow = true; G.add(c); });
      const tw = new THREE.MeshStandardMaterial({ color: '#b9c7d6', roughness: .3, metalness: .4 }); ring(mobile ? 14 : 26, 90, 150, (x, z, i) => { const h = 25 + (i * 37 % 60), w = 8 + (i % 4) * 3; const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, w), tw); b.position.set(x, h / 2, z); G.add(b); }); }
    if (T == 'executive' || T == 'night') { wm.roughness = .5;
      const cv = document.createElement('canvas'); cv.width = 64; cv.height = 128; const g = cv.getContext('2d'); g.fillStyle = '#0e121c'; g.fillRect(0, 0, 64, 128); for (let y = 4; y < 124; y += 8) for (let x = 4; x < 60; x += 8) { g.fillStyle = Math.random() < .5 ? '#ffd27a' : '#1b2233'; g.fillRect(x, y, 4, 5); }
      const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace; const bm = new THREE.MeshStandardMaterial({ map: tx, emissive: '#ffffff', emissiveMap: tx, emissiveIntensity: 1 });
      const SX = WS == 'office' ? 46 : 16; for (let i = 0; i < 40; i++) { const side = i % 3, h = 18 + Math.random() * 40, w = 5 + Math.random() * 5, b = new THREE.Mesh(new THREE.BoxGeometry(w, h, w), bm);
        if (side == 0) b.position.set(-75 + (i / 3 | 0) * 11.5 + Math.random() * 3, h / 2, BX[2] - 14 - Math.random() * 12); else b.position.set((side == 1 ? -1 : 1) * (SX + Math.random() * 14), h / 2, BX[2] - 8 + (i / 3 | 0) * 4); G.add(b); } }
    if (T == 'cyber') { wm.metalness = .7; wm.roughness = .35; const pc = ['#2fd4ff', '#ff2fb3']; for (let i = 0; i < 16; i++) { const a = i / 16 * Math.PI * 2, r = WS == 'office' ? 48 : 16; const h = 6 + (i % 4) * 4; const t = new THREE.Mesh(new THREE.BoxGeometry(2, h, 2), mat('#15131f')); t.position.set(Math.cos(a) * r * 1.2, h / 2, Math.sin(a) * r); G.add(t); em(2.05, .15, 2.05, pc[i % 2], t.position.x, h - .3, t.position.z, 2.5); } }
    if (T == 'zen') { wm.roughness = 1; const RK = ctex(64, (g, n) => { g.fillStyle = '#d9d5cc'; g.fillRect(0, 0, n, n); g.strokeStyle = '#bdb8ad'; g.lineWidth = 2; for (let y = 4; y < n; y += 8) { g.beginPath(); g.moveTo(0, y); g.lineTo(n, y); g.stroke(); } }, 1);
      const pad = 3.5, w = BX[1] - BX[0] + pad * 2, d = BX[3] - BX[2] + pad * 2; RK.repeat.set(w / 2, d / 2); const rk = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ map: RK, roughness: 1 })); rk.rotation.x = -Math.PI / 2; rk.position.set((BX[0] + BX[1]) / 2, .005, (BX[2] + BX[3]) / 2 + 1); rk.receiveShadow = true; G.add(rk);
      [[BX[0] - 1.5, BX[2] + 1], [BX[1] + 1.5, BX[2] + 2], [BX[0] - 1.8, BX[3] - 1]].forEach(([x, z]) => { const r = new THREE.Mesh(new THREE.DodecahedronGeometry(.8, 0), mat('#7d7a72')); r.scale.y = .6; r.position.set(x, .35, z); G.add(r); const m = new THREE.Mesh(new THREE.SphereGeometry(.9, 8, 4, 0, Math.PI * 2, 0, Math.PI / 2), mat('#4f6e3a')); m.scale.y = .25; m.position.set(x + .9, .02, z + .5); G.add(m); }); }
  }

  // v87: procedural floor pattern per style (one small cached canvas, repeat-wrapped) + strong wall/floor contrast
  if (WS != 'resort') { const FW = WS == 'office' ? 56 : 14, FD = WS == 'office' ? 40 : 10;
    const P = { cozy: [2, (g, n) => { for (let i = 0; i < 4; i++) { g.fillStyle = ['#c48a52', '#b97f49', '#cf965c', '#bd8450'][i]; g.fillRect(0, i * 32, n, 32); g.fillStyle = '#7a4f2c'; g.fillRect(0, i * 32, n, 2); g.fillRect((i * 47 + 20) % n, i * 32, 2, 32); } }],
      modern: [1.2, (g, n) => { g.fillStyle = '#e9eaec'; g.fillRect(0, 0, n, n); g.fillStyle = '#a9adb3'; g.fillRect(0, 0, n, 4); g.fillRect(0, 0, 4, n); }],
      executive: [3.2, (g, n) => { g.fillStyle = '#26282d'; g.fillRect(0, 0, n, n); for (let k = 0; k < 70; k++) { const x = Math.random() * n, y = Math.random() * n, r = n * (.08 + Math.random() * .25), l = Math.random() < .5, gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, l ? 'rgba(78,82,90,.22)' : 'rgba(8,9,11,.28)'); gr.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = gr; for (const ox of [-n, 0, n]) for (const oy of [-n, 0, n]) { g.save(); g.translate(ox, oy); g.fillRect(x - r, y - r, r * 2, r * 2); g.restore(); } } g.fillStyle = 'rgba(10,10,12,.85)'; g.fillRect(0, 0, n, 2); g.fillRect(0, 0, 2, n); g.fillStyle = 'rgba(120,125,135,.18)'; g.fillRect(0, 2, n, 1); g.fillRect(2, 0, 1, n); }, 256],
      cyber: [2, (g, n) => { g.fillStyle = '#1b1f2e'; g.fillRect(0, 0, n, n); g.fillStyle = '#232839'; g.fillRect(6, 6, n - 12, n - 12); g.fillStyle = '#2fd4ff'; g.fillRect(0, 0, n, 2); g.fillRect(0, 0, 2, n); }] }[T];
    if (P) { const c = document.createElement('canvas'); c.width = c.height = P[2] || 128; P[1](c.getContext('2d'), c.width); const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(FW / P[0], FD / P[0]); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = ANI;
      const fm = mat(THP.fl); fm.map = t; fm.color.set('#ffffff'); if (T == 'cyber') { fm.emissive = new THREE.Color('#ffffff'); fm.emissiveMap = t; fm.emissiveIntensity = .25; } if (T == 'executive') { fm.roughness = .18; fm.metalness = .35; fm.envMapIntensity = 1.2; } fm.needsUpdate = true; } }
  if (T == 'cozy') { sky('#2a1d16', '#2a1d16', 30, 120); lit('#ffe2b8', '#5a3a22', .9, '#ffc98a', 1.3);
    if (WS == 'room') { shelf(-4.8, -4.85, 2.6); shelf(4.8, -4.85, 2.6); shelf(-6.85, -2.6, 2, Math.PI / 2);
      cyl(.04, .04, 1.6, '#3a2a1a', -6.5, .8, 2.6, G, 6); const sh = new THREE.Mesh(new THREE.ConeGeometry(.32, .35, 12, 1, true), new THREE.MeshStandardMaterial({ color: '#ffd9a0', emissive: '#ffb347', emissiveIntensity: 1.2, side: 2 })); sh.position.set(-6.5, 1.75, 2.6); G.add(sh); pl('#ffb36b', 5, 9, -6.5, 1.7, 2.6);
      [-3, 0, 3].forEach(x => { em(.32, .22, .32, '#ffcf8a', x, 2.95, -1.5, 1.4); }); pl('#ffc47a', 6, 14, 0, 2.7, -1.5);
      const rg = box(4.2, .02, 2.8, '#9c4a2c', -2, .11, 1.8, G); rg.receiveShadow = true; plant(-3.2, 4.2); } }
  else if (T == 'modern') { sky('#dcecf8', '#e8f2fa', 120, 400); lit('#ffffff', '#d8d8d0', 1.3, '#ffffff', 2.5);
    if (WS == 'office' && !ROBOT_ROOM) { for (let x = -24; x <= 24; x += 8) { glass(6.6, 2.4, .05, x, 1.9, -21.93); box(.12, 3.3, .12, '#ffffff', x + 3.5, 1.7, -21.9, G); }
      shelf(-12, -21.65, 5, 0); shelf(12, -21.65, 5, 0); box(56, .12, .2, '#b8865a', 0, 3.3, -21.85, G); box(.2, .12, 40, '#b8865a', -27.85, 3.3, -2, G); box(.2, .12, 40, '#b8865a', 27.85, 3.3, -2, G);
      [-19.5, -6.5, 6.5, 19.5].forEach(x => [-16.5, -6.5].forEach(z => em(6, .05, .2, '#ffffff', x, 3.0, z, .9))); } }
  else if (T == 'executive') { sky('#151b2c', '#151b2c', 70, 260); lit('#ffcf9a', '#3a2818', .8, '#a8b8ff', .7); hideSky();
    const W = WS == 'office' ? 28 : 7, Zb = WS == 'office' ? -22 : -5.1, Zf = WS == 'office' ? 18 : 5;
    em(2 * W, .08, .12, '#ff9a3c', 0, 3.38, Zb + .25, 2.2); em(.12, .08, Zf - Zb, '#ff9a3c', -W + .25, 3.38, (Zb + Zf) / 2, 2.2); em(.12, .08, Zf - Zb, '#ff9a3c', W - .25, 3.38, (Zb + Zf) / 2, 2.2);
    [-.6, 0, .6].forEach(f => pl('#ff9a4a', 6, W * .9, f * W, 3, Zb + 4));
    const cv = document.createElement('canvas'); cv.width = 64; cv.height = 128; const g = cv.getContext('2d'); g.fillStyle = '#10141f'; g.fillRect(0, 0, 64, 128); for (let y = 4; y < 124; y += 8) for (let x = 4; x < 60; x += 8) { g.fillStyle = Math.random() < .55 ? '#ffd27a' : '#1b2233'; g.fillRect(x, y, 4, 5); }
    const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace; const bm = new THREE.MeshStandardMaterial({ map: tx, emissive: '#ffffff', emissiveMap: tx, emissiveIntensity: .9 });
    for (let i = 0; i < 26; i++) { const h = 14 + Math.random() * 36, w = 5 + Math.random() * 6, b = new THREE.Mesh(new THREE.BoxGeometry(w, h, w), bm); b.position.set(-90 + i * 7.2, h / 2, Zb - 45 - Math.random() * 30); G.add(b); }
    shelf(-W * .45, Zb + .45, Math.min(5, W * .35), 0, '#ffb066'); shelf(W * .45, Zb + .45, Math.min(5, W * .35), 0, '#ffb066');
    if (WS == 'office') { const rg = box(8, .02, 5, '#6e2f22', 3, .11, 9, G); rg.receiveShadow = true; } }
  else if (T == 'cyber') { sky('#08061a', '#0b0820', 50, 200); lit('#7a5cff', '#120a20', .5, '#6fd0ff', .5); hideSky();
    const W = WS == 'office' ? 28 : 7, Zb = WS == 'office' ? -22 : -5.1, Zf = WS == 'office' ? 18 : 5;
    em(2 * W, .05, .1, '#ff2fb3', 0, .12, Zb + .25, 2.5); em(.1, .05, Zf - Zb, '#ff2fb3', -W + .25, .12, (Zb + Zf) / 2, 2.5); em(.1, .05, Zf - Zb, '#ff2fb3', W - .25, .12, (Zb + Zf) / 2, 2.5);
    em(2 * W, .06, .1, '#2fd4ff', 0, 3.3, Zb + .25, 2.5); em(.1, .06, Zf - Zb, '#2fd4ff', -W + .25, 3.3, (Zb + Zf) / 2, 2.5); em(.1, .06, Zf - Zb, '#2fd4ff', W - .25, 3.3, (Zb + Zf) / 2, 2.5);
    const sc = ['#2fd4ff', '#ff2fb3', '#7a5cff', '#28f0a8']; for (let i = 0; i < (WS == 'office' ? 24 : 8); i++) { const x = -W + 1.5 + i * ((2 * W - 3) / ((WS == 'office' ? 24 : 8) - 1)); [2.0, 2.8].forEach((y, r) => em(1.1, .62, .04, sc[(i + r) % 4], x, y, Zb + .2, 1.1)); }
    [-1, 1].forEach(sd => { for (let k = 0; k < 4; k++) em(.04, 1.2, 1.6, sc[k % 4], sd * (W - .2), 1.9, Zb + 4 + k * (Zf - Zb - 6) / 4, .7); });
    pl('#ff2fb3', 8, W * 1.2, -W * .5, 2.5, 0); pl('#2fd4ff', 8, W * 1.2, W * .5, 2.5, Zb + 6); }
  else if (T == 'zen') { sky('#cfdfcf', '#cfdfcf', 35, 150); lit('#f4f1e6', '#6f8a5f', 1.05, '#fff4dc', 1.8);
    const Zf = WS == 'office' ? 18 : 5.1, cx = 0, cz = Zf + 4.5;
    const pw = new THREE.Mesh(new THREE.BoxGeometry(11, .06, 5), new THREE.MeshStandardMaterial({ color: '#2f5f5a', roughness: .08, metalness: .2 })); pw.position.set(cx, .03, cz); G.add(pw); box(11.6, .12, .3, '#9a8f80', cx, .06, cz - 2.65, G); box(11.6, .12, .3, '#9a8f80', cx, .06, cz + 2.65, G);
    for (let i = 0; i < 6; i++) { const st = cyl(.42, .45, .12, '#b9b2a6', cx - 4.5 + i * 1.8, .1, cz + Math.sin(i) * .9, G, 9); st.receiveShadow = true; }
    const pb = cyl(1.6, 1.6, .08, '#d8d2c6', cx + 7.5, .05, cz, G, 18); for (let i = 0; i < 26; i++) { const p = new THREE.Mesh(new THREE.SphereGeometry(.09 + Math.random() * .06, 5, 4), mat(['#efe9de', '#cfc7b8', '#a39b8d'][i % 3])); const a = i * 2.4, r = .3 + (i % 5) * .25; p.position.set(cx + 7.5 + Math.cos(a) * r, .12, cz + Math.sin(a) * r); G.add(p); }
    cyl(.12, .2, 1.1, '#5d4128', cx + 7.5, .6, cz, G, 6); [[0, 1.3, 0, .7], [.6, 1.05, .3, .5], [-.5, 1.15, -.2, .55]].forEach(([a, y, c, r]) => { const k = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 0), mat('#3e6b3a')); k.scale.y = .55; k.position.set(cx + 7.5 + a, y, cz + c); k.castShadow = true; G.add(k); });
    const R0 = WS == 'office' ? 34 : 11; for (let i = 0; i < (mobile ? 26 : 48); i++) { const a = i / (mobile ? 26 : 48) * Math.PI * 2, r = R0 + (i % 4) * 2.2; const x = Math.cos(a) * r * 1.25, z = Math.sin(a) * r - 2; if (z > Zf + 1 && Math.abs(x) < 10) continue; tree(x, z, 4 + (i % 3) * 1.4, ['#2f5d3a', '#3c6e45', '#26503a'][i % 3]); } }
  else if (T == 'beach') { lit('#fff8ec', '#e8d6b0', 1.2, '#fff3dc', 2.3);
    const arch = (x, z, r = 3) => { const a = new THREE.Mesh(new THREE.TorusGeometry(r, .35, 8, 20, Math.PI), mat('#fbfaf6')); a.position.set(x, 0, z); a.castShadow = true; G.add(a); for (let i = 1; i < 6; i++) { const t = i / 6 * Math.PI; const v = new THREE.Mesh(new THREE.IcosahedronGeometry(.28, 0), mat('#4e9a4c')); v.position.set(x + Math.cos(t) * r, Math.sin(t) * r - .45, z); G.add(v); } };
    const Z = RS ? 19.5 : WS == 'office' ? 20.5 : 7.5, X = RS ? [-40, -32, 32, 40] : WS == 'office' ? [-20, -10, 10, 20] : [-4, 4];
    X.forEach(x => arch(x, Z)); X.forEach((x, i) => { palmT(x + (i % 2 ? 3.5 : -3.5), Z + 1.5, 5); [-.8, .8].forEach(o => { box(.6, .08, .6, '#ffffff', x + o, .45, Z + 1.2, G); box(.6, .55, .08, '#ffffff', x + o, .75, Z + 1.5, G); }); }); }
}

// ===== Open beach space (v45): no building, just seats on the sand near the sea =====
if (BEACH) { const TX = 0, TZ = 10; depts.push(...BEACHB.map((b, i) => ({ b, x: TX - 3 + i * 3, z: TZ })));
  const bg = new THREE.Group(); bg.position.set(TX, 0, TZ); S.add(bg);
  const UC = ['#ef476f', '#ffd166', '#06d6a0', '#118ab2'];
  const seatsB = [[-3.6, 0], [0, -.6], [3.6, 0], [-1.8, 3.2], [1.8, 3.2]]; for (let i = 5; i < BEACHB.length; i++) seatsB.push([-3.6 + ((i - 5) % 3) * 3.6, 6.4 + ((i - 5) / 3 | 0) * 3.2]);
  seatsB.forEach(([a, c], k) => { // small table with laptop + beach chair facing the sea (+z)
    cyl(.45, .45, .06, '#c8955f', a, .72, c - .75, bg, 14); cyl(.05, .05, .7, '#8b5a2b', a, .36, c - .75, bg, 5);
    box(.5, .03, .35, '#333', a, .77, c - .75, bg); const lid = box(.5, .32, .03, '#2b2b2b', a, .94, c - .92, bg); lid.rotation.x = -.2; box(.45, .26, .01, '#5ec8f2', a, .94, c - .905, bg).rotation.x = -.2;
    const ch = UC[k % UC.length]; box(.7, .08, .7, ch, a, .45, c, bg); const bk = box(.7, .7, .08, ch, a, .8, c + .38, bg); bk.rotation.x = -.25; [-.3, .3].forEach(o => [-.3, .3].forEach(q => cyl(.03, .03, .45, '#ddd', a + o, .22, c + q, bg, 4)));
    if (k < 3) { cyl(.04, .04, 2.8, '#eee', a + .9, 1.4, c - .2, bg, 5); const u = new THREE.Mesh(new THREE.ConeGeometry(1.5, .6, 10), mat(UC[(k + 1) % UC.length])); u.position.set(a + .9, 2.9, c - .2); u.castShadow = true; bg.add(u); } });
  const rug = box(11, .02, 7, '#f1dcb0', 0, .03, 1.3, bg); rug.material = new THREE.MeshStandardMaterial({ color: '#efd9a7', roughness: 1, transparent: true, opacity: .6 });
  if (typeof palm == 'function') { palm(TX - 7, TZ - 1, 5); palm(TX + 7, TZ + 2, 5); }
  /* v60: tenant name lives on the flag now */
  BEACHB.forEach((b, i) => { b.pos3 = [TX, TZ]; const s = b.staffList[0]; if (!s || !seatsB[i]) return; const o = mkStaff(b, s, 0, true, TX + seatsB[i][0], TZ + seatsB[i][1]); o.special = 'tent'; o.tent = [TX, TZ + 2]; o.seated = true; });
  idleSpots = { chatting: [[TX - 1, TZ + 5], [TX + 1, TZ + 5.5]], walk: [[TX - 5, TZ + 6], [TX + 5, TZ + 6], [TX, TZ + 7]] }; }
themeDeco();
staff.forEach(o => { if (o.real && o.b.id == 'it') { o.patrol = 0; o.t = 1; } });
const patrolPts = () => staff.filter(x => x.real && x.b.id != 'it').map(x => ({ p: x.home.clone().add(new THREE.Vector3(1.1, 0, .2)), n: shortN(x.b) }));
// interaction
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), pop = document.getElementById('pop');
// v55: one person popup for click and follow
let POPO = null;
function showPersonPop(o) { POPO = o; if (!o) { pop.style.display = 'none'; return; } if (o.hired) { pop.classList.remove('ap'); pop.innerHTML = `<h3 style="display:flex;align-items:center;gap:6px"><span style="flex:1">${esc(o.label)}</span><button data-px title="Close" style="background:none;border:0;font-size:15px;cursor:pointer;color:#123">✕</button></h3><p>Hired from Marketplace · <b>DEMO</b><br>Status: idle (sample - no real agent connected)<br><small>To remove: 🤖 AI Staffs → Fire</small></p>`; pop.style.display = 'block'; return; } const b = (IBOTS || []).find(x => x.id == o.b.id) || o.b;
  const iss = o.real ? (IS.list || []).filter(x => x.assignee == b.id && isOpenIssue(x)) : [];
  const lead = o.real && !!wireBtn(b), w = b.wiring || {}, st = w.paused ? 'paused' : b.status;  // lead: owner/admin (Agent Settings)
  const [tone, state] = { busy: ['ok', 'Online · Working'], idle: ['ok', 'Online · Idle'], queued: ['mid', 'Online · Starting'], waiting: ['mid', 'Online · Waiting'],
    alert: ['bad', 'Needs attention'], offline: ['bad', 'Offline'], inactive: ['bad', 'Not set up'], paused: ['mid', 'Paused'] }[st] || ['mid', stL(st)];
  const lastTs = Math.max(+(b.last && b.last.ts) || 0, +(b.recent && b.recent.updated) || 0, +(b.work && b.work.last_update) || 0, +b.last_seen || 0);
  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago'; };
  const idle = ['idle', 'inactive', 'paused', 'offline'].includes(st) || !b.work?.task;
  const title = st == 'paused' ? 'Paused' : st == 'idle' ? 'Waiting for next task' : st == 'inactive' ? 'Not working yet' : doingHTML(b, IS.list, { name: o.label, canSetup: lead });  // Settings is below
  const sub = st == 'paused' ? 'Resume it to let it answer again' : st == 'idle' ? (b.recent || b.last ? recentHTML(b, IS.list) : 'Ready to receive messages') : idle ? '' : recentHTML(b, IS.list);
  const br = w.brain, ch = w.channel, dotc = x => x == 'working' ? 'ok' : x == 'failed' ? 'bad' : 'mid';
  const ic = d => `<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  const I = { bot: '<rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 4v4M9 13h.01M15 13h.01"/>', brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 3 5 3 3 0 0 0 5 1V5a3 3 0 0 0-3-1zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-3 5 3 3 0 0 1-5 1"/>',
    send: '<path d="M21 3 3 10l7 3 3 7z"/><path d="m10 13 4-4"/>', chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12z"/>', pause: '<circle cx="12" cy="12" r="9"/><path d="M10 9v6M14 9v6"/>',
    play: '<circle cx="12" cy="12" r="9"/><path d="m10 8 6 4-6 4z"/>', gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>' };
  const tip = h => String(h).replace(/<[^>]+>/g, '').replace(/"/g, '&quot;');  // the full line on hover (values are already escaped)
  const stat = (n, label, attr = '') => `<${attr ? 'button' : 'div'} class="apst"${attr}><b>${n}</b><span>${label}</span></${attr ? 'button' : 'div'}>`;
  pop.classList.add('ap');
  pop.innerHTML = `<div class="aphd"><span class="apav">${ic(I.bot)}</span><div class="apnm"><b>${esc(o.label)}</b><span>${esc(b.name || '')}${o.real ? '' : ' · filler'}</span></div>
      <button class="apx" data-px title="Close" aria-label="Close">✕</button></div>
    <div class="apstate"><span class="${tone}"><i></i>${esc(state)}</span>${lastTs ? `<small>Last active ${esc(ago(lastTs))}</small>` : ''}</div>
    <div class="apact"><small>CURRENT ACTIVITY</small><b title="${tip(title)}">${title}</b>${sub ? `<span title="${tip(sub)}">${sub}</span>` : ''}</div>
    <div class="apstats">${stat(b.tasks || 0, 'Tasks today')}${stat(b.messages || 0, 'Messages')}${stat(iss.length, 'Issues', iss.length ? ` data-ia="${esc(b.id)}" title="Open issues"` : '')}</div>
    ${o.real ? `<div class="aprow"><span>${ic(I.brain)} Brain</span><span>${br ? `${esc(br.name)} <i class="${dotc(br.status)}" title="${esc(br.status || '')}"></i>` : '<em>None yet</em>'}</span></div>
    <div class="aprow"><span>${ic(I.send)} Channel</span><span>${ch ? `${esc(ch.label)}${ch.name ? ` <a href="https://t.me/${encodeURIComponent(ch.name)}" target="_blank" rel="noopener noreferrer" title="Open in Telegram">@${esc(ch.name)}</a>` : ''} <i class="ok"></i>` : '<em>Chat in Palverse only</em>'}</span></div>` : ''}
    ${lead ? `<div class="apbtn"><button class="pri" data-apchat="${esc(b.id)}">${ic(I.chat)} Chat</button>
      ${b.wiring ? `<button data-appause="${esc(b.id)}" data-on="${w.paused ? 1 : 0}">${ic(w.paused ? I.play : I.pause)} ${w.paused ? 'Resume' : 'Pause'}</button>` : ''}
      <button data-swopen="${esc(b.id)}">${ic(I.gear)} Settings</button></div>` : ''}`;
  pop.style.display = 'block'; placePop(); }
// The popup stays beside its agent (right, else left) and inside the window; on a narrow screen it sits in the middle.
const popV = new THREE.Vector3();
function placePop() {
  if (!POPO || !POPO.g || pop.style.display != 'block') return;
  if (pop.style.left && !mobile && pop.matches(':hover')) return;  // it holds still under the mouse while the agent walks
  POPO.g.getWorldPosition(popV); popV.y += 1;
  const px = innerHeight / (2 * Math.tan(cam.fov * Math.PI / 360) * Math.max(.1, popV.distanceTo(cam.position)));  // pixels per metre there
  popV.project(cam); if (popV.z > 1) return;  // behind the camera
  const x = (popV.x * .5 + .5) * innerWidth, y = (-popV.y * .5 + .5) * innerHeight, w = pop.offsetWidth, h = pop.offsetHeight, gap = px * .6 + 14;
  const top = document.querySelector('.bar').getBoundingClientRect().bottom + (mobile && document.body.classList.contains('following') ? 56 : 8);
  if (mobile || innerWidth <= 700) {  // a narrow screen: in the middle (beside the agent it covers the Get started and Chat buttons)
    pop.style.left = Math.round(Math.max(12, (innerWidth - w) / 2)) + 'px';
    pop.style.top = Math.round(Math.max(top, (innerHeight - h) / 2)) + 'px'; pop.style.bottom = 'auto'; return; }
  let l = x + gap, t = y - h / 2;
  if (l + w > innerWidth - 12) l = x - gap - w;
  if (l < 12) { l = x - w / 2; t = y - px * 1.3 - 24 - h; if (t < top) t = y + px * 1.1 + 12; }
  pop.style.left = Math.round(Math.max(12, Math.min(l, innerWidth - w - 12))) + 'px';
  pop.style.top = Math.round(Math.max(top, Math.min(t, innerHeight - h - 12))) + 'px'; pop.style.bottom = 'auto';
}
{ const s = document.createElement('style'); s.textContent = `#pop{width:fit-content;max-width:min(480px,calc(100vw - 24px))}
#pop .skv>span:nth-child(even){white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#pop .sdot{width:11px;height:11px;border-radius:50%;flex:none;box-shadow:0 0 0 2px #0003}
#pop .skv{display:grid;grid-template-columns:auto minmax(0,1fr);gap:6px 14px;margin:4px 0 2px;align-items:baseline}#pop .skv>span:nth-child(odd){opacity:.7;white-space:nowrap}
#pop .skv a{color:#7fb3ff;text-decoration:none}#pop .skv a.cta{color:#ffd166;font-weight:700}#pop .skv a:hover{text-decoration:underline}#pop .skv small{opacity:.7}
#pop .sact{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}#pop .sact br{display:none}#pop .sact button{margin:0!important}`; document.head.appendChild(s); }
const fireKind = b => /^web-/.test(b.id) && b.note == 'Builds your websites' ? 'sb' : /^ins-/.test(b.id) && b.note == 'Finds what your customers need' ? 'ins' : b.custom ? 'custom' : '';
// AI Staffs → 🗑️: how this agent is removed ('' = it cannot be: the Business Owner / Alex)
const staffDelKind = b => b.default || b.id == 'brain' ? '' : fireKind(b) || 'staff';
// Fire (Agent Settings → Fire, staffwire.js): '' when this person cannot fire it (not owner/admin, or the Business Owner)
window.__pvFireKind = id => { if (!(IS.adm || window.PV_ROLE == 'owner' || window.PV_ROLE == 'admin')) return ''; const b = (IBOTS || []).find(x => x.id == id); return b && !b.default ? fireKind(b) : ''; };
// The Website Builder and Customer Insights are tools: firing turns the tool off (sites / needs stay). Others are deleted (Agent Settings → Delete).
window.__pvFire = async (id, kind) => {
  const msg = kind == 'sb' ? 'Fire the Website Builder? Your websites stay online, but no new requests can be made.' : kind == 'ins' ? 'Fire Customer Insights? Needs and evidence are kept, but the Insights key stops working.' : 'Fire this agent? It leaves the office and its key stops working.';
  if (!confirm(msg)) return false;
  if (kind == 'sb') { await iapi('POST', './api/sb/fire'); window.__pvSetHired && window.__pvSetHired('sitebuilder', false); }
  else if (kind == 'ins') { await iapi('POST', './api/ins/fire'); window.__pvSetHired && window.__pvSetHired('insights', false); }
  else await iapi('DELETE', './api/staff/' + encodeURIComponent(id));
  location.reload(); return true;
};
pop.addEventListener('click', async e => {
  if (e.target.closest('[data-px]')) { pop.style.display = 'none'; POPO = null; return; }
  const oi = e.target.closest('[data-oi]'), ia = e.target.closest('[data-ia]');
  if (oi) { e.preventDefault(); e.stopPropagation(); window.__pvOpenIssue(+oi.dataset.oi); return; }
  if (ia) { e.preventDefault(); e.stopPropagation(); window.__pvOpenIssuesFor(ia.dataset.ia); return; }
  if (e.target.closest('[data-swopen]')) { pop.style.display = 'none'; POPO = null; }  // Settings: Agent Settings opens (staffwire.js), the small popup closes
  const ch = e.target.closest('[data-apchat]'), pa = e.target.closest('[data-appause]');
  if (ch) { pop.style.display = 'none'; POPO = null; openAgentChat(window.PV_ME, ch.dataset.apchat); return; }  // Chat with this agent
  if (pa) { pa.disabled = true;  // Pause / Resume: as in Agent Settings
    try { const r = await fetch('./api/wiring/' + encodeURIComponent(pa.dataset.appause), { method: 'PUT', credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ enabled: pa.dataset.on == '1' }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'HTTP ' + r.status);
      const bb = (IBOTS || []).find(x => x.id == pa.dataset.appause); if (bb) bb.wiring = { ...(bb.wiring || {}), paused: pa.dataset.on != '1' }; showPersonPop(POPO);
    } catch (er) { pa.disabled = false; alert('Could not change it: ' + er.message); } }
});
{ const c = document.createElement('style'); c.textContent = `#pop.ap{width:min(460px,calc(100vw - 24px));max-width:none;padding:18px;background:#121a2c;color:#e8ecf6;border:1px solid #ffffff1f;border-radius:18px;box-shadow:0 18px 50px #000b;font:14px system-ui}
#pop.ap .aphd{display:flex;align-items:center;gap:12px}#pop.ap .apav{width:46px;height:46px;border-radius:12px;background:#24304a;display:grid;place-items:center;color:#9fc2ff;flex:none}#pop.ap .apav svg{width:24px;height:24px}
#pop.ap .apnm{flex:1;min-width:0;display:flex;flex-direction:column}#pop.ap .apnm b{font-size:19px;line-height:1.2}#pop.ap .apnm span{color:#aab6cf;font-size:13.5px}
#pop.ap .apx{background:none;border:0;color:#aab6cf;font-size:17px;cursor:pointer;align-self:flex-start;padding:2px 4px}
#pop.ap .apstate{display:flex;justify-content:space-between;align-items:center;margin:12px 0 10px;font-size:13.5px}#pop.ap .apstate small{color:#aab6cf;font-size:13px}
#pop.ap .apstate span i,#pop.ap .aprow i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}#pop.ap .aprow i{margin:0 0 0 6px}
#pop.ap .ok{color:#7fe3a5}#pop.ap .ok i,#pop.ap i.ok{background:#3ad07a}#pop.ap .mid{color:#f6d36b}#pop.ap .mid i,#pop.ap i.mid{background:#f1c40f}#pop.ap .bad{color:#ff8f8f}#pop.ap .bad i,#pop.ap i.bad{background:#ff6b6b}
#pop.ap .apact{background:#1b2438;border-radius:12px;padding:12px 14px;display:flex;flex-direction:column;gap:3px}#pop.ap .apact small{color:#9aa6c2;font-size:11px;letter-spacing:.06em}#pop.ap .apact b{font-size:15px}#pop.ap .apact span{color:#aab6cf;font-size:13px}#pop.ap .apact b,#pop.ap .apact span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#pop.ap .apact a{color:#7fb3ff;text-decoration:none}#pop.ap .apact a.cta{color:#ffd166;font-weight:700}
#pop.ap .apstats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}#pop.ap .apst{background:#1b2438;border:0;border-radius:12px;padding:10px 6px;display:flex;flex-direction:column;align-items:center;color:#e8ecf6;font:inherit}
#pop.ap button.apst{cursor:pointer}#pop.ap button.apst:hover{background:#232e47}#pop.ap .apst b{font-size:20px}#pop.ap .apst span{color:#aab6cf;font-size:12.5px}
#pop.ap .aprow{display:flex;justify-content:space-between;align-items:center;padding:7px 2px;font-size:13.5px}#pop.ap .aprow>span:first-child{color:#9aa6c2;display:flex;align-items:center;gap:8px}#pop.ap .aprow em{color:#8793ad;font-style:normal}#pop.ap .aprow a{color:#7fb3ff;text-decoration:none}#pop.ap .aprow a:hover{text-decoration:underline}
#pop.ap .apbtn{display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:8px;margin-top:12px;padding-top:12px;border-top:1px solid #ffffff17}
#pop.ap .apbtn button{display:flex;align-items:center;justify-content:center;gap:7px;padding:10px 8px;border-radius:10px;border:0;background:#24304a;color:#e8ecf6;font:600 14px system-ui;cursor:pointer;margin:0}
#pop.ap .apbtn button:hover{background:#2c3a59}#pop.ap .apbtn button.pri{background:#3b6cf0}#pop.ap .apbtn button.pri:hover{background:#4a79f5}#pop.ap .apbtn button:disabled{opacity:.6}`; document.head.appendChild(c); }
setInterval(() => { if (POPO && pop.style.display == 'block' && !pop.contains(document.activeElement)) showPersonPop(POPO); }, 2000);
{ const c = document.createElement('style'); c.textContent = `#pop{max-height:calc(100vh - 140px);overflow:auto;box-sizing:border-box}`; document.head.appendChild(c); }
const dpop = document.createElement('div'); dpop.id = 'dpop'; document.body.appendChild(dpop);
const dcss = document.createElement('style'); dcss.textContent = `#dpop{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:8;width:min(340px,calc(100vw - 24px));max-height:70vh;overflow:auto;background:rgba(1,25,83,.96);color:#eef;border:1px solid #fff3;border-top:4px solid;border-radius:10px;padding:10px 12px;font:13px system-ui;display:none;box-sizing:border-box}#dpop h3{margin:0 0 6px;font-size:15px;display:flex;align-items:center;gap:6px}#dpop h3 span{flex:1}#dpop .p{background:#ffffff10;border-radius:8px;padding:7px 8px;margin:6px 0}#dpop ul{margin:4px 0 0;padding-left:16px}#dpop li{margin:2px 0}#dpop small{color:#9ab}.card{pointer-events:auto!important;cursor:pointer}`; document.head.appendChild(dcss);
function deptPopup(b) {
  if (b.department) {
    const members = staff.filter(o => o.real && o.b.department?.id == b.department.id);
    dpop.style.borderTopColor = b.color;
    dpop.innerHTML = `<h3><span>${esc(b.department.name)}</span><button data-x>✕</button></h3>` + members.map(o => `<div class="p"><b>${esc(o.label)}</b> · ${esc(o.b.name)}<br><span style="color:${statusCol[o.b.status]}">●</span> ${stL(o.b.status)} · ${o.b.tasks} tasks · ${o.b.messages} msgs<button data-dept-person="${esc(o.b.id)}">View staff</button></div>`).join('');
    dpop.style.display = 'block'; return;
  }
  const ppl = staff.filter(o => o.b.id === b.id && o.real);
  const iss = (IS.list || []).filter(x => x.assignee == b.id && (x.status == 'approved' || x.status == 'open'));
  const last = b.work?.task ? {text: b.work.task.text, ts: b.work.task.started} : null;
  const tasks = [...iss.map(x => `<li>#${x.id} ${esc(x.title)} <small>(${x.status == 'open' ? 'open' : 'approved'} · v${esc(x.target_version || '—')})</small></li>`), ...(last ? [`<li>${esc(last.text || 'task')} <small>(started ${hhmm(last.ts)})</small></li>`] : [])];
  dpop.style.borderTopColor = b.color;
  dpop.innerHTML = `<h3><span style="color:${b.color};flex:none">■</span><span>${esc(b.name)}</span><button data-x>✕</button></h3>` + ppl.map(o => `<div class="p"><b>${esc(o.label)}</b> · <b style="color:${statusCol[b.status]}">${stL(b.status)}</b><br>${tasks.length ? `<ul>${tasks.join('')}</ul>` : '<small>No active tasks</small>'}<br><small title="${esc(miTip(b.id))}">${miLine(b.id)}</small>${cnBtn(b)}</div>`).join('');
  dpop.style.display = 'block'; pop.style.display = 'none'; }
dpop.addEventListener('click', e => { if (e.target.dataset.deptPerson) { const o = staff.find(o => o.real && o.b.id == e.target.dataset.deptPerson); if (o) { dpop.style.display = 'none'; showPersonPop(o); } return; } if (e.target.dataset.x != null) dpop.style.display = 'none'; });
document.addEventListener('pointerdown', e => { if (dpop.style.display == 'block' && !dpop.contains(e.target) && !e.target.closest('.card')) dpop.style.display = 'none'; });
function pointAtScene(e) {
  const rect = R.domElement.getBoundingClientRect();
  mouse.set((e.clientX-rect.left)/rect.width*2-1, 1-(e.clientY-rect.top)/rect.height*2);
  ray.setFromCamera(mouse, cam);
}
let boardPress = null;
R.domElement.addEventListener('pointerdown', e => {
  boardPress = null;
  if (!issuesBoard || !e.isPrimary || e.button !== 0) return;
  pointAtScene(e);
  if (ray.intersectObject(issuesBoard, false).length) boardPress = [e.clientX,e.clientY];
});
function movedOffPress(e) {
  return boardPress && Math.hypot(e.clientX-boardPress[0],e.clientY-boardPress[1]) > 6;
}
R.domElement.addEventListener('pointercancel', () => { boardPress = null; });
R.domElement.addEventListener('pointermove', e => {
  if (!issuesBoard) return;
  if (movedOffPress(e)) boardPress = null;
  if (e.buttons || e.pointerType === 'touch') return;
  pointAtScene(e);
  const board = ray.intersectObject(issuesBoard, false)[0];
  const person = board && ray.intersectObjects(pickables, true)[0];
  R.domElement.style.cursor = board && (!person || board.distance < person.distance) ? 'pointer' : '';
});
R.domElement.addEventListener('click', e => {
  const tappedBoard = boardPress && !movedOffPress(e);
  boardPress = null;
  pointAtScene(e);
  const dm = [];
  S.traverse(m => { if (m.isMesh && m.visible && m.material?.userData?.dept) dm.push(m); });
  const dh = ray.intersectObjects(dm, false)[0], h = ray.intersectObjects(pickables, true)[0];
  const board = tappedBoard && ray.intersectObject(issuesBoard, false)[0];
  if (board && (!h || board.distance < h.distance) && (!dh || board.distance < dh.distance)) {
    pop.style.display = 'none';
    POPO = null;
    openIssuesList();
    return;
  }
  if (dh && (!h || dh.distance <= h.distance)) { deptPopup(dh.object.material.userData.dept); return; }
  if (!h) { pop.style.display = 'none'; POPO = null; return; }
  showPersonPop(h.object.userData.o);
});
const T = data.totals;
// name cards
const cardHTML = b => { if (b.department) { const members = [...new Set(b.staffList.map(s => s._bot))]; return `<b>${esc(b.department.name)}</b><br>${members.length} staff`; } b = b.staffList?.[0]?._bot || b; return `<b>${esc(b.name)}</b><br><span style="color:${statusCol[b.status]}">●</span> ${stL(b.status)} · ${b.tasks} tasks · ${b.messages} msgs`; };
const cards = [];
function refreshDepartmentCards() {
  if (ROBOT_ROOM) return;
cards.forEach(c => c.d.remove()); cards.splice(0, cards.length, ...ROOMS.map(b => { const d = document.createElement('div'); d.className = 'card'; d.style.borderColor = b.color; d.innerHTML = cardHTML(b); document.body.appendChild(d); d.onclick = e => { e.stopPropagation(); deptPopup(b.department ? b : B[b.id] || b); }; return { d, b }; })); }
refreshDepartmentCards();
const B = Object.fromEntries(data.bots.map(b => [b.id, b]));
let departmentKey = JSON.stringify(MAIN.map(b => b.department));
function updateDepartmentScene() {
  const key = JSON.stringify(MAIN.map(b => b.department));
  if (key == departmentKey) return;
  departmentKey = key;
  ROOMS.splice(0, ROOMS.length, ...departmentRooms(MAIN));
  if (rebuildDepartmentRooms) {
    const previousStaff = new Map(staff.map(o => [o.b.id + '|' + o.s.name + '|' + o.real, o]));
    const removed = new Set(); departmentNodes.forEach(n => n.traverse(o => removed.add(o)));
    departmentNodes.forEach(n => S.remove(n));
    for (let i = tagSpr.length - 1; i >= 0; i--) if (removed.has(tagSpr[i][0])) tagSpr.splice(i, 1);
    for (let i = roofs.length - 1; i >= 0; i--) if (removed.has(roofs[i])) roofs.splice(i, 1);
    staff.splice(0); pickables.splice(0); depts.splice(0); officeRooms.splice(0);
    POPO = null; pop.style.display = 'none'; dpop.style.display = 'none';
    buildDepartmentScene(rebuildDepartmentRooms);
    staff.forEach((o, i) => { const old = previousStaff.get(o.b.id + '|' + o.s.name + '|' + o.real); if (old) { Object.assign(old, o); staff[i] = old; old.g.traverse(m => m.userData.o = old); } });
    bubbles.forEach(b => { b.sp.material.map?.dispose(); b.sp.material.dispose(); }); bubbles.splice(0);
    walls = null; setRoof(rIn.value);
    NAV.built = false;
  } else if (WS == 'room') { window.assignSeats?.(); }
  ROOMS.forEach(b => { if (logoMats[b.id]) logoMats[b.id].userData.dept = b; });
  refreshDepartmentCards();
  groupStaffRows();
}
hooks.activity = d => { setTimeout(() => window.assignSeats && WS == 'room' && assignSeats(), 0); if (d.bots.some(n => n.name && B[n.id] && B[n.id].name !== n.name) && !window.__nmReload) { window.__nmReload = 1; setTimeout(() => location.reload(), 500); } if (!window.__cnReload && d.bots.some(n => !B[n.id])) { window.__cnReload = 1; setTimeout(() => location.reload(), 800); } d.bots.forEach(n => { const b = B[n.id]; if (!b) return; Object.assign(b, { work: n.work, connected: n.connected, last_seen: n.last_seen, department: n.department, status: n.status, tasks: n.tasks, messages: n.messages, alertsToday: n.alertsToday, last: n.last }); });
  if (!tickBreaks) staff.forEach(o => { if (o.real && o.workState != o.b.work?.state) { o.workState = o.b.work?.state; o.mode = null; o.swim = false; o.target = null; o.path = null; if (o.workState == 'working') setDest(o, o.home.clone()); } });
  updateDepartmentScene();
  cards.forEach(c => c.d.innerHTML = cardHTML(c.b)); staff.forEach(o => o.dot.material.color.set(statusCol[o.b.status] || '#fff')); };
// speech bubbles
var frameN = 0, cardR = []; const bubbles = []; if (/[?&]debug/.test(location.search)) window.__bub = bubbles;
const ICO = { task_started: '\u{1F6E0}\uFE0F', task_done: '\u2705', message: '\u{1F4AC}', alert: '\u26A0\uFE0F' };
function wrapTxt(g, t, w) { const L = []; for (const para of t.split('\n')) { let cur = '';
  for (const wd of para.split(' ')) { const tr = cur ? cur + ' ' + wd : wd; if (g.measureText(tr).width <= w) { cur = tr; continue; }
    if (cur) L.push(cur); cur = ''; for (const ch of wd) { if (g.measureText(cur + ch).width > w && cur) { L.push(cur); cur = ''; } cur += ch; } }
  L.push(cur); } return L; }
function speak(o, text, type, ms = 12000) { if (o.b.status == 'inactive') return; const t = String(text || '');
  const W = 300, c = document.createElement('canvas'); const g0 = c.getContext('2d'); g0.font = '600 22px system-ui'; const L = wrapTxt(g0, t, W - 28);
  const H = 22 + L.length * 27 + 16; c.width = W * 2; c.height = H * 2; const g = c.getContext('2d'); g.scale(2, 2);
  const col = SHIRT[o.b.id] || o.b.color; g.fillStyle = 'rgba(255,255,255,.95)'; g.strokeStyle = type == 'alert' ? '#e5484d' : col; g.lineWidth = 3;
  g.beginPath(); g.roundRect(2, 2, W - 4, H - 18, 14); g.moveTo(W / 2 - 10, H - 17); g.lineTo(W / 2, H - 3); g.lineTo(W / 2 + 10, H - 17); g.fill(); g.stroke();
  g.fillStyle = 'rgba(255,255,255,.95)'; g.fillRect(W / 2 - 9, H - 20, 18, 5);
  g.fillStyle = '#1b1f27'; g.font = '600 22px system-ui'; g.textAlign = 'center'; g.textBaseline = 'middle'; L.forEach((l, i) => g.fillText(l, W / 2, 2 + 14 + i * 27 + 10));
  const tx = crisp(new THREE.CanvasTexture(c)); let u = bubbles.find(x => x.o === o);
  if (!u) { const sp = new THREE.Sprite(new THREE.SpriteMaterial({ transparent: true, depthWrite: false, depthTest: false })); sp.center.set(.5, 0); sp.renderOrder = 20; sp.position.y = REAL ? 2.3 : 2.25; o.g.add(sp); u = { o, sp }; bubbles.push(u); }
  if (u.sp.material.map) u.sp.material.map.dispose(); u.sp.material.map = tx; u.sp.material.needsUpdate = true; u.w = W / 230; u.h = H / 230; u.ar = W / H; u.px = H; u.until = performance.now() + ms; }
hooks.chat = m => { const b = B[m.bot]; if (!b) return; const o = staff.find(x => x.b === b && x.real); if (o) speak(o, m.text.length > 160 ? m.text.slice(0, 157) + '…' : m.text, 'message', 12000); };
hooks.event = ev => { const b = B[ev.bot]; if (!b) return; const mine = staff.filter(o => o.b === b);
  const o = mine.find(x => ev.staff && x.s.name.toLowerCase().startsWith(String(ev.staff).toLowerCase())) || mine[0];
  if (!tickBreaks && b.work?.state == 'working') mine.forEach(m => { m.mode = null; setDest(m, m.home.clone()); m.swim = false; });
  if (o && o.real) speak(o, ev.text || ev.type, ev.type);
  hooks.activity({ bots: [b] }); };
data.bots.forEach(b => { const l = b.last; const age = l ? Date.now() - new Date(l.ts) : 1e9; if (age < 12000) { const o = staff.find(x => x.b.id === b.id && x.real); o && speak(o, l.text || l.type, l.type, 12000 - age); } });
let filter = 'all'; { const fEl = document.getElementById('filter'); if (fEl) fEl.onchange = e => { filter = e.target.value; }; }
const match = o => filter == 'all' || o.b.status == filter || (filter == 'online' && o.b.work?.connection == 'online');
// views
const views = { overview: [[0, mobile ? 60 : 38, mobile ? 80 : 52], [0, 0, 0]], top: [[0, 75, .1], [0, 0, 0]], iso: [[48, 45, 48], [0, 0, 0]] };
function setView(v) { cam.position.set(...views[v][0]); ctl.target.set(...views[v][1]); document.querySelectorAll('button[data-v]').forEach(b => b.classList.toggle('on', b.dataset.v == v)); }
if (WS == 'room') Object.assign(views, { overview: [[0, mobile ? 22 : 12, mobile ? 24 : 15], [0, 0, 0]], top: [[0, mobile ? 30 : 20, .1], [0, 0, 0]], iso: [[13, 12, 13], [0, 0, 0]] });
if (WS == 'office') Object.assign(views, { overview: [[0, mobile ? 60 : 36, mobile ? 64 : 40], [0, 0, -2]], top: [[0, mobile ? 80 : 58, .1], [0, 0, -2]], iso: [[38, 36, 38], [0, 0, -2]] });
if (BEACH) Object.assign(views, { overview: [[0, mobile ? 12 : 9, mobile ? 23 : 20], [0, 0, 10]], top: [[0, 30, 10.1], [0, 0, 10]], iso: [[18, 16, 28], [0, 0, 10]] });
if (WS == 'room') ctl.minDistance = 4;
setView('overview');
function frameOffice() {
  const overview = robotOverview(layout,cam.aspect,cam.fov);
  const distance = new THREE.Vector3(...overview[0]).distanceTo(new THREE.Vector3(...overview[1]));
  ctl.maxDistance = distance * 2;
  cam.far = Math.max(900, distance * 4);
  cam.updateProjectionMatrix();
  views.overview = overview;
  views.top = [[0,distance,overview[1][2]+.1],overview[1]];
  setView('overview');
}
if (ROBOT_ROOM) frameOffice();
function focusBot(id) { const b = B[id]; if (!b || !b.pos3) return; const p = staff.find(o => o.b === b && o.real)?.g.position;
  const [x,z] = p ? [p.x,p.z] : b.pos3;
  cam.position.set(x + 2, 3.1, z + 10); ctl.target.set(x, 1.8, z); ctl.update(); ctl.target.y = 1.8; }
const fh = () => { const m = /focus=(\w+)/.exec(location.hash); if (m) focusBot(m[1]); }; addEventListener('hashchange', fh); fh();
const onRs = () => { const w = document.documentElement.clientWidth || innerWidth, h = innerHeight; const resized = cam.aspect !== w/h; cam.aspect = w / h; if (ROBOT_ROOM && resized) frameOffice(); cam.updateProjectionMatrix(); R.setSize(w, h); }; addEventListener('resize', onRs); addEventListener('orientationchange', () => setTimeout(onRs, 300)); visualViewport && visualViewport.addEventListener('resize', onRs);
// staff panel + follow
const actOf = o => o.real ? workText(o.b) : 'Decorative character';
const staffStatusHTML = o => { const b = o.b, updated = b.work?.last_update ?? b.last_seen ?? b.last?.ts; const label = o.real ? b.work?.label || stL(b.status) : 'Decorative character'; return `<span class="work-label">${esc(label)}</span><small class="last-update">Last update ${updated ? esc(hhmm(updated)) : '—'}</small>`; };
const actCol = { 'inactive · no agent': '#8a8a8a', 'getting coffee': '#c08552', 'playing billiards': '#06d6a0', chatting: '#ffd166', 'having a snack': '#f4a261', standing: '#ccc', swimming: '#4fc3f7', walking: '#ddd', 'walking to swim': '#ddd', 'walking to meeting': '#ddd', alert: '#e74c3c', busy: '#f39c12', chilling: '#f4a261', meeting: '#90caf9', working: '#2ecc71' };
const css = document.createElement('style'); css.textContent = `
#sp{position:fixed;left:10px;top:var(--hb,60px);z-index:6;width:${mobile ? 'calc(100vw - 20px)' : '270px'};max-height:${mobile ? '45vh' : '60vh'};overflow:auto;background:#0f1a24e8;color:#fff;border-radius:12px;font:13px system-ui;display:none;-webkit-overflow-scrolling:touch}
#sp h4{margin:0;padding:7px 10px 4px;font-size:13px;position:sticky;top:0;background:var(--pv-bg)}#pvm.pane #sp h4.staff-department{display:block!important}#sp h4.staff-department{color:#9cd;padding:12px 12px 6px;font-size:12px}#sp .r{display:flex;justify-content:space-between;padding:7px 12px;border-top:1px solid #ffffff12;cursor:pointer}#sp .r:hover,#sp .r.on{background:#ffffff1f}#sp .d{color:#999}#sp .mi{color:#9ab;font-size:11px;line-height:1.45}#sp .a{display:flex;flex-direction:column;align-items:flex-end;gap:2px;font-size:12px;max-width:60%;text-align:right;white-space:normal;line-height:1.4}#sp .a .last-update{font-size:11px;font-weight:400;color:#9ab}#sp .od{display:inline-block;width:7px;height:7px;border-radius:50%;background:#3c6;margin-left:6px;vertical-align:middle}#sp .od[hidden]{display:none}${ownerCSS}
#sp .ra{display:inline-flex;gap:2px;margin-left:8px;vertical-align:middle}#sp:not(.adm) .ra{display:none}#sp .ra button{background:none;border:0;border-radius:6px;padding:2px 5px;font-size:13px;line-height:1;cursor:pointer;opacity:.6;filter:grayscale(.4)}#sp .ra button:hover,#sp .ra button:focus-visible{opacity:1;filter:none;background:#ffffff1f}#sp .ra button[data-sdel]:hover{background:#c0392b55}
#spNew .card.del h3 span{color:#ffb3b3}#spNew .card.del ul{margin:6px 0 4px;padding-left:20px;color:#dde;font-size:13.5px;line-height:1.55}#spNew .card.del ul b{color:#fff}#spNew .card.del b.dl,#spNew .card.del b.dk{display:block;margin-top:12px;font:700 11px system-ui;letter-spacing:.6px;text-transform:uppercase}#spNew .card.del b.dl{color:#ff9b9b}#spNew .card.del b.dk{color:#9be0b0}#spNew button.bad{width:auto;margin:0;border-radius:9px;padding:9px 16px;font:600 14px system-ui;cursor:pointer;background:#9d2a2a;color:#fff;border:1px solid #c0392b}#spNew button.bad:disabled{opacity:.55;cursor:default}
#spAdd{padding:8px 10px 10px}#spAdd [data-copen]{width:100%;background:transparent;color:inherit;border:1px dashed #ffffff66;border-radius:8px;padding:8px 10px;font:600 13px system-ui;cursor:pointer;min-height:32px}
#spNew{position:fixed;inset:0;z-index:90;background:#000a;display:flex;align-items:center;justify-content:center;padding:16px;box-sizing:border-box;white-space:normal}#spNew[hidden]{display:none}#spNew .card{display:block;width:min(440px,100%);background:#121a2c;color:#eef;border:1px solid #ffffff1f;border-radius:16px;padding:18px 20px;box-sizing:border-box;box-shadow:0 18px 50px #0009;font:14px system-ui;text-align:left}#spNew .card[hidden]{display:none}#spNew h3{margin:0 0 14px;display:flex;align-items:center;gap:8px;font:700 17px system-ui}#spNew h3 span{flex:1}#spNew [data-nx]{background:none;border:0;color:#9ab;font-size:18px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:6px}#spNew [data-nx]:hover{color:#fff;background:#ffffff14}#spNew label{display:block;margin:0}#spNew label small{display:block;color:#9ab;font-size:12px;margin-bottom:6px}#spNew input{display:block;width:100%;box-sizing:border-box;background:#0b1220;color:#eef;border:1px solid #ffffff2e;border-radius:10px;padding:10px 12px;font:15px system-ui}#spNew input:focus{outline:none;border-color:var(--pv-accent)}#spNew p{color:#9ab;font-size:12.5px;line-height:1.45;margin:8px 0 0}#spNew p.err{color:#ffb3b3}#spNew .actions{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}#spNew button.ok,#spNew button.ghost{width:auto;margin:0;border-radius:9px;padding:9px 16px;font:600 14px system-ui;cursor:pointer}#spNew button.ok{background:var(--pv-accent);color:#fff;border:1px solid var(--pv-accent)}#spNew button.ok:disabled{opacity:.55;cursor:default}#spNew button.ghost{background:#ffffff10;color:#eef;border:1px solid #ffffff2e}#spNew button.ghost:hover{background:#ffffff1c}#spNew pre{white-space:pre-wrap;word-break:break-all;background:#0b1220;border:1px solid #ffffff1a;border-radius:10px;padding:10px;font-size:11.5px;max-height:140px;overflow:auto;margin:10px 0 0}#spNew .row{display:flex;gap:8px;margin-top:10px}
#fol{position:fixed;left:50%;${mobile ? 'top:var(--hb,150px)' : 'bottom:20px'};transform:translateX(-50%);z-index:7;background:#0f1a24ee;color:#fff;border-radius:14px;padding:8px 10px;font:14px system-ui;display:none;white-space:nowrap}#fol button{margin-left:6px;background:var(--pv-accent);color:#fff;border:0;border-radius:8px;padding:6px 9px;font:600 13px system-ui}#fol button.x{background:#c0392b}`; document.head.appendChild(css);
const spBtn = document.createElement('button'); spBtn.id = 'spBtn'; spBtn.textContent = mobile ? '🤖' : '🤖 AI Staffs'; spBtn.title = 'AI Staffs'; const barEl = document.querySelector('.bar'); barEl.insertBefore(spBtn, document.getElementById('rbar'));
const sp = document.createElement('div'); sp.id = 'sp'; document.body.appendChild(sp); const hb = () => document.documentElement.style.setProperty('--hb', barEl.getBoundingClientRect().bottom + 6 + 'px'); hb(); addEventListener('resize', hb);
spBtn.onclick = e => { e.stopPropagation(); hb(); const o = sp.style.display != 'block'; sp.style.display = o ? 'block' : 'none'; spBtn.classList.toggle('on', o); if (o && window.closeRoof) closeRoof(); };
document.addEventListener('pointerdown', e => { if (sp.style.display == 'block' && !sp.contains(e.target) && e.target !== spBtn) { sp.style.display = 'none'; spBtn.classList.remove('on'); } });
const rows = []; data.bots.forEach(b => {
  staff.filter(o => o.b === b && o.real).forEach(o => { const r = document.createElement('div'); r.className = 'r'; r.innerHTML = `<span><span style="color:${b.color}">■</span> ${esc(o.label)}<i class="od" title="Manager is viewing this workspace"${(window.PV_ONLINE || []).includes(b.id) ? '' : ' hidden'}></i><span class="ra"><button type="button" data-sedit="${esc(b.id)}" title="Edit: Agent Settings" aria-label="Edit ${esc(o.label)}">✏️</button>${staffDelKind(b) ? `<button type="button" data-sdel="${esc(b.id)}" title="Delete" aria-label="Delete ${esc(o.label)}">🗑️</button>` : ''}</span></span><span class="a"></span>`; r.onclick = e => { if (e.target.closest('button.own,select.own,.ra')) return; follow(o); }; sp.appendChild(r); rows.push({ r, o, a: r.lastChild }); }); });
function groupStaffRows() {
  sp.querySelectorAll('[data-staff-department]').forEach(h => h.remove());
  const grouped = rows.some(x => x.o.b.department?.id);
  const groups = new Map();
  rows.forEach(row => { const d = row.o.b.department; const id = grouped ? d?.id || '' : ''; if (!groups.has(id)) groups.set(id, { name: d?.name || 'Unassigned', rows: [] }); groups.get(id).rows.push(row); });
  const fragment = document.createDocumentFragment();
  const ordered = [...groups.entries()].sort(([a], [b]) => a === b ? 0 : a === '' ? 1 : b === '' ? -1 : 0);
  ordered.forEach(([, group]) => {
    if (grouped) { const heading = document.createElement('h4'); heading.dataset.staffDepartment = ''; heading.className = 'staff-department'; heading.textContent = `${group.name} (${group.rows.length})`; fragment.appendChild(heading); }
    group.rows.forEach(({ r }) => fragment.appendChild(r));
  });
  sp.insertBefore(fragment, sp.firstChild);
}
groupStaffRows();
// v238: owner (managed-by) is edited here. Click the name — including "none (owner)" — to choose a member. Members no longer lists bots.
window.PV_MI = { mg: {}, cl: null }; let miReady = false;
const miTip = id => { const c = window.PV_MI.cl && window.PV_MI.cl[id]; return c ? `client: ${clientLabel(c.client) || '—'}\nUA: ${c.ua || '—'}\nIP: ${c.ip || '—'}\nseen: ${c.ts ? new Date(c.ts).toLocaleString('en-GB', { timeZone: 'Asia/Saigon' }) : '—'}` : ''; };
const miLine = o => { const M = window.PV_MI, c = M.cl && M.cl[o.b.id]; return staffOwnerLine(o.b, (M.mg || {})[o.b.id], window.PV_ROLE, o.label, M.cl ? `<span class="cl">${esc(clientLabel(c.client) || '—')}</span>` : ''); };
function paintOwners(forceId) { if (!miReady) return; (window.PV_ROWS || rows).forEach(({ r, o }) => { if (r.querySelector('select.own') && o.b.id !== forceId) return; let m = r.querySelector('.mi'); if (!m) { m = document.createElement('small'); m.className = 'mi'; r.firstChild.appendChild(m); } m.innerHTML = '<br>' + miLine(o); m.title = miTip(o.b.id); }); }
window.__pvPaintOwners = paintOwners;
bindOwnerEditor(sp, {
  getRole: () => window.PV_ROLE,
  getManagers: () => window.PV_MI.mg || {},
  getMembers: async () => { if (window.PV_MEM) return window.PV_MEM; if (window.PV_EDITION == 'self') return (window.PV_MEM = []);  /* one person: no members list */ try { const j = await iapi('GET', './api/members'); window.PV_MEM = (j.members || []).filter(x => x.status != 'removed').map(x => x.email); } catch (e) { window.PV_MEM = []; } return window.PV_MEM; },
  getBot: id => (window.PV_BOTS || data.bots).find(b => b.id == id) || { id },
  getStaffName: id => { const row = (window.PV_ROWS || rows).find(x => x.o.b.id == id); return (row && row.o.label) || id; },
  save: async (id, email) => { const j = await iapi('PUT', './api/botmgr/' + encodeURIComponent(id), { email }); window.PV_MI.mg = applyManager(window.PV_MI.mg, id, j.manager_email != null ? j.manager_email : email); if (window.PV_BMG) window.PV_BMG = applyManager(window.PV_BMG, id, window.PV_MI.mg[id]); window.__pvChatReload && window.__pvChatReload(); },
  onPaint: id => { paintOwners(id); const row = (window.PV_ROWS || rows).find(x => x.o.b.id == id); const btn = row && row.r.querySelector('button.own'); if (btn) { btn.style.outline = '2px solid #3c6'; setTimeout(() => { btn.style.outline = ''; }, 1200); } },
  onError: err => alert(err.message),
});
iapi('GET', './api/botmgr').then(j => { window.PV_MI = { mg: j.managers || {}, cl: j.clients || null }; miReady = true; paintOwners(); }).catch(() => {});
window.PV_ROWS = rows; window.PV_BOTS = data.bots;
// v212: the Marketplace lists the real built-in AI staff; the old sample hires (v78, localStorage) are cleared
try { Object.keys(localStorage).filter(k => k.startsWith('pv-hired-')).forEach(k => localStorage.removeItem(k)); } catch (e) {}
{ // Custom agent: only the button sits in the list. The name is entered in a popup.
  const add = document.createElement('div'); add.id = 'spAdd'; add.hidden = true; add.innerHTML = `<button type="button" data-copen>＋ Custom AI agent</button>`;
  sp.appendChild(add);
  const dlg = document.createElement('div'); dlg.id = 'spNew'; dlg.hidden = true; dlg.innerHTML = `<form class="card"><h3><span>Custom AI agent</span><button type="button" data-nx aria-label="Close">✕</button></h3><label><small>Agent name</small><input name="name" maxlength="60" placeholder="e.g. Sales Assistant" required></label><p>It runs on your side and reports its status to Palverse with an API key.</p><p class="err" data-cerr hidden></p><div class="actions"><button type="button" class="ghost" data-ncancel>Cancel</button><button class="ok" type="submit">Create</button></div></form><div class="card" data-cout hidden></div>`;
  document.body.appendChild(dlg);
  const form = dlg.querySelector('form'), out = dlg.querySelector('[data-cout]');
  const err = form.querySelector('[data-cerr]'), showErr = m => { err.textContent = m || ''; err.hidden = !m; };
  const closeNew = () => { dlg.hidden = true; form.hidden = false; out.hidden = true; dlg.querySelectorAll('.card.del').forEach(x => { x.hidden = true; }); showErr(''); };
  window.__pvAddVis = () => { const can = !!(IS.adm || window.PV_ROLE == 'owner' || window.PV_ROLE == 'admin'); add.hidden = !can; sp.classList.toggle('adm', can); };
  window.__pvAddVis();
  // AI Staffs row icons: ✏️ opens Agent Settings (rename is there), 🗑️ asks in a popup, then removes the agent
  const del = document.createElement('div'); del.className = 'card del'; del.hidden = true; dlg.appendChild(del);
  const closeDel = () => { del.hidden = true; dlg.hidden = true; };
  sp.addEventListener('click', e => {
    const ed = e.target.closest('[data-sedit]'), dl = e.target.closest('[data-sdel]'); if (!ed && !dl) return;
    e.stopPropagation();
    if (ed) { openWiring(ed.dataset.sedit); return; }
    const row = rows.find(x => x.o.b.id == dl.dataset.sdel); if (!row) return;
    const b = (IBOTS || []).find(x => x.id == row.o.b.id) || row.o.b, kind = staffDelKind(b); if (!kind) return;
    const what = kind == 'sb' ? 'Your websites stay online, but no new requests can be made.' : kind == 'ins' ? 'Needs and evidence are kept, but the Insights key stops working.' : 'It leaves the office and stops working for you.';
    del.innerHTML = `<h3><span>Delete ${esc(row.o.label)}?</span><button type="button" data-nx aria-label="Close">✕</button></h3><p>${esc(what)}</p><div data-dimp><p>Checking what you would lose…</p></div><p>This cannot be undone.</p><p class="err" data-derr hidden></p><div class="actions"><button type="button" class="ghost" data-dcancel>Cancel</button><button type="button" class="bad" data-dyes disabled>Delete</button></div>`;
    form.hidden = true; out.hidden = true; del.hidden = false; dlg.hidden = false;
    del.querySelector('[data-nx]').onclick = closeDel; del.querySelector('[data-dcancel]').onclick = closeDel;
    const yes = del.querySelector('[data-dyes]'); del.querySelector('[data-dcancel]').focus();
    // the numbers: what stops or is not refunded, and what stays
    const li = (x, ic) => `<li><span class="ic" aria-hidden="true">${ic}</span><span>${x.n != null ? `<b>${esc(Number(x.n).toLocaleString('en-US'))}</b> ` : ''}${esc(x.label)}</span></li>`;
    iapi('GET', './api/staff/' + encodeURIComponent(b.id) + '/impact').then(j => {
      if (del.hidden) return;
      del.querySelector('[data-dimp]').innerHTML = `<b class="dchh">You lose</b><ul class="dchk">${j.lose.map(x => li(x, '✕')).join('')}</ul>`
        + (j.keep.length ? `<b class="dchh">Kept</b><ul class="dchk keep">${j.keep.map(x => li(x, '✓')).join('')}</ul>` : '');
      if (j.blocked) { const er = del.querySelector('[data-derr]'); er.textContent = j.blocked.charAt(0).toUpperCase() + j.blocked.slice(1) + '.'; er.hidden = false; } else yes.disabled = false;
    }).catch(() => { if (!del.hidden) { del.querySelector('[data-dimp]').innerHTML = '<p>Could not load the details.</p>'; yes.disabled = false; } });
    yes.onclick = async () => { yes.disabled = true; const er = del.querySelector('[data-derr]');
      try {
        if (kind == 'sb') { await iapi('POST', './api/sb/fire'); window.__pvSetHired && window.__pvSetHired('sitebuilder', false); }
        else if (kind == 'ins') { await iapi('POST', './api/ins/fire'); window.__pvSetHired && window.__pvSetHired('insights', false); }
        else await iapi('DELETE', './api/staff/' + encodeURIComponent(b.id));
        location.reload();
      } catch (err) { er.textContent = err.message; er.hidden = false; yes.disabled = false; } };
  });
  add.querySelector('[data-copen]').onclick = e => { e.stopPropagation(); dlg.querySelectorAll('.card.del').forEach(x => { x.hidden = true; }); form.hidden = false; out.hidden = true; dlg.hidden = false; form.querySelector('input').focus(); };
  dlg.querySelector('[data-nx]').onclick = closeNew; dlg.querySelector('[data-ncancel]').onclick = closeNew;
  dlg.addEventListener('click', e => { if (e.target === dlg) closeNew(); });
  form.onsubmit = async e => { e.preventDefault(); e.stopPropagation(); const name = form.querySelector('input').value.trim(); if (name.length < 2) return showErr('Enter a name of at least 2 characters.'); showErr(''); const btn = form.querySelector('[type=submit]'); btn.disabled = true;
    try { const j = await iapi('POST', './api/staff', { name }); form.hidden = true; out.hidden = false; out.innerHTML = `<h3><span>Custom AI agent</span><button type="button" data-nx aria-label="Close">✕</button></h3><p>Created <b>${esc(j.bot.name)}</b>. Copy the key now; it is shown once.</p><pre>${esc(j.key)}</pre><div class="row"><button type="button" class="ghost" data-ccopy>Copy key</button><button type="button" class="ghost" data-csetup>Copy setup</button></div><div class="actions"><button type="button" class="ok" data-cdone>Done</button></div>`;
      out.querySelector('[data-nx]').onclick = closeNew;
      out.querySelector('[data-ccopy]').onclick = () => navigator.clipboard.writeText(j.key).catch(() => {});
      out.querySelector('[data-csetup]').onclick = () => navigator.clipboard.writeText(j.setup || '').catch(() => {});
      out.querySelector('[data-cdone]').onclick = () => location.reload();
    } catch (e2) { showErr(e2.message); } btn.disabled = false; };
}
const fol = document.createElement('div'); fol.id = 'fol'; fol.innerHTML = '<span></span><button>◀</button><button>▶</button><button class="x">Stop following</button>'; document.body.appendChild(fol);
let F = null; const lastF = new THREE.Vector3();
function follow(o) { F = o; lastF.copy(o.g.position); ctl.target.set(o.g.position.x, 1.2, o.g.position.z); ctl.minDistance = 3; cam.position.set(o.g.position.x + 1.5, 2.7, o.g.position.z + 5.5); fol.style.display = 'block'; rows.forEach(x => x.r.classList.toggle('on', x.o === o)); if (mobile) { sp.style.display = 'none'; spBtn.classList.remove('on'); } }
function unfollow() { F = null; ctl.minDistance = WS == 'room' ? 4 : 8; fol.style.display = 'none'; rows.forEach(x => x.r.classList.remove('on')); if (/follow=/.test(location.hash)) history.replaceState(null, '', location.pathname); }
const cyc = d => { const i = F ? staff.indexOf(F) : -1; follow(staff[(i + d + staff.length) % staff.length]); };
// v55: following opens the same person popup
{ const f0 = follow, u0 = unfollow; follow = o => { f0(o); document.body.classList.add('following'); showPersonPop(o); }; unfollow = () => { u0(); document.body.classList.remove('following'); showPersonPop(null); }; }
window.__pvFollow = o => follow(o); fol.children[1].onclick = () => cyc(-1); fol.children[2].onclick = () => cyc(1); fol.children[3].onclick = unfollow;
addEventListener('keydown', e => { if (e.key == 'Escape') unfollow(); });
const ffh = () => { const m = /follow=([^&]+)/.exec(location.hash); if (!m) return; const n = decodeURIComponent(m[1]).toLowerCase(); const o = staff.find(x => x.label.toLowerCase() == n) || staff.find(x => x.label.toLowerCase().startsWith(n)); if (o) follow(o); }; addEventListener('hashchange', ffh); setTimeout(ffh, 0);
const rfBtn = document.createElement('button'); rfBtn.textContent = mobile ? '🏠' : '🏠 Roof & walls'; rfBtn.title = 'Roof & walls transparency'; barEl.appendChild(rfBtn);
const rf = document.createElement('div'); rf.id = 'rf'; rf.innerHTML = BK('disp') + 'Roof & walls <input type="range" min="0" max="100" step="5"> <span></span>'; document.body.appendChild(rf);
window.closeRoof = () => { rf.style.display = 'none'; rfBtn.classList.remove('on'); };
rfBtn.onclick = e => { e.stopPropagation(); hb(); const o = rf.style.display != 'flex'; if (o) { rf.style.display = 'flex'; rfBtn.classList.add('on'); sp.style.display = 'none'; spBtn.classList.remove('on'); } else closeRoof(); };
document.addEventListener('pointerdown', e => { if (rf.style.display == 'flex' && !rf.contains(e.target) && e.target !== rfBtn) closeRoof(); });
const rcss = document.createElement('style'); rcss.textContent = `#rf{position:fixed;right:10px;left:auto;top:var(--hb,60px);z-index:63;background:#123c;color:#fff;border:1px solid #fff5;border-radius:16px;padding:4px 12px;font:600 14px system-ui;display:none;align-items:center;gap:8px;height:${mobile ? 44 : 34}px;box-sizing:border-box}#rf input{width:${mobile ? 130 : 110}px;height:28px;accent-color:var(--pv-accent)}#rf span{min-width:38px}`; document.head.appendChild(rcss);
const rIn = rf.querySelector('input'), rTx = rf.querySelector('span');
let walls = null; function getWalls() { if (walls) return walls; walls = []; const rs = new Set(roofs); S.traverse(m => { if (!m.isMesh || rs.has(m) || m.userData.o) return; let o = m; while (o) { if (o.userData.o) return; o = o.parent; }
    const gm = m.geometry; if (m.material === glassM) { walls.push(m); return; } if (!gm || gm.type != 'BoxGeometry') return; const pr = gm.parameters, sc = m.getWorldScale(new THREE.Vector3()); const h = pr.height * sc.y, w = pr.width * sc.x, d = pr.depth * sc.z;
    if (h >= 1.5 && Math.min(w, d) <= .45 && Math.max(w, d) >= 1) { m.material = m.material.clone(); m.userData.op0 = m.material.opacity; walls.push(m); } }); glassM.userData.op0 = glassM.opacity; return walls; }
function setRoof(pc) { pc = Math.max(0, Math.min(100, +pc)); rIn.value = pc; rTx.textContent = pc + '%'; try { localStorage.setItem('pv-roof3', pc); } catch (e) {}
  getWalls().forEach(m => { if (m.material === glassM) return; m.visible = pc > 0; m.castShadow = pc >= 100; m.material.transparent = pc < 100; m.material.opacity = (m.userData.op0 ?? 1) * pc / 100; m.material.depthWrite = pc >= 100; m.material.needsUpdate = true; });
  glassM.opacity = glassM.userData.op0 * pc / 100; glassM.visible = pc > 0;
  roofs.forEach(m => { m.visible = pc > 0; m.castShadow = pc >= 100; m.material.transparent = pc < 100; m.material.opacity = pc / 100; m.material.depthWrite = pc >= 100; m.material.needsUpdate = true; }); }
rIn.oninput = () => setRoof(rIn.value); let rs = null; try { rs = localStorage.getItem('pv-roof3'); localStorage.removeItem('pv-roof'); } catch (e) {} setRoof(rs == null ? 30 : rs);
const wsBtn = document.createElement('button'); wsBtn.id = 'wsBtn'; wsBtn.title = 'Workspace'; wsBtn.textContent = '🎨 ' + THN[THEME][0] + ' ▾'; barEl.appendChild(wsBtn);
const wsP = document.createElement('div'); wsP.id = 'wsP'; wsP.innerHTML = BK('disp') + `<small class="thh">Workspace style</small><div class="thg">` + THL.map(([k, n]) => `<button data-ws="${k}" class="${k == THEME ? 'on' : ''}"><img src="./assets/themes/${k}-${STYLE}.webp" alt="" loading="lazy"><span>${n}</span></button>`).join('') + `</div><small class="thn"></small>`; document.body.appendChild(wsP);
const wcss = document.createElement('style'); wcss.textContent = `#wsP{position:fixed;top:var(--hb,60px);right:10px;z-index:63;background:#0f1a24f2;border:1px solid #fff4;border-radius:12px;padding:6px;display:none;flex-direction:column;gap:6px;min-width:200px}#wsP button{font:600 15px system-ui;text-align:left;padding:${mobile ? 12 : 8}px 12px;border-radius:8px;border:0;background:#ffffff14;color:#fff}#wsP button.on{background:var(--pv-accent)}#wsP .thg{display:grid;grid-template-columns:1fr 1fr;gap:6px;width:${mobile ? 'calc(100vw - 40px)' : '320px'}}#wsP .thg button{display:flex;flex-direction:column;gap:4px;padding:5px;font:600 12px system-ui;text-align:center}#wsP .thg img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:6px;display:block}#wsP small{color:#9ab;font:12px system-ui;padding:0 4px}`; document.head.appendChild(wcss);
const closeWs = () => { wsP.style.display = 'none'; wsBtn.classList.remove('on'); };
wsBtn.onclick = e => { e.stopPropagation(); hb(); if (wsP.style.display == 'flex') return closeWs(); wsP.style.display = 'flex'; wsBtn.classList.add('on'); closeRoof(); sp.style.display = 'none'; spBtn.classList.remove('on'); };
document.addEventListener('pointerdown', e => { if (wsP.style.display == 'flex' && !wsP.contains(e.target) && e.target !== wsBtn) closeWs(); });
{ const nt = wsP.querySelector('.thn'); const upd = () => { nt.textContent = IS.adm ? 'Saved for everyone in this workspace.' : 'Preview only — the workspace owner chooses the style.'; }; upd(); setTimeout(upd, 3000); }
wsP.querySelectorAll('button[data-ws]').forEach(b => b.onclick = async () => { const k = b.dataset.ws; if (k == THEME && !THPV) return closeWs();
  if (IS.adm) { b.disabled = true; try { await iapi('POST', './api/tenant/settings', { theme: k }); } catch (e) { b.disabled = false; return alert(e.message); } R.setAnimationLoop(null); location.href = location.pathname; return; }
  R.setAnimationLoop(null); location.href = location.pathname + '?theme=' + k + '#theme=' + k; });
const stBtn = document.createElement('button'); stBtn.id = 'stBtn'; stBtn.title = 'Style'; stBtn.textContent = mobile ? STN[STYLE].split(' ')[0] + '▾' : STN[STYLE] + ' ▾'; barEl.appendChild(stBtn);
const stP = document.createElement('div'); stP.id = 'stP'; stP.innerHTML = BK('disp') + Object.keys(STN).map(k => `<button data-st="${k}" class="${k == STYLE ? 'on' : ''}">${STN[k]}</button>`).join(''); document.body.appendChild(stP);
const scss = document.createElement('style'); scss.textContent = wcss.textContent.replace(/#wsP/g, '#stP'); document.head.appendChild(scss);
const closeSt = () => { stP.style.display = 'none'; stBtn.classList.remove('on'); };
stBtn.onclick = e => { e.stopPropagation(); hb(); if (stP.style.display == 'flex') return closeSt(); stP.style.display = 'flex'; stBtn.classList.add('on'); closeWs(); closeRoof(); sp.style.display = 'none'; spBtn.classList.remove('on'); };
document.addEventListener('pointerdown', e => { if (stP.style.display == 'flex' && !stP.contains(e.target) && e.target !== stBtn) closeSt(); });
stP.querySelectorAll('button[data-st]').forEach(b => b.onclick = () => { const k = b.dataset.st; try { localStorage.setItem('pv-style', k); } catch (e) {} if (k == STYLE) return closeSt(); R.setAnimationLoop(null); location.href = location.pathname + '?style=' + k + '#style=' + k; });
{ const dB = document.createElement('button'); dB.id = 'dispBtn'; dB.textContent = mobile ? '🖥▾' : '🖥 Display ▾'; dB.title = 'Display'; const dP = document.createElement('div'); dP.id = 'dispP'; dP.className = 'pvpop'; document.body.appendChild(dP);
  rfBtn.textContent = '🏠 Roof & walls'; wsBtn.textContent = '🎨 ' + THN[THEME][0] + ' ▾'; stBtn.textContent = STN[STYLE] + ' ▾'; (ROBOT_ROOM ? [rfBtn] : [rfBtn, wsBtn, stBtn]).forEach(b => { dP.appendChild(b); b.addEventListener('click', () => { dP.style.display = 'none'; dB.classList.remove('on'); }); });
  if (ROBOT_ROOM) { wsBtn.remove(); stBtn.remove(); }  // the public edition: one design, no pickers
  rbar().appendChild(dB); pvPop(dB, dP); }
addEventListener('hashchange', () => { const m = /style=(\w+)/.exec(location.hash); if (m && STN[m[1]] && m[1] != STYLE) { try { localStorage.setItem('pv-style', m[1]); } catch (e) {} location.reload(); } });
addEventListener('hashchange', () => { const m = /theme=(\w+)/.exec(location.hash); if (m && THN[m[1]] && m[1] != THEME) location.reload(); });
// loop
if (/[?&]debug\b/.test(location.search)) window.__pv = { staff, B, THREE, cam, ctl, person, sitPose, R, pr: () => R.getPixelRatio() };
const _frm = new THREE.Matrix4(), _fru = new THREE.Frustum(), _sph = new THREE.Sphere(new THREE.Vector3(), 1.2); const _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _ax = new THREE.Vector3(1, 0, 0);
function bendWorld(bn, ang) { bn.parent.getWorldQuaternion(_q2); _q.setFromAxisAngle(_ax, ang); bn.quaternion.premultiply(_q2.clone().invert().multiply(_q).multiply(_q2)); bn.updateMatrixWorld(true); }
function sitPose(mx) { const B2 = mx.bones, k = mx.sit; mx.m.position.y = mx.inf.y0 - k * Math.max(0, mx.inf.hip - .68); mx.m.updateMatrixWorld(true); _ax.set(1, 0, 0).applyQuaternion(mx.m.getWorldQuaternion(new THREE.Quaternion()));
  for (const sd of ['L', 'R']) { bendWorld(B2['UpperLeg' + sd], -Math.PI / 2 * k); bendWorld(B2['LowerLeg' + sd], Math.PI / 2 * k); bendWorld(B2['Foot' + sd], 0); bendWorld(B2['UpperArm' + sd], -.5 * k); bendWorld(B2['LowerArm' + sd], -.7 * k); } }
let prF = 0, prT = 0; const clk = new THREE.Clock(), v = new THREE.Vector3(); let fr = 0, mxAcc = 0;
// v60: tenant flagpole (logo + name) at the centre crossroads / beach centre
let FLAGT = null;
if (RS || BEACH) fetch('./api/me', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).then(me => { if (!me || !me.tenant) return;
  const tn = me.tenant.name || '', tid = me.tenant.id, cols = { palverse: ['#011953', '#0b6fe0'] }, [c1, c2] = cols[tid] || ['#264653', '#2a9d8f'];
  const url = me.tenant.logo_url || ({ palverse: './assets/logos/palverse.png' })[tid] || '';
  const [FX, FZ] = BEACH ? [-6.5, 16.5] : [3.6, 3.6], H = 8, FW = 4.2, FH = 2.6;
  const g = new THREE.Group(); g.position.set(FX, 0, FZ); g.scale.setScalar(BEACH ? .75 : 1.5); S.add(g);
  cyl(.9, 1.1, .45, '#9e9a92', 0, .22, 0, g, 7); cyl(.65, .8, .3, '#b9b4aa', 0, .6, 0, g, 7);
  cyl(.09, .12, H, '#e8e4dc', 0, H / 2 + .7, 0, g, 8); const fin = new THREE.Mesh(new THREE.IcosahedronGeometry(.22, 0), new THREE.MeshStandardMaterial({ color: '#f2c14e', metalness: .7, roughness: .3, flatShading: true })); fin.position.y = H + .85; g.add(fin);
  const mkTex = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d')); return crisp(new THREE.CanvasTexture(c)); };
  const initials = tn.split(/\s+/).map(w => w[0] || '').join('').slice(0, 2).toUpperCase();
  const drawFlag = (x, img) => { const W = 1024, Hh = 634; const gr = x.createLinearGradient(0, 0, W, Hh); gr.addColorStop(0, c1); gr.addColorStop(1, c2); x.fillStyle = gr; x.fillRect(0, 0, W, Hh);
    x.strokeStyle = '#f2c14e'; x.lineWidth = 14; x.strokeRect(18, 18, W - 36, Hh - 36);
    x.fillStyle = '#fff'; x.beginPath(); x.arc(W / 2, 250, 165, 0, 7); x.fill();
    if (img) x.drawImage(img, W / 2 - 125, 125, 250, 250); else { x.fillStyle = c1; x.font = 'bold 150px system-ui'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(initials, W / 2, 255); }
    x.fillStyle = '#fff'; x.font = 'bold 110px system-ui'; x.textAlign = 'center'; x.textBaseline = 'alphabetic'; let fs = 110; while (x.measureText(tn).width > W - 80 && fs > 40) x.font = `bold ${fs -= 6}px system-ui`; x.shadowColor = '#0006'; x.shadowBlur = 8; x.fillText(tn, W / 2, 560); };
  const fg = new THREE.PlaneGeometry(FW, FH, 24, 12); fg.translate(FW / 2, 0, 0);
  const fm = new THREE.MeshStandardMaterial({ map: mkTex(1024, 634, x => drawFlag(x)), side: THREE.DoubleSide, roughness: .85 });
  const flag = new THREE.Mesh(fg, fm); flag.position.set(.1, H + .7 - FH / 2 - .1, 0); flag.castShadow = true; g.add(flag);
  if (url) { const im = new Image(); im.crossOrigin = 'anonymous'; im.onload = () => { fm.map.dispose(); fm.map = mkTex(1024, 634, x => drawFlag(x, im)); fm.needsUpdate = true; }; im.src = url; }
  const base = fg.attributes.position.array.slice(), pa = fg.attributes.position.array;
  FLAGT = t => { for (let i = 0; i < pa.length; i += 3) { const x = base[i], y = base[i + 1], k = x / FW; pa[i + 2] = (Math.sin(x * 1.6 - t * 3.2) * .28 + Math.sin(y * 1.3 + x * .7 - t * 2.1) * .07) * k; pa[i + 1] = y - k * k * .12; } fg.attributes.position.needsUpdate = true; fg.computeVertexNormals(); g.rotation.y = Math.sin(t * .3) * .08; };
}).catch(() => {});
R.setAnimationLoop(() => { const dt = Math.min(clk.getDelta(), .05), t = clk.elapsedTime; gridDbgTick(t); if (!tickBreaks && !NAV.built && fr > 2) { navBuild(); if (localStorage.getItem('pv-griddbg') == '1') gridDbg(true); staff.forEach(o => { if (o.target) setDest(o, o.path && o.path.length ? o.path[o.path.length - 1] : o.target); }); } if (FLAGT) FLAGT(t); if (!F) { ctl.target.x = THREE.MathUtils.clamp(ctl.target.x, -45, 45); ctl.target.z = THREE.MathUtils.clamp(ctl.target.z, -35, 35); ctl.target.y = THREE.MathUtils.clamp(ctl.target.y, 0, 2); }
  const p = wg.attributes.position.array; for (let i = 0; i < p.length; i += 3) p[i + 2] = Math.sin(p[i] * .15 + t * 1.2) * .25 + Math.cos(p[i + 1] * .3 + t) * .15 * (p[i+1] > 150 ? 1 : .5); wg.attributes.position.needsUpdate = true;
  foam.material.opacity = .4 + Math.sin(t * 1.2) * .25; if (fire) { fire.scale.y = 1 + Math.sin(t * 13) * .15; fl.intensity = 7 + Math.sin(t * 17) * 1.5; }
  staff.forEach(o => { o.g.visible = match(o); o.t -= dt; o.g.position.y -= o.gyA || 0; { const gq = isGhost(o); if (o.gl !== gq) ghostLook(o, gq); }
    if (tickBreaks) { tickBreaks(o,dt,t); return; }
    if (NAV.built) { if (!NAV.occ) NAV.occ = new Int16Array(NAV.W * NAV.H); const me = o.ix || (o.ix = staff.indexOf(o) + 1), O = NAV.occ, on = o.g.visible && !isGhost(o) && !o.swim, kc = on ? navK(o.g.position.x, o.g.position.z) : -1; // v66: cell occupancy
      if (o.kc !== kc) { if (o.kc >= 0 && O[o.kc] == me) O[o.kc] = 0; o.kc = kc; } if (kc >= 0 && !O[kc]) O[kc] = me; if (o.kn >= 0 && (!o.target || o.kn == kc || !on)) { if (O[o.kn] == me && o.kn != kc) O[o.kn] = 0; o.kn = -1; } } if (o.dot.material === o.dot.material) {}
    const idle = o.b.work?.state == 'idle';
    const pat = o.patrol !== undefined, busy = o.b.work?.state == 'working';
    if ((pat ? busy : !idle) && (WS != 'room' || o.seated) && !o.target && Math.hypot(o.g.position.x - o.home.x, o.g.position.z - o.home.z) > .2) { o.mode = null; setDest(o, o.home.clone()); }
    if (pat && idle && !o.target && o.t < 0) { const L = patrolPts(); if (L.length) { const q = L[o.patrol++ % L.length]; setDest(o, q.p.clone()); o.mode = 'checking'; o.chk = q.n; o.swim = false; } }
    if (o.special == 'tent' && idle && !o.target && o.t < 0) { const a = Math.random() * 6.28, r = 1 + Math.random() * 2.5; const near = Math.random() < .35; setDest(o, near ? o.home.clone() : new THREE.Vector3(o.tent[0] + Math.cos(a) * r, 0, o.tent[1] + Math.abs(Math.sin(a)) * r)); o.mode = near ? 'desk' : 'walk'; o.swim = false; }
    if (!RS && !pat && !o.special && o.t < 0 && !o.target && idle) { const ks = Object.keys(idleSpots).concat(o.seated === false ? [] : ['desk']); const kind = ks[Math.random() * ks.length | 0]; const d = kind == 'desk' ? [o.home.x, o.home.z] : idleSpots[kind][Math.random() * idleSpots[kind].length | 0];
      setDest(o, new THREE.Vector3(d[0] + (Math.random() - .5) * .5, 0, d[1] + (Math.random() - .5) * .5)); o.mode = kind; o.swim = false; }
    if (RS && !pat && !o.special && idle && o.t < 0 && !o.target) { const r = Math.random(); let d, kind = 'walk';
      if (r < .3) d = lounge[Math.random() * lounge.length | 0], kind = 'lounge';
      else if (r < .5) d = [LX + 1 + Math.random() * 10, LZ + 4.3 + Math.random() * 2.4], kind = 'pool';
      else if (r < .65) d = [-30 + Math.random() * 60, 52 + Math.random() * 8], kind = 'sea';
      else if (r < .72) d = meets[Math.random() * meets.length | 0], kind = 'meet';
      else if (r < .82) d = o.home.toArray().filter((_, i) => i != 1), kind = 'desk';
      else d = [-40 + Math.random() * 80, -20 + Math.random() * 26];
      setDest(o, new THREE.Vector3(d[0] + (Math.random() - .5) * .8, 0, d[1] + (Math.random() - .5) * .8)); o.mode = kind; o.swim = false; }
    if (o.target && NAV.built && !isGhost(o) && !o.swim) { const lp = o.lp || (o.lp = o.g.position.clone()); const mv = Math.hypot(o.g.position.x - lp.x, o.g.position.z - lp.z); lp.copy(o.g.position); lp.y = 0;
      o.ns = mv < dt * .4 ? (o.ns || 0) + dt : 0; if (o.ns > .3 && (o.rpT || 0) < t) { o.rpT = t + .5; o.ns = 0; navReroute(o); } } // v66: active rerouting
    if (o.target) { v.subVectors(o.target, o.g.position); v.y = 0; const l = v.length();
      if (l > .15) { if (o.swim && !inWater(o.g.position.x, o.g.position.z)) o.swim = false; const sw = o.swim || ((o.mode == 'sea' || o.mode == 'pool') && inWater(o.g.position.x, o.g.position.z));
        v.normalize(); const gho = isGhost(o); let hold = false; if (NAV.built && !gho && !sw) { const me = o.ix, O = NAV.occ, kn = navK(o.target.x, o.target.z); if (kn >= 0 && kn != o.kc) { if (O[kn] && O[kn] != me) hold = true; else { if (o.kn >= 0 && o.kn != kn && O[o.kn] == me && o.kn != o.kc) O[o.kn] = 0; O[kn] = me; o.kn = kn; } } } // reserve next cell, wait if taken
        if (false) { let px = 0, pz = 0; for (const q of staff) { if (q === o || !q.g.visible || q.swim || isGhost(q)) continue; const ddx = o.g.position.x - q.g.position.x, ddz = o.g.position.z - q.g.position.z, d2 = ddx * ddx + ddz * ddz; if (d2 > .64 || d2 < 1e-6) continue;
            const w = (.64 - d2) / .64; px += ddx / Math.sqrt(d2) * w; pz += ddz / Math.sqrt(d2) * w; if (!q.target && (ddx * v.x + ddz * v.z) < -.5 * Math.sqrt(d2) && l > .8) { px += -v.z * w * (o.phase > 3 ? 1 : -1); pz += v.x * w * (o.phase > 3 ? 1 : -1); } }
          if (px || pz) { v.x += px * .9; v.z += pz * .9; v.normalize(); } }
        const ox = o.g.position.x, oz = o.g.position.z; if (!hold) o.g.position.addScaledVector(v, Math.min(l, dt * (sw ? 1.2 : 2.6)));
        if (NAV.built && !sw && !gho && navBlk(o.g.position.x, o.g.position.z) && !navBlk(ox, oz)) { o.g.position.x = ox; o.g.position.z = oz; v.subVectors(o.target, o.g.position); v.y = 0; v.normalize(); o.g.position.addScaledVector(v, Math.min(l, dt * 2.6)); if (navBlk(o.g.position.x, o.g.position.z)) { o.g.position.x = ox; o.g.position.z = oz; o.ns = (o.ns || 0) + .3; } }
        if (!hold) { const ty = Math.atan2(v.x, v.z); let dr = ty - o.g.rotation.y; dr = Math.atan2(Math.sin(dr), Math.cos(dr)); o.g.rotation.y += gho || sw ? dr : dr * Math.min(1, dt * 14); }
        o.g.position.y = sw ? (o.mode == 'pool' ? -.55 : -.95) + Math.sin(t * 3 + o.phase) * .08 : Math.abs(Math.sin(t * 10)) * .12; o.g.rotation.z = sw ? Math.sin(t * 6 + o.phase) * .25 : 0; }
      else if (o.path && o.path.length) o.target = o.path.shift();
      else { o.target = null; o.swim = (o.mode == 'pool' || o.mode == 'sea') && inWater(o.g.position.x, o.g.position.z); o.t = o.mode == 'checking' ? 3 : 8 + Math.random() * 14; if ((!idle && o.mode != 'checking') || o.mode == 'desk') o.g.rotation.y = ROBOT_ROOM ? 0 : Math.PI; } }
    else if (o.swim && !inWater(o.g.position.x, o.g.position.z)) { o.swim = false; o.g.rotation.z = 0; o.g.position.y = 0; }
    else if (o.swim) { o.g.position.y = (o.mode == 'pool' ? -.55 : -.95) + Math.sin(t * 2 + o.phase) * .1; o.g.rotation.z = Math.sin(t * 4 + o.phase) * .2; o.g.rotation.y += dt * .4; }
    else { o.g.rotation.z = 0; o.g.position.y = Math.sin(t * 2 + o.phase) * .04; }
    const mx = o.g.userData.mx; if (mx) { if (!o.swim && !(o.target && o.mode == 'pool' && o.g.position.y < -.3)) { o.g.position.y = 0; o.g.rotation.z = 0; }
      const wt = o.target ? 1 : 0; mx.w += (wt - mx.w) * Math.min(1, dt * 6); mx.walk.weight = mx.w; mx.idle.weight = 1 - mx.w; }
    const inW = inWater(o.g.position.x, o.g.position.z) && (o.swim || o.g.position.y < -.3);
    if (inW) { o.gy = 0; o.gyA = 0; } else { const gh = navH(o.g.position.x, o.g.position.z); o.gy = o.gy == null ? gh : o.gy + (gh - o.gy) * Math.min(1, dt * (gh > o.gy ? 25 : 12)); if (o.gy < gh - .08) o.gy = gh - .08; o.gyA = o.gy; o.g.position.y += o.gy; } });
  if (BLK) for (const o of staff) blkAnim(o, t, dt);
  if (REAL) { mxAcc += dt; if (fr % 2 == 0) { _frm.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse); _fru.setFromProjectionMatrix(_frm); staff.forEach(o => { if (!o.g.visible) return; _sph.center.copy(o.g.position); _sph.center.y = 1; if (!_fru.intersectsSphere(_sph)) return; const mx = o.g.userData.mx;
      const sitting = !o.target && !o.swim && o.seated !== false && Math.hypot(o.g.position.x - o.home.x, o.g.position.z - o.home.z) < .3 && (!o.mode || o.mode == 'desk');
      mx.sit += ((sitting ? 1 : 0) - mx.sit) * Math.min(1, mxAcc * 5); mx.mixer.update(mxAcc); if (mx.sit > .01) sitPose(mx); else mx.m.position.y = mx.inf.y0; }); mxAcc = 0; } }
  { const k = 2 * Math.tan(cam.fov * Math.PI / 360) / innerHeight; for (const [sp, bw, bh, maxPx] of tagSpr) { sp.getWorldPosition(v); const d = v.distanceTo(cam.position); const hh = TAGPX * d * k; sp.scale.set(bw * hh / bh, hh, 1); const op = THREE.MathUtils.clamp((d - 2.5) / 2.5, 0, 1); sp.material.opacity = op; sp.visible = op > .01; } }
  { const nw = performance.now(); prF++; if (!prT) prT = nw; else if (nw - prT > 2000) { const fps = prF * 1000 / (nw - prT); if (fps < 30 && prI < PRS.length - 1 && nw > 4000) { prI++; R.setPixelRatio(PRS[prI]); R.setSize(innerWidth, innerHeight); } prT = nw; prF = 0; } }
  const bTop = {}; { const k = 2 * Math.tan(cam.fov * Math.PI / 360) / innerHeight, sc = mobile ? .62 : .7, vv = new THREE.Vector3();
    const nowB = performance.now(); for (const u of bubbles) { const left = u.until - nowB; if (left <= 0 || u.o.g.visible === false || !match(u.o)) { u.sp.visible = false; continue; }
      u.sp.getWorldPosition(v); vv.copy(v).project(cam); if (vv.z > 1) { u.sp.visible = false; continue; } const d = v.distanceTo(cam.position);
      const pxH = u.px * sc, pxW = pxH * u.ar, hh = pxH * d * k; u.sp.scale.set(hh * u.ar, hh, 1);
      const tagPx = TAGPX; const x = (vv.x * .5 + .5) * innerWidth; let cx = .5;
      if (x - pxW / 2 < 4) cx = .5 - (4 - (x - pxW / 2)) / pxW; else if (x + pxW / 2 > innerWidth - 4) cx = .5 + (x + pxW / 2 - innerWidth + 4) / pxW;
      u.sp.center.set(cx, -(tagPx / 2 + 1) / pxH); u.sp.material.opacity = Math.min(1, left / 800); u.sp.visible = true;
      const ty = (-vv.y * .5 + .5) * innerHeight - tagPx / 2 - 1 - pxH; const id = u.o.b.id; bTop[id] = Math.min(bTop[id] ?? 1e9, ty); } }
  placePop();
  cards.forEach(({ d, b }) => { if (!b.pos3 || (WS == 'office' && mobile)) { d.style.display = 'none'; return; } v.set(b.pos3[0], WS == 'office' ? 4.8 : 5.3, b.pos3[1]).project(cam); const vis = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.1 && staff.some(o => (b.department ? o.b.department?.id == b.department.id : o.b.id == b.id) && match(o));
    d.style.display = vis ? 'block' : 'none'; d.style.left = (v.x * .5 + .5) * innerWidth + 'px'; let ty = (-v.y * .5 + .5) * innerHeight; if (bTop[b.id] != null) ty = Math.min(ty, bTop[b.id] - 4); if (vis) ty = Math.max(ty, barEl.getBoundingClientRect().bottom + d.offsetHeight + 4); d.style.top = ty + 'px'; });
  if (F) { v.subVectors(F.g.position, lastF); v.y = 0; cam.position.add(v); ctl.target.add(v); lastF.copy(F.g.position); }
  if (ROBOT_ROOM) clampRoom();
  ctl.update();
  if (ROBOT_ROOM) clampRoom();
  if (fr % 15 == 0) { rows.forEach(x => { const a = staffStatusHTML(x.o); if (x.a.dataset.statusHTML != a) { x.a.dataset.statusHTML = a; x.a.innerHTML = a; x.a.title = (x.o.b.work?.reason || '') + (x.o.b.work?.connection ? ' · Agent: ' + x.o.b.work.connection : ''); x.a.style.color = statusCol[x.o.b.status] || '#bbb'; } }); if (F) fol.firstChild.innerHTML = `<b style="color:${F.real ? F.b.color : '#aaa'}">${esc(F.label)}</b> · ${actOf(F)}`; }
  fr++; R.render(S, cam); });
}

// ---- v62: early-access admin list + first-login setup wizard ----
{ const c = document.createElement('style'); c.textContent = `#eaP{position:fixed;inset:5vh 50% auto auto;transform:translateX(50%);width:min(760px,94vw);max-height:calc(var(--vh,1vh) * 88);overflow:auto;z-index:60;background:#101820f2;color:#e8f1fa;border-radius:14px;padding:14px 16px;box-shadow:0 10px 40px #0009;font:14px system-ui}
#eaP .m{display:flex;align-items:center;gap:8px}#eaP .m b{flex:1}#eaP .rq{border-top:1px solid #ffffff22;padding:10px 0}#eaP .rq small{opacity:.75}#eaP button,#eaP a.bt{background:#ffffff1a;color:#fff;border:1px solid #ffffff33;border-radius:8px;padding:6px 10px;cursor:pointer;text-decoration:none;font-size:13px}#eaP .ok{background:var(--pv-accent)}#eaP .no{background:#c0392b}#eaP pre{white-space:pre-wrap;background:#0006;padding:10px;border-radius:8px;font:12px/1.5 ui-monospace,Menlo,monospace}
.st{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#ffffff22}.st.pending{background:#e9a23b}.st.approved{background:var(--pv-accent)}.st.rejected{background:#7f8c8d}
`; document.head.appendChild(c); }
function pvEarly() { let P = document.getElementById('eaP'); if (!P) { P = document.createElement('div'); P.id = 'eaP'; document.body.appendChild(P); } P.style.display = 'block';
  const draw = async (note) => { P.innerHTML = `<div class="m"><b>📝 Early access requests</b><button data-x>✕</button></div>${note || ''}<div data-l><small>Loading…</small></div>`;
    try { const j = await iapi('GET', './api/admin/signups'); P.querySelector('[data-l]').innerHTML = j.requests.length ? j.requests.map(r => `<div class="rq"><div class="m"><b>${esc(r.company)}</b><span class="st ${esc(r.status)}">${esc(r.status)}</span></div>
      <small>${esc(r.email)}${r.name ? ' · ' + esc(r.name) : ''}${r.team_size ? ' · team ' + esc(r.team_size) : ''} · ${new Date(r.created).toLocaleString()}</small>${r.use ? `<div>“${esc(r.use)}”</div>` : ''}
      ${r.status == 'pending' ? `<div class="m" style="margin-top:6px"><button class="ok" data-ok="${r.id}">Approve</button><button class="no" data-no="${r.id}">Reject</button></div>` : r.tenant_id ? `<small>workspace <b>${esc(r.tenant_id)}</b></small> ${r.email_out ? `<button data-em="${r.id}">✉️ Confirmation email</button>` : ''}` : ''}</div>`).join('') : '<small>No requests yet.</small>';
      P._rq = j.requests; } catch (er) { P.querySelector('[data-l]').textContent = er.message; } };
  const mailBox = m => { const mt = `mailto:${encodeURIComponent(m.to)}?subject=${encodeURIComponent(m.subject)}&body=${encodeURIComponent(m.body)}`;
    return `<div class="rq"><b>✉️ Confirmation email (not sent: manual mode)</b><br><small>To: ${esc(m.to)}</small><br><small>Subject: ${esc(m.subject)}</small><pre>${esc(m.body)}</pre><div class="m"><button data-cp>📋 Copy</button><a class="bt" href="${mt}">✉️ Open in mail app</a></div></div>`; };
  P.onclick = async e => { const t = e.target.closest('button,a'); if (!t) return;
    if (t.dataset.x != null) { P.style.display = 'none'; return; }
    if (t.dataset.cp != null) { const m = P._mail; try { await navigator.clipboard.writeText(`To: ${m.to}\nSubject: ${m.subject}\n\n${m.body}`); t.textContent = '✅ Copied'; } catch (er) { alert('Copy failed'); } return; }
    if (t.dataset.em != null) { const r = P._rq.find(x => x.id == t.dataset.em); P._mail = r.email_out; return draw(mailBox(r.email_out)); }
    if (t.dataset.no != null) { if (!confirm('Reject this request?')) return; t.disabled = true; try { await iapi('POST', `./api/admin/signups/${t.dataset.no}/reject`); } catch (er) { alert(er.message); } return draw(); }
    if (t.dataset.ok != null) { t.disabled = true; try { const j = await iapi('POST', `./api/admin/signups/${t.dataset.ok}/approve`); P._mail = j.email; return draw(`<div class="rq">✅ Workspace <b>${esc(j.tenant)}</b> created.</div>` + mailBox(j.email)); } catch (er) { alert(er.message); return draw(); } } };
  draw(); }
// v44: tenant switcher + members panel
(() => {
  const st = document.createElement('style'); st.textContent = `#tnw{display:none}
#tnw select,#tnw button{-webkit-appearance:none;appearance:none;background:rgba(1,25,83,.9);color:#eef;border:1px solid #fff4;border-radius:8px;padding:5px 8px;font-size:12px;cursor:pointer}
#mp{position:fixed;top:var(--hb,60px);right:10px;z-index:61;width:min(320px,92vw);max-height:70vh;overflow:auto;background:rgba(1,25,83,.97);color:#eef;border:1px solid #fff3;border-radius:10px;padding:10px;font:13px system-ui;display:none}
#mp .m{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 0;border-bottom:1px solid #fff1}#mp small{color:#aab}#mp input{flex:1;background:var(--pv-panel);color:#eef;border:1px solid #fff4;border-radius:6px;padding:5px}
#mp button{background:var(--pv-accent);color:#fff;border:0;border-radius:6px;padding:5px 8px;cursor:pointer}#mp button.no{background:#9d2a2a}` + membersCSS; document.head.appendChild(st);
  const w = document.createElement('div'); w.id = 'tnw'; document.body.appendChild(w);
  const mp = document.createElement('div'); mp.id = 'mp'; document.body.appendChild(mp);
  let ME = null;
  const renderMP = async () => { mp.innerHTML = BK('adm') + '<small>Loading…</small>'; let j; try { j = await iapi('GET', './api/members'); } catch (e) { mp.innerHTML = esc(e.message); return; }
    const own = ME.tenant.role == 'owner';
    mp.innerHTML = BK('adm') + renderMembers({ tenantName: ME.tenant.name, members: j.members, own }); };
  mp.addEventListener('click', async e => { const t = e.target;
    if (t.dataset.mx != null) { mp.style.display = 'none'; return; }
    if (t.dataset.inv != null) { const em = mp.querySelector('[data-em]').value.trim(); if (!em) return; let r = null; try { r = await iapi('POST', './api/members', { email: em }); } catch (er) { alert(er.message); } await renderMP(); if (r && r.invite_link) { const box = document.createElement('div'); box.className = 'note'; box.style.cssText = 'margin:8px 0;padding:8px;border-radius:8px;background:#0b1020;word-break:break-all'; box.innerHTML = `Send ${esc(em)} this link to set their password (one use, 7 days):<br><code>${esc(r.invite_link)}</code> <button data-cplink>Copy</button>`; box.querySelector('[data-cplink]').onclick = ev => { ev.stopPropagation(); navigator.clipboard.writeText(r.invite_link).then(() => { ev.target.textContent = '✅ Copied'; }).catch(() => {}); }; mp.prepend(box); } return; }
    if (t.dataset.rm) { if (!confirm('Remove ' + t.dataset.rm + '?')) return; try { await iapi('DELETE', './api/members/' + encodeURIComponent(t.dataset.rm)); } catch (er) { alert(er.message); } return renderMP(); } });
  iapi('GET', './api/me').then(me => { ME = me; window.PV_TID = me.tenant && me.tenant.id; window.PV_EDITION = me.edition; window.PV_ME = me; window.__pvHiredSync && window.__pvHiredSync(); initAgentStatus(me); initDepartments(me); try { initTopMenu(me); } catch (er) { console.error('topmenu', er); } window.__pvSplashOk && window.__pvSplashOk('menu');
    const own = me.tenant && me.tenant.role == 'owner', multi = me.tenants.length > 1;
    w.className = 'pvpop'; w.id = 'admP'; w.style.display = 'none';
    w.innerHTML = `<small>Workspace</small>` + (multi ? `<div class="tdd"><button class="tcur" data-tdd title="Switch workspace"><span>${esc(me.tenant.name)}</span></button><div class="tl">${me.tenants.map(t => `<button data-tn="${esc(t.id)}" class="${t.id == me.tenant.id ? 'on' : ''}">${esc(t.name)}</button>`).join('')}</div></div>` : `<button disabled>${esc(me.tenant.name)}</button>`) + (own ? `<button data-mb title="${esc(me.email)}">👥 Members</button><button data-mk>🛒 Marketplace <small>preview</small></button>` : '') + (own || (me.tenant && me.tenant.role == 'admin') || me.platform_owner ? `<button data-swo>🧠 Channels &amp; brains</button>` : '') + (own || (me.tenant && me.tenant.role == 'admin') || me.platform_owner ? `<button data-vlt>🗄️ Vault</button><button data-sbo>🌐 Website Builder</button><button data-ins>🔎 Customer Insights</button><button data-vmo>🎬 Video Maker <small>mock</small></button><button data-tro>📝 Video Transcriber</button>` : '') + (!(own || me.tenant?.role == 'admin' || me.platform_owner) ? '<button data-ins>🔎 Customer Insights</button>' : '') + (me.platform_owner ? `<button data-ea>📝 Early access</button><button data-rag>🖥 Remote Agents</button>` : '') + (own || (me.tenant && me.tenant.role == 'admin') || me.platform_owner ? `<button data-gd>🧭 Debug: walk grid <b>${localStorage.getItem('pv-griddbg') == '1' ? 'ON' : 'OFF'}</b></button>` : '') + `<small>Account</small><button data-bil>💳 Billing &amp; Plans</button><button disabled title="Signed in as">${esc(me.email || 'Signed in')}</button><button data-sw>🔄 Switch account / Log in again</button><button data-lo>🚪 Log out</button>`;
    const aB = document.createElement('button'); aB.id = 'admBtn'; aB.textContent = innerWidth < 700 ? '⚙️▾' : '⚙️ Settings ▾'; aB.title = 'Settings · ' + me.tenant.name; rbar().appendChild(aB); const closeA = pvPop(aB, w);
    w.addEventListener('click', async e => { const t = e.target.closest('button'); if (!t) return; if (t.dataset.gd != null) { const on = localStorage.getItem('pv-griddbg') != '1'; window.__pvGridDbg && window.__pvGridDbg(on); t.querySelector('b').textContent = on ? 'ON' : 'OFF'; return; }
      if (t.dataset.lo != null || t.dataset.sw != null) { e.stopPropagation(); try { localStorage.removeItem('pv-follow'); sessionStorage.clear(); } catch (er) {} location.href = '/api/logout' + (t.dataset.sw != null ? '?switch=1' : ''); return; }
      if (t.dataset.swo != null) { e.stopPropagation(); closeA(); return openWiring(); }
      if (t.dataset.rag != null) { e.stopPropagation(); closeA(); return openRemoteAgents(); }
      if (t.dataset.ea != null) { e.stopPropagation(); closeA(); return pvEarly(); }
      if (t.dataset.tdd != null) { e.stopPropagation(); t.parentElement.classList.toggle('open'); return; }
      if (t.dataset.tn == null) return; e.stopPropagation(); if (t.dataset.tn == me.tenant.id) { t.closest('.tdd').classList.remove('open'); return; }
      try { await iapi('POST', './api/tenant', { tenant: t.dataset.tn }); location.reload(); } catch (er) { alert(er.message); } });
    initOnboarding(me);  // Getting started checklist (owner/admin): connect an AI, say hello
    if (own) w.querySelector('[data-mb]').onclick = e => { e.stopPropagation(); closeA(); const o = mp.style.display != 'block'; mp.style.display = o ? 'block' : 'none'; if (o) renderMP(); };
  }).catch(() => {});
})();
// v46: owner-only Connect agent panel + add staff
(() => {
  const st = document.createElement('style'); st.textContent = `#cnp{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:70;width:min(420px,94vw);max-height:84vh;overflow:auto;background:rgba(1,25,83,.98);color:#eef;border:1px solid #fff3;border-radius:12px;padding:12px;font:13px system-ui;display:none;box-shadow:0 10px 40px #0008}
#cnp h3{margin:0 0 6px;display:flex;justify-content:space-between;align-items:center;font-size:15px}#cnp .sec{border-top:1px solid #fff2;margin-top:10px;padding-top:8px}#cnp code{background:var(--pv-panel);padding:4px 6px;border-radius:6px;font-size:12px;word-break:break-all;display:inline-block;max-width:100%}
#cnp button,[data-cn]{background:var(--pv-accent);color:#fff;border:0;border-radius:6px;padding:6px 9px;cursor:pointer;font-size:12px;margin:3px 3px 0 0}#cnp button.no{background:#9d2a2a}#cnp button.gh{background:var(--pv-muted)}
#cnp input,#cnp select{background:var(--pv-panel);color:#eef;border:1px solid #fff4;border-radius:6px;padding:6px;font-size:12px;margin:3px 0;box-sizing:border-box;width:100%}#cnp small{color:#aab}#cnp .iv{display:flex;justify-content:space-between;align-items:center;padding:4px 0;border-bottom:1px solid #fff1}
#sp .r [data-cn]{padding:2px 6px;margin:0 0 0 6px;font-size:11px}`; document.head.appendChild(st);
  const P = document.createElement('div'); P.id = 'cnp'; document.body.appendChild(P);
  const mask = k => k ? k.slice(0, 4) + '•'.repeat(12) + k.slice(-4) : '(no key yet)';
  let cur = null;
  const loadInv = async bid => { const el = P.querySelector('[data-ivl]'); if (!el) return; try { const j = await iapi('GET', './api/admin/invites?bot=' + encodeURIComponent(bid));
      el.innerHTML = j.invites.length ? j.invites.map(x => `<div class="iv"><span>${esc(x.email)}<br><small>expires ${new Date(x.expires).toLocaleDateString('en-GB', { timeZone: 'Asia/Saigon', day: '2-digit', month: 'short' })}</small></span><button class="no" data-rv="${esc(x.id)}">Revoke</button></div>`).join('') : '<small>No pending invites</small>'; } catch (e) { el.textContent = e.message; } };
  const render = () => { const { b, d, show } = cur;
    P.innerHTML = `<h3><span>🔌 Connect agent · ${esc(b.name)}</span><button class="gh" data-cx>✕</button></h3>
      <small>bot id <b>${esc(b.id)}</b> · workspace <b>${esc(d.tenant)}</b> · ${b.status == 'inactive' ? 'inactive · no agent' : 'connected'}</small>
      <div class="sec"><b>Key</b><br><code>${esc(show ? d.key || '(no key yet)' : mask(d.key))}</code><br>
        ${d.key ? `<button class="gh" data-rvl>${show ? 'Hide' : 'Reveal'}</button><button data-cp>📋 Copy setup</button>` : ''}<button class="no" data-rg>${d.key ? 'Regenerate key' : 'Create key'}</button>
        <br><small>Copy setup gives a ready-to-paste instruction block (with the key) for the agent.</small><span data-msg style="margin-left:6px;color:#7bd389"></span></div>
      <div class="sec"><b>Invite by email</b><br><input data-em type="email" placeholder="person@example.com"><button data-iv>✉️ Create invite + open email draft</button><br><small>One-time link, valid 7 days. They sign in with Google using that email to see the setup once. No key goes in the email.</small>
        <div data-ivl style="margin-top:6px"><small>Loading…</small></div></div>`;
    loadInv(b.id); };
  window.openConnect = async bid => { const b = (window.PV_BOTS || []).find(x => x.id == bid) || { id: bid, name: bid }; P.style.display = 'block'; P.innerHTML = '<small>Loading…</small>';
    try { const d = await iapi('GET', `./api/admin/bots/${encodeURIComponent(bid)}/key`); cur = { b, d, show: false }; render(); } catch (e) { P.innerHTML = '<button data-cx>✕</button> ' + esc(e.message); } };
  const msg = t => { const m = P.querySelector('[data-msg]'); if (m) m.textContent = t; };
  P.addEventListener('click', async e => { const t = e.target; if (t.dataset.cx != null) { P.style.display = 'none'; cur = null; return; } if (!cur) return;
    if (t.dataset.rvl != null) { cur.show = !cur.show; return render(); }
    if (t.dataset.cp != null) { try { await navigator.clipboard.writeText(cur.d.setup); msg('Copied'); } catch (er) { prompt('Copy the setup:', cur.d.setup); } return; }
    if (t.dataset.rg != null) { if (cur.d.key && !confirm('Regenerate the key for ' + cur.b.name + '? The old key stops working immediately.')) return; try { cur.d = await iapi('POST', `./api/admin/bots/${encodeURIComponent(cur.b.id)}/key`); cur.show = false; render(); msg('New key created'); } catch (er) { alert(er.message); } return; }
    if (t.dataset.iv != null) { const em = P.querySelector('[data-em]').value.trim(); if (!em) return; try { const j = await iapi('POST', './api/admin/invites', { bot: cur.b.id, email: em });
        const sub = `Connect your agent to Palverse (${cur.b.name})`, body = `Hi,\n\nYou're invited to connect an agent as "${cur.b.name}" on Palverse.\n\nOpen this one-time link and sign in with Google using ${em}:\n${j.link}\n\nIt shows the setup instructions once and expires in 7 days.\n\nThanks`;
        location.href = `mailto:${encodeURIComponent(em)}?subject=${encodeURIComponent(sub)}&body=${encodeURIComponent(body)}`; loadInv(cur.b.id); } catch (er) { alert(er.message); } return; }
    if (t.dataset.rv) { if (!confirm('Revoke this invite?')) return; try { await iapi('DELETE', './api/admin/invites/' + t.dataset.rv); } catch (er) { alert(er.message); } return loadInv(cur.b.id); } });
  document.addEventListener('click', e => { const c = e.target.closest('[data-cn]'); if (!c || P.contains(c)) return; e.preventDefault(); e.stopPropagation(); window.openConnect(c.dataset.cn); }, true);
  // v238: bot add / rename / key / delete left the Members popup with the Bots section. Connect stays on unconnected staff rows for the platform owner.
  const waitRows = () => new Promise(res => { const t = setInterval(() => { if (window.PV_ROWS) { clearInterval(t); res(window.PV_ROWS); } }, 300); });
  iapi('GET', './api/me').then(async me => { if (!me.platform_owner) return; window.PV_OWNER = true; const rows = await waitRows();
    rows.forEach(({ r, o }) => { if (o.b.connected === true) return; const b = document.createElement('button'); b.dataset.cn = o.b.id; b.textContent = '🔌'; b.title = 'Connect agent'; r.firstChild.appendChild(b); }); }).catch(() => {});
})();

// ===== Live feed and Chat top-menu popups =====
(() => { const feed = document.getElementById('feed'); if (!feed) return; const h3 = feed.querySelector('h3'), items = document.getElementById('items');
  const chatp = document.createElement('div'); chatp.id = 'chatp'; chatp.className = 'pvpop'; chatp.innerHTML = '<h3>💬 Chat <span data-pclose title="Close">✕</span></h3><small class="pvdesc">Team chat — @mention an agent to assign work.</small>'; document.body.appendChild(chatp);  // v220: one-line description
  const box = document.createElement('div'); box.id = 'chatbox'; box.innerHTML = '<div id="chato"></div><div id="chatl"></div><div id="chatf"></div>'; chatp.appendChild(box);
  const CH = { msgs: [], mine: [], bots: {}, online: [], since: 0, me: '' }; let view = '';
  // v152: Live feed and Chat are two top-bar icons (next to Issues), each with its own popup in the Issues popup style
  feed.classList.add('pvpop'); h3.removeAttribute('onclick'); h3.innerHTML = '📡 Live feed <span data-pclose title="Close">✕</span>';
  const POPS = { feed, chat: chatp }, UN = { feed: 0, chat: 0 };
  const badge = () => { for (const k in UN) { const c = document.getElementById(k + 'Chip'); if (!c) continue; const d = c.querySelector('.ibd'); d.textContent = UN[k] > 99 ? '99+' : UN[k]; d.style.display = UN[k] ? 'block' : 'none'; const label = (k == 'feed' ? 'Live feed' : 'Chat') + (UN[k] ? ` · ${UN[k]} unread` : ''); c.title = label; c.dataset.tip = label; c.setAttribute('aria-label', label); } };
  const openPop = k => { for (const x in POPS) { POPS[x].style.display = x == k ? 'flex' : 'none'; document.getElementById(x + 'Chip')?.setAttribute('aria-expanded', String(x == k)); } ip.style.display = 'none'; view = k; UN[k] = 0; badge(); positionMenuPopup(POPS[k], k + 'Chip');
    if (k == 'chat') { render(); const l = box.querySelector('#chatl'); l.scrollTop = l.scrollHeight; } };
  const closePops = () => { for (const x in POPS) { POPS[x].style.display = 'none'; document.getElementById(x + 'Chip')?.setAttribute('aria-expanded', 'false'); } view = ''; };
  addEventListener('keydown', e => { if (e.key == 'Escape') closePops(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && view) { UN[view] = 0; badge(); } });
  window.__pvFeedNew = () => { if (view != 'feed' || document.hidden) { UN.feed++; badge(); } };
  for (const el of Object.values(POPS)) el.addEventListener('click', e => { if (e.target.closest('[data-pclose]')) { e.stopPropagation(); closePops(); } });
  document.addEventListener('pointerdown', e => { if (view && !e.target.closest('#feed,#chatp,#feedChip,#chatChip,#lbx')) closePops(); });
  const FV_ICON = { feed: '<circle cx="12" cy="12" r="2"/><path d="M16.2 7.8a6 6 0 0 1 0 8.4M7.8 16.2a6 6 0 0 1 0-8.4M19 5a10 10 0 0 1 0 14M5 19A10 10 0 0 1 5 5"/>',
    chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>' };
  const addChips = () => { const ic = document.getElementById('issChip'); if (!ic || document.getElementById('feedChip')) return;
    for (const [k, t] of [['feed', 'Live feed'], ['chat', 'Chat']]) { const c = document.createElement('span'); c.id = k + 'Chip'; c.className = 'chip mchip pvfc'; c.tabIndex = 0; c.title = t; c.dataset.tip = t; c.setAttribute('aria-label', t); c.setAttribute('role', 'button'); c.setAttribute('aria-controls', POPS[k].id); c.setAttribute('aria-expanded', String(view == k));
      c.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${FV_ICON[k]}</svg><i class="ibd"></i>`;
      c.onclick = e => { e.stopPropagation(); view == k ? closePops() : openPop(k); c.blur(); }; c.onkeydown = e => { if (e.key == 'Enter' || e.key == ' ') { e.preventDefault(); c.click(); } }; ic.before(c); }
    badge(); };
  addChips(); new MutationObserver(addChips).observe(document.querySelector('.bar') || document.body, { childList: true, subtree: true });
  { const c = document.createElement('style'); c.textContent = '#feed.pvpop,#chatp{position:fixed!important;left:10px!important;right:auto!important;top:var(--hb,60px)!important;bottom:auto!important;z-index:7;width:min(420px,calc(100vw - 20px))!important;height:min(520px,calc(100vh - var(--hb,60px) - 20px))!important;min-height:0!important;max-height:none!important;background:rgba(1,25,83,.95);color:#eef;border:1px solid #fff3;border-radius:10px;padding:10px;font:13px system-ui;display:none;flex-direction:column;overflow:hidden;box-sizing:border-box}'
    + '.pvpop>h3{display:flex;align-items:center;gap:6px;margin:0 0 8px;font-size:15px;cursor:default}.pvpop [data-pclose]{margin-left:auto;cursor:pointer;padding:0 6px;font-size:16px;color:#cde}#feed.pvpop #items{flex:1;min-height:0;overflow:auto}'
    + '#chatp #chatbox{flex:1;min-height:0;display:flex!important;flex-direction:column}#chatp #chatl{flex:1;min-height:0!important;max-height:none!important;overflow:auto}'
    + '.pvfc{cursor:pointer;position:relative}.pvfc .ibd{position:absolute;top:-6px;right:-6px;min-width:16px;height:16px;padding:0 4px;box-sizing:border-box;border-radius:8px;background:#e5383b;color:#fff;font:700 10px/16px system-ui;text-align:center;font-style:normal;display:none;box-shadow:0 0 0 2px #0a192d;pointer-events:none}'; document.head.appendChild(c); }
  const hm = t => { const d = new Date(t); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
  // v220: chat-app look: your messages in a bubble on the right; agents and teammates on the left with an avatar, name, time (agents get Copy)
  const meE = () => (((document.getElementById('pvm') || {})._me) || {}).email, ini = t => esc((String(t || '?').trim()[0] || '?').toUpperCase());
  const ctext = m => esc(m.text).replace(/(^|\s)@([\w-]+)/g, '$1<b class="men">@$2</b>') + (m.files && m.files.length ? `<div class="cfl">${m.files.map(x => `<button class="cfc" data-cfi="${esc(x.id)}" data-cfs="${+x.issue}" data-cfn="${esc(x.name)}" title="Preview ${esc(x.name)}">📄 ${esc(x.name)}</button>`).join('')}</div>` : '') + (m.assigned || []).map(x => `<a class="asg" href="#" data-aiss="${+x.issue_id}">📌 Assigned to ${esc((CH.bots[x.bot] || {}).name || x.bot)} · #${+x.issue_id} (${x.status == 'approved' ? 'Approved' : 'Pending'})</a>`).join('');
  const render = () => { const l = box.querySelector('#chatl'), atEnd = l.scrollTop + l.clientHeight >= l.scrollHeight - 30;
    l.innerHTML = CH.msgs.length ? CH.msgs.map(m => { if (m.user && m.user == meE()) return `<div class="cm me pvlk"><div class="cbub">${ctext(m)}</div><i class="ct">${hm(m.ts)}</i></div>`;
      const b = CH.bots[m.bot] || {}, nm = m.user ? (m.name || m.user.split('@')[0]) : (b.name || m.bot), col = m.user ? '#ffd27f' : (b.color || '#9cf');
      return `<div class="cm pvlk"><span class="cav2" style="background:${esc(col)}">${ini(nm)}</span><div class="cbody"><div class="cn"><b${m.user ? ` title="${esc(m.user)}"` : ''}>${esc(nm)}</b> <i class="ct">${hm(m.ts)}</i></div><div class="ctx">${ctext(m)}</div>${m.user ? '' : `<button class="ccp" data-ccp="${+m.id}">⧉ Copy</button>`}</div></div>`; }).join('') : '<div class="cempty">No messages yet. Say hi to your team, or @mention an agent to give it a task.</div>'; if (atEnd) l.scrollTop = l.scrollHeight; };
  box.addEventListener('click', e => { const fc = e.target.closest('[data-cfi]'); if (fc) { e.preventDefault(); prevFile(fc.dataset.cfs, fc.dataset.cfi, fc.dataset.cfn); } });
  box.addEventListener('click', e => { const c = e.target.closest('[data-ccp]'); if (!c) return; const m = CH.msgs.find(x => x.id == +c.dataset.ccp); if (!m) return;
    (navigator.clipboard ? navigator.clipboard.writeText(m.text) : Promise.reject()).then(() => { c.textContent = '✓ Copied'; setTimeout(() => { c.textContent = '⧉ Copy'; }, 1500); }, () => {}); });
  // v148: members chat as themselves; @agent creates an Issue assigned to that agent (owner/admin: Approved, others: Pending)
  const myName = () => (window.__pvDname && window.__pvDname()) || 'Me';
  const staff = () => Object.values(CH.bots).map(b => ({ id: b.id, name: b.name || b.label || b.id, role: b.role || b.title || b.note || '' }));
  addEventListener('pv-dname', () => { form(); render(); });
  const mpick = () => { const f = box.querySelector('#chatf'), inp = f.querySelector('[data-ct]'), pk = f.querySelector('[data-mpk]'); if (!inp || !pk) return; const m = /(?:^|\s)@([\w-]*)$/.exec(inp.value.slice(0, inp.selectionStart ?? inp.value.length)); if (!m) { pk.hidden = true; return; } const q = m[1].toLowerCase(); const L = staff().filter(x => x.name.toLowerCase().startsWith(q) || x.id.toLowerCase().startsWith(q)).slice(0, 6); pk.hidden = !L.length; pk.innerHTML = L.map(x => `<button data-mpi="${esc(x.name.split(' ')[0])}"><b>${esc(x.name)}</b>${x.role ? ` <small>${esc(x.role)}</small>` : ''}</button>`).join(''); };
  box.addEventListener('input', e => { if (e.target.dataset.ct != null) mpick(); });
  box.addEventListener('click', e => { const pi = e.target.closest('[data-mpi]'); if (pi) { const inp = box.querySelector('[data-ct]'); inp.value = inp.value.replace(/@([\w-]*)$/, '@' + pi.dataset.mpi + ' '); inp.focus(); box.querySelector('[data-mpk]').hidden = true; return; } const ai = e.target.closest('[data-aiss]'); if (ai && window.__pvOpenIssue) { e.preventDefault(); closePops(); window.__pvOpenIssue(+ai.dataset.aiss); } });
  // v230: up to 5 reference files (.txt .md .html, 200KB each) go with an @staff task; the staff (e.g. the Website Builder) uses them as references
  const CF = { files: [] }, CF_RE = /\.(txt|md|html?)$/i;
  const cfl = () => { const el = box.querySelector('[data-cfl]'); if (!el) return; el.hidden = !CF.files.length; el.innerHTML = CF.files.map((f, i) => `<span class="cfc">📄 ${esc(f.name)} <button data-cfx="${i}" title="Remove ${esc(f.name)}" aria-label="Remove ${esc(f.name)}">✕</button></span>`).join(''); };
  box.addEventListener('change', e => { if (e.target.dataset.cfp == null) return; const add = [...e.target.files]; e.target.value = '';
    const bad = add.find(f => !CF_RE.test(f.name)); if (bad) return alert(`${bad.name}: only .txt, .md or .html files`);
    const big = add.find(f => f.size > 200 * 1024); if (big) return alert(`${big.name} is larger than 200KB`);
    if (CF.files.length + add.length > 5) return alert('Max 5 files per message'); CF.files.push(...add); cfl(); });
  box.addEventListener('click', e => { const x = e.target.closest('[data-cfx]'); if (x) { CF.files.splice(+x.dataset.cfx, 1); cfl(); return; } if (e.target.closest('[data-cfa]')) box.querySelector('[data-cfp]').click(); });
  const form = () => { const f = box.querySelector('#chatf'); f.innerHTML = `<div class="mpk" data-mpk hidden></div><div class="cfl cfsel" data-cfl hidden></div><div class="crow"><button data-cfa class="cfa" title="Attach reference files for an @staff task (.txt .md .html, max 5)" aria-label="Attach files">📎</button><input type="file" data-cfp multiple accept=".txt,.md,.html,.htm,text/plain,text/markdown,text/html" hidden><input data-ct maxlength="1000" placeholder="Message your team… type @ to assign an agent"><button data-cs title="Send" aria-label="Send"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></div>`; };
  const send = async () => { const f = box.querySelector('#chatf'), inp = f.querySelector('[data-ct]'), text = inp.value.trim(); if (!text) return; f.querySelector('[data-mpk]').hidden = true;
    if (CF.files.length && !/(^|\s)@[\w-]+/.test(text)) return alert('Files go with a task: @tag a staff member in your message.');
    inp.disabled = true; try { const files = await Promise.all(CF.files.map(async x => ({ name: x.name, data: await f2b(x) }))); await iapi('POST', './api/chat', { text, ...(files.length ? { files } : {}) }); inp.value = ''; CF.files = []; cfl(); } catch (er) { alert(er.message); } inp.disabled = false; inp.focus(); };
  box.addEventListener('click', e => { if (e.target.closest('[data-cs]')) send(); }); box.addEventListener('keydown', e => { if (e.key == 'Enter' && e.target.dataset.ct != null) { e.preventDefault(); send(); } });
  const load = async () => { try { const [bj, mg, cj] = await Promise.all([iapi('GET', './api/bots'), iapi('GET', './api/botmgr'), iapi('GET', './api/chat')]); CH.bots = Object.fromEntries(bj.bots.map(b => [b.id, b])); CH.mine = mg.mine || []; CH.msgs = cj.messages || []; CH.online = cj.online || []; form(); render(); online(); } catch (e) { box.querySelector('#chatf').innerHTML = '<small>Chat unavailable.</small>'; } };
  window.__pvChatReload = load; window.__pvChatMsg = m => { if (CH.msgs.some(x => x.id == m.id)) return; CH.msgs.push(m); if (CH.msgs.length > 200) CH.msgs.shift(); render(); if (view != 'chat' || document.hidden) { UN.chat++; badge(); } hooks.chat && hooks.chat(m); };
  const online = () => { window.PV_ONLINE = CH.online; (window.PV_ROWS || []).forEach(x => { const d = x.r.querySelector('.od'); if (d) d.hidden = !CH.online.includes(x.o.b.id); }); const o = box.querySelector('#chato'); o.innerHTML = CH.online.length ? '<i class="dot"></i>' + CH.online.map(id => `<b style="color:${esc((CH.bots[id] || {}).color || '#9cf')}">${esc((CH.bots[id] || {}).name || id)}</b>`).join(', ') : '<small>No one online</small>'; };
  window.__pvChatOnline = ids => { CH.online = ids || []; online(); };
  window.__pvChatDel = id => { CH.msgs = CH.msgs.filter(x => x.id != id); render(); };
  { const c = document.createElement('style'); c.textContent = '#chatf .cav{width:18px;height:18px;border-radius:50%;background:#2b7cff;color:#fff;display:inline-grid;place-items:center;font:700 11px system-ui;margin-right:4px}#chatf .mk,#chatl .mk{background:#ffb02033;color:#ffcf70;border-radius:6px;padding:0 5px;font-size:10px;margin-left:6px}#chatf .mpk{display:flex;flex-direction:column;gap:2px;background:#0b1530;border:1px solid #fff3;border-radius:8px;padding:4px;margin:4px 0;max-height:150px;overflow:auto}#chatf .mpk[hidden]{display:none}#chatf .mpk button{text-align:left;background:none;border:0;color:#eef;padding:6px 8px;border-radius:6px;cursor:pointer;font:13px system-ui}#chatf .mpk button:hover{background:#ffffff14}#chatf .mpk small{color:#9ab}#chatl .cfl,#chatf .cfl{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}#chatf .cfl[hidden]{display:none}#chatf .cfsel{margin:0 0 4px}.cfl .cfc{display:inline-flex;align-items:center;gap:4px;background:#ffffff14;color:#dfe8ff;border:1px solid #fff3;border-radius:8px;padding:1px 6px;font:11px system-ui;cursor:pointer;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.cfl .cfc button{background:none;border:0;color:#cde;cursor:pointer;padding:0 2px;font-size:11px}#chatf .cfa{background:none;border:0;color:#cde;cursor:pointer;font-size:16px;padding:0 6px}#chatl .asg{display:inline-block;margin-top:4px;background:#2b7cff33;color:#9cd0ff;border:1px solid #2b7cff66;border-radius:10px;padding:1px 8px;font-size:11px}'
    + '#chatp{background:#121a2c!important;border-color:#ffffff1a!important;border-radius:14px!important;padding:12px!important}.pvdesc{display:block;color:#9fb0cc;font-size:12px;margin:-4px 0 8px}#chato{font-size:11px;color:#9fb0cc;margin-bottom:4px}'
    + '#chatl .cm{display:flex;gap:10px;margin:12px 2px;align-items:flex-start;font-size:13.5px}#chatl .cm.me{flex-direction:column;align-items:flex-end;gap:3px}'
    + '#chatl .cbub{background:#26314b;color:#eef;padding:9px 13px;border-radius:14px;max-width:82%;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere}'
    + '#chatl .cav2{flex:none;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font:700 12px system-ui;color:#0b1220}#chatl .cbody{min-width:0;flex:1}'
    + '#chatl .cn{font-size:12px;color:#9fb0cc;margin-bottom:3px}#chatl .cn b{color:#dfe7f5}#chatl .ctx{line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;color:#e8edf7}'
    + '#chatl .ct{font-style:normal;font-size:10px;color:#7d8aa5}#chatl .ccp{margin-top:6px;background:#ffffff12;border:0;color:#c9d3e6;border-radius:6px;padding:3px 8px;font:12px system-ui;cursor:pointer}#chatl .ccp:hover{background:#ffffff22}'
    + '#chatl .cempty{color:#9fb0cc;text-align:center;padding:30px 12px;font-size:13px}#chatl .men{color:#8fc1ff}'
    + '#chatf .crow{background:#232d45;border-radius:999px;padding:5px 5px 5px 8px;align-items:center;gap:8px}#chatf .crow input{background:transparent!important;border:0!important;color:#eef;padding:8px 0!important;font:14px system-ui;outline:none}#chatf .crow input::placeholder{color:#8a96ad}'
    + '#chatf .crow button[data-cs]{width:34px;height:34px;border-radius:50%;background:#3b82f6;border:0;color:#fff;display:grid;place-items:center;padding:0!important;cursor:pointer}#chatf .crow button[data-cs]:hover{background:#2f6fe0}'; document.head.appendChild(c); }
  load(); })();
// v222: one popup colour theme (the chat's slate): theme variables are redefined inside every popup, so panels, inputs and cards follow;
// popups with their own navy/white background get the slate background, a soft border and round corners. Added last so it wins.
{
  const PLUS = ['', ''];
  const P = PLUS[0] + '#trp,#rap,#swp,#pvm,#ip,#feed,#chatp,#mk,#sbp,#insp,#vmp,#bilp,#usgp,#vlt,#pvup,#mp,#eaP,#pfP,#depP,#dpop,#cnp,#chp,#mlp,#mcP,#pvkmPop,#pop,#dispP,#wsP,#stP,#sp,#rf,#wzO';
  const B = PLUS[1] + '#trp .window,#rap .window,#swp .window,#pvm .w,#ip,#feed.pvpop,#chatp,#mk>.w,#sbp>.w,#insp>.w,#vmp>.w,#vlt>.w,#chp>.w,#mlp>.w,#mcP>.w,#pvup .b,#mp,#dpop,#cnp,#pop,#pvkmPop,#wsP,#eaP .m,#rf';
  const c = document.createElement('style'); c.id = 'pvtheme';
  c.textContent = `:is(${P}){--pv-bg:#121a2c;--pv-bg2:#121a2c;--pv-panel:#232d45;--pv-panel2:#1a2337;--pv-muted:#2b3650;--pv-sub:#9fb0cc}`
    + `:is(${B}){background:#121a2c!important;border:1px solid #ffffff1a!important;border-radius:14px!important;box-shadow:0 12px 40px #0009}`
    + '#ip .hd,#pvm .pbar,.sgd>div{background:#121a2c!important}.sgd>div{border-color:#ffffff1a!important}'
    + '#pop,#pvkmPop{color:#e8edf7!important}#pop [style*="color:#123"]{color:#e8edf7!important}#pvkmPop small,#pvkmPop .ds{color:#9fb0cc!important}#depP option{background:#121a2c}';
  const add = () => document.head.appendChild(c); add(); addEventListener('load', add); }  // re-append after the panels inject their own styles
// v73: auto-reload open tabs when a new office.js version is deployed (so stale tabs never keep old styles)
{ const myV = (new URL(import.meta.url).searchParams.get('v')) || ''; const chk = async () => { if (document.hidden) return; try { const t = await (await fetch('./?vchk=' + Date.now(), { cache: 'no-store', credentials: 'same-origin' })).text(); const m = t.match(/office\.js\?v=(\d+)/); if (m && myV && m[1] != myV) location.reload(); } catch (e) {} }; setInterval(chk, 60000); document.addEventListener('visibilitychange', () => { if (!document.hidden) chk(); }); }

// v75: admins close an issue from any status
document.addEventListener('click', async e => { const t = e.target.closest('[data-fcl]'); if (!t) return; e.stopPropagation(); const id = t.dataset.fcl; if (!confirm(`Close issue #${id} now, whatever its status?`)) return; t.disabled = true; try { await iapi('POST', `./api/issues/${id}/close`, { force: true }); } catch (er) { alert(er.message); } loadIssues(); }, true);

