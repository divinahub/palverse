// palverse-wa (v112): READ-ONLY WhatsApp reader for Palverse Channels. Uses Baileys (WhatsApp Web multi-device over WebSocket, no browser).
// Rules: this file never sends messages, reactions, read receipts or "online" presence. Only followed chats are stored (pushed to palverse).
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
import makeWASocket, { useMultiFileAuthState, DisconnectReason, Browsers, fetchLatestWaWebVersion, fetchLatestBaileysVersion } from 'baileys';
import QR from 'qrcode'; import pino from 'pino';

const PORT = 8793, SESS = process.env.WA_SESSIONS || '/sessions', PV = (process.env.PV_URL || 'http://palverse-web:80').replace(/\/$/, '');
const MAX = +process.env.WA_MAX_SESSIONS || 5, RSS_MAX = (+process.env.WA_RSS_MB || 1100) * 1048576, LIFE_MS = (+process.env.WA_RESTART_H || 6) * 3600e3;
const SYNC_MS = 15 * 60e3, FLUSH_MS = 60e3, JOB_MS = 20e3;
const TOKEN = fs.readFileSync(process.env.WA_TOKEN_FILE || '/secrets/token.txt', 'utf8').trim();
const log = pino({ level: process.env.WA_LOG || 'info' }), quiet = pino({ level: 'silent' });
const S = new Map(); let BUF = [];
const T0 = Date.now(), eq = (a, b) => a.length === b.length && Buffer.from(a).equals(Buffer.from(b));
const okKey = k => /^[A-Za-z0-9_-]{1,120}$/.test(k), dirOf = k => path.join(SESS, k);
const tmo = (p, ms = JOB_MS, what = 'job') => Promise.race([p, new Promise((_, r) => setTimeout(() => r(new Error(what + ' timed out')), ms))]);
const wfile = (f, o) => { fs.writeFileSync(f, JSON.stringify(o), { mode: 0o600 }); fs.chmodSync(f, 0o600); };

function meta(s) { return { follow: [...s.follow], chats: Object.fromEntries(s.chats), phone: s.phone, lastSync: s.lastSync, tenant: s.tenant, staff: s.staff }; }
const saveMeta = s => { try { wfile(path.join(dirOf(s.key), 'palverse-meta.json'), meta(s)); } catch (e) {} };
function pub(s) { if (!s) return { status: 'disconnected' };
  return { status: s.status, phone: s.phone || null, qr: s.status === 'qr' ? s.qrSvg : undefined, qr_at: s.qrAt || null, pairing_code: s.status === 'pairing' ? s.pairCode : undefined, last_sync: s.lastSync || null, error: s.lastError || null, followed: s.follow.size }; }

function chatKind(jid) { return jid.endsWith('@newsletter') ? 'channel' : jid.endsWith('@g.us') ? 'group' : null; }
function upsertChat(s, jid, o) { if (!chatKind(jid)) return; const c = s.chats.get(jid) || { name: null, kind: chatKind(jid), members: null, last_at: null }; Object.assign(c, Object.fromEntries(Object.entries(o).filter(([, v]) => v != null))); s.chats.set(jid, c); }

function extract(m) {  // text/caption + media type only; never downloads media
  let x = m.message || {}; if (x.ephemeralMessage) x = x.ephemeralMessage.message || {}; if (x.viewOnceMessage) x = x.viewOnceMessage.message || {}; if (x.viewOnceMessageV2) x = x.viewOnceMessageV2.message || {};
  if (x.protocolMessage || x.reactionMessage || x.senderKeyDistributionMessage && Object.keys(x).length === 1) return null;
  const M = { imageMessage: 'image', videoMessage: 'video', audioMessage: 'audio', documentMessage: 'document', stickerMessage: 'sticker', locationMessage: 'location', contactMessage: 'contact', pollCreationMessage: 'poll', pollCreationMessageV3: 'poll' };
  const mk = Object.keys(x).find(k => M[k]); const text = x.conversation || x.extendedTextMessage?.text || (mk && (x[mk].caption || x[mk].name || x[mk].fileName)) || '';
  if (!text && !mk) return null; return { text: String(text).slice(0, 8000), media: mk ? M[mk] : null };
}

