// ☰ → Tools: the page bar (← Back · Tools · ✕) like Members, tools by group with All / group chips; Back returns to the menu.
// Run: node tools-page.ui.mjs   (SHOT=<folder> also saves a screenshot)
import {chromium} from 'playwright';
import {build} from 'esbuild';
import assert from 'node:assert/strict';

const bundle = await build({entryPoints:['src/topmenu.js'], bundle:true, write:false, globalName:'tm', format:'iife'});
const browser = await chromium.launch({executablePath:process.env.PW_CHROMIUM || undefined});
try {
  const p = await browser.newPage({viewport:{width:1000, height:760}}); p.setDefaultTimeout(3500);
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.route('**/*', r => new URL(r.request().url()).pathname === '/' ? r.fulfill({contentType:'text/html', body:`<!doctype html><body>
    <div class="bar"><img id="pvlogo" src="data:,"><span id="metrics"></span><button id="spBtn"></button></div>
    <div id="admP" style="display:none"><button data-swo></button><button data-sbo></button><button data-vmo></button><button data-ins></button><button data-tro></button><button data-vlt></button><button data-mb></button></div></body>`})
    : r.fulfill({json:{}}));
  await p.goto('http://localhost/');
  await p.addScriptTag({content:bundle.outputFiles[0].text});
  await p.evaluate(() => { tm.initTopMenu({tenant:{id:'t', name:'Acme', role:'owner'}, email:'a@x.io', name:'Ada', plan:'pro',
    hired:{sitebuilder:true, videomaker:true, insights:true, transcripts:true}}); window.__pvMenu(); });
  const m = p.locator('#pvm');
  await m.locator('.t', {hasText:'Tools'}).click();
  await m.locator('.pbar b', {hasText:'Tools'}).waitFor();
  assert(await m.locator('.pbar [data-pbk]').isVisible() && await m.locator('.pbar [data-x]').isVisible(), 'Back and ✕ in the page bar');
  assert(!(await m.locator('.hd').isVisible()), 'the profile header is hidden, as on Members');
  assert.equal(await m.locator('.t', {hasText:'Back'}).count(), 0, 'no Back tile any more');
  assert.deepEqual(await m.locator('[name="tgfGroup"] option').allInnerTexts(), ['All groups', 'Marketing', 'Content', 'Productivity']);
  { const sel = await m.locator('[name="tgfGroup"]').boundingBox(), q = await m.locator('[name="tgfQuery"]').boundingBox(); assert(sel.x < q.x && q.y < sel.y + sel.height, 'dropdown left, keyword right on one line'); }
  assert.deepEqual(await m.locator('h4').allInnerTexts(), ['MARKETING', 'CONTENT', 'PRODUCTIVITY']);
  if (process.env.SHOT) await p.screenshot({path:process.env.SHOT + '/tools-page.png'});
  await m.locator('[name="tgfGroup"]').selectOption('Content');
  assert.deepEqual(await m.locator('h4').allInnerTexts(), ['CONTENT']); assert.deepEqual(await m.locator('.g .t span').allInnerTexts(), ['Video Maker', 'Video Transcriber']);
  await m.locator('[name="tgfGroup"]').selectOption(''); await m.locator('[name="tgfQuery"]').pressSequentially('vid');
  assert.deepEqual(await m.locator('.g .t span').allInnerTexts(), ['Video Maker', 'Video Transcriber']);
  assert.equal(await p.evaluate(() => document.activeElement.name), 'tgfQuery', 'typing keeps the focus');
  await m.locator('[name="tgfQuery"]').pressSequentially(' maker'); assert.deepEqual(await m.locator('.g .t span').allInnerTexts(), ['Video Maker']);
  await m.locator('[name="tgfQuery"]').fill('zzz'); await m.locator('[name="tgfQuery"]').press('End'); await m.locator('[name="tgfQuery"]').pressSequentially('z');
  await m.locator('.tgnone').waitFor();
  await m.locator('.pbar [data-pbk]').click();
  await m.locator('.t', {hasText:'AI Agents'}).waitFor(); assert(await m.locator('.hd').isVisible() && !(await m.locator('.pbar').isVisible()), 'Back: the menu again');
  assert.deepEqual(errors, []);
  console.log('tools page ui ok');
} finally { await browser.close(); }
