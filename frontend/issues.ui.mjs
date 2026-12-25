import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { buildSync } from 'esbuild';
const html=readFileSync('../site/index.html','utf8'),src=readFileSync('src/main.js','utf8');
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
try {
 const page=await browser.newPage({hasTouch:true,viewport:{width:1040,height:1050}});
 page.setDefaultTimeout(2500);
 const ts=Date.parse('2026-12-24T08:17:00+07:00');
 const base={type:'feature',priority:'med',status:'done',created:ts,updated:ts+60000,raised_by:'captain',assignee:'growth',target_version:'1.0.1'};
 const items=[{...base,id:82,title:'Check all social channels',description:'Review all connected social channels in Buffer. Check publishing activity, audience engagement and the upcoming queue.',history:[
 {kind:'status',by:'captain',to:'approved',assignee:'brain',ts,text:'Mission assigned to Alex'},
 {kind:'edit',assignee:'growth',by:'brain',ts,text:'Check the Lotus Tea accounts in Buffer.'},
 {kind:'comment',by:'brain',ts,text:'**Plan:** Max will review the analytics and queue. No publishing changes.'},
 {kind:'status',by:'growth',ts:ts+60000,to:'done',text:'All three channels are connected.\nInstagram reached 1,704 accounts.\nFacebook received 569 impressions.\nOne YouTube Short is scheduled.'}]},
 {...base,id:81,title:'Draft a new post about the winter solstice and send it for approval before scheduling.',history:[]}];
 const posts=[];
 await page.route('https://local.test/',r=>r.fulfill({contentType:'text/html',body:html.match(/<style[^>]*>[\s\S]*?<\/style>/gi).join('')+'<div class="bar"><span id="metrics"></span></div>'}));
 await page.route('**/api/**',r=>{
   const path=new URL(r.request().url()).pathname;
   if(r.request().method()==='POST'){posts.push([path,r.request().postDataJSON()]);return r.fulfill({json:items[0]});}
   return r.fulfill({json:path.endsWith('issues')?{issues:items}:{versions:[{name:'1.0.1',status:'current'}]}});
 });
 await page.goto('https://local.test/');
 const test=[
   "import {missionCategory} from './staff-pop.mjs';",
   "import {issueAvatar,issueDetails} from './issue-details.js';",
   src.match(/^const esc = .*$/m)[0],
   'const missionIssues=()=>{};',
   src.slice(src.indexOf('let IBOTS ='),src.indexOf('window.PV_MEP = fetch')),
   "window.PV_ROLE='owner'; IBOTS=[{id:'brain',name:'Alex · Strategy'},{id:'growth',name:'Max · Growth'}];",
   src.slice(src.indexOf('function openIssuesList()'),src.indexOf('loadIssues(); setInterval(loadIssues')),
   'addIssChip();'
 ].join('\n');
 await page.addScriptTag({content:buildSync({stdin:{contents:test,resolveDir:process.cwd()+'/src'},bundle:true,write:false}).outputFiles[0].text});
 await page.locator('#issChip').click();
 const ip=page.locator('#ip'), details=page.locator('#issueDetails');
 await ip.locator('.it').first().waitFor();
 for(const width of [1040,390]){
   await page.setViewportSize({width,height:width===390?844:1050});
   assert.ok(await ip.evaluate(e=>e.scrollWidth<=e.clientWidth));
   if(process.env.ISSUE_PREVIEW)await ip.screenshot({path:'/private/tmp/issues-'+width+'.png'});
   await ip.locator('.issue-link').first().click();
   await details.waitFor();
   assert.ok(await details.evaluate(e=>e.scrollWidth<=e.clientWidth));
   assert.equal(await details.locator('.md-event').count(),4);
   if(process.env.ISSUE_PREVIEW)await details.screenshot({path:'/private/tmp/issue-details-'+width+'.png'});
   await details.locator('h2').click();
   assert.ok(await details.isVisible());
   if(width===390) await page.touchscreen.tap(3,200);
   else await page.mouse.click(10,200);
   await details.waitFor({state:'hidden'});
   await page.locator('#issChip').click();
   await ip.locator('.issue-link').first().click();
   await details.locator('[data-back]').click();
   await ip.locator('.it').first().waitFor();
 }
 await Promise.all([page.waitForResponse(r=>r.url().endsWith('/versions')),ip.locator('[data-cl]').first().click()]);
 assert.equal(posts[0][0],'/api/issues/82/close');
 await page.evaluate(()=>window.__pvOpenIssue(82));
 await details.locator('[data-more]').click();
 await details.locator('[data-action="reopen"]').click();
 await details.locator('[data-editor] input').fill('Check the scheduled date');
 await details.locator('[data-confirm]').click();
 await details.locator('[data-dismiss]').click();
 assert.equal(posts.at(-1)[0],'/api/issues/82/reopen');
 items[0].status='proposed';
 await page.locator('#issChip').click();
 await ip.locator('[data-ap]').waitFor();
 await ip.locator('[data-id="82"] .issue-link').click();
 await details.locator('[data-more]').click();
 await details.locator('[data-action="approve"]').click();
 await details.locator('[data-owner]').selectOption('brain');
 await details.locator('[data-confirm]').click();
 await details.locator('[data-dismiss]').click();
 assert.deepEqual(posts.at(-1),['/api/issues/82/approve',{assignee:'brain',target_version:'1.0.1'}]);
}finally{await browser.close();}
