// Agent Settings → Files & devices → Workspace, against the real code of both servers (dev/workspace_files_server.py) and real files:
// the folder tree, opening folders, downloading, exporting, importing with keep and with replace, and refusals.
// Run: node workspace-files.ui.mjs   (PYTHON=<python>, SHOT=<folder> also saves screenshots)
import {chromium} from 'playwright';
import {build} from 'esbuild';
import {spawn, execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import net from 'node:net';
import path from 'node:path';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';

const free = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const {port} = s.address(); s.close(() => r(port)); }); });
const py = process.env.PYTHON || '../.venv/bin/python', tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'wsf-')), H = await free(), W = await free();
const work = path.join(tmp, 'data/agents/t1/a/work'), put = (f, v) => { fs.mkdirSync(path.dirname(path.join(work, f)), {recursive:true}); fs.writeFileSync(path.join(work, f), v); };
put('AGENT.md', 'Be kind.'); put('reports/2026/plan.txt', 'PLAN'); put('reports/<img src=x onerror=alert(1)>.txt', 'x'); put('.env', 'SECRET'); put('ảnh đẹp.png', Buffer.alloc(300000));
for (let i = 0; i < 60; i++) put(`many/f${i}.txt`, 'x');
const zip = (name, files) => { const d = path.join(tmp, name), z = d + '.zip';
  for (const [f, v] of Object.entries(files)) { fs.mkdirSync(path.dirname(path.join(d, f)), {recursive:true}); fs.writeFileSync(path.join(d, f), v); }
  execFileSync('zip', ['-qr', z, '.'], {cwd:d}); return z; };
