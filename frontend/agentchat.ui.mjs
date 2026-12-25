// Chat (agentchat.js): a turn shows the person's words and the agent's answer, not the notes and instructions Palverse sent with them.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { buildSync } from 'esbuild';
const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
try {
  const page = await browser.newPage({viewport:{width:1000,height:650}});
  page.setDefaultTimeout(3000);
  const note = '\n\n[Palverse: your settings changed. Added skills: agent-team. Read their SKILL.md before using them.]\n\n[Palverse: these skills were updated since you last read them: issues. Read their SKILL.md again before using them; what you remember about them may be out of date.]';
  const ts = 1798160000;
  const events = [
    {kind:'prompt',turn:1,ts,text:'[Ada · owner] List my 5 files.'+note,show:'List my 5 files.'+note,who:'Ada'},{kind:'result',text:'Here are the 5 files.'},
    {kind:'prompt',turn:2,ts:ts+60,text:'[Palverse: Ada gave you mission #87. Do it now.]\nIssue #87: Fix the footer\nType: feature\n\nDo it with your own tools.'},{kind:'result',text:'The plan is ready.'}];
  await page.route('https://local.test/', r => r.fulfill({contentType:'text/html',body:html.match(/<style[^>]*>[\s\S]*?<\/style>/gi).join('')}));
  await page.route('**/api/**', r => { const p = new URL(r.request().url()).pathname;
    return r.fulfill({json: p === '/api/agentchat' ? {agents:[{staff:'sam',name:'Sam',brain:'Claude'}]} : p.startsWith('/api/agentchat/') ? {log:[],busy:false,session:'ra_0123456789ab'} : {events,next:4}}); });
  await page.goto('https://local.test/');
  await page.addScriptTag({content:buildSync({entryPoints:['src/agentchat.js'],bundle:true,write:false,globalName:'Chat'}).outputFiles[0].text});
  await page.evaluate(() => Chat.openAgentChat({email:'me@example.org',tenant:{id:'t',name:'T',role:'owner'}}, 'sam'));
  const asked = page.locator('#agc .cc-user');
  await asked.nth(1).waitFor();
  assert.deepEqual(await asked.allTextContents(), ['List my 5 files.', 'Ada gave you mission #87\nFix the footer']);
  assert.deepEqual(await page.locator('#agc .cc-who:not(.ai)').allTextContents(), ['Ada', 'Palverse']);
  const all = await page.locator('#agc .screen').innerText();
  assert.match(all, /Here are the 5 files\.[\s\S]*The plan is ready\./);
  assert.doesNotMatch(all, /SKILL\.md|own tools/);
  if (process.env.CHAT_PREVIEW) await page.screenshot({path: process.env.CHAT_PREVIEW});
} finally { await browser.close(); }
