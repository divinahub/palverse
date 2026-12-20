// palverse-zalo (v123): READ-ONLY Zalo personal-account reader for Palverse Channels. zca-js 2.2.0 (unofficial; imitates Zalo Web over HTTP + websocket), no browser.
// Rules: this file never calls any send / reaction / seen / typing API. Groups only (user/private threads ignored), followed groups only, new messages only.
// Never logs cookies, imei, login data, QR data, phone numbers or message text. Login data lives only in /sessions/<key>/creds.json (0600).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { Zalo, ThreadType, LoginQRCallbackEventType as Q } from 'zca-js';

process.umask(0o077);
const PORT = 8795, SESS = process.env.ZL_SESSIONS || '/sessions', PV = (process.env.PV_URL || 'http://palverse-web:80').replace(/\/$/, '');
const MAX = +(process.env.ZL_MAX_SESSIONS || 5), TOKEN = fs.readFileSync(process.env.ZL_TOKEN_FILE || '/secrets/token.txt', 'utf8').trim();
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36';
const S = new Map(); let BUF = []; const T0 = Date.now();
const log = (...a) => console.log(new Date().toISOString(), ...a);
const okKey = k => /^[A-Za-z0-9_-]{1,120}$/.test(k || ''), dirOf = k => path.join(SESS, k), now = () => Date.now();
const opts = { selfListen: false, checkUpdate: false, logging: false };

class Sess {
  constructor(key, tenant, staff) { Object.assign(this, { key, tenant, staff, status: 'starting', qr: null, qr_at: null, api: null, follow: new Set(), chats: {}, last_sync: null, error: null, name: null, abort: null, seen: new Set(), seenQ: [], started: now() }); }
  pub() { const o = { status: this.status, last_sync: this.last_sync, error: this.error, followed: this.follow.size, started: this.started };
    if (this.status === 'qr' && this.qr) { o.qr = this.qr; o.qr_at = this.qr_at; } return o; }
  save() { try { fs.mkdirSync(dirOf(this.key), { recursive: true, mode: 0o700 }); fs.writeFileSync(path.join(dirOf(this.key), 'palverse-meta.json'), JSON.stringify({ tenant: this.tenant, staff: this.staff, follow: [...this.follow], last_sync: this.last_sync })); } catch (e) {} }
}
const credsPath = k => path.join(dirOf(k), 'creds.json');

function markSeen(s, id) { if (s.seen.has(id)) return false; s.seen.add(id); s.seenQ.push(id); if (s.seenQ.length > 5000) s.seen.delete(s.seenQ.shift()); return true; }
function onMsg(s, m) {
  try {
    if (m.type !== ThreadType.Group) return;  // groups only: private chats are never read
    const cid = 'zl:' + m.threadId; if (!s.follow.has(cid)) return;
    const d = m.data || {}; if (!d.msgId || !markSeen(s, cid + ':' + d.msgId)) return;
    let text = '', media = null;
    if (typeof d.content === 'string') text = d.content; else if (d.content && typeof d.content === 'object') { media = String(d.msgType || 'attachment').replace(/^chat\./, '').slice(0, 20); text = String(d.content.title || d.content.description || '').slice(0, 2000); }
    if (!text && !media) return;
    const c = s.chats[cid] || {}; c.last_at = now(); s.chats[cid] = c;
    if (BUF.length >= 5000) return;
    BUF.push({ tenant: s.tenant, staff: s.staff, provider: 'zalo', chat: cid, chat_name: c.name || null, kind: 'group', id: String(d.msgId), sender: d.dName || null,
      sender_id: d.uidFrom ? String(d.uidFrom) : null, from_me: !!m.isSelf, ts: +d.ts || now(), text: text.slice(0, 8000), media });
  } catch (e) { log('msg handler error', e && e.name); }
}

async function syncChats(s) {
  const all = await s.api.getAllGroups(); const ids = Object.keys((all && all.gridVerMap) || {}); const out = {};
  for (let i = 0; i < ids.length && i < 500; i += 50) {
    const r = await s.api.getGroupInfo(ids.slice(i, i + 50)); const M = (r && r.gridInfoMap) || {};
    for (const [id, g] of Object.entries(M)) out['zl:' + id] = { name: String(g.name || '').slice(0, 200), kind: 'group', members: g.totalMember || null, last_at: (s.chats['zl:' + id] || {}).last_at || null };
    await new Promise(r => setTimeout(r, 1000));
  }
  s.chats = out; s.last_sync = now(); s.save();
}

