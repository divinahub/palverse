const css = `
#feed.pvpop.live-feed{
  position:fixed;display:none;flex-direction:column;bottom:auto;z-index:7;box-sizing:border-box;
  width:min(540px,calc(100vw - 20px));height:min(690px,calc(100dvh - var(--feed-top,76px) - 12px));
  min-height:0;max-height:none;overflow:hidden;padding:0;border-radius:18px;border:1px solid transparent;
  background:radial-gradient(ellipse at 38% 0,#182e58,transparent 43%) padding-box,
    linear-gradient(125deg,#111939fa,#07122cfa 60%,#111b3afa) padding-box,
    linear-gradient(140deg,#a47bff,#57c9ff 22%,#5642ca 49%,#bb6eff 90%,#746eff) border-box;
  color:#f7f8ff;box-shadow:0 14px 50px #03062388,inset 0 -6px 20px #734aff33;backdrop-filter:blur(16px);
  font:14px/1.35 system-ui;text-align:left
}
#feed.live-feed>h3{display:flex;align-items:center;gap:12px;margin:0;padding:13px 15px 12px 20px;font:700 19px/1.2 system-ui;cursor:default;flex:none}
#feed .lf-dish{width:32px;flex:none;filter:drop-shadow(0 0 7px #a687ffbb)}
#feed .lf-title{flex:1;min-width:0}
#feed .lf-title small{display:block;font:400 13px/1.4 system-ui;color:#c6d6fb;margin-top:2px}
#feed .lf-connection{display:flex;align-items:center;gap:7px;background:#ffc35118;color:#ffdb96;border-radius:22px;padding:5px 10px;font:600 13px system-ui}
#feed .lf-connection.connected{background:#00b27520;color:#70f7a9}
#feed .lf-connection:before{content:'';width:8px;height:8px;border-radius:50%;background:currentColor;box-shadow:0 0 9px #33ed9133}
#feed.live-feed [data-pclose]{margin:0;cursor:pointer;color:#cad6fb;background:none;border:0;font:24px/1 system-ui;padding:4px}
#feed.live-feed [data-pclose]:hover{color:white;background:#ffffff10;border-radius:7px}
#feed.live-feed #items{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;overflow-anchor:none;scrollbar-width:thin;scrollbar-color:#475780 transparent;
  border:1px solid transparent;border-bottom:none;border-radius:17px;margin:0 5px 3px;padding:4px 12px 9px 25px;
  background:linear-gradient(110deg,#101a39,#09132e 62%,#111c3c) padding-box,linear-gradient(105deg,#443786,#80cfff 55%,#453c88) border-box}
#feed .lf-event{position:relative;display:grid;grid-template-columns:36px minmax(0,1fr);gap:11px;padding:8px 0;margin-left:36px;overflow-wrap:anywhere}
#feed .lf-event+.lf-event{border-top:1px solid #334064}
#feed .lf-event:not(:last-child):before{content:'';position:absolute;top:24px;bottom:-25px;left:-25px;width:1px;background:linear-gradient(var(--tone),#6bafff)}
#feed .lf-symbol{display:grid;place-items:center;position:absolute;left:-37px;top:12px;width:23px;height:23px;border:1px solid var(--tone);border-radius:50%;background:color-mix(in srgb,var(--tone) 25%,#07102a);color:color-mix(in srgb,var(--tone) 36%,white);box-shadow:0 0 12px color-mix(in srgb,var(--tone) 40%,transparent)}
#feed .lf-event time{font:12px/20px system-ui;font-variant-numeric:tabular-nums;color:#becbee}
#feed .lf-by{display:flex;gap:5px 12px;flex-wrap:wrap;align-items:center;margin-bottom:1px}
#feed .lf-by b{font-weight:650;color:var(--agent)}
#feed .lf-by span{font:550 11px/16px system-ui;border-radius:20px;background:color-mix(in srgb,var(--tag) 14%,#0d1836);color:var(--tag);border:1px solid color-mix(in srgb,var(--tag) 34%,transparent);padding:0 8px}
#feed .lf-day{position:sticky;top:-4px;z-index:1;display:flex;align-items:center;gap:10px;margin:0 -2px;padding:9px 2px;background:linear-gradient(100deg,#101a39,#0a142f);font:650 13px/19px system-ui;color:#d4ddff}
#feed .lf-day:before{content:'';width:7px;height:7px;margin:0 7px;border-radius:50%;background:#9d99ff;box-shadow:0 0 9px #927aff}
#feed .lf-day:after{content:'';flex:1;height:1px;background:linear-gradient(90deg,#6677bc,#36456b)}
#feed .lf-empty{padding:28px 10px;color:#bbc9eb;text-align:center}
@media(max-width:480px){
 #feed.live-feed>h3{padding:12px 9px;gap:6px;font-size:17px}
 #feed .lf-dish{width:25px}
 #feed .lf-title small{font-size:11px}
 #feed .lf-connection{font-size:11px;padding:4px 7px}
 #feed.live-feed #items{padding:5px 8px 8px 11px}
 #feed .lf-event{gap:6px;grid-template-columns:34px minmax(0,1fr);font-size:13px;margin-left:32px}
 #feed .lf-symbol{left:-32px}
 #feed .lf-event:not(:last-child):before{left:-20px}
}
`;
const symbols = {
  message:'M21 11a9 8 0 0 1-12 8l-5 2 1-5a9 8 0 1 1 16-5ZM8 11h.1m4 0h.1m4 0h.1',
  check:'m4 12 5 5L20 6', play:'M7 4v16l13-8z',
  clock:'M12 3a9 9 0 1 0 .01 0M12 7v5l3 2',
  alert:'M12 3 2 21h20ZM12 10v4m0 3v.1',
  clipboard:'M9 5H5v16h14V5h-4M9 3h6v4H9zM9 12h6m-6 4h4',
  team:'M12 3a3 3 0 1 0 .01 0M6 20v-2a6 6 0 0 1 12 0v2ZM5 6a3 3 0 0 0 0 6m14-6a3 3 0 0 1 0 6M2 19v-2l1-2m19 4v-2l-1-2'
};
const types = new Map([
  ['task_started',['Task Started','#68c9ff','play']],['task_progress',['In Progress','#6dcaff','clock']],
  ['task_done',['Task Done','#64f3a0','check']],['task_failed',['Task Failed','#ff829e','alert']],
  ['task_queued',['Queued','#d699ff','clock']],['task_waiting',['On Hold','#ffcd75','clock']],
  ['alert',['Alert','#ffbe72','alert']]
]);
const dish = `<svg class="lf-dish" viewBox="0 0 40 40" fill="none" aria-hidden="true"><defs>
<linearGradient id="lf-silver" x2=".8" y2="1"><stop stop-color="#fff"/><stop offset=".5" stop-color="#a690ff"/><stop offset="1" stop-color="#e6eaff"/></linearGradient></defs>
<path d="M10 24 5 35h17l-3-8" fill="#907ce3"/><path d="M8 10Q2 30 29 33Z" fill="url(#lf-silver)"/>
<ellipse cx="19" cy="21" rx="5.8" ry="16" transform="rotate(-45 19 21)" fill="#7562bc" stroke="url(#lf-silver)" stroke-width="2"/>
<path d="m18 23 9-11m0-6q7 0 7 7M26 2q12 0 12 12" stroke="#eeeaff" stroke-width="2" stroke-linecap="round"/><circle cx="27" cy="12" r="3" fill="white"/></svg>`;

