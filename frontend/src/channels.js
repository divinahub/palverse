// v123: real Zalo (palverse-zalo). v116: real Telegram personal-account reader (palverse-tg). v115 was the mock. v112: + link with phone number (pairing code). v111: per-staff Channels — real WhatsApp reader (palverse-wa, read-only). v110 was the mock. See docs/channels.md.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = (m, u, b) => fetch(u, { method: m, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  .then(async r => { const j = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(j.error || 'HTTP ' + r.status), { status: r.status }); return j; });
let CH = null; const STAFF = {};
export async function loadChannels() { try { CH = await api('GET', '/api/channels'); (CH.staff || []).forEach(s => STAFF[s.staff] = s); } catch (e) { CH = null; } }
export const chBtn = b => CH && STAFF[b.id] ? `<br><button data-chopen="${esc(b.id)}" style="margin-top:6px;background:var(--pv-muted);color:#fff;border:0;border-radius:6px;padding:6px 9px;cursor:pointer">📡 Channels</button>` : '';
const css = `#chp{position:fixed;inset:0;z-index:85;background:#000a;color:#eef;font:14px system-ui}
#chp>.w{position:absolute;left:50%;transform:translateX(-50%);top:5%;width:min(760px,90vw);height:90%;box-sizing:border-box;padding:16px 20px;background:var(--pv-bg2);border:1px solid #fff2;border-radius:16px;box-shadow:0 12px 50px #000c;display:flex;flex-direction:column}
@media(max-width:700px){#chp>.w{width:96vw;top:calc(8px + env(safe-area-inset-top,0px));height:calc(100% - 16px - env(safe-area-inset-top,0px) - env(safe-area-inset-bottom,0px));padding:12px}}
#chp .hd{display:flex;align-items:center;gap:8px;flex:none}#chp h2{margin:0;font-size:20px;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#chp .tag{background:#7a5b00;color:#ffe08a;border-radius:6px;padding:2px 7px;font:700 11px system-ui;text-transform:uppercase;letter-spacing:.04em}
#chp .sc{flex:1;min-height:0;overflow:auto;padding:10px 2px}#chp button{background:var(--pv-panel);color:#eef;border:1px solid #fff3;border-radius:8px;padding:7px 12px;font:600 13px system-ui;cursor:pointer}#chp button:disabled{opacity:.45;cursor:default}#chp button.p{background:#2f6f4f;border-color:#2f6f4f}#chp button.d{border-color:#c55;color:#f99}
#chp .it{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:2px 10px;padding:9px 12px;border:1px solid #fff1;border-radius:10px;margin:6px 0;background:var(--pv-panel2)}#chp .it.c{cursor:pointer}#chp .it.c:hover{border-color:#5ec8f2}
#chp .it b,#chp .it span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#chp small,#chp .mu{color:#9ab}#chp .ok{color:#7bd88f}
#chp .warn{border:1px solid #c9a227;background:#2b2410;border-radius:10px;padding:12px;margin:8px 0}#chp label{display:flex;gap:8px;align-items:center;margin:10px 0}
#chp .qr{width:220px;height:220px;background:#fff;border-radius:10px;padding:8px;margin:10px 0}#chp .qr svg{width:100%;height:100%}
#chp .sw{width:40px;height:22px;border-radius:11px;background:#334;position:relative;border:0;padding:0}#chp .sw::after{content:'';position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:8px;background:#ccd;transition:.15s}#chp .sw.on{background:#2f8f5f}#chp .sw.on::after{left:21px;background:#fff}
#chp .ro{display:inline-block;background:#1f3a4a;color:#9fdcff;border-radius:6px;padding:3px 8px;font:600 12px system-ui;margin:4px 0 8px}
#chp .m{padding:8px 10px;border-radius:10px;background:var(--pv-panel2);margin:6px 0}#chp .m b{color:#9fdcff}#chp .m pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.45 system-ui;margin:4px 0 0}
#chp .cf{position:absolute;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;border-radius:16px}#chp .cf>div{background:var(--pv-panel2);border:1px solid #fff3;border-radius:12px;padding:16px;max-width:320px}`;
let root, st = {};
const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago'; };
const tm = t => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const base = () => `/api/channels/${encodeURIComponent(st.bot)}/whatsapp`;
async function refresh() { try { const j = await api('GET', `/api/channels/${encodeURIComponent(st.bot)}`); st.wa = j.channels[0]; st.tg = j.channels.find(c => c.id == 'telegram') || st.tg; st.zl = j.channels.find(c => c.id == 'zalo') || st.zl; st.fb = j.channels.find(c => c.id == 'facebook') || st.fb; } catch (e) { st.err = e.message; } }
async function loadGroups(rf) { st.groups = null; draw(); try { const j = await api('GET', base() + '/groups' + (rf ? '?refresh=1' : '')); st.groups = j.groups; st.sync = j.last_sync; } catch (e) { st.err = e.message; } draw(); }

// ---- v116: Telegram personal account (palverse-tg, Telethon user login like Telegram Web; read-only; groups + channels only) ----
const tb = () => `/api/channels/${encodeURIComponent(st.bot)}/telegram`;
const tgBad = s => /logged_out|error|expired/.test(s);
function tgPoll() { clearInterval(st.tpoll); st.tpoll = setInterval(async () => { if (!/^tg(qr|code|pw)$/.test(st.view)) return clearInterval(st.tpoll);
  const s2 = await api('GET', tb() + '/status').catch(() => null); if (!s2) return; st.tg = s2;
  if (s2.status == 'connected') { clearInterval(st.tpoll); tgGo('tgchats'); }
  else if (s2.status == 'password' && st.view != 'tgpw') { st.view = 'tgpw'; draw(); }
  else if (s2.status == 'qr' && st.view == 'tgqr' && s2.qr && s2.qr.data != st.tqr) { st.tqr = s2.qr.data; draw(); }
  else if (tgBad(s2.status)) { clearInterval(st.tpoll); st.err = s2.error || s2.health; st.view = 'list'; draw(); } }, 2500); }
async function tgGo(v) { st.view = v; st.err = ''; if (v != 'tgchats') return draw(); st.tch = null; draw();
  try { const j = await api('GET', tb() + '/chats' + (st.trf ? '?refresh=1' : '')); st.tch = j.groups; st.tsync = j.last_sync; } catch (e) { st.err = e.message; } st.trf = 0; draw(); }