function onMessages(s, msgs) {
  for (const m of msgs || []) { const jid = m.key?.remoteJid; if (!jid || !chatKind(jid)) continue;
    const ts = (+m.messageTimestamp || 0) * 1000 || Date.now(); upsertChat(s, jid, { last_at: Math.max(ts, s.chats.get(jid)?.last_at || 0) });
    if (!s.follow.has(jid)) continue;  // only followed chats are kept
    const e = extract(m); if (!e) continue;
    BUF.push({ tenant: s.tenant, staff: s.staff, chat: jid, chat_name: s.chats.get(jid)?.name || null, kind: chatKind(jid), id: m.key.id, sender: m.pushName || null, sender_id: m.key.participant || null, from_me: !!m.key.fromMe, ts, ...e });  // v114: from_me lets Insights skip the spare number's own messages
  }
  if (BUF.length > 5000) BUF = BUF.slice(-5000);
}

async function refreshChats(s) { if (s.status !== 'connected' || !s.sock) return;
  try { const g = await tmo(s.sock.groupFetchAllParticipating(), JOB_MS, 'group list'); for (const [jid, v] of Object.entries(g || {})) upsertChat(s, jid, { name: v.subject, members: v.size || v.participants?.length }); } catch (e) { log.warn({ k: s.key, e: e.message }, 'groups'); }
  for (const [jid, c] of s.chats) if (c.kind === 'channel') { try { const md = await tmo(s.sock.newsletterMetadata('jid', jid), 10e3, 'channel info'); if (md) upsertChat(s, jid, { name: md.name || md.thread_metadata?.name?.text, members: +(md.subscribers || md.thread_metadata?.subscribers_count) || null }); } catch (e) {} }
  for (const jid of s.follow) if (jid.endsWith('@newsletter')) {  // channels: fetch the latest posts (read-only query)
    try { const r = await tmo(s.sock.newsletterFetchMessages(jid, 30), JOB_MS, 'channel posts'); const arr = Array.isArray(r) ? r : r?.messages || [];
      onMessages(s, arr.map(x => ({ ...x, key: { ...(x.key || {}), remoteJid: jid, id: x.key?.id || String(x.server_id || x.id || '') } })).filter(x => x.key.id)); } catch (e) {} }
  s.lastSync = Date.now(); saveMeta(s);
}

