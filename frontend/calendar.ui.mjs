// Click-through of ☰ → Tools → Calendar with a stubbed API: month view, agent filter, day list, months, errors, phone layout.
// Run: node frontend/calendar.ui.mjs [screenshot folder]
import { createServer } from 'node:http';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { chromium } from 'playwright';

const src = join(dirname(fileURLToPath(import.meta.url)), 'src'), shots = process.argv[2];
const out = await build({ stdin: { contents: `import { openCalendar } from './calendar.js'; window.openCalendar = openCalendar;`, resolveDir: src }, bundle: true, format: 'esm', write: false });
const H = 3600e3, D = 24 * H, noon = Date.UTC(2026, 11, 15, 5);
let fail = false, gone = []; const ranges = [];
const run = (id, started, status, detail) => ({ id, trigger: 'scheduled', by: null, started, finished: started + 5000, status, detail });
const auto = (id, staff, name, x) => ({ id, staff, name, prompt: 'Do ' + name, schedule: '0 9 * * *', trigger: 'schedule', tz: 'Asia/Ho_Chi_Minh', enabled: true, last_status: 'done', times: [], runs: [], ...x });
const events = [
  { id: 'ev_00000000000a', staff: 'leo', title: 'Launch <i>week</i>', start: '2026-12-21', end: '2026-12-23', all_day: true, labels: ['Launch', 'Content'], notes: 'Line 1', start_at: Date.UTC(2026, 11, 21), end_at: Date.UTC(2026, 11, 24) },
  { id: 'ev_00000000000b', staff: 'max', title: 'Newsletter', start: '2026-12-22 09:00', tz: 'UTC', all_day: false, labels: ['Content'], notes: '', start_at: noon + 7 * D, end_at: noon + 7 * D }];
const answer = () => ({ truncated: false, labels: ['Content', 'Launch'], events: events.filter(e => !gone.includes(e.id)), agents: [{ staff: 'max', name: 'Max', color: '#7bd389' }, { staff: 'leo', name: 'Leo', color: 'red;x' }], automations: [
  auto('au_1', 'max', 'Morning <b>report</b>', { times: [1, 2, 3].map(i => noon + i * D - 3 * H), runs: [run('r1', noon - 3 * H, 'done', 'Sent.'), run('r2', noon - D - 3 * H, 'failed', 'Claude Code failed.')] }),
  auto('au_2', 'leo', 'Check inbox', { times: Array.from({ length: 20 }, (_, i) => noon + D + i * H / 4) }),
  auto('au_3', 'leo', 'Old job', { enabled: false }), auto('au_4', 'leo', 'Post A', { times: [noon + D + H] }), auto('au_5', 'leo', 'Post B', { times: [noon + D + 2 * H] })] });