let notices = '';
const procs = [spawn(py, ['../dev/workspace_files_server.py', 'host', H, tmp]), spawn(py, ['../dev/workspace_files_server.py', 'web', W, H])];
procs[1].stdout.on('data', b => notices += b); procs.forEach(x => x.stderr.on('data', b => process.stderr.write(b)));
const bundle = await build({entryPoints:['src/staffwire.js'], bundle:true, write:false, globalName:'wiring'});
let browser;
try {
  for (let i = 0; ; i++) { if ((await fetch(`http://127.0.0.1:${W}/api/wiring/a/workspace`).catch(() => null))?.ok) break; assert(i < 100, 'servers started'); await new Promise(r => setTimeout(r, 150)); }
  browser = await chromium.launch({executablePath:process.env.PW_CHROMIUM || undefined});
  const p = await browser.newPage({viewport:{width:1100, height:820}}); p.setDefaultTimeout(5000);
  const errors = [], uploads = []; p.on('pageerror', e => errors.push(e.message)); p.on('dialog', d => { errors.push('dialog'); d.dismiss(); });
  const wire = {enabled:true, channel:null, brain:{type:'claude_code',id:'b1',name:'Demo',status:'working',tools:[],mcp:[]}, chats:[]}; let hold = 0, down = true;
  await p.route('**/*', async route => {
    const q = route.request(), u = new URL(q.url());
    if (u.pathname === '/') return route.fulfill({contentType:'text/html', body:'<meta name="viewport" content="width=device-width"><style>:root{--pv-bg2:#121a2c;--pv-accent:#2f6fe0}#swp .window{background:#121a2c}</style>'});
    if (down && u.pathname.endsWith('/workspace')) return route.fulfill({status:503, json:{error:'The agent server needs an update.'}});
    if (u.pathname.includes('/workspace')) { if (q.method() === 'PUT') { uploads.push(q.postDataBuffer()?.length); if (hold) await new Promise(r => setTimeout(r, hold)); } return route.continue().catch(() => {}); }
    if (u.pathname.endsWith('/wiring')) return route.fulfill({json:{staff:[{staff:'a',name:'Alex',wiring:wire}],brains:[],channels:[],auth_methods:['login'],tools:{skills:[],permissions:[]},llm:[],pool:[]}});
    if (u.pathname.endsWith('/instructions')) { const f = work + '/AGENT.md'; if (q.method() === 'PUT') fs.writeFileSync(f, q.postDataJSON().text); return route.fulfill({json:{text:fs.existsSync(f) ? fs.readFileSync(f, 'utf8') : '', versions:[{id:'v1',ts:1700000000,by:'Ada'}]}}); }
    return route.fulfill({json:wire});
  });
  await p.goto(`http://127.0.0.1:${W}/`); await p.addScriptTag({content:bundle.outputFiles[0].text});
  const shot = async n => { if (process.env.SHOT) await p.screenshot({path:`${process.env.SHOT}/${n}.png`}); };
  const open = async () => { await p.evaluate(() => wiring.openWiring('a')); await p.locator('[data-section="workspace"]').click(); await p.locator('[data-workspace]').waitFor(); };
  await p.evaluate(() => wiring.openWiring('a')); await p.locator('[data-section="workspace"]').click();  // failed: says so, no endless Loading…, Retry works
  await p.locator('[data-ws-failed]').waitFor(); assert.equal(await p.locator('.sec-dialog').getByText('Loading…').count(), 0); await shot('ws-failed');
  down = false; await p.locator('[data-ws-failed] button').click(); await p.locator('[data-workspace]').waitFor();
  const tree = p.locator('.wtree .nm'), rows = p.locator('.wlist .wrow .nm'), crumb = p.locator('.crumbs b');
  assert.deepEqual(await tree.allTextContents(), ['Workspace', 'many', 'reports']);
  assert.deepEqual(await rows.allTextContents(), ['many', 'reports', 'AGENT.md · instructions', 'ảnh đẹp.png'], 'folders first, hidden files left out');
  await p.getByText('Whole workspace: 64 files').waitFor(); await shot('ws-desktop');

  // AGENT.md opens the instructions editor; Back returns here; also when the agent has none yet
  const md = p.locator('.wlist [data-section="instructions"]'), text = p.locator('[name="instrText"]');
  await md.click(); await text.waitFor(); assert.equal(await text.inputValue(), 'Be kind.'); await p.getByText('Earlier versions').waitFor(); await shot('ws-instructions');
  await text.fill('Be brief.'); await p.locator('[data-instr-save]').click(); await p.locator('.sec-dialog .note', {hasText:'Instructions saved'}).waitFor(); assert.equal(fs.readFileSync(work + '/AGENT.md', 'utf8'), 'Be brief.');
  await p.locator('[data-sw-back]').click(); await p.locator('[data-workspace]').waitFor();
  fs.rmSync(work + '/AGENT.md'); await p.locator('[data-ws-refresh]').click(); await md.getByText('write instructions').waitFor(); await md.click(); await text.waitFor(); assert.equal(await text.inputValue(), '');
  await text.fill('Be kind.'); await p.locator('[data-instr-save]').click(); await p.locator('.sec-dialog .note', {hasText:'Instructions saved'}).waitFor(); await p.locator('[data-sw-back]').click(); await md.getByText('· instructions').waitFor();

  // the tree opens and closes; a folder opens from the tree, the list or the path
  await p.locator('[data-ws-twist="reports"]').click(); assert.deepEqual(await tree.allTextContents(), ['Workspace', 'many', 'reports', '2026']);
  await p.locator('[data-ws-twist="reports"]').click(); assert.equal(await tree.count(), 3);
  await p.locator('.wlist [data-ws-open="reports"]').click(); await crumb.getByText('reports').waitFor();
  assert.deepEqual(await rows.allTextContents(), ['2026', '<img src=x onerror=alert(1)>.txt']);
  await p.locator('.wlist [data-ws-open="reports/2026"]').click(); await crumb.getByText('2026').waitFor();
  assert.equal(await p.locator('.wtree .sel').textContent(), '2026'); await shot('ws-folder');
  await p.locator('.crumbs [data-ws-open="reports"]').click(); await crumb.getByText('reports').waitFor();

  const get = async l => { const [d] = await Promise.all([p.waitForEvent('download'), l.click()]); return [d.suggestedFilename(), fs.readFileSync(await d.path())]; };
  await p.locator('.crumbs [data-ws-open=""]').click(); await crumb.getByText('Workspace').waitFor();
  let [n, b] = await get(p.getByRole('link', {name:'Download ảnh đẹp.png'})); assert.deepEqual([n, b.length], ['ảnh đẹp.png', 300000]);
  [n, b] = await get(p.locator('[data-ws-export]')); assert.match(n, /^a-workspace-\d{8}\.zip$/); fs.writeFileSync(tmp + '/out.zip', b);
  const listed = execFileSync('unzip', ['-Z1', tmp + '/out.zip']).toString(); assert(listed.includes('reports/2026/plan.txt') && !listed.includes('.env'));
  [n] = await get(p.getByRole('link', {name:'Download folder reports as a zip'})); assert.match(n, /^reports-\d{8}\.zip$/);

  // import, keeping what exists (the default), in several pieces; the form follows the open folder
  const big = crypto.randomBytes(9 * 1024 * 1024), z1 = zip('one', {'2026/plan.txt':'NEW', '2026/big.bin':big, 'new/x.txt':'x', '.secret':'s'});
  const form = p.locator('[data-ws-import-form]'), done = p.locator('.wimp', {hasText:'Import finished.'});
  await p.locator('[data-ws-import]').click(); await form.getByText('whole workspace').waitFor();
  await form.locator('[value="replace"]').check(); await p.locator('.wlist [data-ws-open="reports"]').click(); await form.getByText('the folder reports').waitFor();
  assert(await form.locator('[value="replace"]').isChecked(), 'the choice stays'); await form.locator('[value="keep"]').check();
  await form.locator('[name="wsZip"]').setInputFiles(z1); await shot('ws-import'); hold = 400; await form.getByRole('button', {name:'Import'}).click();
  await p.getByText(/Uploading one\.zip · \d+%/).waitFor(); await shot('ws-upload'); hold = 0;
  await done.waitFor(); assert.match(await done.textContent(), /2 files added · 1 already there and kept · 1 hidden or linked left out/);
  assert.equal(uploads.length, 2); assert.equal(fs.readFileSync(work + '/reports/2026/plan.txt', 'utf8'), 'PLAN'); assert(fs.readFileSync(work + '/reports/2026/big.bin').equals(big));
  assert.deepEqual(await rows.allTextContents(), ['2026', 'new', '<img src=x onerror=alert(1)>.txt'], 'the list is fresh'); await shot('ws-done');
  await p.locator('[data-ws-import-close]').click();

  // import, replacing what exists; files not in the zip stay
  const run = async (z, mode) => { await p.locator('[data-ws-import]').click(); await form.locator(`[value="${mode}"]`).check(); await form.locator('[name="wsZip"]').setInputFiles(z); await form.getByRole('button', {name:'Import'}).click(); };
  await run(z1, 'replace'); await done.waitFor(); assert.match(await done.textContent(), /0 files added · 3 replaced/);
  assert.equal(fs.readFileSync(work + '/reports/2026/plan.txt', 'utf8'), 'NEW'); assert(fs.existsSync(work + '/reports/<img src=x onerror=alert(1)>.txt')); await p.locator('[data-ws-import-close]').click();
  assert.match(notices, /2 files imported into reports\n.*3 files imported into reports \(3 replaced\)/);

  // refusals: not a zip; the agent is working
  fs.writeFileSync(tmp + '/bad.zip', 'not a zip'); await run(tmp + '/bad.zip', 'replace'); await form.locator('.error').waitFor(); assert(await form.locator('[value="replace"]').isChecked());
  console.log('  not a zip:', await form.locator('.error').textContent()); await form.getByRole('button', {name:'Cancel'}).click();
  await fetch(`http://127.0.0.1:${H}/working/1`, {method:'POST'}); await run(z1, 'replace'); await form.locator('.error').waitFor(); console.log('  busy agent:', await form.locator('.error').textContent());
  await p.locator('[data-ws-refresh]').click(); await p.getByText('The agent is working now').waitFor(); await form.getByRole('button', {name:'Cancel'}).click(); await fetch(`http://127.0.0.1:${H}/working/0`, {method:'POST'});
  // cancelled upload: nothing is imported or left behind
  hold = 600; await run(z1, 'replace'); await p.locator('[data-ws-import-cancel]').click(); await p.waitForTimeout(1500); hold = 0;
  assert.equal(await p.locator('.wimp').count(), 0); assert.deepEqual(fs.readdirSync(tmp + '/data/workspace-imports'), []);

  // a folder the agent deleted meanwhile: an error, the list stays
  fs.renameSync(work + '/many', tmp + '/gone'); await p.locator('.wtree [data-ws-open="many"]').click(); await p.locator('.sec-dialog .error, #swp .error').first().waitFor(); console.log('  deleted folder:', await p.locator('#swp .error').first().textContent());
  fs.renameSync(tmp + '/gone', work + '/many');

  // phone: tree above the list, nothing wider than the screen; the list keeps its place when the tree opens
  await p.setViewportSize({width:390, height:844}); await open(); await p.locator('.wlist [data-ws-open="many"]').click(); await crumb.getByText('many').waitFor();
  const wide = await p.locator('.sec-dialog').evaluate(d => [d.scrollWidth - d.clientWidth, d.getBoundingClientRect().right]); assert(wide[0] <= 1 && wide[1] <= 390, 'fits: ' + wide);
  await p.locator('.wlist').evaluate(l => l.scrollTop = 200); await p.locator('[data-ws-twist="reports"]').click(); assert.equal(await p.locator('.wlist').evaluate(l => l.scrollTop), 200); await shot('ws-phone');
  assert.deepEqual(errors, []);
  console.log('workspace files ui ok');
} finally { await browser?.close(); procs.forEach(x => x.kill()); fs.rmSync(tmp, {recursive:true, force:true}); }
