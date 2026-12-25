import { missionCategory } from './staff-pop.mjs';
export const icon = (body, size=18, color='currentColor') => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;
export const completion = d => d.history?.findLast(h => h.kind === 'status' && h.to === 'done');
export const summary = d => completion(d)?.text?.replace(/\s*\(asked by [^)]*\)$/, '').trim();
export function issueAvatar(esc,name) {
  const avatar = (id,i,size=44) => {
    const c = ['#b885ff','#62cfff','#6bf3b1','#f69bd7','#ffcd72'][i%5];
    return `<svg role="img" aria-label="${esc(name(id))}" width="${size}" height="${size}" viewBox="0 0 44 44" style="flex:none"><title>${esc(name(id))}</title>
      <circle cx="22" cy="22" r="21" fill="${c}33" stroke="${c}66"/><path d="M22 7v6" stroke="${c}" stroke-width="2"/><circle cx="22" cy="6" r="2" fill="${c}"/>
      <rect x="5" y="19" width="34" height="9" rx="4" fill="${c}"/><rect x="8" y="12" width="28" height="21" rx="9" fill="#edf1ff" stroke="${c}" stroke-width="2"/>
      <rect x="12" y="17" width="20" height="12" rx="6" fill="#0d1642"/><g fill="${c}"><circle cx="18" cy="23" r="2"/><circle cx="26" cy="23" r="2"/><path d="M12 40Q22 29 32 40Q22 45 12 40"/></g></svg>`;
  };
  return avatar;
}
export const categoryBadge = d => { const c = missionCategory(d); return `<span class="badge ${c.toLowerCase()}">${c}</span>`; };
export const participants = (d,parts=[]) => [...new Set([d,...parts].flatMap(item=>[...(item.history||[]).map(h=>h.assignee),item.assignee]).filter(Boolean))];