async function start(key, tenant, staff) {
  let s = S.get(key); if (s && s.sock && !['logged_out', 'banned', 'disconnected', 'needs_rescan'].includes(s.status)) return s;
  if (!s && [...S.values()].filter(x => x.sock).length >= MAX) throw Object.assign(new Error(`at most ${MAX} WhatsApp sessions at once`), { code: 429 });
  const dir = dirOf(key); fs.mkdirSync(dir, { recursive: true, mode: 0o700 }); fs.chmodSync(dir, 0o700);
  let old = {}; try { old = JSON.parse(fs.readFileSync(path.join(dir, 'palverse-meta.json'), 'utf8')); } catch (e) {}
  s = s || { key, tenant: tenant || old.tenant, staff: staff || old.staff, follow: new Set(old.follow || []), chats: new Map(Object.entries(old.chats || {})), phone: old.phone || null, lastSync: old.lastSync || null };
  s.status = 'starting'; s.stopping = false; s.lastError = null; S.set(key, s); saveMeta(s);
  const { state, saveCreds } = await useMultiFileAuthState(dir);
  // v112: fetchLatestBaileysVersion can be stale and block linking (Baileys #2679); prefer the live WA Web version
  let version; try { version = (await tmo(fetchLatestWaWebVersion({}), 8e3)).version; } catch (e) {}
  if (!version) try { version = (await tmo(fetchLatestBaileysVersion(), 8e3)).version; } catch (e) {}
  log.info({ key, version: (version || []).join('.'), registered: !!state.creds.registered }, 'wa start')
  const sock = makeWASocket({ auth: state, version, logger: quiet, browser: Browsers.macOS('Chrome'), printQRInTerminal: false,
    markOnlineOnConnect: false, syncFullHistory: false, shouldSyncHistoryMessage: () => false, fireInitQueries: true, generateHighQualityLinkPreview: false,
    getMessage: async () => undefined, connectTimeoutMs: JOB_MS, defaultQueryTimeoutMs: JOB_MS });
  s.sock = sock;
  sock.ev.on('creds.update', async () => { await saveCreds(); try { for (const f of fs.readdirSync(dir)) fs.chmodSync(path.join(dir, f), 0o600); } catch (e) {} });
  sock.ev.on('connection.update', async u => {
    // info log: states/codes only — never QR contents, keys, creds or message text
    if (u.connection || u.isNewLogin || u.palverseRegRefresh || u.lastDisconnect) log.info({ key, connection: u.connection, isNewLogin: u.isNewLogin, regRefresh: u.palverseRegRefresh, code: u.lastDisconnect?.error?.output?.statusCode, err: u.lastDisconnect?.error?.message }, 'wa connection.update');
    if (u.isNewLogin) log.info({ key }, 'wa pair-success');
    if (u.qr && s.mode === 'code') { s.qrAt = s.qrAt || Date.now(); return; }
    if (u.qr) { s.status = 'qr'; s.qrAt = Date.now(); s.qrSvg = await QR.toString(u.qr, { type: 'svg', margin: 1 }); }
    if (u.connection === 'open') { s.status = 'connected'; s.qrSvg = null; s.phone = '+' + String(sock.user?.id || '').split(/[:@]/)[0]; saveMeta(s); setTimeout(() => refreshChats(s), 3000); }
    if (u.connection === 'close') { const code = u.lastDisconnect?.error?.output?.statusCode; s.sock = null;
      if (s.stopping) return;
      if (code === DisconnectReason.restartRequired) { s.status = 'starting'; s.lastError = null; s.mode = null; s.pairCode = null; start(key).catch(e => { s.status = 'needs_rescan'; s.lastError = e.message; }); }
      else if (code === DisconnectReason.loggedOut) { s.status = 'logged_out'; s.lastError = 'logged out from the phone — scan again'; wipeCreds(key); }
      else if (code === DisconnectReason.forbidden || code === 403) { s.status = 'banned'; s.lastError = 'WhatsApp refused this number (possibly banned)'; }
      else if (code === DisconnectReason.timedOut && !state.creds.registered) { s.status = 'needs_rescan'; s.lastError = s.mode === 'code' ? 'pairing code expired — try again' : 'QR expired — press Connect again'; wipeCreds(key); }
      else if (code === DisconnectReason.connectionReplaced) { s.status = 'needs_rescan'; s.lastError = 'another WhatsApp Web session replaced this one'; }
      else { s.status = 'reconnecting'; s.lastError = 'connection dropped (' + (code || '?') + ')'; setTimeout(() => !s.stopping && start(key).catch(e => { s.status = 'needs_rescan'; s.lastError = e.message; }), 5000); }
    }
  });
  sock.ev.on('messages.upsert', ({ messages }) => onMessages(s, messages));
  sock.ev.on('chats.upsert', cs => cs.forEach(c => upsertChat(s, c.id, { name: c.name })));
  sock.ev.on('chats.update', cs => cs.forEach(c => upsertChat(s, c.id, { name: c.name })));
  sock.ev.on('groups.update', gs => gs.forEach(g => upsertChat(s, g.id, { name: g.subject })));
  sock.ev.on('messaging-history.set', ({ chats }) => (chats || []).forEach(c => upsertChat(s, c.id, { name: c.name })));
  return s;
}
function wipeCreds(key) { try { fs.rmSync(dirOf(key), { recursive: true, force: true }); } catch (e) {} }
async function stop(key, logout) { const s = S.get(key); if (s) { s.stopping = true;
    try { if (logout && s.sock) await tmo(s.sock.logout(), 10e3, 'logout'); } catch (e) {} try { s.sock?.end(undefined); } catch (e) {} s.sock = null; }
  S.delete(key); wipeCreds(key); }

async function flush() { if (!BUF.length) return; const items = BUF.splice(0, 500);
  try { const r = await tmo(fetch(PV + '/api/channels/_ingest', { method: 'POST', headers: { authorization: 'Bearer ' + TOKEN, 'content-type': 'application/json' }, body: JSON.stringify({ items }) }), JOB_MS, 'push');
    if (!r.ok) throw new Error('palverse ' + r.status); } catch (e) { BUF = items.concat(BUF).slice(-5000); log.warn({ e: e.message }, 'push failed'); } }

