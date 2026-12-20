// Build-time backport onto baileys@7.0.0-rc14 compiled lib (fails the build if a pattern is missing).
// 1) WhiskeySockets/Baileys PR #2765: handle <notification type="companion_reg_refresh"> (rotate adv secret, re-render QR).
//    Without it the phone shows "Couldn't link device / check your connection" after scanning (issue #2737).
// 2) PR #2765 messages-recv: allow acks before creds.me is set.  3) #2600/#2602 guard: link_code_companion_reg without pairing data.
import fs from 'node:fs';
const L = 'node_modules/baileys/lib/Socket/';
function rep(f, a, b) { const p = L + f, s = fs.readFileSync(p, 'utf8'); if (!s.includes(a)) { console.error('patch-baileys: pattern missing in ' + f + ': ' + a.slice(0, 60)); process.exit(1); } fs.writeFileSync(p, s.replace(a, b)); }
rep('socket.js', 'const advB64 = creds.advSecretKey;',
  "let curRef; refreshPairingQR = () => { if (curRef && ws.isOpen) ev.emit('connection.update', { qr: buildPairingQRData(curRef, noiseKeyB64, identityKeyB64, creds.advSecretKey, browser) }); };");
rep('socket.js', 'const qr = buildPairingQRData(ref, noiseKeyB64, identityKeyB64, advB64, browser);',
  'curRef = ref; const qr = buildPairingQRData(ref, noiseKeyB64, identityKeyB64, creds.advSecretKey, browser);');
rep('socket.js', "ws.on('CB:iq,,pair-success',",
  `let refreshPairingQR;
    ws.on('CB:notification,type:companion_reg_refresh', (node) => { try {
        if (!(getBinaryNodeChild(node, 'companion_reg_refresh') || getBinaryNodeChild(node, 'pair-device-rotate-qr'))) { logger.warn('companion_reg_refresh without expected child; ignoring'); return; }
        if (creds.me) return;
        creds.advSecretKey = require_crypto_randomBytes(32).toString('base64');
        ev.emit('creds.update', { advSecretKey: creds.advSecretKey });
        ev.emit('connection.update', { palverseRegRefresh: true });
        refreshPairingQR?.();
    } catch (e) { logger.warn({ e: e?.message }, 'companion_reg_refresh failed'); } });
    ws.on('CB:iq,,pair-success',`);
{ const p = L + 'socket.js'; let s = fs.readFileSync(p, 'utf8'); s = "import { randomBytes as require_crypto_randomBytes } from 'crypto';\n" + s; fs.writeFileSync(p, s); }
rep('messages-recv.js', 'buildAckStanza(node, errorCode, authState.creds.me.id)', 'buildAckStanza(node, errorCode, authState.creds.me?.id)');
rep('messages-recv.js', "const linkCodeCompanionReg = getBinaryNodeChild(node, 'link_code_companion_reg');",
  "const linkCodeCompanionReg = getBinaryNodeChild(node, 'link_code_companion_reg'); if (!linkCodeCompanionReg || !getBinaryNodeChildBuffer(linkCodeCompanionReg, 'link_code_pairing_ref') || !getBinaryNodeChildBuffer(linkCodeCompanionReg, 'primary_identity_pub') || !authState.creds.pairingEphemeralKeyPair) break;");
console.log('patch-baileys: ok');