export function baseStyle(){
  if(document.getElementById('work-dialog-styles'))return;
  const style=document.createElement('style');
  style.id='work-dialog-styles';
  style.textContent=`.mdlg{color-scheme:dark;color:#f6f8ff;background:#0a1229;border:1px solid #475686;border-radius:22px;width:min(830px,94vw);max-width:96vw;max-height:92dvh;box-sizing:border-box;padding:24px;box-shadow:0 24px 90px #0008;font:14px/1.5 system-ui;text-align:left;overflow:auto;overflow-wrap:anywhere}
.mdlg::backdrop{background:#03091cbd;backdrop-filter:blur(6px)}
.mdlg *{box-sizing:border-box}
.mdlg h2,.mdlg h3,.mdlg p{margin:0;color:inherit}
.mdlg h2{font:750 26px/1.2 system-ui;letter-spacing:-.7px}
.mdlg h3{font:650 16px/1.35 system-ui}
.mdlg small,.mdlg time,.mdlg .muted{color:#b3bfdf;font-size:13px}
.mdlg button,.mdlg input,.mdlg select{background:#151f3b;color:inherit;border:1px solid #415078;border-radius:10px;padding:10px 15px;font:600 14px system-ui}
.mdlg button{cursor:pointer}
.mdlg button:hover{background-color:#273864;border-color:#a290ff}
.mdlg button:focus-visible{outline:2px solid #a897ff;outline-offset:2px}
.mdlg .dismiss{position:absolute;right:12px;top:10px;background:none;border:0;color:#c6d0f5;font:26px/1 system-ui;padding:7px 10px}
.mdlg .primary{background:linear-gradient(115deg,#8451f7,#5326c3);border-color:#bd91ff;box-shadow:inset 0 0 10px #c7a9ff52}
.mdlg .primary:hover{filter:brightness(1.16)}
.mdlg .badge{display:inline-block;border-radius:20px;padding:3px 10px;font:600 12px system-ui;background:#243962;color:#c7dcff}
.mdlg .quest{background:#43268a;color:#e2d3ff}
.mdlg .task{background:#0d4a5c;color:#b5f0ff}
.mdlg .done{background:#075638;color:#c1ffda}
.mdlg .proposed,.mdlg .approved{color:#ffde8f;background:#46381e}
.mdlg .rejected{color:#ffb8c1;background:#512438}
.mdlg input{min-width:0;flex:1;font-weight:400}`;
  document.head.append(style);
}
// The mission detail dialog uses the same permission checks and issue history as the Issues panel.
const css = `
.mdlg.work-details{width:min(875px,96vw);max-height:96dvh;padding:0;border:1px solid transparent;background:linear-gradient(125deg,#191d47,#07132a 52%,#18193f) padding-box,linear-gradient(140deg,#b477fc,#4362c0,#8762ec) border-box;scrollbar-width:thin;scrollbar-color:#485787 #111936}
.mdlg.work-details :is(header,.md-row,.md-team,.md-stats,.md-summary,.md-tabs,.md-file,.md-compose,.md-member,.md-tags,.md-actions){display:flex;align-items:center;gap:12px}
.mdlg.work-details header{padding:13px 21px}
.mdlg.work-details h2{font-size:20px;flex:1}
.mdlg.work-details button{font-size:13px;padding:7px 12px;display:inline-flex;align-items:center;justify-content:center;gap:7px}
.mdlg.work-details button:disabled{opacity:.5;cursor:wait}
.mdlg.work-details button[data-dismiss]{font-size:25px;background:transparent;border:none;padding:0 5px}
.mdlg.work-details .md-body{position:relative;background:radial-gradient(ellipse at 85% 0,#24204780,transparent 35%),linear-gradient(150deg,#0b102a,#08132a 65%,#1b2152);padding:20px;border-top:1px solid #4d5ea6;border-radius:22px}
.mdlg.work-details .md-summary{align-items:flex-start;padding:0 5px 17px;gap:17px}
.mdlg.work-details .md-summary h3{font-size:21px;letter-spacing:-.4px}
.mdlg.work-details .md-summary p{white-space:pre-wrap;margin-top:8px}
.mdlg.work-details .md-tags{font-size:13px;margin-top:8px;flex-wrap:wrap;gap:8px}
.mdlg.work-details .md-kind{background:#482d84;border:1px solid #8552d6;color:#fff;text-transform:capitalize}
.mdlg.work-details .md-doc{padding:10px;border-radius:13px;background:linear-gradient(145deg,#4e217c,#1e306a 70%,#126461);border:1px solid #9b96ff;box-shadow:0 0 16px #734df955;color:#d2ccff;display:flex}
.mdlg.work-details .md-trophy{width:126px;flex:none;filter:drop-shadow(0 0 12px #f9a33e60);align-self:center}
.mdlg.work-details .md-stats,.mdlg.work-details .md-team,.mdlg.work-details .md-box,.mdlg.work-details .md-compose{border:1px solid #344372;border-radius:13px;padding:13px;background:linear-gradient(140deg,#20285488,#10193666)}
.mdlg.work-details .md-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:0}
.mdlg.work-details .md-stats>div{display:flex;align-items:center;gap:11px;padding:0 12px;border-left:1px solid #425282}
.mdlg.work-details .md-stats>div:first-child{border:0}
.mdlg.work-details .md-stats svg{flex:none;color:#cbd4ff}
.mdlg.work-details .md-stats small{display:block;font-size:12px}
.mdlg.work-details .md-team{margin:14px 0 18px;background:#121b3722;padding:10px 18px;gap:26px}
.mdlg.work-details .md-team>div:first-child{min-width:36%}
.mdlg.work-details .md-team>div+div{border-left:1px solid #3b4777;padding-left:25px}
.mdlg.work-details .md-member{flex-direction:column;gap:1px;font-size:12px;max-width:120px;text-align:center}
.mdlg.work-details .md-row,.mdlg.work-details .md-actions{gap:9px;flex-wrap:wrap}
.mdlg.work-details .md-row b{flex:1}
.mdlg.work-details select{max-width:100%;padding:7px}
.mdlg.work-details .md-actions{margin:0 0 14px}
.mdlg.work-details .md-tabs{gap:6px;flex-wrap:wrap;padding-bottom:9px}
.mdlg.work-details .md-tabs button{padding:9px 17px}
.mdlg.work-details .md-grid{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:16px}
.mdlg.work-details .md-pane{border-top:1px solid #30406a;padding:15px 14px 0 4px;min-width:0}
.mdlg.work-details .md-event{display:grid;grid-template-columns:30px 1fr;gap:13px;position:relative;padding-bottom:15px;font-size:14px}
.mdlg.work-details .md-event:not(:last-child):before{content:'';position:absolute;left:14px;top:25px;bottom:-6px;width:1px;background:linear-gradient(#61e5db,#746be7)}
.mdlg.work-details .md-node{position:relative;display:grid;place-items:center;border-radius:50%;width:28px;height:28px;background:#182359;border:1px solid currentColor;box-shadow:0 0 12px #7565fe55}
.mdlg.work-details .md-event p{white-space:pre-wrap}
.mdlg.work-details .md-event strong{display:block;margin:2px 0}
.mdlg.work-details .md-side{border-left:1px solid #303e6b;padding-left:15px}
.mdlg.work-details .md-box{margin-bottom:12px}
.mdlg.work-details .md-box h3{font-size:15px;display:flex;gap:9px;align-items:center;margin-bottom:8px}
.mdlg.work-details .md-green{background:linear-gradient(135deg,#0b3736,#0d1f33);border-color:#21605d}
.mdlg.work-details .md-green p{display:flex;align-items:flex-start;gap:9px;margin:7px 0;line-height:1.4}
.mdlg.work-details .md-green p:before{content:'✓';color:#acffdb;background:#006448;border:1px solid #71eeb1;border-radius:50%;font:bold 12px/16px system-ui;flex:none;width:16px;text-align:center;margin-top:2px}
.mdlg.work-details .md-file{background:#101d40;border:1px solid #344675;border-radius:7px;padding:8px;margin:5px 0;color:#eef3ff;font-size:13px;text-decoration:none;gap:8px}
.mdlg.work-details .md-file span{flex:1}
.mdlg.work-details .md-file:hover{border-color:#b29aff}
.mdlg.work-details .md-compose{margin-top:13px;padding:10px 12px;gap:6px;border-color:#51639c}
.mdlg.work-details .md-compose:has(textarea:focus){border-color:#8c9bd8}
.mdlg.work-details textarea{padding:6px;flex:1;min-width:0;font:14px/1.4 system-ui;color:#fff;resize:vertical;background:transparent;border:none;outline:none}
.mdlg.work-details textarea::placeholder{color:#c4cde9}
.mdlg.work-details [data-pick]{background:transparent;border:none;padding:5px}
.mdlg.work-details output{display:block;color:#ffcf99;margin-top:4px}
.mdlg.work-details .md-approval{margin:0 0 16px;padding:14px 16px;border-radius:13px;border:1px solid #c9952f;background:linear-gradient(140deg,#3d2c0e,#1d1a2a)}
.mdlg.work-details .md-approval h3{color:#ffd58a;margin-bottom:6px}.mdlg.work-details .md-approval p{white-space:pre-wrap;margin-bottom:10px}
.mdlg.work-details button.md-file{width:100%;background:#101d40;border:1px solid #344675;border-radius:7px;font:400 13px system-ui;text-align:left;justify-content:flex-start}
.mdlg.ws-preview{width:min(820px,94vw);padding:0}.mdlg.ws-preview header{display:flex;align-items:center;gap:10px;padding:12px 16px;border-bottom:1px solid #344372}
.mdlg.ws-preview header b{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.mdlg.ws-preview a{color:#fff;background:#3d4f8a;border-radius:8px;padding:6px 10px;text-decoration:none;font-size:13px}
.mdlg.ws-preview pre{margin:0;padding:16px;max-height:70dvh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.55 ui-monospace,Menlo,monospace}
.mdlg.work-details .md-options{position:absolute;z-index:2;right:20px;top:55px;background:#101837;border:1px solid #445583;padding:8px;border-radius:12px;box-shadow:0 12px 30px #0008}
.mdlg.work-details .md-options button{display:flex;width:100%;margin:3px 0}
@media(max-width:670px){
.mdlg.work-details .md-body{padding:13px}
.mdlg.work-details header{padding:10px 13px}
.mdlg.work-details .md-summary{padding:0 0 12px;display:block}
.mdlg.work-details .md-summary h3{font-size:18px}
.mdlg.work-details .md-doc{display:none}
.mdlg.work-details .md-trophy{float:right;width:78px;margin-left:6px}
.mdlg.work-details .md-stats{grid-template-columns:1fr 1fr;gap:12px 0;padding:10px 0;font-size:13px}
.mdlg.work-details .md-stats>div{gap:6px;padding:0 7px}
.mdlg.work-details .md-stats>div:nth-child(3){border:0}
.mdlg.work-details .md-team{display:block;padding:10px}
.mdlg.work-details .md-team>div+div{margin-top:8px;border:none;padding:0}
.mdlg.work-details .md-grid{display:flex;flex-direction:column;gap:0}
.mdlg.work-details .md-side{border:0;padding:0}
.mdlg.work-details .md-tabs button{font-size:12px;padding:9px 7px;flex:auto}
.mdlg.work-details .md-tabs svg{display:none}
.mdlg.work-details .md-compose{padding:7px}
}
`;
const art = `<svg class="md-trophy" viewBox="0 0 138 112" aria-hidden="true"><defs>
<linearGradient id="cupGold"><stop stop-color="#c86c0e"/><stop offset=".18" stop-color="#ffe39b"/><stop offset=".4" stop-color="#ffbd38"/><stop offset=".75" stop-color="#ea8014"/><stop offset="1" stop-color="#fff79a"/></linearGradient>
<radialGradient id="cupGlow"><stop stop-color="#c997ff"/><stop offset="1" stop-color="#733eff" stop-opacity="0"/></radialGradient></defs>
<ellipse cx="69" cy="96" rx="68" ry="16" fill="url(#cupGlow)"/><ellipse cx="69" cy="94" rx="52" ry="8" fill="#382b7c" stroke="#c192ff" stroke-width="2"/>
<g fill="none" stroke="url(#cupGold)" stroke-width="5"><path d="M45 21H31Q28 48 55 54M93 21h14q3 27-24 33"/></g>
<g fill="url(#cupGold)" stroke="#ffdb77"><path d="M40 12Q42 61 66 64Q68 80 50 83H88Q70 80 72 64Q96 61 98 12Z"/><ellipse cx="69" cy="12" rx="30" ry="4"/></g>
<path fill="#ffef8b" stroke="#fffad2" d="m69 23 4 9 10 1-8 7 2 10-8-5-9 5 2-10-8-7 11-1Z"/>
<rect x="48" y="83" width="42" height="8" rx="3" fill="#352845" stroke="#b28755"/>
${[1,-1].map(sign=>`<g transform="translate(${sign===1?0:138} 0) scale(${sign} 1)"><path d="M47 85Q10 80 9 34" stroke="#f5bf4b" fill="none"/>${[0,1,2,3,4].map(i=>`<g transform="translate(${10+i*i*1.5} ${41+i*10}) rotate(${-i*14})" fill="url(#cupGold)"><path d="M0 1Q-9-1-6-12Q0-7 0 1M1 3Q0-6 8-10Q8 0 1 3"/></g>`).join('')}</g>`).join('')}</svg>`;

