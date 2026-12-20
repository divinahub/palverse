// Click-through of the real owner editor: persistence, tenant-shaped member list, and no control on built-ins without an office bot.
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, devices } from 'playwright';

const root = dirname(fileURLToPath(import.meta.url));
const src = join(root, 'src');
const html = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--pv-bg:#121a2c;--pv-panel:#232d45;--pv-accent:#0b6fe0;--pv-text:#f1f7fe}
body{margin:0;background:#0b1220;color:var(--pv-text);font:13px system-ui}
.stage{display:flex;gap:16px;align-items:flex-start;padding:16px;box-sizing:border-box}
#mp,#sp{background:#121a2c;border:1px solid #ffffff1a;border-radius:14px;box-shadow:0 12px 40px #0009;box-sizing:border-box}
#mp{width:min(320px,100%);max-height:70vh;overflow:auto;padding:10px;font:13px system-ui}
#mp .m{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 0;border-bottom:1px solid #fff1}
#mp small{color:#aab}#mp input{flex:1;background:var(--pv-panel);color:#eef;border:1px solid #fff4;border-radius:6px;padding:8px}
#mp button{background:var(--pv-accent);color:#fff;border:0;border-radius:6px;padding:8px 10px;cursor:pointer;min-height:32px}
#mp button.no{background:#9d2a2a}
#sp{position:static;display:block;width:min(320px,100%);max-height:70vh;overflow:auto;color:#fff;font:13px system-ui}
#sp h4{margin:0;padding:10px 12px 4px;font-size:13px}
#sp .r{display:flex;justify-content:space-between;gap:8px;padding:7px 12px;border-top:1px solid #ffffff12}
#sp .mi{color:#9ab;font-size:11px;line-height:1.45}
#sp .a{font-size:12px;color:#9ab;text-align:right}
#spAdd{padding:8px 10px 10px}#spAdd button{width:100%;background:transparent;color:inherit;border:1px dashed #ffffff66;border-radius:8px;padding:8px;font:600 13px system-ui}
#spNew{position:fixed;inset:0;z-index:90;background:#0008;display:flex;align-items:center;justify-content:center;padding:16px}#spNew[hidden]{display:none}#spNew .card{width:min(420px,100%);background:#121a2c;color:#eef;border:1px solid #ffffff1a;border-radius:14px;padding:14px}#spNew h3{margin:0 0 8px;display:flex}#spNew h3 span{flex:1}#spNew input{width:100%;box-sizing:border-box;margin:8px 0;background:#232d45;color:#eef;border:1px solid #ffffff33;border-radius:8px;padding:8px}#spNew .ok{width:100%;background:#0b6fe0;color:#fff;border:0;border-radius:8px;padding:8px}#spNew p{color:#9ab;font-size:12px}
@media (max-width:700px){.stage{flex-direction:column;padding:10px}#mp,#sp{width:100%}}
@media (pointer:coarse){#mp button,#mp input{min-height:44px;font-size:16px}input,select,textarea{font-size:16px!important}}
</style></head><body><div class="stage"><div id="mp"></div><div id="sp"></div></div>
<script type="module">
import { applyManager, bindOwnerEditor, clientLabel, membersCSS, ownerCSS, renderMembers, staffOwnerLine } from './staff-owner.mjs';
const s = document.createElement('style'); s.textContent = ownerCSS + membersCSS; document.head.appendChild(s);
const members = [{ email: 'ada@palverse.test', role: 'owner', status: 'active' }, { email: 'bob@palverse.test', role: 'member', status: 'active' }];
document.getElementById('mp').innerHTML = renderMembers({ tenantName: 'Palverse', members, own: true });
const bots = [
  { id: 'alpha', label: 'Alex', name: 'Alex · Strategy', color: '#b388eb', client: 'desk' },
  { id: 'growth', label: 'Max', name: 'Max · Growth', color: '#7bd389', client: '—' },
  { id: 'web-1', label: 'Wren', name: 'Website Builder', color: '#2a9d8f', client: 'Palverse (built-in)' },
  { id: 'juno', label: 'Juno', name: 'Video Maker', color: '#f4a261', client: '—', office: false },
];
let managers = { alpha: 'ada@palverse.test', growth: '', 'web-1': '', juno: '' };
const sp = document.getElementById('sp');
const line = b => staffOwnerLine({ id: b.id, name: b.name, office: b.office }, managers[b.id] || '', 'owner', b.label, '<span class="cl">' + clientLabel(b.client) + '</span>');
function paint(forceId) {
  if (!sp.querySelector('.r')) {
    sp.innerHTML = '<h4>🤖 AI Staffs</h4>' + bots.map(b => \`<div class="r" data-id="\${b.id}"><span><span style="color:\${b.color}">■</span> \${b.label}<small class="mi"></small></span><span class="a">idle</span></div>\`).join('');
  }
  for (const b of bots) {
    const row = sp.querySelector('[data-id="' + b.id + '"]');
    if (row.querySelector('select.own') && b.id !== forceId) continue;
    row.querySelector('.mi').innerHTML = '<br>' + line(b);
  }
  if (!sp.querySelector('#spAdd')) {
    const d = document.createElement('div'); d.id = 'spAdd'; d.innerHTML = '<button type="button" data-copen>＋ Custom AI agent</button>'; sp.appendChild(d);
    const dlg = document.createElement('div'); dlg.id = 'spNew'; dlg.hidden = true; dlg.innerHTML = '<form class="card"><h3><span>Custom AI agent</span><button type="button" data-nx aria-label="Close">✕</button></h3><input name="name" placeholder="Agent name" aria-label="Agent name"><button class="ok" type="button">Create</button><p>They run on your side and report status with an API key.</p></form>';
    document.body.appendChild(dlg);
    d.querySelector('[data-copen]').onclick = () => { dlg.hidden = false; };
    dlg.querySelector('[data-nx]').onclick = () => { dlg.hidden = true; };
  }
}
paint();
bindOwnerEditor(sp, {
  getRole: () => 'owner',
  getManagers: () => managers,
  getMembers: async () => members.map(m => m.email),
  getBot: id => bots.find(b => b.id == id),
  getStaffName: id => bots.find(b => b.id == id).label,
  save: async (id, email) => { managers = applyManager(managers, id, email); },
  onPaint: id => paint(id),
});
window.__managers = () => managers;
</script></body></html>`;

const marketCss = readFileSync(join(src, 'market.js'), 'utf8').match(/const css = `([\s\S]*?)`;/)[1];
const hire = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
${marketCss}
#pvm{width:360px;background:#121a2c;color:#eef;border-radius:16px;overflow:auto;font:13px system-ui}
#pvm .pbar{position:sticky;top:0;display:flex;gap:8px;align-items:center;padding:10px 12px;background:#121a2c;border-bottom:1px solid #ffffff1a}
#pvm .pane>*{position:static!important;height:auto!important;width:auto!important;padding:0!important;margin:0!important;overflow:visible!important}
#pvm .pane>*>.w{position:static!important;left:auto!important;top:auto!important;width:100%!important;padding:0!important;height:auto!important;border-radius:14px;overflow:hidden}
#mk>.w{overflow:hidden}
</style></head><body><div id="pvm" class="pane"><div class="w"><div class="pbar"><button>← Back</button><b>Hire</b><button>✕</button></div><div class="pane"><div id="mk" style="display:block"><div class="w"><div class="top"><small class="mu" style="display:block;margin-bottom:10px">Hire an AI staff member and it appears in your WORK menu, ready to use. You can fire them any time.</small><div class="lim"><div class="ub"><div class="ul"><span>Credits left this month</span><b>90 of 100</b></div><div class="ubar"><i class="cr" style="width:90%"></i></div></div></div><input placeholder="Search agents"></div></div></div></div></div></div></body></html>`;
const web = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
body{margin:0;background:#0b1220;color:#eef;font:14px system-ui}
.card{width:min(420px,calc(100% - 24px));margin:16px auto;background:#121a2c;border:1px solid #ffffff1a;border-radius:14px;padding:14px;box-sizing:border-box}
button{font:600 13px system-ui;border-radius:8px;padding:8px 12px;cursor:pointer}
.ok{background:#0b6fe0;color:#fff;border:0}.bad{background:#9d2a2a;color:#fff;border:0}
small{color:#9ab}input{width:100%;box-sizing:border-box;margin:8px 0;background:#232d45;color:#eef;border:1px solid #ffffff33;border-radius:8px;padding:8px;font:16px system-ui}
.npop{position:fixed;inset:0;background:#0008;display:none;align-items:center;justify-content:center;padding:16px}.npop.on{display:flex}
.npop form{width:min(420px,100%);background:#121a2c;border-radius:14px;padding:14px}
h3{margin:0 0 8px;display:flex}h3 span{flex:1}
</style></head><body>
<div class="card" id="sites"><small>Wren, your Website Builder, works here.</small><div style="margin-top:10px"><button class="ok" id="newsite">＋ New website</button></div></div>
<div class="card" id="detail"><b>Wren</b><p><small>Staff: Wren<br>Status: Idle</small></p><button class="bad">Fire</button></div>
<div class="npop" id="npop"><form><h3><span>New website</span><button type="button" id="nx">✕</button></h3><input placeholder="Name of the new website, e.g. Lotus Bloom Tea House" aria-label="Website name"><button class="ok">Create</button></form></div>
<script>document.getElementById('newsite').onclick=()=>document.getElementById('npop').classList.add('on');document.getElementById('nx').onclick=()=>document.getElementById('npop').classList.remove('on');</script>
</body></html>`;
const server = createServer((req, res) => {
  if (req.url.startsWith('/staff-owner.mjs')) {
    res.setHeader('content-type', 'text/javascript');
    res.end(readFileSync(join(src, 'staff-owner.mjs')));
    return;
  }
  res.setHeader('content-type', 'text/html');
  res.end(req.url.startsWith('/hire') ? hire : req.url.startsWith('/web') ? web : html);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const port = server.address().port;
const base = `http://127.0.0.1:${port}/`;
const out = process.env.SHOT_DIR || '/tmp/staff-owner-shots';
await import('node:fs').then(fs => fs.mkdirSync(out, { recursive: true }));

async function checkLayout(page, label) {
  const pair = await page.evaluate(() => {
    const input = document.querySelector('#mp input[data-em]').getBoundingClientRect();
    const button = document.querySelector('#mp button[data-inv]').getBoundingClientRect();
    const xs = [...document.querySelectorAll('#sp .dev')].map(el => Math.round(el.getBoundingClientRect().x * 10) / 10);
    const who = document.querySelector('#sp [data-id="web-1"] .who');
    return { input: input.height, button: button.height, xs, clipped: who.scrollWidth > who.clientWidth + 1 };
  });
  if (Math.abs(pair.input - pair.button) > 1) throw new Error(label + ' invite field height ' + pair.input + ' does not match the button ' + pair.button);
  if (Math.max(...pair.xs) - Math.min(...pair.xs) > 1) throw new Error(label + ' computer icons are not in one column ' + pair.xs.join(','));
  if (pair.clipped) throw new Error(label + ' owner label is clipped');
}
const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined });
const shots = [];
try {
  const desk = await browser.newContext({ viewport: { width: 1100, height: 800 } });
  const page = await desk.newPage();
  await page.goto(base);
  const membersText = await page.locator('#mp').innerText();
  if (membersText.includes('Bots ·') || membersText.includes('Managed by')) throw new Error('bots section still in Members: ' + membersText);
  if (!membersText.includes('Invite') || !membersText.includes('bob@palverse.test')) throw new Error('member invite UI missing');
  await checkLayout(page, 'desktop');
  const staffText = await page.locator('#sp').innerText();
  if (!staffText.includes('Palverse') || /built-?in/i.test(staffText)) throw new Error('built-in client should display as Palverse: ' + staffText);
  if (!staffText.includes('desk')) throw new Error('other client names should stay: ' + staffText);
  await page.screenshot({ path: join(out, 'desktop-owner-edit.png') });
  shots.push(join(out, 'desktop-owner-edit.png'));
  const juno = page.locator('#sp [data-id="juno"]');
  if (await juno.locator('button.own, select.own').count()) throw new Error('Video Maker gained an owner control');
  if (!(await juno.innerText()).includes('none (owner)')) throw new Error('unassigned built-in should still show none (owner)');
  const maxBtn = page.getByRole('button', { name: 'Owner of Max: none (owner). Change owner' });
  const box = await maxBtn.boundingBox();
  const font = await maxBtn.evaluate(el => getComputedStyle(el).fontSize);
  if (font !== '11px' || !box || box.height > 22) throw new Error('owner control should be small and hug the text ' + font + ' ' + JSON.stringify(box));
  await maxBtn.click();
  await checkLayout(page, 'desktop open');
  const sel = page.locator('#sp select.own');
  if (await sel.count() !== 1) throw new Error('owner select did not open');
  const selBox = await sel.boundingBox();
  const selFont = await sel.evaluate(el => getComputedStyle(el).fontSize);
  if (selFont !== '11px' || !selBox || selBox.height > 24 || selBox.width > 150) throw new Error('owner list should fit its label ' + selFont + ' ' + JSON.stringify(selBox));
  const options = await sel.locator('option').allTextContents();
  if (!options.includes('none (owner)') || !options.includes('bob@palverse.test')) throw new Error('options ' + options.join('|'));
  await sel.selectOption('bob@palverse.test');
  await page.getByRole('button', { name: 'Owner of Max: bob. Change owner' }).waitFor();
  const saved = await page.evaluate(() => window.__managers());
  if (saved.growth !== 'bob@palverse.test' || saved.alpha !== 'ada@palverse.test') throw new Error('manager map ' + JSON.stringify(saved));
  await page.getByRole('button', { name: 'Owner of Alex: ada. Change owner' }).click();
  await page.locator('#sp select.own').selectOption('');
  await page.getByRole('button', { name: 'Owner of Alex: none (owner). Change owner' }).waitFor();
  const cleared = await page.evaluate(() => window.__managers());
  if (cleared.alpha !== '' || cleared.growth !== 'bob@palverse.test') throw new Error('clear failed ' + JSON.stringify(cleared));
  if (await page.locator('#sp [data-id="web-1"] button.own').count() !== 1) throw new Error('office built-in Wren should keep the owner control');
  await desk.close();

  const phone = await browser.newContext({ ...devices['iPhone 13'] });
  const mob = await phone.newPage();
  await mob.goto(base);
  await checkLayout(mob, 'phone');
  const mobBtn = mob.getByRole('button', { name: 'Owner of Max: none (owner). Change owner' });
  const mb = await mobBtn.boundingBox();
  const mf = await mobBtn.evaluate(el => getComputedStyle(el).fontSize);
  if (mf !== '11px' || !mb || mb.height > 22) throw new Error('mobile owner control should stay small ' + mf + ' ' + JSON.stringify(mb));
  await mobBtn.click();
  await mob.locator('#sp select.own').selectOption('ada@palverse.test');
  await mob.getByRole('button', { name: 'Owner of Max: ada. Change owner' }).waitFor();
  await mob.screenshot({ path: join(out, 'mobile-owner-saved.png'), fullPage: true });
  shots.push(join(out, 'mobile-owner-saved.png'));
  if (await mob.locator('#sp input[placeholder="Agent name"]').count()) throw new Error('agent name should not sit in the list');
  if (!(await mob.locator('#spAdd').innerText()).includes('Custom AI agent')) throw new Error('custom agent button missing');
  await mob.locator('#spAdd button').click();
  await mob.locator('#spNew input').waitFor();
  await mob.screenshot({ path: join(out, 'mobile-create-agent.png'), fullPage: true });
  shots.push(join(out, 'mobile-create-agent.png'));
  await mob.locator('#spNew [data-nx]').click();
  await mob.goto(base + 'hire');
  const blurb = await mob.locator('#mk .mu').boundingBox();
  const card = await mob.locator('#mk > .w').boundingBox();
  const text = await mob.locator('#mk .mu').innerText();
  if (!text.startsWith('Hire an AI staff')) throw new Error('hire blurb ' + text);
  if (!blurb || !card || blurb.x < card.x + 8 || blurb.y < card.y + 8) throw new Error('hire text overlaps the panel edge ' + JSON.stringify({ blurb, card }));
  await mob.screenshot({ path: join(out, 'hire-phone.png') });
  shots.push(join(out, 'hire-phone.png'));
  await mob.goto(base + 'web');
  if (await mob.locator('#sites input').count()) throw new Error('website name should be in the popup');
  if (await mob.locator('#sites button.bad').count()) throw new Error('Fire should not sit on the website list');
  if (!(await mob.locator('#detail').innerText()).includes('Fire')) throw new Error('Fire missing from agent details');
  await mob.locator('#newsite').click();
  await mob.screenshot({ path: join(out, 'mobile-new-website.png') });
  shots.push(join(out, 'mobile-new-website.png'));
  await phone.close();
} finally {
  await browser.close();
  server.close();
}
console.log('ui ok');
for (const s of shots) console.log(s);
