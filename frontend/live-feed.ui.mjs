import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { buildSync } from 'esbuild';

const html = readFileSync('../site/index.html','utf8');
const src = readFileSync('src/main.js','utf8');
const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
try {
  const page=await browser.newPage({viewport:{width:900,height:800},deviceScaleFactor:1.5});
  page.setDefaultTimeout(3000);
  await page.setContent(html.match(/<style[^>]*>[\s\S]*?<\/style>/gi).join('')+
    '<div class="bar"><span id="issChip"></span></div><div id="ip"></div>'+html.match(/<div id="feed">.*?<\/div><\/div>/)[0]);
  const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
  const test = [
    "import {initFeed,monitorFeed,renderFeed} from './live-feed.js';",
    "const ip=document.getElementById('ip');",
    src.match(/^const esc = .*$/m)[0],src.match(/^const hhmm = .*$/m)[0],
    cut('function positionMenuPopup','const positionMenuPopups'),
    cut('// ===== Live feed and Chat','  const hm = t =>'), '})();',
    'window.positionFix=()=>positionMenuPopup(document.getElementById("feed"),"feedChip");window.stream=new EventTarget();monitorFeed(stream);window.fill=(events,bots)=>renderFeed(events,bots,esc,hhmm);'
  ].join('\n');
  await page.addScriptTag({content:buildSync({stdin:{contents:test,resolveDir:process.cwd()+'/src'},bundle:true,write:false}).outputFiles[0].text});
  const bots={ins:{name:'Customer Insights',color:'#fa81d1'},alex:{name:'Alex · Strategy',color:'#c995ff'},max:{name:'Max · Growth',color:'#72ee98'}};
  const events=[
    ['ins','message','Collected 13 new comments from Joey Yap', '14:21'],
    ['ins','message','Collected 1 new comment from renerqi', '14:21'],
    ['ins','message','Collected 2 new comments from Joey Yap','08:20'],
    ['max','task_done','Done #82 (awaiting review): check all social channels','08:17'],
    ['alex','message','Assigned #82: check all social channels → Max (Check Lotus Tea social connections in Buffer, last post dates and upcoming scheduled posts)','08:17'],
    ['alex','task_started','Working on #82: check all social channels','08:17'],
    ['alex','message','Mission #82 assigned to Alex','08:17'],
    ['max','task_done','Done #81 (awaiting review): Draft content about yin to yang switching at winter solstice, then send for approval.','08:15'],
    ['alex','message','Assigned #81: Draft content about yin to yang switching at winter solstice → Max','08:14']
  ].map(([bot,type,text,time],i)=>({id:90-i,bot,type,text,ts:Date.parse((i<5?'2026-12-24T':'2026-12-23T')+time+':00+07:00')}));
  const fill=list=>page.evaluate(([list,bots])=>window.fill(list,bots),[list,bots]);
  await fill(events);
  await page.evaluate(()=>{stream.dispatchEvent(new Event('open'));window.__pvFeedNew();});
  await page.locator('#feedChip').click();
  const feed=page.locator('#feed'), badge=feed.locator('.lf-connection');
  assert.equal(await badge.textContent(),'Live');
  assert.equal(await feed.locator('.lf-event').count(),9);
  assert.deepEqual(await feed.locator('.lf-day').allTextContents(),['Thu, Dec 24, 2026','Wed, Dec 23, 2026']);
  for (const width of [900,390]){
    await page.setViewportSize({width,height:800});
    await page.evaluate(()=>positionFix());
    assert.ok(await page.locator('#items').evaluate(el=>el.scrollWidth<=el.clientWidth));
    if(process.env.FEED_PREVIEW)await feed.screenshot({path:'/private/tmp/feed-'+width+'.png'});
  }
  const extra=events.map(e=>({...e,id:e.id-10}));
  await fill([...events,...extra]);
  await page.locator('#items').evaluate(el=>el.scrollTop=200);
  const pos=async()=> (await page.locator('[data-event="85"]').boundingBox()).y;
  const y=await pos();
  await fill([{...events[0],id:91,text:'<img src=x>'},...events,...extra]);
  assert.ok(Math.abs(await pos()-y)<1);
  assert.equal(await feed.locator('img').count(),0);
  await page.evaluate(()=>stream.dispatchEvent(new Event('error')));
  assert.equal(await badge.textContent(),'Reconnecting');
  await fill([0,-1].map((delta,i)=>({...events[i],ts:Date.parse('2026-12-24T00:00:00+07:00')+delta})));
  assert.deepEqual(await feed.locator('.lf-day').allTextContents(),['Thu, Dec 24, 2026','Wed, Dec 23, 2026']);
  assert.deepEqual(await feed.locator('time').allTextContents(),['00:00','23:59']);
  await fill([]);
  assert.ok(await feed.locator('.lf-empty').isVisible());
  await feed.locator('[data-pclose]').click();
  assert.ok(await feed.isHidden());
} finally {await browser.close();}