function tgDraw() { const t = st.tg || {}; let h = '';
  const cancel = '<button data-tgcancel>Cancel</button>';
  if (st.view == 'tgwarn') h += `<div class="warn">⚠️ <b>${esc(CH.tg_warning || '')}</b><label><input type="checkbox" data-tgack ${st.tgack ? 'checked' : ''}> I understand</label><button class="p" data-tgqr ${st.tgack ? '' : 'disabled'}>Continue with QR</button> <button data-v="list">Cancel</button>
    <div style="margin-top:12px">Or log in with phone number:<br><input data-tph type="tel" placeholder="+84 912 345 678" style="margin:6px 0;width:180px" autocomplete="off"> <button class="p" data-tgphone ${st.tgack ? '' : 'disabled'}>Send code</button></div></div>`;
  else if (st.view == 'tgwait') h += '<div class="mu">Starting a Telegram login… (up to 15 s)</div>';
  else if (st.view == 'tgqr') h += `<div>Open Telegram on the phone → Settings → Devices → <b>Link Desktop Device</b>, then scan:</div><div class="qr">${st.tqr || ''}</div><div class="mu" style="margin-bottom:8px">The code changes every ~30 seconds; this page keeps it fresh.</div>${cancel}`;
  else if (st.view == 'tgcode') h += `<div>Enter the login code Telegram sent to the Telegram app:</div><input data-tcode inputmode="numeric" autocomplete="one-time-code" maxlength="8" style="margin:10px 0;width:140px;font:600 20px monospace;letter-spacing:3px"><div><button class="p" data-tgcode>Log in</button> ${cancel}</div>`;
  else if (st.view == 'tgpw') h += `<div>This account has a 2FA cloud password. Enter it once — Palverse never stores it:</div><input data-tpw type="password" autocomplete="off" style="margin:10px 0;width:220px"><div><button class="p" data-tgpw>Log in</button> ${cancel}</div>`;
  else if (st.view == 'tgchats') h += `<div class="mu">Telegram · <span class="ok">connected · ${esc(t.phone || '')}</span>${st.tsync ? ' · synced ' + ago(st.tsync) : ''} · <a href="#" data-tgref style="color:#5ec8f2">↻</a> · <a href="#" data-v="list" style="color:#5ec8f2">all channels</a></div>`
    + (st.tch == null ? '<div class="mu">Loading groups and channels…</div>' : st.tch.length ? '' : '<div class="mu">No groups or channels yet — press ↻ in a minute.</div>')
    + (st.tch || []).map(g => `<div class="it ${g.following ? 'c' : ''}" ${g.following ? `data-tgg="${esc(g.id)}"` : ''}><span><b>${g.kind == 'channel' ? '📢' : '👥'} ${esc(g.name)}</b><br><small>${g.kind}${g.members ? ' · ' + g.members.toLocaleString() + (g.kind == 'channel' ? ' subscribers' : ' members') : ''}${g.last_at ? ' · last message ' + ago(g.last_at) : ''}${g.following ? ' · tap to read' : ''}</small></span><button class="sw ${g.following ? 'on' : ''}" data-tgf="${esc(g.id)}" title="Follow"></button></div>`).join('')
    + '<div class="mu" style="margin-top:8px">Private chats are never read. Only new messages in followed chats are saved.</div><div style="margin-top:16px"><button class="d" data-tgdisc>Disconnect Telegram</button></div>';
  else if (st.view == 'tgmsgs') { const m = st.tmsgs; h += `<div><a href="#" data-tgback style="color:#5ec8f2">‹ Chats</a></div>` + (m ? `<h3 style="margin:8px 0 2px;font-size:16px">${esc(m.group.name)}</h3><span class="ro">👁 Reading only — Palverse never sends on Telegram</span>` + (m.messages.length ? m.messages.map(x => `<div class="m"><b>${esc(x.sender || '—')}</b> <small>${tm(x.ts)}${x.media ? ' · ' + esc(x.media) : ''}</small><pre class="cl5">${esc(x.text)}</pre></div>`).join('') : '<div class="mu">No messages since you followed this chat.</div>') : '<div class="mu">Loading…</div>'); }
  if (st.cf == 'tg') h += '<div class="cf"><div>Disconnect Telegram? This logs Palverse out on Telegram and deletes the saved login.<div style="margin-top:12px"><button class="d" data-tgdiscok>Disconnect</button> <button data-cfx>Keep</button></div></div></div>';
  return h; }
// ---- v123: Zalo personal account (palverse-zalo, zca-js: QR login like Zalo Web; read-only; groups only) ----
const ZB = '<span style="background:#0068ff;color:#fff;border-radius:6px;padding:1px 7px;font:700 11px system-ui">Zalo</span>';
const zb = () => `/api/channels/${encodeURIComponent(st.bot)}/zalo`;
const zBad = s => /logged_out|error|expired|needs_reconnect/.test(s);
function zlRow() { const z = st.zl || {};
  if (z.status == 'connected') return `<div class="it c" data-zl="groups"><span><b>🟢 Zalo</b><br><small class="ok">connected</small>${z.last_sync ? `<br><small>last sync ${ago(z.last_sync)}</small>` : ''}</span><span class="mu">›</span></div>`;
  if (z.status && z.status != 'disconnected' && !/^(qr|scanned|starting)$/.test(z.status)) return `<div class="it"><span><b>${zBad(z.status) ? '🔴' : '🟡'} Zalo</b><br><small>${esc(z.health || z.status)}${z.error ? ' · ' + esc(z.error) : ''}</small></span><button class="p" data-zl="warn" style="background:#0068ff;border-color:#0068ff">Connect again</button></div>`;
  return `<div class="it"><span><b>Zalo</b></span>${CH.zl_service && CH.zl_service != 'ok' ? `<small class="mu">${esc(CH.zl_service)}</small>` : '<button class="p" data-zl="warn" style="background:#0068ff;border-color:#0068ff">Connect</button>'}</div>`; }
function zlPoll() { clearInterval(st.zpoll); st.zpoll = setInterval(async () => { if (!/^zl(qr|wait)$/.test(st.view)) return clearInterval(st.zpoll);
  const s2 = await api('GET', zb() + '/status').catch(() => null); if (!s2) return; st.zl = s2;
  if (s2.status == 'connected') { clearInterval(st.zpoll); zlGo('zlgroups'); }
  else if (s2.status == 'qr' && s2.qr && s2.qr.data != st.zqr) { st.zqr = s2.qr.data; st.view = 'zlqr'; draw(); }
  else if (s2.status == 'scanned' && !st.zscan) { st.zscan = 1; draw(); }
  else if (zBad(s2.status) || s2.status == 'disconnected') { clearInterval(st.zpoll); st.err = s2.error || s2.health; st.view = 'list'; draw(); } }, 2500); }
async function zlGo(v) { st.view = v; st.err = ''; if (v != 'zlgroups') return draw(); st.zch = null; draw();
  try { const j = await api('GET', zb() + '/chats' + (st.zrf ? '?refresh=1' : '')); st.zch = j.groups; st.zsync = j.last_sync; } catch (e) { st.err = e.message; } st.zrf = 0; draw(); }