async function becameConnected(s, api) {
  s.api = api; s.status = 'connected'; s.error = null; s.qr = null; s.abort = null; s.save(); log('session', s.key, 'connected');
  const L = api.listener;
  L.on('message', m => onMsg(s, m));
  L.on('closed', code => { if (S.get(s.key) !== s) return; if (code === 3000 || code === 3003) { s.status = 'needs_reconnect'; s.error = 'Zalo was opened on another Zalo Web/PC session - connect again'; log('session', s.key, 'taken over', code); }
    else if (s.status === 'connected') { s.status = 'error'; s.error = 'connection closed'; log('session', s.key, 'closed', code); } });
  L.on('error', e => log('listener error', s.key, e && e.name));
  L.start({ retryOnClose: true });
  try { await syncChats(s); } catch (e) { log('sync', s.key, 'failed', e && e.name); }
}

async function stop(key, forget) {
  const s = S.get(key); S.delete(key);
  if (s) { try { s.abort && s.abort(); } catch (e) {} try { s.api && s.api.listener.stop(); } catch (e) {} }
  if (forget || !(s && s.status === 'connected')) fs.rmSync(dirOf(key), { recursive: true, force: true });  // never leave half-logins behind
}

async function startQR(key, tenant, staff) {
  const cur = S.get(key); if (cur && cur.status === 'connected') return cur;
  await stop(key, false);
  if (S.size >= MAX) { const e = new Error(`max ${MAX} Zalo sessions`); e.code = 409; throw e; }
  const s = new Sess(key, tenant, staff); S.set(key, s); s.save(); let tries = 0;
  const z = new Zalo(opts);
  z.loginQR({ userAgent: UA, language: 'vi' }, ev => {
    if (S.get(key) !== s) { try { ev.actions && ev.actions.abort(); } catch (e) {} return; }
    if (ev.actions && ev.actions.abort) s.abort = ev.actions.abort;
    if (ev.type === Q.QRCodeGenerated) { s.qr = 'data:image/png;base64,' + ev.data.image; s.qr_at = now(); s.status = 'qr'; }
    else if (ev.type === Q.QRCodeExpired) { if (++tries < 3) ev.actions.retry(); else { s.status = 'expired'; s.error = 'QR expired - press Connect again'; s.qr = null; ev.actions.abort(); } }
    else if (ev.type === Q.QRCodeScanned) { s.status = 'scanned'; s.qr = null; }
    else if (ev.type === Q.QRCodeDeclined) { s.status = 'error'; s.error = 'login declined on the phone'; s.qr = null; ev.actions.abort(); }
    else if (ev.type === Q.GotLoginInfo) { fs.mkdirSync(dirOf(key), { recursive: true, mode: 0o700 }); fs.writeFileSync(credsPath(key), JSON.stringify({ cookie: ev.data.cookie, imei: ev.data.imei, userAgent: ev.data.userAgent }), { mode: 0o600 }); }
  }).then(api => { if (S.get(key) === s) return becameConnected(s, api); try { api.listener.stop(); } catch (e) {} })
    .catch(e => { if (S.get(key) === s && s.status !== 'expired' && s.status !== 'error') { s.status = 'error'; s.error = 'Zalo login failed'; } log('qr', key, 'ended', e && e.name); });
  for (let i = 0; i < 30 && s.status === 'starting'; i++) await new Promise(r => setTimeout(r, 500));
  return s;
}

async function resumeAll() {
  if (!fs.existsSync(SESS)) return;
  for (const k of fs.readdirSync(SESS)) {
    if (!okKey(k) || S.has(k)) continue;
    try {
      const m = JSON.parse(fs.readFileSync(path.join(dirOf(k), 'palverse-meta.json'), 'utf8'));
      if (!fs.existsSync(credsPath(k))) { fs.rmSync(dirOf(k), { recursive: true, force: true }); continue; }
      const s = new Sess(k, m.tenant, m.staff); s.follow = new Set(m.follow || []); s.last_sync = m.last_sync; S.set(k, s);
      try { const api = await new Zalo(opts).login(JSON.parse(fs.readFileSync(credsPath(k), 'utf8'))); await becameConnected(s, api); }
      catch (e) { s.status = 'logged_out'; s.error = 'Zalo ended this login - connect again'; log('resume', k, 'failed', e && e.name); }
    } catch (e) { log('resume', k, 'bad meta'); }
  }
}

async function flush() {
  if (!BUF.length) return; const items = BUF.slice(0, 500); BUF = BUF.slice(500);
  try { const r = await fetch(PV + '/api/channels/_ingest', { method: 'POST', headers: { 'content-type': 'application/json', authorization: 'Bearer ' + TOKEN }, body: JSON.stringify({ items }), signal: AbortSignal.timeout(20000) });
    if (r.status !== 200) throw new Error('HTTP ' + r.status); }
  catch (e) { log('push failed', e.message, items.length, 'queued'); BUF = items.concat(BUF).slice(0, 5000); }
}

