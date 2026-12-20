import {chromium} from 'playwright';
import {build} from 'esbuild';
import assert from 'node:assert/strict';

const bundle = await build({entryPoints:['src/staffwire.js'], bundle:true, write:false, globalName:'wiring'});
const browser = await chromium.launch({executablePath:process.env.PW_CHROMIUM || undefined});
try {
  const p = await browser.newPage();
  p.setDefaultTimeout(3500);
  p.on('pageerror', e => console.error(e));
  const jobs = [];
  let sessions = false;
  await p.route('**/*', route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path === '/') return route.fulfill({contentType:'text/html', body:'<style>:root{--pv-bg2:#282828}</style>'});
    let json = {};
    if (path.endsWith('/wiring')) json = {staff:[{staff:'a',name:'Agent'}],brains:[],channels:[],pool:[]};
    if (path.endsWith('/computers')) json = {can_cli:true,computers:[{id:'dev',terminal_sessions:sessions,name:'Studio',os:'macOS',user:'alex',mode:'auto',online:true}]};
    if (path.endsWith('/action')) {
      jobs.push(req.postDataJSON());
      json = {job:{status:'done', result:{cwd:'/Users/alex/project',next_cwd:'/Users/alex', ...jobs.length === 1 ? {exit:0,stdout:'hello\n'} : {exit:1,stderr:'<invalid>'}}}};
    }
    return route.fulfill({json});
  });
  await p.goto('http://localhost/');
  await p.addScriptTag({content:bundle.outputFiles[0].text});
  await p.evaluate(() => wiring.openComputers());
  await p.click('[data-comp-cli]');
  const input = p.locator('[name=compCmd]');
  await input.fill('cd ..');
  await input.press('Enter');
  await p.getByText('hello',{exact:true}).waitFor();
  assert.equal(await p.locator('.path').last().textContent(),'/Users/alex');
  await input.fill('draft');
  await input.press('ArrowUp');
  assert.equal(await input.inputValue(),'cd ..');
  await input.press('ArrowDown');
  assert.equal(await input.inputValue(),'draft');
  await input.press('Shift+Enter');
  await input.press('Control+Enter');
  await p.getByText('<invalid>',{exact:true}).waitFor();
  assert.deepEqual(jobs.map(j => j.cwd),['','/Users/alex']);
  assert.deepEqual(jobs.map(j => j.command),['cd ..','draft\n']);
  for (const width of [1100,375]) {
    await p.setViewportSize({width,height:700});
    assert(await p.locator('.terminal').evaluate(d => d.scrollWidth <= d.clientWidth && d.querySelector('footer').getBoundingClientRect().bottom <= d.getBoundingClientRect().bottom));
    if (process.env.PREVIEW) await p.locator('.terminal').screenshot({path:process.env.PREVIEW + width + '.png'});
  }
  await p.click('[data-term-clear]');
  assert.equal(await p.locator('.terminal .output').count(),0);
  await p.keyboard.press('Escape');
  await p.locator('[data-comp-cli]').waitFor();
  assert.equal(await p.locator('.terminal').count(),0);
  sessions = true;
  await p.evaluate(() => wiring.openComputers());
  await p.click('[data-comp-cli]');
  await input.pressSequentially('pwd');
  assert.equal(jobs.length,2);
  await input.press('Enter');
  await p.locator('.terminal .output').waitFor();
  await input.fill('cd ..');
  await input.press('Enter');
  await p.locator('.terminal .output').nth(1).waitFor();
  assert.match(jobs[2].terminal,/^[a-f0-9]{32}$/);
  assert.equal(jobs[2].terminal,jobs[3].terminal);
  assert.equal(jobs[3].resume,true);
  const closing = p.waitForRequest(r => r.url().endsWith('/action'));
  await p.click('[data-comp-tool-close]');
  assert.equal((await closing).postDataJSON().close,true);
  console.log('Computer terminal passed');
} finally { await browser.close(); }
