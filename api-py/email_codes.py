"""Palverse Cloud accounts by email + password, confirmed with a 6-digit code sent by email (2026-12-21).

- Sign up: POST /api/auth/signup {email, password} keeps the password (hashed) with a code and mails the code;
  POST /api/auth/signup/verify {email, code} makes the account (accounts.set_password) and the caller then makes the free workspace.
- Forgot password: POST /api/auth/reset {email} mails a code when the email has an account or a workspace (also people who signed
  in with Google before, so they can set a password); POST /api/auth/reset/verify {email, code, password} sets it.
Codes: 10 minutes, single use, 5 wrong tries end them; one live code per email and purpose (a new one replaces it); at most one email a
minute and 5 an hour per address, 20 an hour per IP. Kept in auth_tokens {hash: 'otp:<purpose>:<email>', code (sha256), tries, pw?}.
Mail: SMTP from /secrets/smtp.json {host, port: 465, user, password, from_address, from_name}. Without it (local development) the code
is printed in the API log instead. The logo (email_logo.png) travels inside the email as an inline attachment (cid:), never
loaded from a website: Gmail held a first version that loaded its logo picture from a domain other than the sender's."""
import asyncio, hashlib, hmac, json, os, secrets, smtplib, ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html import escape

import accounts as ACC

TTL_MIN, MAX_TRIES = 10, 5
LOGO_CID = 'palverse-logo@palverse.io'
LOGO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'email_logo.png')
_sent: dict = {}  # (kind, key) -> [ms]: codes mailed, per address and per IP


def smtp_cfg(A):
    try: return json.load(open(f'{A.SEC}/smtp.json', encoding='utf-8'))
    except Exception: return None


# ---------------------------------------------------------------- the email (table layout, inline styles: Gmail, Outlook, Apple Mail)
NAVY, ACCENT, INK, MUTED, SOFT, PANEL, LINE = '#0B1324', '#D4F08A', '#0B0F2A', '#5B6072', '#8A8FA0', '#F3F4F8', '#E4E5EA'
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "'SFMono-Regular',Menlo,Consolas,'Courier New',monospace"
LEAD = {'signup': 'Use the following code to confirm your email and finish creating your Palverse Cloud account.',
        'reset': 'Use the following code to set a new password for your Palverse Cloud account.'}


def _row(icon, title, note):
    return (f'<tr><td valign="top" width="42" style="padding:0 12px 12px 0">'
            f'<div style="width:34px;height:34px;line-height:34px;text-align:center;background:{PANEL};border-radius:8px;font-size:16px">{icon}</div></td>'
            f'<td valign="top" style="padding:0 0 12px;font-family:{FONT}">'
            f'<div style="font-size:14px;font-weight:600;color:{INK}">{escape(title)}</div>'
            f'<div style="font-size:13px;line-height:18px;color:{MUTED};padding-top:2px">{escape(note)}</div></td></tr>')


def code_email(code, purpose, site):
    """(subject, text, html) for a sign-up or password-reset code. site: https://palverse.io (logo and links)."""
    lead, year, c = LEAD[purpose], datetime.now(timezone.utc).year, escape(str(code))
    subject = 'Your Palverse verification code'
    expires = 'Expires in 10 minutes · Single use only'
    warning = "Do not share this code with anyone. If you didn't request this code, you can safely ignore this email."
    rows = [('&#129302;', '5 AI agents', 'Your Business Owner agent included; it helps you build the rest of the team.'),
            ('&#129504;', '1 brain', 'Your own Claude or ChatGPT plan, or an OpenAI, Anthropic or Fireworks AI key.'),
            ('&#128190;', '100 MB storage', 'For your agents\u2019 files and work.')] if purpose == 'signup' else []
    text = (f'Your verification code: {code}\n\n{lead}\n{expires}\n\n{warning}\n\n'
            + (''.join(f'- {t}: {n}\n' for _, t, n in rows) + '\n' if rows else '')
            + f'Palverse · Your AI team, working live in one office.\n© {year} Palverse\n{site}\n')
    extra = (f'''<tr><td style="padding:18px 16px 0">
  <div style="font-family:{FONT};font-size:15px;font-weight:600;color:{INK};padding-bottom:12px">Your free workspace</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{''.join(_row(*r) for r in rows)}</table>
  <div style="font-family:{FONT};font-size:12px;color:{SOFT};padding:0 0 20px">AI work runs on the AI account you connect, billed by that provider.</div>
</td></tr>''' if rows else '<tr><td style="padding:0 0 20px"></td></tr>')
    s = escape(site)
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{escape(subject)}</title></head>
<body style="margin:0;padding:0;background:#FFFFFF">
<div style="display:none;max-height:0;overflow:hidden">{escape(lead)} {c}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;margin:0 auto;background:#FFFFFF">
<tr><td style="background:{NAVY};border-bottom:3px solid {ACCENT}" align="center">
  <div style="padding:28px 16px 24px">
    <img src="cid:{LOGO_CID}" width="64" height="64" alt="Palverse" style="display:block;margin:0 auto;width:64px;height:64px;border:0">
    <div style="font-family:{FONT};font-size:24px;font-weight:600;color:{ACCENT};padding-top:14px">Palverse</div>
    <div style="font-family:{FONT};font-size:13px;color:#B7C2D9;letter-spacing:.2px;padding-top:6px">You have the vision. Your AI team does the work.</div>
  </div>
