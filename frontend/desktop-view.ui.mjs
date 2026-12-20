import {fileURLToPath} from 'node:url';
// Local-only browser test. A fixture supplies a desktop and records the input protocol.
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInterface} from 'node:readline';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {readFileSync} from 'node:fs';

const rtc = process.env.RTC_PYTHON;
const failVideo = process.env.RTC_FALLBACK === '1';
let sender, exited;
const browser = await chromium.launch({args:['--log-file='+join(tmpdir(),'palverse-ui-chromium.log')],executablePath: process.env.PW_CHROMIUM || undefined});
try {
  const page = await browser.newPage({viewport:{width:1100,height:720}});
  page.setDefaultTimeout(4000);
  const events = [], errors = [];
  page.on('pageerror', err => {errors.push(err); console.error(err);});
  const frame = await page.evaluate(() => {
    const c = document.createElement('canvas');
    c.width=1600; c.height=900;
    c.getContext('2d').fillRect(0,0,1600,900);
    return c.toDataURL().split(',')[1];
  });
  await page.route('**/*', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path === '/') return route.fulfill({contentType:'text/html',body:'<button id="profile">Profile</button><script type="module">import {openComputers} from "./staffwire.js";document.querySelector("#profile").onclick=openComputers;openComputers()</script>'});
    if (['/staffwire.js','/desktopview.js','/desktopvideo.js'].includes(path)) return route.fulfill({contentType:'application/javascript',body:readFileSync(new URL('./src'+path,import.meta.url))});
    let json = {};
    if (path === '/api/wiring') json = {workspace:'demo',staff:[{staff:'mia',name:'Mia'}],brains:[],pool:[],channels:[]};
    if (path.endsWith('/computers')) json = {can_view:true,computers:[{id:'dv_123456781234',service:'desktop',name:'Studio',version:'0.9.5',mode:'auto',desktop_session:'console',os:'Windows',online:true}]};
    if (path.endsWith('/viewer')) {
      const event = req.postDataJSON();
      events.push(event);
      if ((rtc || failVideo) && event.kind === 'start') json.video = true;
      if (failVideo && event.kind === 'offer') json.sdp = 'invalid simulated answer';
      else if (rtc && event.kind === 'offer') {
        sender = spawn(rtc,[fileURLToPath(new URL('../desktop-agent/test_video.py',import.meta.url)), '--serve'],{windowsHide:true,stdio:['pipe','pipe','inherit']});
        exited = once(sender, 'exit');
        const lines = createInterface({input:sender.stdout});
        sender.stdin.end(JSON.stringify(event.sdp)+'\n');
        json = JSON.parse((await once(lines,'line'))[0]);
      }
      if (event.kind === 'frame') json = {width:1600,height:900,data:frame,mouse:[100,100]};
    }
    return route.fulfill({json});
  });
  await page.goto('https://viewer.test/');
  const button = name => page.getByRole('button',{name,exact:true});
  await button('Open desktop').click();
  const screen = page.locator('#pv-desktop canvas');
  await screen.waitFor();
  if (failVideo) {
    await page.waitForResponse(r => r.url().endsWith('/viewer') && r.request().postDataJSON().kind === 'frame', {timeout:5000});
    assert(events.some(x=>x.kind==='fallback'));
  } else if (rtc) {
    await page.locator('#pv-desktop [data-info]').filter({hasText:'WebRTC'}).waitFor({timeout:12000});
    assert(await screen.evaluate(c => c.getContext('2d').getImageData(40,40,1,1).data[0] > 180));
    assert(events.some(x=>x.kind==='keep'));
    await page.waitForRequest(r => r.url().endsWith('/viewer') && r.postDataJSON().kind === 'keep');
    assert(!events.some(x=>x.kind==='fallback'));
  }
  const pairing = await page.locator('#pv-desktop [data-pairing]').textContent();
  assert.match(pairing, /demo.*dv_123456781234.*v0.9.5.*Automatic access.*Console session/);
  await screen.click();
  await button('Full screen').click();
  await button('Exit full screen').click();
  await button('Take control').click();
  assert(events.every(e => ['start','frame','control','offer','keep','fallback'].includes(e.kind)));
  await screen.click();
  await page.keyboard.press('a');
  await page.keyboard.press('Control+c');
  await screen.dblclick();
  await screen.click({button:'right'});
  const box = await screen.boundingBox();
  await page.mouse.move(box.x+20, box.y+40);
  await page.mouse.down();
  await page.mouse.move(box.x+140, box.y+60);
  await page.mouse.up();
  await page.mouse.wheel(0,100);
  await page.getByLabel('Text to send').fill('Xin chào');
  await button('Send').click();
  await page.keyboard.press('Escape');
  await button('Take control').waitFor();
  await page.setViewportSize({width:390,height:844});
  await button('Disconnect').click();
  await page.locator('#pv-desktop').waitFor({state:'detached'});
  if (rtc && !failVideo) {
    assert.equal((await exited)[0], 0);
    assert.equal(events.filter(x => x.kind === 'frame').length, 1);
  }
  assert(events.some(x => x.kind==='click' && Math.abs(x.x-800)<3 && Math.abs(x.y-450)<3));
  assert(events.some(x => x.double));
  assert(events.some(x => x.kind==='drag' && x.x2>x.x && x.y2>x.y));
  assert(events.some(x => x.text==='Xin chào'));
  assert(events.some(x => x.button==='right'));
  assert(events.some(x => x.kind==='scroll' && x.dy<0));
  assert(events.some(x => x.keys==='ctrl+c'));
  assert(events.some(x => x.text==='a'));
  assert(events.some(x => x.kind==='view'));
  assert(events.some(x => x.kind==='close'));
  assert.equal(new Set(events.map(x=>x.session)).size,1);
  // A hidden modal must not leave the entire office inert after returning from Computers.
  for (const exit of ['back', 'escape']) {
    if (exit === 'back') await page.locator('[data-sw-back]').click();
    else await page.keyboard.press('Escape');
    await page.locator('#swp').waitFor({state:'hidden'});
    assert.equal(await page.locator('dialog:modal').count(),0);
    await button('Profile').click();
    await button('Open desktop').waitFor();
  }
  // Close while the computers list is still loading, then let the late response finish.
  await page.locator('[data-sw-back]').click();
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  await page.route('**/api/wiring/_/computers', async route => {
    await delayed;
    await route.fulfill({json:{computers:[]}});
  }, {times:1});
  const pending = page.waitForRequest('**/api/wiring/_/computers');
  await button('Profile').click();
  await pending;
  await page.locator('[data-sw-back]').click();
  const response = page.waitForResponse('**/api/wiring/_/computers');
  release();
  await (await response).finished();
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert.equal(await page.locator('dialog:modal').count(),0);
  await button('Profile').click();
  await button('Open desktop').waitFor();
  assert.deepEqual(errors,[]);
  console.log('Desktop viewer UI passed');
} finally { sender?.kill(); await browser.close(); }