function zlDraw() { const z = st.zl || {};
  if (st.view == 'zlwarn') return `<div class="warn">⚠️ <b>${esc(CH.zl_warning || '')}</b><label><input type="checkbox" data-zlack ${st.zlack ? 'checked' : ''}> I understand — I'm using a spare Zalo account</label><button class="p" data-zl="start" ${st.zlack ? '' : 'disabled'} style="background:#0068ff;border-color:#0068ff">Continue with QR</button> <button data-zl="list">Cancel</button></div>`;
  if (st.view == 'zlwait') return '<div class="mu">Starting a Zalo login… (up to 15 s)</div>';
  if (st.view == 'zlqr') return `<div>${ZB}</div><div style="margin-top:8px">Open Zalo on the <b>spare</b> phone → <b>QR scanner</b> (top right) → scan, then confirm login on the phone:</div><div class="qr">${st.zqr ? `<img src="${esc(st.zqr)}" alt="Zalo QR" style="width:100%;height:100%;object-fit:contain">` : ''}</div><div class="mu" style="margin-bottom:8px">${st.zscan ? '✅ Scanned — confirm the login on the phone.' : 'The code refreshes automatically for about 5 minutes.'}</div><button data-zl="cancel">Cancel</button>`;
  if (st.view == 'zlgroups') return `<div class="mu">${ZB} <span class="ok">connected</span>${st.zsync ? ' · synced ' + ago(st.zsync) : ''} · <a href="#" data-zl="refresh" style="color:#5ec8f2">↻</a> · <a href="#" data-zl="list" style="color:#5ec8f2">all channels</a></div>`
    + (st.zch == null ? '<div class="mu">Loading groups…</div>' : st.zch.length ? '' : '<div class="mu">No groups yet — press ↻ in a minute.</div>')
    + (st.zch || []).map(g => `<div class="it ${g.following ? 'c' : ''}" ${g.following ? `data-zg="${esc(g.id)}"` : ''}><span><b>👥 ${esc(g.name)}</b><br><small>group${g.members ? ' · ' + g.members.toLocaleString() + ' members' : ''}${g.last_at ? ' · last message ' + ago(g.last_at) : ''}${g.following ? ' · tap to read' : ''}</small></span><button class="sw ${g.following ? 'on' : ''}" data-zf="${esc(g.id)}" title="Follow"></button></div>`).join('')
    + '<div class="mu" style="margin-top:8px">Groups only — private chats are never read. Only new messages in followed groups are saved. Opening Zalo Web/PC on this account disconnects Palverse.</div><div style="margin-top:16px"><button class="d" data-zl="disc">Disconnect Zalo</button></div>';
  if (st.view == 'zlmsgs') { const m = st.zmsgs;
    return `<div><a href="#" data-zl="groups" style="color:#5ec8f2">‹ Groups</a></div>` + (m ? `<h3 style="margin:8px 0 2px;font-size:16px">${esc(m.group.name)}</h3><span class="ro">👁 Reading only — Palverse never sends on Zalo</span>`
      + (m.messages.length ? m.messages.map(x => `<div class="m" style="border-left:3px solid #0068ff"><b>${esc(x.sender || '—')}</b> <small>${tm(x.ts)}${x.media ? ' · ' + esc(x.media) : ''}</small><pre class="cl5">${esc(x.text)}</pre></div>`).join('') : '<div class="mu">No messages since you followed this group.</div>') : '<div class="mu">Loading…</div>'); }
  return ''; }
// ---- Facebook groups (palverse-fb: headless browser logged in with cookies the owner pastes — never a password; read-only; groups only) ----
const FBB = '<span style="background:#1877f2;color:#fff;border-radius:6px;padding:1px 7px;font:700 11px system-ui">Facebook</span>';
const FBL = 'background:#1877f2;border-color:#1877f2', fbb = () => `/api/channels/${encodeURIComponent(st.bot)}/facebook`;
const fBad = s => /needs_reconnect|error/.test(s);
function fbRow() { const f = st.fb || {};
  if (f.status == 'connected') return `<div class="it c" data-fb="groups"><span><b>🟢 Facebook</b><br><small class="ok">connected</small>${f.last_run ? `<br><small>last read ${ago(f.last_run)}</small>` : ''}</span><span class="mu">›</span></div>`;
  if (f.status && f.status != 'disconnected') return `<div class="it"><span><b>${fBad(f.status) ? '🔴' : '🟡'} Facebook</b><br><small>${esc(f.health || f.status)}${f.error ? ' · ' + esc(f.error) : ''}</small></span><button class="p" data-fb="warn" style="${FBL}">Connect again</button></div>`;
  return `<div class="it"><span><b>Facebook</b></span>${CH.fb_service && CH.fb_service != 'ok' ? `<small class="mu">${esc(CH.fb_service)}</small>` : `<button class="p" data-fb="warn" style="${FBL}">Connect</button>`}</div>`; }
async function fbGo(v) { st.view = v; st.err = ''; if (v != 'fbgroups') return draw(); st.fch = null; draw();
  try { const j = await api('GET', fbb() + '/chats' + (st.frf ? '?refresh=1' : '')); st.fch = j.groups; st.fsync = j.last_sync; } catch (e) { st.err = e.message; } st.frf = 0; draw(); }