</td></tr>
<tr><td align="center" style="padding:24px 16px 0;font-family:{FONT}">
  <div style="font-size:19px;font-weight:600;color:{INK}">Your verification code</div>
  <div style="font-size:14px;line-height:20px;color:{MUTED};padding-top:8px">{escape(lead)}</div>
</td></tr>
<tr><td style="padding:18px 16px 0">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PANEL};border-radius:10px">
  <tr><td align="center" style="padding:18px 8px;font-family:{MONO};font-size:32px;font-weight:700;letter-spacing:8px;color:{INK}">{c}</td></tr>
  </table>
</td></tr>
<tr><td align="center" style="padding:12px 16px 0;font-family:{FONT};font-size:13px;color:{SOFT}">&#128339;&nbsp;{escape(expires)}</td></tr>
<tr><td style="padding:14px 16px 0;font-family:{FONT};font-size:13px;line-height:19px;color:{MUTED}">
  <div style="padding-bottom:18px;border-bottom:1px solid {LINE}">{escape(warning)}</div></td></tr>
{extra}
<tr><td align="center" style="background:{NAVY};padding:18px 16px;font-family:{FONT}">
  <div style="font-size:15px;color:{ACCENT}">Palverse</div>
  <div style="font-size:12px;line-height:18px;color:#A9ACBD;padding-top:4px">Your AI team, working live in one office.<br>&copy; {year} Palverse</div>
  <div style="padding-top:4px"><a href="{s}" style="font-size:13px;color:{ACCENT};text-decoration:none">{escape(site.split('//')[-1])}</a></div>