const body = req => new Promise((ok, no) => { let d = ''; req.on('data', c => { d += c; if (d.length > 1e6) req.destroy(); }); req.on('end', () => { try { ok(d ? JSON.parse(d) : {}); } catch (e) { ok({}); } }); req.on('error', no); });
const J = (res, c, o) => { res.writeHead(c, { 'content-type': 'application/json', 'cache-control': 'no-store' }); res.end(JSON.stringify(o)); };
http.createServer(async (req, res) => {
  try {
    const u = new URL(req.url, 'http://x'), p = u.pathname.split('/').filter(Boolean), m = req.method;
    if (u.pathname === '/health') return J(res, 200, { ok: true, sessions: S.size, connected: [...S.values()].filter(s => s.status === 'connected').length, max: MAX, rss_mb: Math.round(process.memoryUsage().rss / 1048576), uptime_s: Math.round((Date.now() - T0) / 1000), queued: BUF.length });
    if (!eq(String(req.headers.authorization || ''), 'Bearer ' + TOKEN)) return J(res, 401, { error: 'unauthorized' });
    if (p[0] === 'sessions' && p.length === 1 && m === 'GET') { const t = u.searchParams.get('tenant'); return J(res, 200, { sessions: [...S.values()].filter(s => !t || s.tenant === t).map(s => ({ key: s.key, tenant: s.tenant, staff: s.staff, ...pub(s), qr: undefined })) }); }
    if (p[0] !== 'sessions' || !okKey(p[1] || '')) return J(res, 404, { error: 'not found' });
    const key = p[1], s = S.get(key), rest = p.slice(2).join('/');
    if (rest === 'connect' && m === 'POST') { const b = await body(req); const x = await start(key, b.tenant, b.staff);
      for (let i = 0; i < 30 && !['qr', 'connected', 'banned', 'logged_out', 'needs_rescan'].includes(x.status); i++) await new Promise(r => setTimeout(r, 500));
      return J(res, 200, pub(x)); }
    if (rest === 'pair' && m === 'POST') { const b = await body(req); const ph = String(b.phone || '').replace(/[\s()+.-]/g, '');
      if (!/^[1-9]\d{7,14}$/.test(ph)) return J(res, 400, { error: 'phone must be the full number with country code, digits only (8–15 digits)' });
      if (s && s.status === 'connected') return J(res, 409, { error: 'already connected' });
      if (s) await stop(key, false);
      const x = await start(key, b.tenant, b.staff); x.mode = 'code';
      for (let i = 0; i < 30 && !['qr', 'connected', 'banned', 'logged_out', 'needs_rescan'].includes(x.status) && !x.qrAt; i++) await new Promise(r => setTimeout(r, 500));
      if (!x.sock) return J(res, 502, { error: 'WhatsApp session did not start', ...pub(x) });
      try { const c = await tmo(x.sock.requestPairingCode(ph), JOB_MS, 'pairing code'); x.pairCode = String(c); x.status = 'pairing'; x.qrSvg = null; log.info({ key }, 'wa pairing code issued'); }
      catch (e) { log.warn({ key, e: e.message }, 'pairing code failed'); return J(res, 502, { error: 'WhatsApp did not issue a code: ' + e.message }); }
      return J(res, 200, pub(x)); }
    if (rest === 'status' && m === 'GET') return J(res, 200, pub(s));
    if (rest === 'chats' && m === 'GET') { if (!s || s.status !== 'connected') return J(res, 409, { error: 'not connected', ...pub(s) });
      if (u.searchParams.get('refresh') === '1' || !s.lastSync) await refreshChats(s);
      return J(res, 200, { last_sync: s.lastSync, chats: [...s.chats].map(([jid, c]) => ({ jid, ...c, following: s.follow.has(jid) })) }); }
    if (rest === 'follow' && m === 'PUT') { if (!s) return J(res, 409, { error: 'not connected' }); const b = await body(req); s.follow = new Set((b.jids || []).filter(j => chatKind(String(j)))); saveMeta(s); return J(res, 200, { followed: s.follow.size }); }
    if (rest === '' && m === 'DELETE') { await stop(key, true); return J(res, 200, { status: 'disconnected' }); }
    if (rest === 'cancel' && m === 'POST') { if (s && s.status === 'connected') return J(res, 409, { error: 'connected; use DELETE to disconnect' }); await stop(key, false); return J(res, 200, { status: 'disconnected' }); }
    return J(res, 404, { error: 'not found' });
  } catch (e) { J(res, e.code === 429 ? 429 : 500, { error: e.code === 429 ? e.message : 'internal error' }); log.error({ e: e.message }, 'req'); }
}).listen(PORT, () => log.warn('palverse-wa listening on ' + PORT));

setInterval(flush, FLUSH_MS);
setInterval(() => { for (const s of S.values()) refreshChats(s); }, SYNC_MS);
setInterval(async () => { const big = process.memoryUsage().rss > RSS_MAX, old = Date.now() - T0 > LIFE_MS;
  if (big || old) { log.warn({ big, old }, 'planned restart'); await flush(); for (const s of S.values()) { s.stopping = true; try { s.sock?.end(undefined); } catch (e) {} } process.exit(0); } }, 60e3);
// resume registered sessions after a restart (creds stay on the mounted volume)
try { for (const k of fs.readdirSync(SESS)) { if (!okKey(k)) continue; try { const c = JSON.parse(fs.readFileSync(path.join(dirOf(k), 'creds.json'), 'utf8')); if (c.registered || c.me) start(k).catch(() => {}); else wipeCreds(k); } catch (e) { wipeCreds(k); } } } catch (e) {}