function fbDraw() {
  if (st.view == 'fbwarn') return `<div><a href="#" data-fb="list" style="color:#5ec8f2">‹ All channels</a></div><div style="margin-top:8px">${FBB}</div>
    <div class="warn" style="margin-top:8px">⚠️ <b>${esc(CH.fb_warning || '')}</b></div>
    <div style="max-width:420px;margin:12px 0"><div class="mu" style="margin-bottom:8px">On a computer, log in to the <b>spare</b> account in Chrome → open facebook.com → <b>F12</b> (DevTools) → <b>Application</b> → <b>Cookies</b> → https://www.facebook.com → copy the <b>Value</b> of each cookie below. Never type the password here.</div>
    <label>c_user<br><input data-fcu inputmode="numeric" autocomplete="off" placeholder="100012345678" style="width:100%;margin:2px 0 8px"></label>
    <label>xs<br><input data-fxs type="password" autocomplete="off" placeholder="12%3Aab…" style="width:100%;margin:2px 0 8px"></label>
    <label>datr <small class="mu">(optional, helps avoid security checks)</small><br><input data-fdt type="password" autocomplete="off" style="width:100%;margin:2px 0 8px"></label>
    <label><input type="checkbox" data-fback> I understand — this is a spare Facebook account and it may be checked or disabled</label>
    <div style="margin-top:10px"><button class="p" data-fb="start" style="${FBL}" disabled>Connect</button> <button data-fb="list">Cancel</button></div></div>`;
  if (st.view == 'fbwait') return `<div>${FBB}</div><div class="mu" style="margin-top:8px">Checking the login and loading your groups… (up to 2 minutes)</div>`;
  if (st.view == 'fbgroups') return `<div class="mu">${FBB} <span class="ok">connected</span>${st.fsync ? ' · groups synced ' + ago(st.fsync) : ''} · <a href="#" data-fb="refresh" style="color:#5ec8f2">↻</a> · <a href="#" data-fb="list" style="color:#5ec8f2">all channels</a></div>`
    + (st.fch == null ? '<div class="mu">Loading groups…</div>' : st.fch.length ? '' : '<div class="mu">No joined groups found — join groups with the account on Facebook, then press ↻.</div>')
    + (st.fch || []).map(g => `<div class="it ${g.following ? 'c' : ''}" ${g.following ? `data-fg="${esc(g.id)}"` : ''}><span><b>👥 ${esc(g.name)}</b><br><small>group${g.last_at ? ' · new posts ' + ago(g.last_at) : ''}${g.following ? ' · tap to read' : ''}</small></span><button class="sw ${g.following ? 'on' : ''}" data-ff="${esc(g.id)}" data-fn="${esc(g.name)}" title="Follow"></button></div>`).join('')
    + '<div class="mu" style="margin-top:8px">Groups only — Messenger, profile and news feed are never read. Followed groups (max 10) are read every few hours; only new posts are saved. Palverse never posts, comments or reacts.</div><div style="margin-top:16px"><button class="d" data-fb="disc">Disconnect Facebook</button></div>';
  if (st.view == 'fbmsgs') { const m = st.fmsgs;
    return `<div><a href="#" data-fb="groups" style="color:#5ec8f2">‹ Groups</a></div>` + (m ? `<h3 style="margin:8px 0 2px;font-size:16px">${esc(m.group.name)}</h3><span class="ro">👁 Reading only — Palverse never posts on Facebook</span>`
      + (m.messages.length ? m.messages.map(x => `<div class="m" style="border-left:3px solid #1877f2"><b>${esc(x.sender || '—')}</b> <small>${tm(x.ts)}</small><pre class="cl5">${esc(x.text)}</pre></div>`).join('') : '<div class="mu">No posts yet — followed groups are read every few hours.</div>') : '<div class="mu">Loading…</div>'); }
  return ''; }

// ---- v126: Telegram BOT sender (real Bot API via palverse-web; token stays on the server). Separate from the Telegram reading channel. ----
const TBL = 'background:#2aabee;border-color:#2aabee;color:#04212f', bb = () => `/api/channels/${encodeURIComponent(st.bot)}/tgbots`;
const TTY = { private: '👤 person', group: '👥 group', supergroup: '👥 group', channel: '📢 channel' };
const tLabel = t => esc(t.label || t.title || t.id);
async function tbLoad(refresh) { st.err = ''; try { const B = st.tb || {}; if (refresh && B.bots && B.bots[0]) { const r = await api('POST', `${bb()}/bots/${encodeURIComponent(st.tbb || B.bots[0].id)}/refresh`); if (r.error) st.err = r.error; }
  st.tb = await api('GET', bb()); if (!st.tbb || !st.tb.bots.find(x => x.id == st.tbb)) st.tbb = (st.tb.bots[0] || {}).id; } catch (x) { st.err = x.message; } draw(); }
function tbRow() { const b = st.tb; return `<h3 style="margin:18px 0 6px;font-size:15px">Send</h3><div class="it c" data-tbt="home"><span><b>🤖 Telegram bots</b><br><small>${b && b.bots.length ? `${b.bots.map(x => '@' + esc(x.username)).join(', ')} · ${b.targets.length} chats` : 'Send messages to a Telegram chat with your bot'}</small></span><span class="mu">›</span></div>`; }
function tbDraw() { const b = st.tb, bk = '<div><a href="#" data-tbt="list" style="color:#5ec8f2">‹ All channels</a></div>';
  if (!b) return bk + '<div class="mu">Loading…</div>';
  const note = '<div class="mu" style="font-size:12px;margin:6px 0">A person must open the bot and press <b>Start</b>, or the bot must be added to the group/channel (as admin for channels), before it can send there.</div>';
  if (!b.bots.length) return `${bk}<h3 style="margin:8px 0 2px;font-size:16px">🤖 Telegram bots</h3><div class="mu" style="margin:8px 0">Separate from the Telegram reading channel. Palverse sends only when you press Send and confirm.</div>
    <form data-tbadd class="m"><b>Add a bot</b><div class="mu" style="font-size:12px;margin:6px 0">In Telegram open <b>@BotFather</b> → /newbot → copy the token. It is stored only on the Palverse server and never shown again.</div><input name="tok" type="password" autocomplete="off" placeholder="Bot token 123456789:AA…" style="width:100%;margin-bottom:8px"><button class="p" style="${TBL}">Check &amp; add bot</button></form>${note}`;
  const bot = b.bots.find(x => x.id == st.tbb) || b.bots[0], T = b.targets, sel = T.find(x => x.id == st.tbt);
  const tRow = t => { const inb = t.bots[bot.id]; const bad = !inb || /left|kicked/.test(inb);
    return `<div class="it c ${st.tbt == t.id ? 'on' : ''}" data-tbp="${esc(t.id)}" style="${st.tbt == t.id ? 'border-color:#2aabee' : ''}"><span><b>${tLabel(t)}</b><br><small>${TTY[t.type] || 'chat'} · ${esc(t.id)}${bad ? ` · <span style="color:#ffb35e">${inb ? 'bot ' + esc(inb) : 'bot not in this chat yet'}</span>` : ` · <span class="ok">bot ${esc(inb)}</span>`}${t.sources.includes('personal') ? ' · from your Telegram' : ''}</small></span>${t.sources.includes('saved') ? `<button data-tbx="${esc(t.id)}" title="Remove saved chat">✕</button>` : ''}</div>`; };
  return `${bk}<h3 style="margin:8px 0 2px;font-size:16px">🤖 ${esc(bot.name || '')} <small class="mu">@${esc(bot.username)}</small></h3><div class="mu">token ${esc(bot.token)} · ${b.bots.length > 1 ? b.bots.map(x => `<a href="#" data-tbb="${esc(x.id)}" style="color:#5ec8f2">@${esc(x.username)}</a>`).join(' ') + ' · ' : ''}<a href="#" data-tbt="add" style="color:#5ec8f2">+ bot</a> · <a href="#" data-tbt="rm" style="color:#ff8a8a">remove bot</a></div>
    ${st.tbt == 'add' ? `<form data-tbadd class="m"><input name="tok" type="password" autocomplete="off" placeholder="Bot token from @BotFather" style="width:100%;margin-bottom:8px"><button class="p" style="${TBL}">Check &amp; add bot</button></form>` : ''}
    <h3 style="margin:14px 0 6px;font-size:15px">Where to send <a href="#" data-tbt="refresh" style="color:#5ec8f2;font-size:13px">↻ Refresh</a></h3>
    ${T.length ? T.map(tRow).join('') : '<div class="mu">No chats yet. Add the bot to a group or press Start on it, then press ↻ Refresh.</div>'}
    <form data-tbtg style="display:flex;gap:6px;margin:8px 0"><input name="l" placeholder="Label" style="flex:1;min-width:0"><input name="i" placeholder="Chat ID, e.g. -1001234567890" style="flex:1.4;min-width:0"><button>Save</button></form>${note}
    <h3 style="margin:14px 0 6px;font-size:15px">Compose</h3>${sel ? `<div class="m" style="border-left:3px solid #2aabee">To: <b>${tLabel(sel)}</b> · ${TTY[sel.type] || 'chat'} · ${esc(sel.id)}</div>` : '<div class="mu">Pick a chat above.</div>'}
    <form data-tbsend><textarea name="m" rows="4" maxlength="4096" placeholder="Message" style="width:100%;margin:8px 0">${esc(st.tbm || '')}</textarea><button class="p" style="${TBL}" ${sel ? '' : 'disabled'}>Send…</button></form>
    ${st.tbok ? `<div class="m" style="border-left:3px solid #2aabee">✅ Sent to <b>${esc(st.tbok.title || st.tbok.chat)}</b> · message_id ${esc(st.tbok.message_id)}</div>` : ''}
    ${b.log.length ? '<h3 style="margin:14px 0 6px;font-size:15px">Send log</h3>' + b.log.map(l => `<div class="it"><span><b>${l.ok ? '✅' : '⚠️'} ${esc(l.title || l.label || l.chat)}</b><br><small>${esc(l.bot)} · ${tm(l.at)} · ${l.length} chars · ${esc(l.by || '')}${l.ok ? ' · message_id ' + l.message_id : ' · ' + esc(l.error || '')}</small></span></div>`).join('') : ''}`; }