export function initFeed(feed) {
  const style=document.createElement('style');
  style.textContent=css;
  document.head.append(style);
  feed.classList.add('pvpop','live-feed');
  const heading=feed.querySelector('h3');
  heading.removeAttribute('onclick');
  heading.innerHTML=`${dish}<span class="lf-title">Live Feed<small>Real-time updates from your AI team</small></span>
    <span class="lf-connection" role="status">Connecting</span><button data-pclose aria-label="Close Live Feed">×</button>`;
  const items=feed.querySelector('#items');
  items.tabIndex=0;
  items.setAttribute('aria-label','Team activity');
  items.setAttribute('role','region');
}

export function monitorFeed(stream) {
  const badge=document.querySelector('#feed .lf-connection');
  if (!badge) return;
  stream.addEventListener('open',()=>{badge.classList.add('connected');badge.textContent='Live';});
  stream.addEventListener('error',()=>{
    badge.classList.remove('connected');
    badge.textContent=stream.readyState===2?'Offline':'Reconnecting';
  });
}

const feedDate = new Intl.DateTimeFormat('en-US', {
  timeZone:'Asia/Ho_Chi_Minh', weekday:'short', month:'short', day:'numeric', year:'numeric'
});

export function renderFeed(events,byId,esc,hhmm) {
  const items=document.getElementById('items');
  if(!items) return;
  const days=new Map();
  for (const f of events) {
    const day=feedDate.format(f.ts);
    if (!days.has(day)) days.set(day,[]);
    days.get(day).push(f);
  }
  const html=Array.from(days,([day,rows])=>`<section><h4 class="lf-day">${day}</h4>${rows.map(f=>{
    const bot=byId[f.bot], agent=bot?.staffList?.[0]?.name || bot?.name || f.bot || 'Office';
    const kind=types.get(f.type);
    const color=bot?.color && /^#[a-f0-9]{6}$/i.test(bot.color)?bot.color:'#d095ff';
    const [label,tone,symbol]=kind || [f.type==='message'?'Message':String(f.type||'Update').replaceAll('_',' '),color,
      /^Mission #/i.test(f.text)?'clipboard':/^(assigned|delegated|reassigned) #/i.test(f.text)?'team':'message'];
    return `<div class="lf-event" data-event="${esc(f.id)}" style="--tone:${tone};--agent:${color};--tag:${kind?tone:'#e0e7ff'}">
      <span class="lf-symbol"><svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" fill="${symbol==='play'?'currentColor':'none'}"><path d="${symbols[symbol]}"/></svg></span>
      <time title="${day} · ${hhmm(f.ts)}">${hhmm(f.ts)}</time>
      <div><div class="lf-by"><b>${esc(agent)}</b><span>${esc(label)}</span></div><div class="pvlk">${esc(f.text)}</div></div></div>`;
  }).join('')}</section>`).join('') || '<div class="lf-empty">No activity yet. Team updates will appear here.</div>';
  if (items._feedHTML===html) return;
  const top=items.getBoundingClientRect().top;
  const anchor=items.scrollTop>0 && [...items.querySelectorAll('.lf-event')].find(el=>el.getBoundingClientRect().bottom>top);
  const offset=anchor && anchor.getBoundingClientRect().top;
  items.innerHTML=items._feedHTML=html;
  if(anchor){
    const row=[...items.querySelectorAll('.lf-event')].find(el=>el.dataset.event===anchor.dataset.event);
    if(row) items.scrollTop+=row.getBoundingClientRect().top-offset;
  }
}