const server = createServer((q, r) => {
  if (q.url === '/app.js') return r.setHeader('content-type', 'text/javascript').end(out.outputFiles[0].text);
  if (q.method === 'DELETE') { gone.push(q.url.split('/').pop()); return r.end('{}'); }
  if (q.url.startsWith('/api/wiring/_/calendar')) { ranges.push(new URL(q.url, 'http://x').searchParams); r.statusCode = fail ? 500 : 200; return r.setHeader('content-type', 'application/json').end(JSON.stringify(fail ? { error: 'Down.' } : answer())); }
  if (q.url.startsWith('/api')) { r.statusCode = 404; return r.end('{}'); }
  r.setHeader('content-type', 'text/html').end('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>:root{--pv-bg2:#011953;--pv-panel:#232d45;--pv-panel2:#1a2440;--pv-accent:#0b6fe0}</style><body><script type="module" src="/app.js"></script>');
}).listen(0, '127.0.0.1');
await new Promise(r => server.once('listening', r));
const browser = await chromium.launch();
try {
  for (const [name, viewport] of [['desktop', { width: 1280, height: 800 }], ['phone', { width: 390, height: 844 }]]) {
    const page = await browser.newPage({ viewport, timezoneId: name === 'phone' ? 'Atlantic/Azores' : 'Asia/Ho_Chi_Minh' }), errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.clock.setFixedTime(noon); await page.goto(`http://127.0.0.1:${server.address().port}/`); await page.waitForFunction(() => window.openCalendar);
    await page.evaluate(() => window.openCalendar());
    const ag = page.locator('#calp .ag'), day = n => page.locator(`#calp [data-d="2026-11-${n}"]`);
    await ag.getByText('Morning <b>report</b>').waitFor();  // today's run, its name shown as text
    assert.equal(await page.locator('#calp .d').count(), 42); assert.equal(await day(15).getAttribute('aria-pressed'), 'true');
    assert.ok(+ranges.at(-1).get('to') - +ranges.at(-1).get('from') <= 45 * D);
    if (shots) await page.screenshot({ path: join(shots, `calendar-${name}.png`) });
    await day(14).click(); await ag.getByText('Claude Code failed.').waitFor(); assert.equal(await ag.locator('.tg.failed').count(), 1);
    await day(16).click(); await ag.getByText('planned ×20').waitFor(); assert.equal(await ag.locator('.it').count(), 4);
    if (name === 'desktop') assert.equal(await day(16).locator('.more').textContent(), '+2 more');
    if (shots) await page.screenshot({ path: join(shots, `calendar-${name}-day.png`) });
    await page.locator('#calp [data-staff]').selectOption('max'); assert.equal(await ag.locator('.it').count(), 1); await page.locator('#calp [data-staff]').selectOption('');
    const label = page.locator('#calp [data-label]'), staff = page.locator('#calp [data-staff]'), its = () => ag.locator('.it').count();
    for (const n of [20, 24]) { await day(n).click(); assert.equal(await its(), 0); }
    await day(22).click(); assert.equal(await its(), 2); await ag.getByText('Launch <i>week</i>').waitFor();  // all-day events keep their dates in any timezone
    if (shots) await page.screenshot({ path: join(shots, `calendar-${name}-events.png`) });
    await label.selectOption('l:Launch'); assert.equal(await its(), 1); await staff.selectOption('max'); assert.equal(await its(), 0);
    await label.selectOption('l:Content'); assert.equal(await its(), 1); await staff.selectOption(''); assert.equal(await its(), 2);
    await label.selectOption(':auto'); assert.equal(await its(), 0); await day(16).click(); assert.equal(await its(), 4);
    await label.selectOption('l:Content'); assert.equal(await its(), 0); await label.selectOption('');
    await day(22).click(); await ag.locator('[data-del="ev_00000000000a"]').click(); await ag.locator('[data-keep]').click(); assert.equal(await its(), 2);
    await ag.locator('[data-del="ev_00000000000a"]').click(); await ag.locator('[data-del-yes]').click(); await ag.getByText('Launch <i>week</i>').waitFor({ state: 'detached' }); assert.deepEqual(gone, ['ev_00000000000a']); gone = [];
    await page.locator('#calp [data-go="1"]').click(); assert.equal(await page.locator('#calp .mo').textContent(), 'January 2027');
    fail = true; await page.locator('#calp [data-go="0"]').click(); await page.getByRole('alert').getByText('Down.').waitFor();
    fail = false; await page.locator('#calp [data-retry]').click(); await page.getByRole('alert').waitFor({ state: 'detached' });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await day(15).click(); await ag.locator('[data-open="max"]').first().click(); assert.equal(await page.locator('#calp').isVisible(), false); assert.equal(await page.locator('#swp').count(), 1);
    await page.evaluate(() => window.openCalendar()); await page.locator('#swp').evaluate(e => { e.style.display = 'none'; }); await page.keyboard.press('Escape'); assert.equal(await page.locator('#calp').isVisible(), false);
    assert.deepEqual(errors, []); await page.close();
  }
  console.log('calendar.ui ok');
} finally { await browser.close(); server.close(); }
