import {receiveDesktopVideo} from './desktopvideo.js';
// Owner-only desktop. Keep the viewer independent of the settings dialog's periodic redraws.
export function openDesktop(computer, workspace) {
  if (!computer || document.querySelector('#pv-desktop')) return;
  const dialog = document.createElement('dialog');
  dialog.id = 'pv-desktop';
  dialog.setAttribute('aria-label', 'Remote desktop');
  dialog.innerHTML = `<style>
    #pv-desktop {width:min(1500px,96vw);height:94vh;height:94dvh;max-width:100vw;max-height:100dvh;padding:0;border:1px solid #344256;border-radius:14px;background:#101823;color:#edf4fb;font:14px system-ui;overflow:hidden;margin:auto}
    #pv-desktop[open]{display:flex;flex-direction:column}
    #pv-desktop::backdrop{background:#060b12e6}
    #pv-desktop .viewer{display:flex;flex-direction:column;height:100%;background:#101823}
    #pv-desktop .viewer:fullscreen{width:100vw;height:100vh;border:0;border-radius:0}
    #pv-desktop header,#pv-desktop footer,#pv-desktop form{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 14px}
    #pv-desktop header strong{font-size:16px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;max-width:45vw}
    #pv-desktop .grow{flex:1}
    #pv-desktop small{color:#b3c3d5;font-size:12px}
    #pv-desktop button,#pv-desktop input{font:inherit;border:1px solid #415268;background:#1f2d40;color:inherit;border-radius:7px;padding:7px 12px;cursor:pointer}
    #pv-desktop button:hover{background:#334861}
    #pv-desktop button:disabled{opacity:.48;cursor:default}
    #pv-desktop button[data-control]{background:#1764cd;border-color:#2878eb}
    #pv-desktop button[aria-pressed=true]{background:#9e481e;border-color:#eb935b}
    #pv-desktop button[data-end]{color:#ffbaba}
    #pv-desktop .stage{flex:1;min-height:0;position:relative;display:grid;place-items:center;background:#05080d;grid-template:100% / 100%;overflow:hidden}
    #pv-desktop canvas{display:block;max-width:100%;max-height:100%;outline:none;user-select:none}
    #pv-desktop canvas.active{touch-action:none;cursor:crosshair;box-shadow:0 0 0 2px #eb935b}
    #pv-desktop .message{position:absolute;max-width:440px;text-align:center;padding:20px;line-height:1.6}
    #pv-desktop form{padding:0;flex:1}
    #pv-desktop input{min-width:90px;flex:1;cursor:text}
    #pv-desktop [hidden]{display:none!important}
    #pv-desktop [data-mode]{border-radius:24px;padding:4px 10px;background:#25354b;color:#bcd7ff}
    #pv-desktop [data-mode].live{background:#143d37;color:#8aefd0}
  </style>
  <div class="viewer"><header><strong></strong><small data-mode>Connecting</small><small data-pairing></small><span class="grow"></span>
    <button data-control aria-pressed="false" disabled>Take control</button>
    <button data-full>Full screen</button><button data-end>Disconnect</button></header>
  <div class="stage"><canvas hidden tabindex="0" aria-label="Remote screen"></canvas>
    <div class="message" role="status">Connecting to Palverse…</div></div>
  <footer><small data-info></small><small class="grow" data-help>View only. Mouse and keyboard stay local.</small>
    <form hidden><button type="button" data-esc>Send Esc</button><input aria-label="Text to send" placeholder="Type or paste text" maxlength="2000" autocomplete="off"><button>Send</button></form>
  </footer></div>`;
  const $ = s => dialog.querySelector(s);
  const canvas = $('canvas'), ctx = canvas.getContext('2d'), control = $('[data-control]'), mode = $('[data-mode]');
  $('strong').textContent = computer.name;
  const automatic = computer.mode === 'auto';
  const desktop = {console:'Console session',rdp:'RDP session',disconnected:'RDP disconnected'}[computer.desktop_session];
  $('[data-pairing]').textContent = [workspace, computer.id, 'v' + (computer.version || '?'),
    automatic ? 'Automatic access' : 'Approval required', desktop].filter(Boolean).join(' · ');
  const began = Date.now();
  function waiting() {
    const seconds = Math.floor((Date.now() - began) / 1000);
    const limit = started ? 65 : 15;
    if (seconds >= limit) {
      end(Error('No screen received. Check the workspace, device ID and agent version, then reopen the desktop.'));
      return;
    }
    mode.textContent = (started ? 'Waiting for screen' : 'Connecting') + ' · ' + seconds + 's';
    if (started && desktop && computer.desktop_session === 'disconnected') {
      $('.message').textContent = 'Last reported session was disconnected. Reconnect to RDP and use Unattended VPS in Palverse Agent before leaving.';
      return;
    }
    if (started) $('.message').textContent = (automatic
      ? 'Waiting for the first screen. Automatic access is on. No approval is needed.'
      : 'Check the computer for an approval prompt. Choose a timed session for continuous viewing.') +
      (seconds >= 5 ? ' If the version or access mode differs from the app, disconnect and check the selected workspace and computer.' : '');
  }
  document.body.append(dialog);
  dialog.showModal();
  const url = './api/wiring/_/computers/' + encodeURIComponent(computer.id) + '/viewer';
  const session = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2,'0')).join('');
  const abort = new AbortController();
  let ended = false, started = false, driving = false, sending = false, startPoint, clickTimer, pendingClick;
  let lastFrame = 0, width, height, queue = [], lastMove = 0;
  const post = async (kind, args = {}) => {
    const r = await fetch(url, {method:'POST', credentials:'same-origin', headers:{'content-type':'application/json'},
      body:JSON.stringify({...args, kind, session}), ...(kind === 'close' ? {keepalive:true} : {signal:abort.signal})});
    if (r.redirected) throw Error('Sign in to Palverse again to view the desktop.');
    const data = await r.json();
    if (!r.ok && data.error?.includes('--capture') && data.error.includes('3762504530')) {
      throw Error('The Windows capture helper crashed (.NET 0xE0434352). Unlock the desktop and dismiss any secure prompt. If using RDP, reconnect to the same session and keep its window visible. If this repeats, check Windows Event Viewer → Windows Logs → Application for the .NET Runtime error.');
    }
    if (!r.ok) throw Object.assign(Error(data.error || 'Desktop connection failed.'), {fatal:[401,403,409].includes(r.status)});
    return data;
  };
  function clearInput() {
    driving = false; queue = []; startPoint = pendingClick = null;
    clearTimeout(clickTimer);
    canvas.classList.remove('active');
    control.textContent = 'Take control'; control.setAttribute('aria-pressed', 'false');
    $('form').hidden = true; $('input').value = '';
    $('[data-help]').textContent = 'View only. Mouse and keyboard stay local.';
  }
  function end(error) {
    if (ended) return;
    ended = true;
    clearInput(); clearInterval(watch); abort.abort();
    if (started) post('close').catch(() => {});
    canvas.width = 0; canvas.hidden = true; control.disabled = true;
    if (!error) return dialog.close();
    mode.textContent = 'Disconnected'; mode.classList.remove('live');
    $('.message').hidden = false; $('.message').textContent = error.message || 'Desktop disconnected.';
    $('[data-end]').textContent = 'Close';
  }
  const watch = setInterval(() => {
    if (!lastFrame) return waiting();
    if (lastFrame && Date.now() - lastFrame > 6000) {
      mode.textContent = 'Waiting for screen'; mode.classList.remove('live');
      if (driving) end(Error('Screen updates stopped. Reopen the computer to resume control.'));
    }
  }, 1000);
  dialog.onclose = () => { end(); dialog.remove(); };
  $('[data-end]').onclick = () => ended ? dialog.close() : end();
  dialog.addEventListener('keydown', e => {
    e.stopPropagation();
    if (driving && e.key === 'Escape') {
      e.preventDefault(); setControl(false);
    }
  });
  dialog.oncancel = e => {
    if (driving) { e.preventDefault(); setControl(false); }
  };
  window.addEventListener('pagehide', () => end(), {signal:abort.signal});
  document.addEventListener('visibilitychange', () => { if (document.hidden) end(); }, {signal:abort.signal});
  const full = $('[data-full]');
  full.hidden = !document.fullscreenEnabled;
  full.onclick = () => document.fullscreenElement ? document.exitFullscreen() : $('.viewer').requestFullscreen().catch(() => {});
  dialog.onfullscreenchange = () => { full.textContent = document.fullscreenElement ? 'Exit full screen' : 'Full screen'; };

  async function refresh() {
    try {
      const sessionInfo = await post('start'); started = true; waiting();
      let tryVideo = sessionInfo.video && window.RTCPeerConnection && HTMLVideoElement.prototype.requestVideoFrameCallback;
      while (!ended) {
        const begin = performance.now();
        const frame = await post('frame');
        const img = new Image();
        img.src = 'data:image/' + (frame.data.startsWith('/9j') ? 'jpeg' : 'png') + ';base64,' + frame.data;
        await img.decode();
        if (ended) break;
        if (driving && (width !== frame.width || height !== frame.height)) await setControl(false);
        if (ended) break;
        width = frame.width; height = frame.height;
        canvas.width = img.naturalWidth; canvas.height = img.naturalHeight;
        ctx.drawImage(img, 0, 0);
        if (Array.isArray(frame.mouse) && frame.mouse.every(Number.isFinite)) {
          const x = frame.mouse[0]*canvas.width/width, y = frame.mouse[1]*canvas.height/height;
          ctx.beginPath(); ctx.arc(x,y,8,0,Math.PI*2); ctx.lineWidth=4; ctx.strokeStyle='#132139'; ctx.stroke();
          ctx.lineWidth=2; ctx.strokeStyle='#69f5ff'; ctx.stroke();
        }
        canvas.hidden = false; $('.message').hidden = true;
        if (!lastFrame) control.disabled = false;
        lastFrame = Date.now();
        mode.textContent = driving ? 'Controlling' : 'Live view'; mode.classList.add('live');
        $('[data-info]').textContent = width + ' × ' + height + ' · ' + Math.round(performance.now()-begin) + ' ms · Snapshot';
        if (tryVideo) {
          tryVideo = false;
          mode.textContent = 'Connecting video';
          try {
            await receiveDesktopVideo({post,signal:abort.signal,stun:sessionInfo.stun,paint:video => {
              if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
                canvas.width = video.videoWidth; canvas.height = video.videoHeight;
              }
              ctx.drawImage(video,0,0);
              lastFrame = Date.now();
              mode.textContent = driving ? 'Controlling' : 'Live video';
              mode.classList.add('live');
              $('[data-info]').textContent = width + ' × ' + height + ' · WebRTC';
            }});
          } catch (error) {
            if (error.fatal) throw error;
          }
          if (ended) return;
          if (driving) await setControl(false);
          await post('fallback');
          mode.textContent = 'Switching to snapshots';
          continue;
        }
        await new Promise(resolve => setTimeout(resolve, 50));
      }
    } catch (e) { end(e); }
  }
  async function setControl(on) {
    if (ended || control.disabled) return;
    control.disabled = true;
    if (!on) clearInput();
    try {
      await post(on ? 'control' : 'view');
      if (ended) return;
      if (on) {
        driving = true; canvas.classList.add('active'); canvas.focus();
        control.textContent = 'Release control'; control.setAttribute('aria-pressed','true');
        $('form').hidden = false;
        $('[data-help]').textContent = 'Click the screen to type. Esc releases control.';
      }
      mode.textContent = on ? 'Controlling' : 'Live view'; control.disabled = false;
    } catch (e) { end(e); }
  }
  control.onclick = () => setControl(!driving);
  async function drain() {
    if (sending) return;
    sending = true;
    try {
      while (driving && queue.length) {
        const {kind, args} = queue.shift();
        await post(kind, args);
      }
    } catch (e) { end(e); }
    finally { sending = false; }
  }
  function send(kind, args) {
    if (!driving || ended) return;
    if (kind !== 'click' && pendingClick) flushClick();
    const tail = queue[queue.length - 1];
    if (tail?.kind === 'move') queue.pop();
    if (kind === 'scroll' && tail?.kind === 'scroll') {
      for (const axis of ['dx','dy']) tail.args[axis] = Math.max(-50, Math.min(50, tail.args[axis]+args[axis]));
      return;
    }
    if (kind === 'type' && tail?.kind === 'type' && tail.args.text.length + args.text.length <= 2000) tail.args.text += args.text;
    else queue.push({kind,args});
    if (queue.length > 30) return end(Error('The desktop fell behind. Remaining inputs were discarded.'));
    drain();
  }
  function point(e) {
    const r = canvas.getBoundingClientRect();
    const map = (v, size) => Math.max(0, Math.min(size-1, Math.floor(v*size)));
    return {x:map((e.clientX-r.left)/r.width, width), y:map((e.clientY-r.top)/r.height, height)};
  }
  function flushClick() {
    clearTimeout(clickTimer);
    const p = pendingClick; pendingClick = null;
    if (p) send('click', p);
  }
  const near = (a,b) => Math.hypot(a.x-b.x,a.y-b.y) < 6;
  canvas.oncontextmenu = e => e.preventDefault();
  canvas.onpointerdown = e => {
    if (!driving || !e.isPrimary || ![0,2].includes(e.button)) return;
    canvas.focus(); canvas.setPointerCapture(e.pointerId);
    startPoint = point(e);
  };
  canvas.onpointercancel = () => { startPoint = null; };
  canvas.onpointerup = e => {
    if (!startPoint || !e.isPrimary) return;
    const p = point(e), from = startPoint; startPoint = null;
    if (!near(from,p)) return send('drag', {...from,x2:p.x,y2:p.y});
    if (pendingClick && near(pendingClick,p) && e.button === 0) {
      pendingClick.double = true; return flushClick();
    }
    flushClick();
    if (e.button === 2) return send('click',{...p,button:'right'});
    pendingClick = p; clickTimer = setTimeout(flushClick,260);
  };
  canvas.onpointermove = e => {
    if (!driving || startPoint || pendingClick || e.pointerType !== 'mouse' || performance.now()-lastMove < 120) return;
    lastMove = performance.now(); send('move',point(e));
  };
  canvas.onwheel = e => {
    if (!driving) return;
    e.preventDefault();
    const lines = v => -Math.sign(v)*Math.min(12,Math.ceil(Math.abs(v)/45));
    send('scroll',{...point(e),dx:lines(e.deltaX),dy:lines(e.deltaY)});
  };
  canvas.onkeydown = e => {
    if (!driving || e.key === 'Escape' || e.isComposing) return;
    e.preventDefault(); e.stopPropagation();
    if (['Control','Shift','Alt','Meta'].includes(e.key)) return;
    if (e.key.length === 1 && !(e.ctrlKey || e.metaKey || e.altKey)) return send('type',{text:e.key});
    const key = e.key.replace(/^Arrow/,'').toLowerCase();
    if (!/^(?:[a-z0-9]|enter|tab|backspace|delete|up|down|left|right|home|end|pageup|pagedown|f[1-9]|f1[0-2]|[-=,./;])$/.test(key)) return;
    const mac = /mac|darwin/i.test(computer.os);
    send('key',{keys:[e.ctrlKey && 'ctrl', e.metaKey && 'cmd', e.altKey && 'alt', e.shiftKey && 'shift',
      key === 'delete' && mac ? 'forwarddelete' : key].filter(Boolean).join('+')});
  };
  $('[data-esc]').onclick = () => { send('key',{keys:'esc'}); canvas.focus(); };
  $('form').onsubmit = e => {
    e.preventDefault();
    const input = $('input');
    if (input.value) send('type',{text:input.value});
    input.value = ''; canvas.focus();
  };
  refresh();
}