let n = 0;
setInterval(async () => {
  n++; await flush();
  for (const s of [...S.values()]) {  // auto-stop: unfinished logins after 6 min, failed sessions after 30 min (memory only; saved logins stay for reconnect)
    if (/^(starting|qr|scanned|expired|error)$/.test(s.status) && !fs.existsSync(credsPath(s.key)) && now() - s.started > 6 * 60000) await stop(s.key, false);
    else if (/^(logged_out|needs_reconnect|error)$/.test(s.status) && now() - s.started > 30 * 60000) { try { s.api && s.api.listener.stop(); } catch (e) {} s.api = null; }
  }
  if (n % 240 === 0) for (const s of S.values()) if (s.status === 'connected') { try { await syncChats(s); } catch (e) {} }  // hourly
}, 15000);

const J = (res, c, o) => { res.writeHead(c, { 'content-type': 'application/json' }); res.end(JSON.stringify(o)); };
const body = req => new Promise(ok => { let b = ''; req.on('data', d => { b += d; if (b.length > 1 << 20) req.destroy(); }); req.on('end', () => { try { ok(JSON.parse(b || '{}')); } catch (e) { ok({}); } }); });
const tokOk = h => { const a = Buffer.from(h || ''), b = Buffer.from('Bearer ' + TOKEN); return a.length === b.length && crypto.timingSafeEqual(a, b); };

http.createServer(async (req, res) => {
  try {
    const u = new URL(req.url, 'http://x'), p = u.pathname.split('/').filter(Boolean), m = req.method;
    if (u.pathname === '/health') return J(res, 200, { ok: true, sessions: S.size, connected: [...S.values()].filter(s => s.status === 'connected').length, max: MAX, uptime_s: Math.round((now() - T0) / 1000), queued: BUF.length, rss_mb: Math.round(process.memoryUsage().rss / 1048576) });
    if (!tokOk(req.headers.authorization)) return J(res, 401, { error: 'invalid token' });
    if (p[0] !== 'sessions') return J(res, 404, { error: 'not found' });
    if (p.length === 1 && m === 'GET') { const t = u.searchParams.get('tenant'); return J(res, 200, { sessions: [...S.values()].filter(s => !t || s.tenant === t).map(s => ({ staff: s.staff, ...s.pub() })) }); }
    const k = p[1], rest = p[2] || '', s = S.get(k);
    if (!okKey(k)) return J(res, 404, { error: 'bad key' });
    if (rest === 'status' && m === 'GET') return J(res, 200, s ? s.pub() : { status: 'disconnected' });
    if (rest === '' && m === 'DELETE') { await stop(k, true); return J(res, 200, { status: 'disconnected' }); }
    if (rest === 'cancel' && m === 'POST') { if (s && s.status === 'connected') return J(res, 409, { error: 'connected; use DELETE to disconnect' }); await stop(k, false); return J(res, 200, { status: 'disconnected' }); }
    if (rest === 'qr' && m === 'POST') { const b = await body(req); try { const s2 = await startQR(k, String(b.tenant), String(b.staff)); return J(res, 200, s2.pub()); } catch (e) { return J(res, e.code || 503, { error: e.code ? e.message : 'cannot reach Zalo right now - try again' }); } }
    if (rest === 'follow' && m === 'PUT') { if (!s) return J(res, 409, { error: 'not connected' }); const b = await body(req); s.follow = new Set((b.ids || []).filter(x => /^zl:\d{1,25}$/.test(String(x)))); s.save(); return J(res, 200, { followed: s.follow.size }); }
    if (rest === 'chats' && m === 'GET') { if (!s || s.status !== 'connected') return J(res, 409, { error: 'not connected' });
      if (u.searchParams.get('refresh') === '1' || !Object.keys(s.chats).length) await syncChats(s);
      return J(res, 200, { last_sync: s.last_sync, chats: Object.entries(s.chats).map(([id, c]) => ({ id, ...c })) }); }
    return J(res, 405, { error: 'method not allowed' });
  } catch (e) { log('handler error', e && e.name); J(res, 500, { error: 'Zalo service error' }); }
}).listen(PORT, '0.0.0.0', () => { log('palverse-zalo listening on', PORT); fs.mkdirSync(SESS, { recursive: true }); resumeAll(); });
process.on('unhandledRejection', e => log('unhandled', e && e.name));
