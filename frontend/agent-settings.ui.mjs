// Agent Settings popup: Agent options sit under Linked chats; on phones the header buttons show icons only; the Assigned brain box
// picks, edits, adds and (⋯) detaches or deletes brains; a brain in use cannot be deleted; AI keys live under Connections.
// Run: node agent-settings.ui.mjs   (SHOT=<folder> also saves screenshots)
import {chromium} from 'playwright';
import {build} from 'esbuild';
import assert from 'node:assert/strict';

const bundle = await build({entryPoints:['src/staffwire.js'], bundle:true, write:false, globalName:'wiring'});
const browser = await chromium.launch({executablePath:process.env.PW_CHROMIUM || undefined});
try {
  const p = await browser.newPage({viewport:{width:1000,height:760}});
  p.setDefaultTimeout(3500);
  let admin = false;
  const dels = [], edits = [], pool = [{id:'b1',type:'claude_code',name:'Demo brain',auth:'login',status:'working'},{id:'b2',type:'claude_code',name:'Spare brain',auth:'login',status:'working'},{id:'b3',type:'claude_code',name:'Home brain',auth:'login',status:'working',local:true,computer:'Studio Mac'}];
  const maya = {enabled:true, brain:{type:'claude_code',id:'b1',status:'working'}};
  const skills = [], errors = [], puts = []; p.on('pageerror', e => errors.push(e.message));
  const wire = {enabled:true, channel:{type:'telegram_bot',mode:'webhook',bot_username:'demo_bot',bot_name:'Demo',link:'https://t.me/demo_bot'}, brain:{type:'claude_code',id:'b1',name:'Demo brain',status:'working',tools:[],mcp:[]},
    chats:[{chat_id:'7',title:'Demo person',user:{username:'demo'},paired_at:Date.now(),last_at:Date.now()}]};
  await p.route('**/*', route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path === '/') return route.fulfill({contentType:'text/html', body:'<meta name="viewport" content="width=device-width"><style>:root{--pv-bg2:#121a2c;--pv-accent:#2f6fe0}#swp .window{background:#121a2c}</style>'});
    if (req.method() === 'PUT' && path.includes('/brain-pool/')) { edits.push(req.postDataJSON()); Object.assign(pool.find(b => path.endsWith(b.id)), req.postDataJSON()); return route.fulfill({json:{}}); }
    if (req.method() === 'PUT') { puts.push([path, req.postDataJSON()]); if ('enabled' in req.postDataJSON()) wire.enabled = req.postDataJSON().enabled; }
    if (req.method() === 'DELETE') { dels.push(path); if (path.endsWith('/a/brain')) wire.brain = null; if (path.endsWith('/brain-pool/b1')) pool.shift(); return route.fulfill({json:path.includes('brain-pool') ? {ok:true} : wire}); }
    if (path.endsWith('/connections')) return route.fulfill({json:{tools:{images:{state:'not_connected',detail:'Your key'}},llm:[]}});
    if (path.endsWith('/workspaces')) return route.fulfill({json:{workspaces:[]}});
    if (path.endsWith('/wiring')) return route.fulfill({json:{staff:[{staff:'a',name:'Alex',wiring:wire},{staff:'m',name:'Maya',wiring:maya}],brains:[{type:'claude_code',label:'Claude Code',allowed:true,models:['haiku','opus','sonnet']}],auth_methods:admin ? ['login','token','credentials_file'] : ['login'],channels:[],reply_footer:false,tools:{skills,permissions:[]},
      llm:[{id:'k1',name:'Demo key',label:'OpenAI',hint:'…1234',used_by:[]}], pool:pool.map(b => ({...b, assigned_count:[wire, maya].filter(w => w.brain?.id === b.id).length}))}});
    return route.fulfill({json:wire});
  });
  await p.goto('http://localhost/');
  await p.addScriptTag({content:bundle.outputFiles[0].text});
  await p.evaluate(() => { window.__fired = []; window.__pvFireKind = id => id === 'a' ? 'sb' : ''; window.__pvFire = async (id, kind) => { window.__fired.push([id, kind]); return true; }; });
  await p.evaluate(() => wiring.openWiring('a'));
  const opts = p.locator('[data-agent-options]'), rename = p.locator('[data-rn]');
  await opts.waitFor();
  const box = l => l.evaluate(d => { const r = d.getBoundingClientRect(); return {x:r.x, y:r.y, b:r.bottom, w:r.width}; });
  const under = async () => { const c = await box(p.locator('.chat').first()), o = await box(opts); assert(o.y > c.b, 'options are below the linked chats'); assert(Math.abs(o.x - c.x) < 30, 'same column'); };
  await under();
  assert.equal(await p.locator('[name="replyFooter"]').count(), 1);
  {  // Fire moved here from the office popup: under Agent options, for owners and admins (main.js __pvFireKind)
    const fb = p.locator('[data-agent-fire-box]'); await fb.waitFor(); const f = await box(fb), o = await box(opts);
    assert(f.y > o.b && Math.abs(f.x - o.x) < 30, 'Fire sits under Agent options'); assert.match(await fb.innerText(), /Website Builder/);
    await p.locator('[data-agent-fire]').click(); assert.deepEqual(await p.evaluate(() => window.__fired), [['a', 'sb']]);
  }
  for (const w of ['Rename', 'Delete', 'Pause']) assert(await p.locator('.head .hb span', {hasText:w}).isVisible(), w + ' shows its word on a computer');
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/settings-desktop.png'});

  await p.setViewportSize({width:390, height:844});
  await under();
  for (const w of ['Rename', 'Delete', 'Pause']) {
    assert.equal(await p.locator('.head .hb span', {hasText:w}).isVisible(), false, w + ' is icon only on a phone');
    assert(await p.getByRole('button', {name:w, exact:true}).isVisible(), w + ' keeps its name for screen readers');
  }
  const ys = await p.locator('.head button').evaluateAll(b => b.map(x => Math.round(x.getBoundingClientRect().y + x.getBoundingClientRect().height / 2)));
  assert(Math.max(...ys) - Math.min(...ys) <= 2, 'header stays on one line: ' + ys);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/settings-phone.png'});
  await p.locator('[data-enabled]').click();
  await p.getByRole('button', {name:'Resume', exact:true}).waitFor();
  await opts.getByText('Show token usage at the end of every Telegram reply').waitFor();
  await p.locator('[name="replyFooter"]').click(); await p.getByText('Telegram replies end with the brain, time and tokens used').waitFor();
  assert(puts.some(([, b]) => JSON.stringify(b).includes('true')), 'the option still saves: ' + JSON.stringify(puts));
  await rename.click(); await p.locator('[name="staffName"]').waitFor();
  await p.locator('[data-rn-cancel]').click();

  // sections: no Intelligence; Files & devices is last
  await p.setViewportSize({width:1000, height:800});
  assert.deepEqual(await p.locator('.sglabel').allTextContents(), ['Capabilities', 'Workflows', 'Files & devices']);
  const bb = p.locator('[data-brain-box]');
  assert.equal(await bb.locator('[name="brainId"]').inputValue(), 'b1');
  // ⋯ menu: opens, closes on a click elsewhere and with Escape (the settings stay open)
  const menu = bb.locator('.bmenu'), more = menu.locator('summary');
  await more.click(); assert(await menu.locator('[data-detach-brain]').isVisible());
  assert.equal(await p.locator('[data-section="instructions"]').count(), 0, 'instructions are AGENT.md in Workspace');
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-menu.png'});
  await p.locator('h2').click(); assert.equal(await menu.locator('[data-detach-brain]').isVisible(), false);
  await more.click(); await p.keyboard.press('Escape'); assert.equal(await menu.locator('[data-detach-brain]').isVisible(), false); assert(await bb.isVisible());
  // a brain that cannot be deleted: the button stays, off, and says why on hover or tap
  const why = async (btn, re) => { await btn.hover(); assert(await btn.locator('.why').isVisible()); assert.match(await btn.locator('.why').textContent(), re); };
  await more.click(); const del = menu.locator('.danger');
  const size = () => menu.locator('> div').evaluate(d => [d.offsetWidth, d.offsetHeight].join()), calm = await size();
  await del.hover(); assert.equal(await size(), calm, 'the tip floats: the menu keeps its size');
  const tip = await box(del.locator('.why')), mb = await box(menu.locator('> div')); assert(tip.x + tip.w <= mb.x, 'beside the menu');
  assert.equal(await del.getAttribute('aria-disabled'), 'true'); await why(del, /Detach it first from: Alex, Maya\./);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-delete.png'});
  await p.mouse.move(5, 5); assert.equal(await del.locator('.why').isVisible(), false);
  await p.setViewportSize({width:390, height:844}); await del.hover(); assert.equal(await size(), calm);
  const pt = await box(del.locator('.why')); assert(pt.x >= 0 && pt.x + pt.w <= 390, 'fits a phone'); if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-delete-phone.png'});
  await p.setViewportSize({width:1000, height:800});
  await del.click({force:true}); await p.mouse.move(5, 5); assert(await del.locator('.why').isVisible(), 'a tap shows it too'); assert.equal(await p.locator('dialog[open]').count(), 0);
  await menu.locator('[data-section="pool"]').click();
  const rows = p.locator('.sec-dialog .chat'), local = rows.filter({hasText:'Home brain'});
  await why(local.locator('.off', {hasText:'Delete'}), /runs on Studio Mac.*Remove it in Palverse Agent/);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-list.png'});
  await why(local.locator('.off', {hasText:'Edit'}), /set in Palverse Agent on Studio Mac/);
  await why(rows.filter({hasText:'Demo brain'}).locator('.off', {hasText:'Delete'}), /Alex, Maya/);
  await rows.filter({hasText:'Spare brain'}).locator('[data-pool-delete]').waitFor();
  wire.brain = maya.brain = null; await p.locator('.sec-dialog [data-sw-back]').click();
  await p.evaluate(() => wiring.openWiring('a')); await more.click(); await menu.locator('[data-section="pool"]').click();
  await p.locator('.sec-dialog [data-pool-delete="b1"]').click(); await p.locator('[data-delete-instance]').click();
  await p.waitForFunction(() => !document.querySelector('[data-delete-instance]'));
  assert(dels.some(x => x.endsWith('/brain-pool/b1')) && !dels.some(x => x.endsWith('/b2')), dels.join());
  assert.equal(await p.locator('.sec-dialog [data-ai-keys]').count(), 0, 'AI keys left the brain list');
  await p.locator('.sec-dialog [data-sw-back]').click();
  // edit: name and model only; AI keys are under Connections, with or without a brain
  wire.brain = {type:'claude_code',id:'b2',name:'Spare brain',status:'working',tools:[],mcp:[]};
  await p.evaluate(() => wiring.openWiring('a')); await bb.locator('[data-pool-edit="b2"]').click();
  const ed = p.locator('dialog[open] [data-edit-brain]'); await ed.waitFor();
  assert.equal(await p.locator('dialog[open]').locator('[data-verify-instance], [data-test]').count(), 0, 'edit is only name and model');
  assert.deepEqual(await ed.locator('option').allTextContents(), ['Default', 'Haiku', 'Opus', 'Sonnet']);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-edit.png'});
  await ed.locator('[name="name"]').fill('Main brain'); await ed.locator('[name="model"]').selectOption('opus'); await ed.locator('button.ok').click();
  await ed.waitFor({state:'detached'}); assert.deepEqual(edits, [{name:'Main brain', model:'opus'}]);
  // sign-in and test are under Manage all brains → Connection; a local brain shows its computer
  assert.match((await bb.locator('option').allTextContents()).join('|'), /Main brain\|.*Home brain · Studio Mac/);
  await more.click(); assert.equal(await menu.getByText('Connection').count(), 0);
  await menu.locator('[data-section="pool"]').click(); await p.locator('.sec-dialog [data-pool-open="b2"]').click();
  await p.locator('dialog[open] [data-verify-instance]').waitFor(); assert.equal(await p.locator('dialog[open] [data-edit-brain]').count(), 0);
  // usual users: browser sign-in only, when connecting and when adding; the platform admin also gets API key and JSON
  assert.deepEqual(await p.locator('dialog[open] [data-verify-instance] button').allTextContents(), ['Sign in with Claude', 'Check connection']);
  await p.locator('dialog[open] [data-test]').waitFor();
  await p.locator('[data-pool-close]').click(); await p.locator('.sec-dialog [data-sw-back]').click(); await bb.locator('[data-pool-open="add"]').click();
  const addForm = async () => { await p.locator('[data-pool-close]').first().click(); await bb.locator('[data-pool-open="add"]').click(); await p.locator('[name="brType"]').selectOption('claude_code'); };
  await addForm(); assert.equal(await p.locator('[name="auth"]').count(), 0); await p.getByRole('button', {name:'Add and sign in'}).waitFor();
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/brain-add.png'});
  await p.locator('[data-pool-close]').click(); admin = true; await p.evaluate(() => wiring.openWiring('a')); await bb.locator('[data-pool-edit]').click();
  await addForm(); assert.deepEqual(await p.locator('[name="auth"] option').allTextContents(), ['Browser sign-in', 'Provider API key', 'Claude Code credentials JSON']);
  await p.locator('[name="auth"]').selectOption('token'); await p.locator('[name="brainToken"]').waitFor();
  await p.locator('[data-pool-close]').click();
  await p.locator('[data-section="connections"]').click(); await p.locator('[data-ai-keys]', {hasText:'Demo key'}).waitFor();
  assert.equal(await p.locator('.sec-dialog .conn').count(), 1);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/connections.png'});
  {  // Tools: one screen; only the list scrolls; Save stays at the bottom; an All / group filter keeps hidden ticks
    for (let i = 0; i < 24; i++) skills.push({id:'s' + i, label:'Skill ' + i, summary:'does thing ' + i, category:['Marketing', 'Sales', 'Data', 'Work'][i % 4], risk:'low'});
    await p.locator('.sec-dialog [data-sw-back]').click(); await p.evaluate(() => wiring.openWiring('a')); await p.locator('[data-section="tools"]').click();
    const dlg = p.locator('.sec-dialog.fit'), list = dlg.locator('.tlist'), save = dlg.locator('[data-save-tools]'); await list.waitFor();
    const m = await dlg.evaluate(d => { const r = d.getBoundingClientRect(), l = d.querySelector('.tlist'), sv = d.querySelector('[data-save-tools]').getBoundingClientRect();
      return {top:r.top, bottom:r.bottom, vh:innerHeight, own:d.scrollHeight - d.clientHeight, list:l.scrollHeight - l.clientHeight, save:sv.bottom, listBottom:l.getBoundingClientRect().bottom}; });
    assert(m.top >= 0 && m.bottom <= m.vh, 'the popup fits the screen'); assert(m.own <= 1, 'the popup itself does not scroll'); assert(m.list > 50, 'the list scrolls');
    assert(m.save <= m.bottom && m.save > m.listBottom, 'Save is under the list, inside the popup');
    assert.deepEqual(await dlg.locator('[name="toolGroup"] option').allInnerTexts(), ['All groups', 'Marketing', 'Sales', 'Performance', 'Productivity']);
    { const [a, b] = await dlg.evaluate(d => ['toolGroup', 'toolQuery'].map(n => d.querySelector(`[name="${n}"]`).getBoundingClientRect().toJSON()));
      assert(a.x < b.x && Math.abs(a.y - b.y) < 12 && a.width > 100, 'dropdown left, keyword right'); }
    await list.evaluate(l => { l.scrollTop = l.scrollHeight; }); assert(await save.isVisible(), 'Save stays visible while scrolling');
    await dlg.locator('[name="toolGroup"]').selectOption('Marketing');
    assert.deepEqual(await dlg.locator('.tgh').allInnerTexts(), ['Marketing']); assert.equal(await dlg.locator('[name="agentTool"]').count(), 6);
    await dlg.locator('[name="agentTool"][value="s0"]').check(); await dlg.locator('[name="toolGroup"]').selectOption('Sales');
    await dlg.locator('[name="agentTool"][value="s1"]').check(); await dlg.locator('[name="toolGroup"]').selectOption('');
    assert(await dlg.locator('[name="agentTool"][value="s0"]').isChecked() && await dlg.locator('[name="agentTool"][value="s1"]').isChecked(), 'ticks survive the filter');
    await dlg.locator('[name="toolQuery"]').pressSequentially('skill 2');  // keyword: every word, label or summary; focus stays
    assert.deepEqual((await dlg.locator('[name="agentTool"]').evaluateAll(x => x.map(i => i.value))).sort(), ['s12', 's2', 's20', 's21', 's22', 's23']);  // every word, in the label or summary ('does thing 12' has a 2)
    assert.equal(await p.evaluate(() => document.activeElement.name), 'toolQuery');
    await dlg.locator('[name="toolQuery"]').fill('nothing here'); await dlg.locator('[name="toolQuery"]').press('End'); await dlg.locator('[name="toolQuery"]').pressSequentially('!');
    assert.match(await dlg.locator('.tlist').innerText(), /No tools match this filter/);
    await dlg.locator('[name="toolQuery"]').fill(''); await dlg.locator('[name="toolQuery"]').press('End'); await dlg.locator('[name="toolQuery"]').pressSequentially(' ');
    assert(await dlg.locator('[name="agentTool"][value="s0"]').isChecked(), 'ticks survive the keyword filter');
    assert(await save.isEnabled()); if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/tools-fit.png'});
    await p.setViewportSize({width:390, height:700}); await p.waitForTimeout(50);
    const k = await dlg.evaluate(d => ({b:d.getBoundingClientRect().bottom, vh:innerHeight, s:d.querySelector('[data-save-tools]').getBoundingClientRect().bottom}));
    assert(k.b <= k.vh && k.s <= k.b, 'fits a phone too'); await p.setViewportSize({width:1000, height:760});
    skills.length = 0; await dlg.locator('[data-sw-back]').click();
  }
  wire.brain = null; await p.evaluate(() => wiring.openWiring('a')); await p.locator('[data-section="connections"]').click(); await p.locator('[data-ai-keys]').waitFor();
  await p.locator('.sec-dialog [data-sw-back]').click();
  pool.length = 0; await p.evaluate(() => wiring.openWiring('a')); await bb.locator('button.ok[data-pool-open="add"]').waitFor();
  assert.equal(await bb.locator('select').count(), 0);
  assert.deepEqual(errors, []);
  console.log('agent settings ui ok');
} finally { await browser.close(); }