</td></tr>
</table>
</body></html>'''
    return subject, text, html


def _smtp_send(cfg, to, subject, text, html):
    sender = cfg.get('from_address') or cfg['user']
    m = EmailMessage()
    m['From'] = formataddr((cfg.get('from_name') or 'Palverse', sender))
    m['To'], m['Subject'], m['Message-ID'], m['Date'] = to, subject, make_msgid(domain=sender.split('@')[-1]), formatdate(localtime=False)
    m.set_content(text); m.add_alternative(html, subtype='html')
    try:
        with open(LOGO_FILE, 'rb') as f: logo = f.read()
    except OSError: logo = None
    if logo:  # the html part becomes multipart/related with the logo, so nothing loads from a website
        m.get_payload()[1].add_related(logo, 'image', 'png', cid=f'<{LOGO_CID}>', filename='palverse.png', disposition='inline')
    port = int(cfg.get('port') or 465)
    if port == 465: s = smtplib.SMTP_SSL(cfg['host'], port, context=ssl.create_default_context(), timeout=30)
    else: s = smtplib.SMTP(cfg['host'], port, timeout=30); s.starttls(context=ssl.create_default_context())
    try: s.login(cfg['user'], cfg['password']); s.send_message(m)
    finally:
        try: s.quit()
        except Exception: pass


async def mail_code(A, to, code, purpose):
    """-> 'smtp' or 'log' (no smtp.json: local development prints the code)."""
    cfg = smtp_cfg(A)
    if not cfg:
        print(f'email code ({purpose}) for {to}: {code}  (no {A.SEC}/smtp.json: not mailed)', flush=True); return 'log'
    await asyncio.to_thread(_smtp_send, cfg, to, *code_email(code, purpose, A.ORIGINS[0] if A.ORIGINS else 'https://palverse.io'))
    return 'smtp'


# ---------------------------------------------------------------- codes
def _key(purpose, em): return f'otp:{purpose}:{em}'
def _digest(em, code): return hashlib.sha256(f'{em}:{code}'.encode()).hexdigest()


def _throttled(em, ip):
    n = ACC.now_ms()
    for k, lim, win in ((('to1', em), 1, 60000), (('to', em), 5, 3600000), (('ip', ip), 20, 3600000)):
        if len([x for x in _sent.get(k, []) if n - x < win]) >= lim: return True
    for k in (('to1', em), ('to', em), ('ip', ip)): _sent[k] = [x for x in _sent.get(k, []) if n - x < 3600000] + [n]
    return False


async def _issue(A, em, purpose, ip, extra=None):
    """-> (status, body). Makes and mails a new code (replacing any earlier one)."""
    if _throttled(em, ip): return 429, {'error': 'A code was sent a moment ago. Wait a minute, then ask for a new one.'}
    code = f'{secrets.randbelow(1_000_000):06d}'
    await ACC.tokens(A).update_one({'hash': _key(purpose, em)}, {'$set': {
        'email': em, 'purpose': 'otp_' + purpose, 'code': _digest(em, code), 'tries': 0, 'created': ACC.now_ms(),
        'expire_at': datetime.now(timezone.utc) + timedelta(minutes=TTL_MIN), **(extra or {})}}, upsert=True)
    try: how = await mail_code(A, em, code, purpose)
    except Exception as e:
        print('email code: send failed', type(e).__name__, flush=True)
        return 502, {'error': 'We could not send the email right now. Try again in a few minutes.'}
    body = {'ok': True, 'sent': True, 'email': em}
    if how == 'log' and getattr(A, 'DEV_LOGIN', False): body['dev_code'] = code  # local development only (localhost)
    return 200, body


async def _take(A, em, purpose, code):
    """(the stored code row, None) when `code` is right (it is used up), else (None, (status, body))."""
    d = await ACC.tokens(A).find_one({'hash': _key(purpose, em)})
    if not d or d['expire_at'].replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return None, (410, {'error': 'This code has expired. Ask for a new one.'})
    if not hmac.compare_digest(d['code'], _digest(em, str(code or '').strip())):
        tries = d.get('tries', 0) + 1
        if tries >= MAX_TRIES: await ACC.tokens(A).delete_one({'_id': d['_id']}); return None, (410, {'error': 'Too many wrong codes. Ask for a new one.'})
        await ACC.tokens(A).update_one({'_id': d['_id']}, {'$set': {'tries': tries}})
        left = MAX_TRIES - tries
        return None, (400, {'error': f'That code is not right. {left} {"tries" if left != 1 else "try"} left.'})
    if not (await ACC.tokens(A).delete_one({'_id': d['_id']})).deleted_count: return None, (410, {'error': 'This code was already used.'})
    return d, None


def _email(o): return str((o or {}).get('email') or '').strip().lower()


async def signup(A, o, ip):
    em, pw = _email(o), o.get('password')
    if not ACC.EMAIL_RE.fullmatch(em): return 400, {'error': 'Enter your email address.'}
    if (why := ACC.pw_problem(pw)): return 400, {'error': why}
    if (await ACC.users(A).find_one({'email': em}) or {}).get('pw'):
        return 409, {'error': 'There is already an account with this email. Sign in, or use Forgot password.'}
    name = ' '.join(str(o.get('name') or '').split())[:60]
    return await _issue(A, em, 'signup', ip, {'pw': ACC.hash_pw(pw), 'name': name})


async def signup_verify(A, o, ip):
    """-> (status, body, email or None): the account exists from now on (the caller makes its workspace)."""
    em = _email(o)
    if ACC.limited('otp', ip, 30, 15 * 60000): return 429, {'error': 'Too many tries. Wait 15 minutes.'}, None
    d, err = await _take(A, em, 'signup', o.get('code'))
    if err: ACC.failed('otp', ip); return (*err, None)
    await ACC.users(A).update_one({'email': em}, {'$set': {'pw': d['pw'], 'updated': ACC.now_ms(), 'verified': ACC.now_ms()},
                                                  '$setOnInsert': {'created': ACC.now_ms()}}, upsert=True)
    return 200, {'ok': True, 'email': em, 'name': d.get('name') or ''}, em


async def reset(A, o, ip, known):
    """known(email) -> bool: the email has a workspace. The answer looks the same whether or not the email has an account."""
    em = _email(o)
    if not ACC.EMAIL_RE.fullmatch(em): return 400, {'error': 'Enter your email address.'}
    same = (200, {'ok': True, 'sent': True, 'email': em})
    if not (await ACC.users(A).find_one({'email': em}) or await known(em)): return same
    code, body = await _issue(A, em, 'reset', ip)
    return (code, body) if code != 200 else (200, {**same[1], **body})


async def reset_verify(A, o, ip):
    em, pw = _email(o), o.get('password')
    if (why := ACC.pw_problem(pw)): return 400, {'error': why}, None  # checked first: a weak password does not use up the code
    if ACC.limited('otp', ip, 30, 15 * 60000): return 429, {'error': 'Too many tries. Wait 15 minutes.'}, None
    d, err = await _take(A, em, 'reset', o.get('code'))
    if err: ACC.failed('otp', ip); return (*err, None)
    await ACC.set_password(A, em, pw)
    await ACC.users(A).update_one({'email': em}, {'$set': {'verified': ACC.now_ms()}})
    return 200, {'ok': True, 'email': em}, em
