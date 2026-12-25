// Agent Settings → Files & devices → Company brain, against the real code of both servers (dev/workspace_files_server.py) and real
// files: the workspace's notes (not an agent's), no AGENT.md and no import, open and save a note, a note an agent changed meanwhile
// is not overwritten, New note, and the Workspace tile still shows the agent's own files afterwards.
// Run: node company-brain.ui.mjs   (PYTHON=<python>, SHOT=<folder> also saves screenshots)
import {chromium} from 'playwright';
import {build} from 'esbuild';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import net from 'node:net';
import path from 'node:path';
import assert from 'node:assert/strict';

const free = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const {port} = s.address(); s.close(() => r(port)); }); });
const py = process.env.PYTHON || '../.venv/bin/python', tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'cbf-')), H = await free(), W = await free();
const put = (root, f, v) => { fs.mkdirSync(path.dirname(path.join(root, f)), {recursive:true}); fs.writeFileSync(path.join(root, f), v); };
const notes = path.join(tmp, 'data/company-brains/t1'), work = path.join(tmp, 'data/agents/t1/a/work');
put(notes, 'index.md', '# Acme notes'); put(notes, 'products/plans-and-pricing.md', 'Plans'); put(notes, '.hidden', 'x'); put(notes, 'AGENT.md', 'just a note');
put(work, 'AGENT.md', 'Be kind.'); put(work, 'mine.txt', 'mine');
const procs = [spawn(py, ['../dev/workspace_files_server.py', 'host', H, tmp]), spawn(py, ['../dev/workspace_files_server.py', 'web', W, H])];
procs.forEach(x => x.stderr.on('data', b => process.stderr.write(b)));
const bundle = await build({entryPoints:['src/staffwire.js'], bundle:true, write:false, globalName:'wiring'});
let browser;
try {
  for (let i = 0; ; i++) { if ((await fetch(`http://127.0.0.1:${W}/api/wiring/_/company-brain`).catch(() => null))?.ok) break; assert(i < 100, 'servers started'); await new Promise(r => setTimeout(r, 150)); }
  browser = await chromium.launch({executablePath:process.env.PW_CHROMIUM || undefined});
  const p = await browser.newPage({viewport:{width:1100, height:820}}); p.setDefaultTimeout(5000);
  const errors = [], answers = []; p.on('pageerror', e => errors.push(e.message)); p.on('dialog', d => { const a = answers.shift(); if (a == null) { errors.push('dialog ' + d.message()); d.dismiss(); } else d.accept(a); });
  const wire = {enabled:true, channel:null, brain:{type:'claude_code',id:'b1',name:'Demo',status:'working',tools:[],mcp:[]}, chats:[]};
  await p.route('**/*', async route => {
    const q = route.request(), u = new URL(q.url());
    if (u.pathname === '/') return route.fulfill({contentType:'text/html', body:'<meta name="viewport" content="width=device-width"><style>:root{--pv-bg2:#121a2c;--pv-accent:#2f6fe0}#swp .window{background:#121a2c}</style>'});
    if (u.pathname.includes('/workspace') || u.pathname.includes('/company-brain')) return route.continue().catch(() => {});
    if (u.pathname.endsWith('/wiring')) return route.fulfill({json:{staff:[{staff:'a',name:'Alex',wiring:wire}],brains:[],channels:[],auth_methods:['login'],tools:{skills:[],permissions:[]},llm:[],pool:[]}});
    return route.fulfill({json:wire});
  });
  await p.goto(`http://127.0.0.1:${W}/`); await p.addScriptTag({content:bundle.outputFiles[0].text});
  const shot = async n => { if (process.env.SHOT) await p.screenshot({path:`${process.env.SHOT}/${n}.png`}); };
  const tree = p.locator('.wtree .nm'), rows = p.locator('.wlist .wrow .nm'), crumb = p.locator('.crumbs b');

  await p.evaluate(() => wiring.openWiring('a'));
  assert.deepEqual(await p.locator('.sgroup', {hasText:'Files & devices'}).locator('[data-section]').evaluateAll(l => l.map(b => b.dataset.section)).then(x => x.slice(0, 2)), ['workspace', 'brain']);
  await p.locator('[data-section="brain"]').click(); await p.locator('[data-workspace]').waitFor();
  await p.locator('.sec-dialog .dhead', {hasText:'Company brain'}).waitFor();
  assert.deepEqual(await tree.allTextContents(), ['Company brain', 'products']);
  assert.deepEqual(await rows.allTextContents(), ['products', 'AGENT.md', 'index.md'], 'AGENT.md is just a note here, hidden files left out');
  assert.equal(await p.locator('[data-ws-import]').count(), 0, 'notes are not imported'); await p.getByText('All notes: 3 files').waitFor();
  assert.equal(await p.locator('[data-ws-rename="AGENT.md"]').count(), 1, 'and it can be renamed'); await shot('cb-list');

  // open and save a note
  const editor = p.locator('[name="wsText"]'), save = p.locator('[data-ws-edit-form] .ok');
  await p.locator('.wlist [data-ws-open="products"]').click(); await crumb.getByText('products').waitFor();
  await p.locator('[data-ws-edit="products/plans-and-pricing.md"]').click(); await editor.waitFor(); assert.equal(await editor.inputValue(), 'Plans');
  await editor.fill('Plans: Pro $19'); await save.click(); await p.locator('[data-ws-state]', {hasText:/^Saved$/}).waitFor();
  assert.equal(fs.readFileSync(notes + '/products/plans-and-pricing.md', 'utf8'), 'Plans: Pro $19');
  await editor.fill('Plans: Pro $21'); await save.click(); await p.locator('[data-ws-state]', {hasText:/^Saved$/}).waitFor();  // saving twice: the new mtime was kept
  assert.equal(fs.readFileSync(notes + '/products/plans-and-pricing.md', 'utf8'), 'Plans: Pro $21');

  // an agent writes the note while it is open: saving says so and keeps the agent's text
  const f = notes + '/products/plans-and-pricing.md'; fs.writeFileSync(f, 'by the agent'); const later = new Date(Date.now() + 5000); fs.utimesSync(f, later, later);
  await editor.fill('mine, stale'); await save.click(); const err = p.locator('[data-ws-edit-form] .error'); await err.waitFor();
  assert.match(await err.textContent(), /changed since you opened it/); assert.equal(fs.readFileSync(f, 'utf8'), 'by the agent'); await shot('cb-conflict');
  answers.push(''); await p.locator('[data-ws-edit-close]').click();  // unsaved: "Leave without saving?" (accepted)

  // New note in the open folder; a name that exists is refused
  answers.push('refunds'); await p.locator('[data-ws-new]').click(); await editor.waitFor(); await p.locator('.wphd b', {hasText:'products/refunds.md'}).waitFor();
  await editor.fill('# Refunds'); await save.click(); await p.locator('[data-ws-state]', {hasText:/^Saved$/}).waitFor();
  assert.equal(fs.readFileSync(notes + '/products/refunds.md', 'utf8'), '# Refunds'); await p.locator('[data-ws-edit-close]').click();
  assert.deepEqual(await rows.allTextContents(), ['plans-and-pricing.md', 'refunds.md']);
  answers.push('refunds.md'); await p.locator('[data-ws-new]').click(); await p.locator('#swp .error', {hasText:'already exists'}).waitFor();

  // Back, then Workspace: the agent's own files, with its AGENT.md as the instructions
  await p.locator('[data-sw-back]').click(); await p.locator('[data-section="workspace"]').click(); await p.locator('[data-workspace]').waitFor();
  await p.locator('.wlist .wrow', {hasText:'mine.txt'}).waitFor(); assert.deepEqual(await tree.allTextContents(), ['Workspace']);
  assert.deepEqual(await rows.allTextContents(), ['AGENT.md · instructions', 'mine.txt']); assert.equal(await p.locator('[data-ws-new]').count(), 0);
  await p.locator('[data-sw-back]').click(); await p.locator('[data-section="brain"]').click(); await crumb.getByText('Company brain').waitFor();  // and back again: the notes, from the top
  assert.deepEqual(await rows.allTextContents(), ['products', 'AGENT.md', 'index.md']);

  // phone: nothing wider than the screen
  await p.setViewportSize({width:390, height:844}); await p.waitForTimeout(100);
  const wide = await p.locator('.sec-dialog').evaluate(d => [d.scrollWidth - d.clientWidth, d.getBoundingClientRect().right]); assert(wide[0] <= 1 && wide[1] <= 390, 'fits: ' + wide); await shot('cb-phone');
  assert.deepEqual(errors, []);
  console.log('company brain ui ok');
} finally { await browser?.close(); procs.forEach(x => x.kill()); fs.rmSync(tmp, {recursive:true, force:true}); }
