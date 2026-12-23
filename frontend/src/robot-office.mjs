// A legacy workspace can designate a seat without changing agent permissions.
export function officeOwnerFor(bots) {
  return bots.find(b => b.office_owner) || bots.find(b => b.default) ||
    bots.find(b => b.id === 'brain') || bots[0];
}

// Half the room's width: the side walls stand at x = ±ROOM_HALF.
export const ROOM_HALF = 18;
const COL = 5.3, ROW = 5;

// Keep two banks of desks furnished even when some agents are away.
export function robotLayout(staffCount) {
  const rows = Math.max(2, Math.ceil((staffCount+1)/5));
  const owner = [-2,-5.8], staffStart = -2.5, seats = [];
  for (let row=0; row<rows; row++) {
    for (const col of row ? [-2,-1,0,1,2] : [-1,1,-2,2]) {
      seats.push([owner[0]+col*COL,staffStart+row*ROW]);
    }
  }
  return {owner,seats,rows,front:15+(rows-2)*ROW};
}

// Fit the floor and both visible wall tops in camera coordinates.
export function robotOverview({front}, aspect, fov) {
  const yaw = -.73, pitch = .46;
  const c = Math.cos(pitch), s = Math.sin(pitch);
  const a = Math.sin(yaw), b = Math.cos(yaw);
  const tan = Math.tan(fov*Math.PI/360);
  const mid = (front-8)/2, height = 1.45;
  let distance = 0;
  for (const x of [-ROOM_HALF,ROOM_HALF+.5]) {
    for (const z of [-8,front]) {
      for (const y of [0,9]) {
        if (y && x<0 && z===front) continue;
        const along = x*a+(z-mid)*b;
        const depth = along*c+(y-height)*s;
        const horizontal = x*b-(z-mid)*a;
        const vertical = (y-height)*c-along*s;
        distance = Math.max(distance,depth+Math.max(Math.abs(horizontal)/(.96*aspect),Math.abs(vertical)/.94)/tan);
      }
    }
  }
  return [[distance*c*a,height+distance*s,mid+distance*c*b],[0,height,mid]];
}

export function paintWall(g,w,h) {
  const wash = g.createLinearGradient(0,0,0,h);
  for (const [stop,color] of [[0,'#0e1a39'],[.32,'#172958'],[.8,'#293e80'],[1,'#132451']]) wash.addColorStop(stop,color);
  g.fillStyle = wash;
  g.fillRect(0,0,w,h);
  const k = h/900, span = w/k;
  g.scale(k,k);
  g.shadowColor = '#ff9c45'; g.shadowBlur = 40; g.fillStyle = '#ffebc6';
  for (let i=0;i<3;i++) g.fillRect(0,40,span,6);
  g.shadowBlur = 0;
  g.translate((span-2400)/2+120,0);
  g.lineWidth = 68;
  g.strokeStyle = '#728ae831';
  g.beginPath(); g.moveTo(0,840); g.bezierCurveTo(900,1050,1100,350,1750,730);
  g.bezierCurveTo(2050,900,2240,520,2400,620); g.stroke();
  const tiles = [['Business','#bf93ff'],['Growth','#62ff88'],['Development','#46caff'],['Research','#ffd957'],['Content','#b97aff']];
  tiles.forEach(([name,color],i) => {
    g.save(); g.translate(1540+i*175,380);
    g.fillStyle='#101f44'; g.strokeStyle='#65bdff'; g.lineWidth=2;
    g.shadowColor='#2488ff'; g.shadowBlur=16;
    g.beginPath(); g.roundRect(-80,-94,160,188,20); g.fill(); g.stroke();
    g.shadowBlur=0; g.fillStyle='#fff'; g.font='600 22px system-ui'; g.textAlign='center';
    g.fillText(name,0,65,148);
    g.translate(0,-20); g.fillStyle=g.strokeStyle=color;
    g.lineWidth=9; g.lineJoin=g.lineCap='round';
    const line = (...pts) => {
      g.beginPath(); pts.forEach(([x,y]) => g.lineTo(x,y)); g.stroke();
    };
    if (i===0) [28,50,75].forEach((v,k)=>g.fillRect(-38+28*k,35-v,20,v));
    if (i===1) { line([-39,31],[-12,-5],[3,9],[37,-32]); line([16,-32],[37,-32],[37,-11]); }
    if (i===2) { line([-24,-20],[-44,0],[-24,20]); line([8,-30],[-8,30]); line([24,-20],[44,0],[24,20]); }
    if (i===3) { g.beginPath(); g.arc(-9,-9,27,0,Math.PI*2); g.stroke(); line([11,11],[36,36]); }
    if (i===4) {
      line([-40,-20],[0,-40],[40,-20],[0,0],[-40,-20]);
      for (const y of [0,20]) line([-40,y],[0,y+20],[40,y]);
    }
    g.restore();
  });
  g.shadowColor='#ffad59'; g.shadowBlur=30; g.fillStyle='#ffe2ae';
  g.fillRect(1550,590,740,9);
}
