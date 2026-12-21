// A legacy workspace can designate a seat without changing agent permissions.
export function officeOwnerFor(bots) {
  return bots.find(b => b.office_owner) || bots.find(b => b.default) ||
    bots.find(b => b.id === 'brain') || bots[0];
}

// Reserve one seat even when a workspace has no designated Business Owner.
export function robotLayout(staffCount) {
  const rows = Math.floor(staffCount / 5);
  const seats = rows === 0
    ? [[-6.9,-4.6],[6.9,-4.6],[-3.8,-.6],[3.8,-.6]]
    : [-5.35, 5.35, -9.65, 9.65].map(x => [x, -4.4]);
  for (let i = 0; i < rows; i++) {
    for (const x of [-8.8, -4.4, 0, 4.4, 8.8]) seats.push([x, -.3 + i * 3.6]);
  }
  return { owner: [0, -5.8], seats, rows, front: rows ? -.6 + rows * 3.6 : 2.4 };
}

// Fit the upper edge of the feature wall and the nearest desk corners.
export function robotOverview({ front, rows }, aspect, fov) {
  const pitch = Math.min(.95, .37 + rows * .075);
  const c = Math.cos(pitch), s = Math.sin(pitch);
  const tan = Math.tan(fov * Math.PI / 360);
  const mid = (front - 8) / 2;
  const height = 2.95;
  let distance = 0;
  for (const [z,y] of [[-8,7.2], [front,0], [front-2,2.7]]) {
    const depth = (z-mid)*c + (y-height)*s;
    const vertical = (y-height)*c - (z-mid)*s;
    distance = Math.max(distance, depth + Math.max(12.3/aspect, Math.abs(vertical)/.86)/tan);
  }
  return [[0,height+distance*s,mid+distance*c],[0,height,mid]];
}

export function paintWall(g,w,h) {
  const wash = g.createLinearGradient(0,0,0,h);
  for (const [stop,color] of [[0,'#0e1a39'],[.32,'#172958'],[.8,'#293e80'],[1,'#132451']]) wash.addColorStop(stop,color);
  g.fillStyle = wash;
  g.fillRect(0,0,w,h);
  g.scale(w/2400,h/900);
  g.lineWidth = 68;
  g.strokeStyle = '#728ae831';
  g.beginPath(); g.moveTo(0,840); g.bezierCurveTo(900,1050,1100,350,1750,730);
  g.bezierCurveTo(2050,900,2240,520,2400,620); g.stroke();
  g.shadowColor = '#ff9c45'; g.shadowBlur = 40; g.fillStyle = '#ffebc6';
  for (let i=0;i<3;i++) g.fillRect(0,144,2400,6);
  g.shadowBlur = 0;
  const tiles = [['Strategy','#bf93ff'],['Growth','#62ff88'],['Development','#46caff'],['Research','#ffd957'],['Operations','#b97aff']];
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