const paths = {
  back:'M20 12H4m8-8-8 8 8 8', clock:'M12 6v6l5 3', calendar:'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16',
  user:'M3 21q0-7 9-7t9 7ZM12 3a4 4 0 1 0 .01 0',
  file:'M5 3h10l4 4v14H5zM9 11h6m-6 5h6', flag:'M5 21V3q4-3 8 0t8 0l-4 5 4 5q-4 3-8 0t-8 0',
  comment:'M3 4h18v13H9l-5 4v-4H3zM8 10h.1m4 0h.1m4 0h.1', assign:'M4 20l1-5L17 3l4 4L9 19zM14 6l4 4',
  attach:'M20 11 11 20A6 6 0 0 1 3 12L13 2a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8',
  done:'M5 12l5 5L20 6', send:'M3 3l18 9-18 9 3-9zm3 9h15', stack:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5'
};
const encode = f => new Promise((resolve,reject)=>{
  const reader = new FileReader();
  reader.onload = ()=>resolve({name:f.name,data:reader.result.split(',')[1]});
  reader.onerror = ()=>reject(Error('Could not read '+f.name));
  reader.readAsDataURL(f);
});
export function issueDetails({esc,avatar,name,status,bots,role,back,save,mission=false,versions=()=>[]}) {
  baseStyle();
  const label='Mission';
  if(!document.getElementById('work-detail-styles')){
    const style=document.createElement('style');
    style.id='work-detail-styles';
    style.textContent=css;
    document.head.append(style);
  }
  const box=document.createElement('dialog');
  box.className='mdlg work-details';
  box.id=mission?'missionDetails':'issueDetails';
  box.setAttribute('aria-labelledby',box.id+'-title');
  document.body.append(box);
  const glyph=(key,size=17,color)=>icon((key==='clock'?'<circle cx="12" cy="12" r="9"/>':'')+`<path d="${paths[key]}"/>`,size,color);
  const stamp=ts=>ts?new Date(ts).toLocaleString('en-US',{timeZone:'Asia/Ho_Chi_Minh',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
  const who=id=>esc(id==='captain'?'Captain':name(id));
  const admin=['owner','admin'].includes(role);
  const $=selector=>box.querySelector(selector);
  let d, parts, tab, busy=false;
  const files=(item,id)=>['files','images'].flatMap(kind=>(item[kind]||[]).map(f=>({
    label:f.name || 'Attachment',url:`./api/issues/${id}/${kind}/${encodeURIComponent(f.id)}?view=1`
  })));
  // a file the agent made in its workspace (the done note named it): opens in a preview here, not as a link
  const made=h=>(h.workspace||found.get(h.ts+'|'+h.by)||[]).map(f=>({label:f.path,url:'ws:'+f.staff+'/'+f.path,ws:[f.staff,f.path]}));
  // work finished before Palverse kept the files a done note names: look them up in the agent's workspace now (owner/admin)
  const found=new Map(),  // 'ts|by' of a done entry → its files
     FILE=/(?<![\w/:.@-])((?:[\w.-]+\/){0,4}[\w-][\w.-]{0,100}\.[A-Za-z0-9]{1,6})(?![\w/])/g;
  async function lookUp(){
    if(!admin)return;
    const todo=[d,...parts].map(x=>[x,completion(x)]).filter(([x,h])=>h && !h.workspace && !found.has(h.ts+'|'+h.by) && x.assignee && bots().some(b=>b.id===x.assignee));
    let any=false;
    for(const [x,h] of todo){
      const key=h.ts+'|'+h.by; found.set(key,[]);
      const names=[...new Set([...(h.text||'').matchAll(FILE)].map(m=>m[1]).filter(s=>!s.includes('://')))].slice(0,8);
      if(!names.length)continue;
      const list=async path=>{const r=await fetch(`./api/wiring/${encodeURIComponent(x.assignee)}/workspace?path=${encodeURIComponent(path)}`,{credentials:'same-origin'});return r.ok?r.json():{};};
      try{
        const root=await list(''), folders={'':root};
        const has=(folder,name)=>(folders[folder]?.entries||[]).some(e=>!e.dir&&e.name===name);
        const out=[];
        for(const p of names){
          const i=p.lastIndexOf('/'), folder=i<0?'':p.slice(0,i), name=p.slice(i+1);
          if(!(folder in folders))folders[folder]=await list(folder);
          let at=has(folder,name)?p:null;
          for(const f of i<0&&!at?(root.folders||[]).slice(0,15):[]){  // a bare name: also its subfolders
            if(!(f in folders))folders[f]=await list(f);
            if(has(f,name)){at=f+'/'+name;break;}
          }
          if(at)out.push({staff:x.assignee,path:at,name});
        }
        if(out.length){found.set(key,out);any=true;}
      }catch{}
    }
    if(any&&box.open)render();
  }
  const fileList=items=>items.map(f=>f.ws?`<button type="button" class="md-file" data-ws="${esc(f.ws[0])}" data-path="${esc(f.ws[1])}" title="Open ${esc(f.label)} from ${esc(name(f.ws[0]))}'s workspace">${glyph('file',17,'#86baff')}<span>${esc(f.label)}</span>👁</button>`
    :`<a class="md-file" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${glyph('file',17,'#86baff')}<span>${esc(f.label)}</span>↗</a>`).join('');
  const prose=text=>esc(text||'').replace(/\*\*([^*\n]+)\*\*/g,'<b>$1</b>');
  function render(){
    const done=completion(d), finished=['done','closed','released'].includes(d.status);
    const end=finished?(done?.ts || d.closed_at || d.updated):null;
    const minutes=Math.max(0,Math.round(((end || Date.now())-d.created)/60000));
    const duration=!d.created?'—':minutes>=60?`${Math.floor(minutes/60)} h ${String(minutes%60).padStart(2,'0')} m`:minutes?minutes+' min':'<1 min';
    const items=[d,...parts];
    const history=items.flatMap(item=>(item.history||[]).map(h=>({...h,item}))).reverse().sort((a,b)=>b.ts-a.ts);
    const results=items.filter(x=>['done','closed','released'].includes(x.status));
    const text=results.includes(d) && summary(d) || results.filter(summary).map(x=>name(x.assignee)+': '+summary(x)).join('\n');
    const attachments=[...items.flatMap(x=>files(x,x.id)),...history.flatMap(h=>files(h,h.item.id))];
    const links=new Map();
    for(const x of results){
      for(const m of (summary(x)||'').matchAll(/(?:\[([^\]]+)\]\()?(https?:\/\/[^\s<>"')]+)/gi)){
        const url=m[2].replace(/[.,;]+$/,'');
        links.set(url,{label:m[1]||url,url});
      }
      for(const f of [...files(completion(x)||{},x.id),...made(completion(x)||{})]) links.set(f.url,f);
    }
    const outcome=`<div class="md-box md-green"><h3>${glyph('flag',19,'#72f696')}Outcome (Summary)</h3>${text?text.split(/\n+/).filter(Boolean).map(s=>`<p>${esc(s.replace(/^\s*[-•*]\s+/,'').replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g,'$1'))}</p>`).join(''):`<small>${finished?'No summary recorded.':'Waiting for a result.'}</small>`}</div>`;
    const deliverables=`<div class="md-box"><h3>${glyph('stack',19,'#bd92ff')}Deliverables (${links.size})</h3>${fileList([...links.values()])||'<small>No deliverables recorded.</small>'}</div>`;
    const timeline=history.map(h=>{
      const key=h.to==='done'?'done':h.kind==='comment'?'comment':h.kind==='edit'?'assign':'clock';
      const color={done:'#6dffc1',comment:'#75eafa',assign:'#839dff',clock:'#d694ff'}[key];
      const title=h.to?status[h.to]||h.to:h.assignee?'Assigned to '+name(h.assignee):h.kind==='edit'?'Edited':'';
      return `<div class="md-event"><div class="md-node" style="color:${color}">${glyph(key)}</div><div><small>${stamp(h.ts)} · ${who(h.by)}${h.item===d?'':' · #'+h.item.id}</small>
        ${title?`<strong>${esc(title)}</strong>`:''}<p>${prose(h.text)}</p>${fileList(h.to==='done'?made(h):files(h,h.item.id))}</div></div>`;
    }).join('') || '<small>No history yet.</small>';
    const team=participants(d,parts);
    const stat=(k,label,value)=>`<div>${glyph(k,23)}<div><small>${label}</small><b>${value}</b></div></div>`;
    const awaiting=d.status==='done' && !!d.approval;
    // the agent asked for a yes before its next step (issue.py … --needs-approval): Approve starts it again, Request changes reopens with what to change
    const approval=awaiting?`<div class="md-approval"><h3>⏳ ${who(d.approval.by||d.assignee)} asks for your approval</h3><p>${prose(d.approval.ask)}</p>
      ${admin?`<div class="md-actions"><button class="primary" data-confirm="proceed">✅ Approve</button><button data-action="reopen">✏️ Request changes</button><button data-action="close">✖️ Close</button></div>`
        :'<small>The workspace owner or an admin answers it.</small>'}</div>`:'';
    const actions=d.status==='proposed' && (!mission||role==='owner')?['approve','reject']:d.status==='done' && (!mission||admin)?['reopen','close']:admin && d.status!=='closed'?['close']:[];
    const canAssign=role==='owner' && ['approved','open','done'].includes(d.status);
    const tabs={history:'History',attachments:`Attachments (${attachments.length})`};  // the outcome and deliverables are always beside them
    $('.md-content').innerHTML=`
      <div class="md-options" hidden><button data-refresh>Refresh</button>${actions.map(a=>`<button data-action="${a}">${a[0].toUpperCase()+a.slice(1)} mission</button>`).join('')}</div>
      <div class="md-body">
      <div class="md-summary"><div class="md-doc">${glyph('file',32)}</div>
      ${finished && (done||d.status==='done') && !awaiting?art.replace('class="md-trophy"','class="md-trophy" style="order:2"'):''}
      <div style="flex:1"><h3 id="${box.id}-title">#${d.id} ${esc(d.title)}</h3>
        <div class="md-tags">${categoryBadge(d)}${awaiting?'<span class="badge proposed">⏳ Awaiting your approval</span>':`<span class="badge ${esc(d.status)}">${d.status==='done'?'✓ ':''}${esc(status[d.status]||d.status)}</span>`}</div>
        <p>${prose(d.description)}</p>
      </div></div>
      <div class="md-stats">${stat('user','Raised by',who(d.raised_by))}${stat('calendar','Created',stamp(d.created))}${stat('calendar',end?(done||d.status==='done'?'Completed':'Closed'):'Updated',stamp(end||d.updated))}${stat('clock',end?'Duration':'Elapsed',esc(duration))}</div>
      <div class="md-team"><div><small>Assignee</small><div class="md-row">${avatar(d.assignee,0,42)}<b>${who(d.assignee)}</b>${canAssign?`<button data-change>${glyph('assign')}Change</button>`:''}</div></div>
      <div><small>Participants (${team.length})</small><div class="md-row">${team.map((id,i)=>`<span class="md-member">${avatar(id,id===d.assignee?0:i+1,35)}${who(id)}</span>`).join('')}</div></div></div>
      ${approval}<div data-editor></div>
      <div class="md-tabs">${Object.entries(tabs).map(([k,label],i)=>`<button data-tab="${k}" aria-pressed="${tab===k}" class="${tab===k?'primary':''}">${glyph({history:'clock',attachments:'attach'}[k])}${label}</button>`).join('')}</div>
      <div class="md-grid"><div class="md-pane">${tab==='attachments'?fileList(attachments)||'No attachments yet.':timeline}</div><div class="md-side">${outcome}${deliverables}</div></div>
      </div>`;
    $('[data-more]').setAttribute('aria-expanded','false');
  }
  box.innerHTML=`<header><button data-back aria-label="Back to ${label}s">${glyph('back',20)}</button><h2>${label} Details</h2><button data-more aria-label="${label} actions">•••</button><button data-dismiss aria-label="Close">×</button></header>
    <div class="md-content"></div>
    <form style="padding:1px 16px 12px;background:#111a39;position:sticky;bottom:0"><div class="md-compose">${glyph('comment',21)}<textarea rows="1" maxlength="1000" aria-label="Comment" placeholder="Add a comment…"></textarea>
    <input hidden type="file" multiple accept=".txt,.md,image/png,image/jpeg,image/webp,image/gif">
    <button type="button" data-pick aria-label="Attach files">${glyph('attach',21)}</button>
    <button type="submit" class="primary" aria-label="Send comment">${glyph('send',20)}</button></div><small data-files></small><output role="status"></output></form>`;
  const picker=$('input[type=file]'), form=$('form');
  picker.onchange=()=>{$('[data-files]').textContent=Array.from(picker.files,f=>f.name).join(' · ');};
  function clear(){form.reset();picker.onchange();$('output').textContent='';}
  function editor(html){
    $('[data-editor]').innerHTML=`<div class="md-actions">${html}<button data-cancel>Cancel</button></div>`;
    $('[data-editor] select, [data-editor] input, [data-editor] button').focus();
    $('[data-editor]').scrollIntoView({block:'nearest'});
  }
  // a file from the agent's workspace (Agent Settings → Files & devices → Workspace): its text here, or a download
  let view;
  async function preview(staff,path){
    if(!view){view=document.createElement('dialog');view.className='mdlg ws-preview';view.onclick=e=>{if(e.target.closest('[data-dismiss]'))view.close();};document.body.append(view);}
    const base=`./api/wiring/${encodeURIComponent(staff)}/workspace`, q='?path='+encodeURIComponent(path);
    view.innerHTML=`<header><b>📄 ${esc(path)} <small>· ${who(staff)}'s workspace</small></b><a href="${base}/file${q}" download>⬇ Download</a><button data-dismiss aria-label="Close">×</button></header><pre>Loading…</pre>`;
    view.showModal();
    try{
      const r=await fetch(base+'/text'+q,{credentials:'same-origin'}), j=await r.json().catch(()=>({}));
      if(!r.ok)throw Error(j.error||'Could not open it (HTTP '+r.status+').');
      view.querySelector('pre').textContent=j.text??'';
    }catch(e){view.querySelector('pre').textContent=e.message;}
  }
  async function request(action,payload={}){
    if(busy)return;
    busy=true;
    $('output').textContent='';
    box.querySelectorAll('button,textarea').forEach(el=>el.disabled=true);
    try{
      if(action==='comment'){
        const files=Array.from(picker.files), images=files.filter(f=>!/\.(md|txt)$/i.test(f.name)), texts=files.filter(f=>!images.includes(f));
        if(images.length>3||texts.length>3||texts.some(f=>f.size>204800))throw Error('Attach up to 3 images and 3 text files (200 KB each).');
        payload.images=await Promise.all(images.map(encode));
        payload.files=await Promise.all(texts.map(encode));
      }
      const response=await fetch('./api/issues/'+d.id+(action?'/'+action:''),action?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
      const data=await response.json();
      if(!response.ok||data.id!==d.id)throw Error(data.error||'Unable to load '+label.toLowerCase()+'.');
      d=data;
      if(action==='comment'){clear();tab='history';}
      save(d);
      render();
    }catch(e){$('output').textContent=e.message;$('output').scrollIntoView({block:'nearest'});}
    finally{busy=false;box.querySelectorAll('button,textarea').forEach(el=>el.disabled=false);}
  }
  box.oncancel=e=>{if(busy)e.preventDefault();};
  form.onsubmit=e=>{
    e.preventDefault();
    const comment=$('textarea').value.trim();
    if(comment||picker.files.length) request('comment',{comment});
  };
  // Native dialogs also target the dialog itself for clicks on its backdrop.
  const onBackdrop=e=>{
    if(e.target!==box)return false;
    const r=box.getBoundingClientRect();
    return e.clientX<r.left || e.clientX>=r.right || e.clientY<r.top || e.clientY>=r.bottom;
  };
  let pressedOutside=false;
  box.onpointerdown=e=>{pressedOutside=!busy && onBackdrop(e);};
  box.onclick=e=>{
    if(pressedOutside && !busy && onBackdrop(e))return box.close();
    const b=e.target.closest('button');
    if(!b||busy)return;
    const a=b.dataset;
    if('more' in a){
      const menu=$('.md-options');
      menu.hidden=!menu.hidden;
      b.setAttribute('aria-expanded',String(!menu.hidden));
      return;
    }
    $('.md-options').hidden=true;
    $('[data-more]').setAttribute('aria-expanded','false');
    if('dismiss' in a||'back' in a){box.close();if('back' in a)back();}
    if('pick' in a)picker.click();
    if(a.ws)return preview(a.ws,a.path);
    if('refresh' in a)request('');
    if(a.tab){tab=a.tab;render();$(`[data-tab="${tab}"]`).focus({preventScroll:true});}
    if('change' in a && !bots().some(b=>b.id!==d.assignee)) return editor('<small>No other agents available.</small>');
    if('change' in a)editor(`<select aria-label="New assignee">${bots().filter(b=>b.id!==d.assignee).map(b=>`<option value="${esc(b.id)}">${who(b.id)}</option>`).join('')}</select><button class="primary" data-confirm="assign">Assign</button>`);
    if('cancel' in a)$('[data-editor]').replaceChildren();
    if(a.action==='approve' && !mission){
      const choices=versions().filter(v=>v.status!=='released');
      return editor(`<select aria-label="Assignee" data-owner>${bots().map(b=>`<option value="${esc(b.id)}" ${b.id===d.assignee?'selected':''}>${who(b.id)}</option>`).join('')}</select>
        <select aria-label="Version" data-version><option value="">Version…</option>${choices.map(v=>`<option ${v.name===(d.target_version||choices.find(x=>x.status==='current')?.name)?'selected':''}>${esc(v.name)}</option>`).join('')}</select>
        <button class="primary" data-confirm="approve">Approve</button>`);
    }
    if(a.action)editor(`<input aria-label="Reason" maxlength="1000" placeholder="${a.action==='reopen'?(d.approval?'What should change? (required)':'Reason required'):'Optional note'}"><button class="primary" data-confirm="${a.action}">Confirm ${a.action}</button>`);
    if(a.confirm){
      const note=$('[data-editor] input')?.value.trim(), assignee=$('[data-editor] select')?.value;
      if(a.confirm==='reopen'&&!note){$('[data-editor] input').focus();return;}
      if(a.confirm==='assign'&&!assignee)return;
      request(a.confirm,{note,assignee,target_version:$('[data-version]')?.value||undefined});
    }
  };
  return (item,children=[])=>{
    if(!item)return;
    d=item;parts=children;tab='history';clear();render();
    box.showModal();box.scrollTop=0;lookUp();
  };
}