function draw() {
  const s = STAFF[st.bot] || {}, sc = root.querySelector('.sc'), wa = st.wa || {};
  root.querySelector('h2').textContent = `📡 ${s.name || st.bot} · Channels`;
  let h = st.err ? `<div class="mu" style="color:#f99">${esc(st.err)}</div>` : '';
  if (st.view == 'list') {
    h += wa.status == 'connected' ? `<div class="it c" data-v="groups"><span><b>🟢 WhatsApp</b><br><small class="ok">connected · ${esc(wa.phone)}${wa.label ? ' (' + esc(wa.label) + ')' : ''}</small>${wa.last_sync ? `<br><small>last sync ${ago(wa.last_sync)}</small>` : ''}</span><span class="mu">›</span></div>`
      : wa.status && wa.status != 'disconnected' ? `<div class="it"><span><b>${/banned|logged_out|needs_rescan/.test(wa.status) ? '🔴' : '🟡'} WhatsApp</b><br><small>${esc(wa.health || wa.status)}${wa.error ? ' · ' + esc(wa.error) : ''}</small></span><button class="p" data-add="whatsapp">Scan again</button></div>`
      : (st.tg || {}).status == 'connected' ? '' : '<div class="mu" style="margin:8px 0">No channels connected yet.</div>';
    if (CH.service && CH.service != 'ok') h += `<div class="mu" style="color:#f99">WhatsApp service: ${esc(CH.service)}</div>`;
    h += `<h3 style="margin:18px 0 6px;font-size:15px">Add channel</h3>` + (CH.providers || []).filter(p => !['zalo', 'facebook', 'youtube'].includes(p.id)).map(p => `<div class="it"><span><b>${esc(p.name)}</b>${p.enabled ? '' : ' <small>· coming soon</small>'}</span>${p.enabled ? p.id == 'telegram' ? (CH.tg_keys === false ? '<small class="mu">API keys not set</small>' : st.tg && !/disconnected|nokeys/.test(st.tg.status) ? `<small class="${st.tg.status == 'connected' ? 'ok' : ''}">${esc(st.tg.health || st.tg.status)}</small>` : '<button class="p" data-add="telegram">Connect</button>') : (p.id == 'whatsapp' && wa.status && wa.status != 'disconnected' ? `<small class="${wa.status == 'connected' ? 'ok' : ''}">${esc(wa.health || wa.status)}</small>` : `<button class="p" data-add="${p.id}">Connect</button>`) : '<button disabled>Soon</button>'}</div>`).join('');
    { const t = st.tg || {}; if (t.status == 'connected') h += `<div class="it c" data-tgv="tgchats"><span><b>🟢 Telegram</b><br><small class="ok">connected · ${esc(t.phone || '')}</small>${t.last_sync ? `<br><small>last sync ${ago(t.last_sync)}</small>` : ''}</span><span class="mu">›</span></div>`;
      else if (t.status && !/disconnected|nokeys/.test(t.status)) h += `<div class="it"><span><b>${tgBad(t.status) ? '🔴' : '🟡'} Telegram</b><br><small>${esc(t.health || t.status)}${t.error ? ' · ' + esc(t.error) : ''}</small></span><button class="p" data-add="telegram">Connect again</button></div>`;
      if (CH.tg_service && CH.tg_service != 'ok' && CH.tg_keys) h += `<div class="mu" style="color:#f99">Telegram service: ${esc(CH.tg_service)}</div>`; }
    h += zlRow(); h += fbRow(); h += tbRow();
  } else if (/^zl/.test(st.view)) { h += zlDraw();
  } else if (/^fb/.test(st.view)) { h += fbDraw();
  } else if (st.view == 'tbots') { h += tbDraw();
  } else if (/^tg/.test(st.view)) { h += tgDraw();
  } else if (st.view == 'warn') {
    h += `<div class="warn">⚠️ <b>${esc(CH.warning)}</b><label><input type="checkbox" data-ack ${st.ack ? 'checked' : ''}> I understand</label><button class="p" data-start ${st.ack ? '' : 'disabled'}>Continue with QR</button> <button data-v="list">Cancel</button>${CH.sample ? '' : `<div style="margin-top:12px">Or link with phone number (if scanning fails):<br><input data-ph type="tel" placeholder="+84 912 345 678" value="${esc(st.ph || '')}" style="margin:6px 0;width:180px"> <button class="p" data-pair ${st.ack ? '' : 'disabled'}>Get code</button></div>`}</div>`;
  } else if (st.view == 'wait') { h += '<div class="mu">Starting a WhatsApp Web session… (up to 15 s)</div>';
  } else if (st.view == 'code') {
    h += `<div>On the <b>spare</b> phone: WhatsApp → Settings → Linked devices → Link a device → <b>Link with phone number instead</b>, then enter:</div><div style="font:600 30px monospace;letter-spacing:4px;margin:14px 0">${esc(st.code || '')}</div><div class="mu" style="margin-bottom:8px">The code works for a few minutes. This page switches to your groups once linked.</div><button data-cancel>Cancel</button>`;
  } else if (st.view == 'qr') {
    h += `<div>Open WhatsApp on the <b>spare</b> phone → Linked devices → Link a device, then scan:</div><div class="qr">${st.qr || ''}</div><div class="mu" style="margin-bottom:8px">${CH.sample ? 'Sample QR — not a real WhatsApp code.' : 'The code changes every ~20 seconds; this page keeps it fresh.'}</div><button data-qrr>↻ Refresh QR</button> ${CH.sample ? '<button class="p" data-scan>Simulate scan (mock)</button> ' : ''}<button data-cancel>Cancel</button>`;
  } else if (st.view == 'groups') {
    h += `<div class="mu">WhatsApp · <span class="ok">connected · ${esc(wa.phone)}${wa.label ? ' (' + esc(wa.label) + ')' : ''}</span>${st.sync ? ' · last sync ' + ago(st.sync) : ''} · <a href="#" data-gref style="color:#5ec8f2">↻</a> · <a href="#" data-v="list" style="color:#5ec8f2">all channels</a></div>`;
    h += !st.groups ? '<div class="mu">Loading…</div>' : st.groups.map(g => `<div class="it ${g.following ? 'c' : ''}" ${g.following ? `data-g="${esc(g.id)}"` : ''}><span><b>${g.kind == 'channel' ? '📢' : '👥'} ${esc(g.name)}</b><br><small>${g.kind} · ${g.members ? g.members.toLocaleString() + (g.kind == 'channel' ? ' followers' : ' members') + ' · ' : ''}${g.last_at ? 'last message ' + ago(g.last_at) : 'no recent messages'}${g.following ? ' · tap to read' : ''}</small></span><button class="sw ${g.following ? 'on' : ''}" data-fol="${esc(g.id)}" title="Follow"></button></div>`).join('');
    h += `<div style="margin-top:16px"><button class="d" data-disc>Disconnect WhatsApp</button></div>`;
  } else if (st.view == 'msgs') {
    const m = st.msgs; h += `<div><a href="#" data-v="groups" style="color:#5ec8f2">‹ Groups</a></div>`;
    h += !m ? '<div class="mu">Loading…</div>' : `<h3 style="margin:8px 0 2px;font-size:16px">${esc(m.group.name)}</h3><span class="ro">👁 Reading only — Palverse never sends on WhatsApp</span>` + (m.messages.length ? '' : '<div class="mu">No messages yet. New messages appear here after you follow (synced every few minutes).</div>') + m.messages.map(x => `<div class="m"><b>${esc(x.sender || '—')}</b> <small>${new Date(x.ts).toLocaleDateString() == new Date().toLocaleDateString() ? tm(x.ts) : new Date(x.ts).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}</small>${x.media ? ` <small>· 📎 ${esc(x.media)}</small>` : ''}<pre class="cl5">${esc(x.text)}</pre></div>`).join('');
  }
  if (st.cf === 1) h += `<div class="cf"><div>Disconnect WhatsApp (${esc(wa.phone)}) from ${esc(s.name || st.bot)}? This logs the device out and deletes the saved session.<div style="margin-top:12px;display:flex;gap:8px"><button class="d" data-discok>Disconnect</button><button data-cfx>Cancel</button></div></div></div>`;
  if (st.cf === 'tb') h += `<div class="cf"><div>Remove this bot from Palverse? The token is deleted from the server. The bot itself keeps working in Telegram.<div style="margin-top:12px"><button class="d" data-tbt="rmok">Remove</button> <button data-cfx>Keep</button></div></div></div>`;
  if (st.cf === 'tbsend' && st.tbq) { const q = st.tbq, b = (st.tb.bots.find(x => x.id == st.tbb) || {}), inb = q.t.bots[st.tbb]; h += `<div class="cf"><div><b>Send this message?</b><div style="margin:8px 0">From <b>@${esc(b.username)}</b> to <b>${tLabel(q.t)}</b><br><small>${TTY[q.t.type] || 'chat'} · ${esc(q.t.id)}${!inb ? ' · <span style="color:#ffb35e">bot not seen in this chat yet — it may fail</span>' : ''}</small></div><pre class="cl5" style="max-height:40vh;overflow:auto">${esc(q.text)}</pre><div style="margin-top:12px"><button class="p" data-tbt="sendok" style="${TBL}">Send now</button> <button data-cfx>Cancel</button></div></div></div>`; }
  if (st.cf === 'zl') h += `<div class="cf"><div>Disconnect Zalo? This logs Palverse out and deletes the saved Zalo login on the server.<div style="margin-top:12px"><button class="d" data-zl="discok">Disconnect</button> <button data-cfx>Keep</button></div></div></div>`;
  sc.innerHTML = h;
}
async function go(v) { st.view = v; st.err = ''; if (v == 'groups') return loadGroups(); draw(); }
export async function openChannels(bot) {
  if (!root) {
    const sty = document.createElement('style'); sty.textContent = css; document.head.appendChild(sty);
    root = document.createElement('div'); root.id = 'chp'; root.innerHTML = '<div class="w"><div class="hd"><h2></h2><span class="tag" hidden>Sample data</span><button data-x>✕</button></div><div class="sc"></div></div>'; document.body.appendChild(root);
    root.addEventListener('click', async e => { const t = e.target;
      if (t === root || t.closest('[data-x]')) { root.style.display = 'none'; clearInterval(st.poll); if ((st.view == 'qr' || st.view == 'code') && !CH.sample) api('POST', base() + '/cancel').catch(() => {}); clearInterval(st.tpoll); if (/^tg(qr|code|pw|wait)$/.test(st.view)) api('POST', tb() + '/cancel').catch(() => {}); clearInterval(st.zpoll); if (/^zl(qr|wait)$/.test(st.view)) api('POST', zb() + '/cancel').catch(() => {}); return; }
      const v = t.closest('[data-v]'); if (v) { e.preventDefault(); return go(v.dataset.v); }
      const tbt = t.closest('[data-tbt]'); if (tbt) { e.preventDefault(); const k = tbt.dataset.tbt;  // v126
        if (k == 'list') return go('list');
        if (k == 'home') { st.view = 'tbots'; st.tbok = null; draw(); return tbLoad(); }
        if (k == 'refresh') return tbLoad(true);
        if (k == 'add') { st.tbt = 'add'; return draw(); }
        if (k == 'rm') { st.cf = 'tb'; return draw(); }
        if (k == 'rmok') { st.cf = 0; try { await api('DELETE', `${bb()}/bots/${encodeURIComponent(st.tbb)}`); st.tbb = null; } catch (x) { st.err = x.message; } return tbLoad(); }
        if (k == 'sendok') { st.cf = 0; const c = st.tbq; st.tbq = null; try { st.tbok = await api('POST', bb() + '/send', { confirm: true, bot: st.tbb, chat_id: c.id, text: c.text }); st.tbm = ''; } catch (x) { st.err = x.message; } return tbLoad(); }
        return; }
      const tbb_ = t.closest('[data-tbb]'); if (tbb_) { e.preventDefault(); st.tbb = tbb_.dataset.tbb; return draw(); }
      const tbp = t.closest('[data-tbp]'); if (tbp && !t.closest('[data-tbx]')) { st.tbt = tbp.dataset.tbp; st.tbok = null; return draw(); }
      const tbx = t.closest('[data-tbx]'); if (tbx) { e.stopPropagation(); try { await api('DELETE', `${bb()}/chats/${encodeURIComponent(tbx.dataset.tbx)}`); } catch (x) { st.err = x.message; } return tbLoad(); }
const fb = t.closest('[data-fb]'); if (fb) { e.preventDefault(); const k = fb.dataset.fb;
        if (k == 'list') { await refresh(); return go('list'); }
        if (k == 'warn') { st.view = 'fbwarn'; st.err = ''; return draw(); }
        if (k == 'groups') return fbGo('fbgroups');
        if (k == 'refresh') { st.frf = 1; return fbGo('fbgroups'); }
        if (k == 'start') { const v = q => (root.querySelector(q) || {}).value || ''; const body = { ack: true, c_user: v('[data-fcu]').trim(), xs: v('[data-fxs]').trim(), datr: v('[data-fdt]').trim() };
          st.view = 'fbwait'; draw(); try { const r = await api('POST', fbb() + '/connect', body); st.fb = r; if (r.status == 'connected') return fbGo('fbgroups'); throw new Error(r.error || r.health); }
          catch (x) { st.err = x.message; st.view = 'fbwarn'; return draw(); } }
        if (k == 'disc') { if (!confirm('Disconnect Facebook? This deletes the saved cookies on the server.')) return; try { await api('DELETE', fbb()); st.fb = null; await refresh(); } catch (x) { st.err = x.message; } return go('list'); }
        return; }
      const ff = t.closest('[data-ff]'); if (ff) { e.stopPropagation(); const g = (st.fch || []).find(x => x.id == ff.dataset.ff); if (!g) return;
        try { await api('PUT', `${fbb()}/chats/${encodeURIComponent(g.id)}/follow`, { follow: !g.following, name: g.name }); g.following = !g.following; } catch (x) { st.err = x.message; } return draw(); }
      const fg = t.closest('[data-fg]'); if (fg) { st.fmsgs = null; st.view = 'fbmsgs'; draw(); try { st.fmsgs = await api('GET', `${fbb()}/chats/${encodeURIComponent(fg.dataset.fg)}/messages`); } catch (x) { st.err = x.message; } return draw(); }
      const zl = t.closest('[data-zl]'); if (zl) { e.preventDefault(); const k = zl.dataset.zl;  // v123
        if (k == 'list') { clearInterval(st.zpoll); if (/^zl(qr|wait)$/.test(st.view)) await api('POST', zb() + '/cancel').catch(() => {}); await refresh(); return go('list'); }
        if (k == 'cancel') { clearInterval(st.zpoll); await api('POST', zb() + '/cancel').catch(() => {}); await refresh(); return go('list'); }
        if (k == 'warn') { st.zlack = false; st.view = 'zlwarn'; st.err = ''; return draw(); }
        if (k == 'start') { try { st.view = 'zlwait'; st.zscan = 0; draw(); const r = await api('POST', zb() + '/connect/qr', { ack: true }); st.zl = r;
          if (r.status == 'connected') return zlGo('zlgroups'); if (r.qr) { st.zqr = r.qr.data; st.view = 'zlqr'; } else if (zBad(r.status)) throw new Error(r.error || r.health); draw(); zlPoll(); } catch (x) { st.err = x.message; st.view = 'list'; draw(); } return; }
        if (k == 'groups') return zlGo('zlgroups');
        if (k == 'refresh') { st.zrf = 1; return zlGo('zlgroups'); }
        if (k == 'disc') { st.cf = 'zl'; return draw(); }
        if (k == 'discok') { st.cf = 0; try { await api('DELETE', zb()); st.zl = null; await refresh(); } catch (x) { st.err = x.message; } return go('list'); }
        return; }
      const zf = t.closest('[data-zf]'); if (zf) { e.stopPropagation(); const g = st.zch.find(x => x.id == zf.dataset.zf); try { const r = await api('PUT', `${zb()}/chats/${encodeURIComponent(g.id)}/follow`, { follow: !g.following, name: g.name }); g.following = r.following; } catch (x) { st.err = x.message; } return draw(); }
      const zg = t.closest('[data-zg]'); if (zg) { st.zmsgs = null; st.view = 'zlmsgs'; draw(); try { st.zmsgs = await api('GET', `${zb()}/chats/${encodeURIComponent(zg.dataset.zg)}/messages`); } catch (x) { st.err = x.message; } return draw(); }
      const tv = t.closest('[data-tgv]'); if (tv) { e.preventDefault(); return tgGo(tv.dataset.tgv); }
      if (t.closest('[data-add=telegram]')) { st.tgack = false; st.view = 'tgwarn'; st.err = ''; return draw(); }
      const tgStart = async (path, b) => { try { st.view = 'tgwait'; draw(); const r = await api('POST', tb() + path, { ack: true, ...b }); st.tg = r;
        if (r.status == 'connected') return tgGo('tgchats'); if (r.status == 'password') st.view = 'tgpw'; else if (r.status == 'code') st.view = 'tgcode'; else if (r.status == 'qr' && r.qr) { st.tqr = r.qr.data; st.view = 'tgqr'; } else throw new Error(r.error || r.health || 'try again');
        draw(); tgPoll(); } catch (x) { st.err = x.message; st.view = 'list'; draw(); } };
      if (t.closest('[data-tgqr]')) return tgStart('/connect/qr', {});
      if (t.closest('[data-tgphone]')) return tgStart('/connect/phone', { phone: (root.querySelector('[data-tph]') || {}).value || '' });
      const tgStep = async (k, sel) => { const el = root.querySelector(sel), v = el ? el.value : ''; if (el) el.value = ''; try { const r = await api('POST', tb() + '/' + k, { [k]: v }); st.tg = r; st.err = '';
        if (r.status == 'connected') return tgGo('tgchats'); if (r.status == 'password') { st.view = 'tgpw'; draw(); } } catch (x) { st.err = x.message; draw(); } };
      if (t.closest('[data-tgcode]')) return tgStep('code', '[data-tcode]');
      if (t.closest('[data-tgpw]')) return tgStep('password', '[data-tpw]');
      if (t.closest('[data-tgcancel]')) { clearInterval(st.tpoll); await api('POST', tb() + '/cancel').catch(() => {}); await refresh(); return go('list'); }
      if (t.closest('[data-tgref]')) { e.preventDefault(); st.trf = 1; return tgGo('tgchats'); }
      if (t.closest('[data-tgback]')) { e.preventDefault(); return tgGo('tgchats'); }
      const tf = t.closest('[data-tgf]'); if (tf) { e.stopPropagation(); const g = st.tch.find(x => x.id == tf.dataset.tgf); try { const r = await api('PUT', `${tb()}/chats/${encodeURIComponent(g.id)}/follow`, { follow: !g.following }); g.following = r.following; } catch (x) { st.err = x.message; } return draw(); }
      const tgg = t.closest('[data-tgg]'); if (tgg) { st.tmsgs = null; st.view = 'tgmsgs'; draw(); try { st.tmsgs = await api('GET', `${tb()}/chats/${encodeURIComponent(tgg.dataset.tgg)}/messages`); } catch (x) { st.err = x.message; } return draw(); }
      if (t.closest('[data-tgdiscok]')) { st.cf = 0; try { await api('DELETE', tb()); st.tg = null; await refresh(); } catch (x) { st.err = x.message; } return go('list'); }
      if (t.closest('[data-tgdisc]')) { st.cf = 'tg'; return draw(); }
      if (t.closest('[data-add]')) { st.ack = false; return go('warn'); }
      if (t.closest('[data-start]')) { try { st.view = 'wait'; draw(); const r = await api('POST', base() + '/connect', { ack: true }); if (r.status == 'connected') { st.wa = r; return go('groups'); } if (!r.qr) throw new Error(r.error || r.health || 'no QR yet — try again'); st.qr = r.qr.data; go('qr'); clearInterval(st.poll); st.poll = setInterval(async () => { if (st.view != 'qr') return clearInterval(st.poll); const s2 = await api('GET', base() + '/status').catch(() => null); if (s2 && s2.qr) { st.qr = s2.qr.data; draw(); } if (s2 && s2.status == 'connected') { clearInterval(st.poll); st.wa = s2; STAFF[st.bot].channels = [s2]; go('groups'); } else if (s2 && /banned|logged_out|needs_rescan/.test(s2.status)) { clearInterval(st.poll); st.wa = s2; st.err = s2.error || s2.health; go('list'); } }, CH.sample ? 20000 : 3000); } catch (x) { st.err = x.message; st.view = 'list'; draw(); } return; }
      if (t.closest('[data-pair]')) { const ph = (root.querySelector('[data-ph]') || {}).value || ''; st.ph = ph; try { st.view = 'wait'; draw(); const r = await api('POST', base() + '/pair', { ack: true, phone: ph }); if (r.status == 'connected') { st.wa = r; return go('groups'); } if (!r.pairing_code) throw new Error(r.error || r.health || 'no code — try again'); st.code = r.pairing_code; go('code'); clearInterval(st.poll); st.poll = setInterval(async () => { if (st.view != 'code') return clearInterval(st.poll); const s2 = await api('GET', base() + '/status').catch(() => null); if (s2 && s2.status == 'connected') { clearInterval(st.poll); st.wa = s2; STAFF[st.bot].channels = [s2]; go('groups'); } else if (s2 && /banned|logged_out|needs_rescan/.test(s2.status)) { clearInterval(st.poll); st.wa = s2; st.err = s2.error || s2.health; go('list'); } }, 3000); } catch (x) { st.err = x.message; st.view = 'list'; draw(); } return; }
      if (t.closest('[data-qrr]')) { const s2 = await api('GET', base() + '/status').catch(() => null); if (s2 && s2.qr) st.qr = s2.qr.data; return draw(); }
      if (t.closest('[data-scan]')) { try { st.wa = await api('POST', base() + '/mock-scan'); STAFF[st.bot].channels = [st.wa]; go('groups'); } catch (x) { st.err = x.message; draw(); } return; }
      const f = t.closest('[data-fol]'); if (f) { e.stopPropagation(); const g = st.groups.find(x => x.id == f.dataset.fol); try { const r = await api('PUT', `${base()}/groups/${encodeURIComponent(g.id)}/follow`, { follow: !g.following }); g.following = r.following; } catch (x) { st.err = x.message; } return draw(); }
      const g = t.closest('[data-g]'); if (g) { st.msgs = null; st.view = 'msgs'; draw(); try { st.msgs = await api('GET', `${base()}/groups/${encodeURIComponent(g.dataset.g)}/messages`); } catch (x) { st.err = x.message; } return draw(); }
      if (t.closest('[data-cancel]')) { clearInterval(st.poll); if (!CH.sample) await api('POST', base() + '/cancel').catch(() => {}); await refresh(); return go('list'); }
      if (t.closest('[data-gref]')) { e.preventDefault(); return loadGroups(1); }
      if (t.closest('[data-disc]')) { st.cf = 1; return draw(); }
      if (t.closest('[data-cfx]')) { st.cf = 0; return draw(); }
      if (t.closest('[data-discok]')) { st.cf = 0; try { await api('DELETE', base()); await refresh(); } catch (x) { st.err = x.message; } return go('list'); }
    });
    root.addEventListener('submit', async e => { const f = e.target, v = n => (f.elements[n] && f.elements[n].value || '').trim();  // v126
      if (f.matches('[data-tbadd]')) { e.preventDefault(); const tok = v('tok'); f.elements.tok.value = ''; try { const r = await api('POST', bb() + '/bots', { token: tok }); st.tbb = r.bot.id; st.tbt = null; } catch (x) { st.err = x.message; } return tbLoad(); }
      if (f.matches('[data-tbtg]')) { e.preventDefault(); try { const r = await api('POST', bb() + '/chats', { label: v('l'), chat_id: v('i') }); st.tbt = r.id; } catch (x) { st.err = x.message; return draw(); } return tbLoad(); }
      if (f.matches('[data-tbsend]')) { e.preventDefault(); const tg = (st.tb.targets || []).find(x => x.id == st.tbt); if (!tg || !v('m')) return; st.tbm = v('m'); st.tbq = { id: tg.id, text: v('m'), t: tg }; st.cf = 'tbsend'; return draw(); } });
    root.addEventListener('change', e => { if (e.target.matches('[data-fback]')) { const b = root.querySelector('[data-fb="start"]'); if (b) b.disabled = !e.target.checked; }  // no redraw: keeps the pasted cookie values
      if (e.target.matches('[data-zlack]')) { st.zlack = e.target.checked; draw(); } if (e.target.matches('[data-tgack]')) { st.tgack = e.target.checked; draw(); } if (e.target.matches('[data-ack]')) { st.ack = e.target.checked; draw(); } });
  }
  st = { bot, view: 'list' }; root.style.display = ''; root.querySelector('.tag').hidden = !CH.sample; draw(); await refresh(); draw(); if (!CH.sample) tbLoad();
}
document.addEventListener('click', e => { const b = e.target.closest('[data-chopen]'); if (b) { e.preventDefault(); openChannels(b.dataset.chopen); } });
