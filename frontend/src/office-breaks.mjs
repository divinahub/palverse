// Coordinates match the furniture in office-decor.mjs. The games move with the last row.
export function breakSpots({front}) {
  const z = front - 3.9;
  return [
    {kind:'coffee', x:-15.2, z:-5.9, yaw:-Math.PI/2, via:[[-15.2,0]]},
    {kind:'tv', x:12.7, z:2.95, yaw:1.02, lift:.42, via:[[10.75,0],[10.75,3.3]]},
    {kind:'tv', x:12.7, z:8.45, yaw:2.12, lift:.42, via:[[10.75,0],[10.75,8.1]]},
    ...[-1,1].map(side => ({
      kind:'chess', x:-2+side*1.84, z, yaw:-side*Math.PI/2, lift:.48,
      via:[[-2+side*1.84,z-2]]
    })),
    ...[-1,1].map(side => ({
      kind:'foosball', x:6, z:z+side*1.91, yaw:side>0?Math.PI:0,
      via:side>0 ? [[2.6,z-2],[2.6,z+1.91]] : []
    }))
  ];
}

export function canRest(b) {
  return b.work?.state === 'idle' && !b.work.active_count &&
    !['busy','inactive','offline','alert'].includes(b.status);
}

function route(home, spot, layout) {
  const {x,z}=home;
  const owner=z===layout.owner[1];
  const aisle=x+(x>=layout.owner[0] && x<8 ? 2.65 : -2.65);
  const game=spot.kind==='chess' || spot.kind==='foosball';
  const cross=game ? layout.front-7.8 : 0;
  // Exit beside the chair. The owner's side panels leave a passage inside the rails.
  const path=owner ? [[x+2.48,z],[x+2.48,z+2.7]] : [[aisle,z]];
  path.push([aisle,cross],...spot.via,[spot.x,spot.z]);
  return [[x,z],...path];
}

export function createBreaks(layout, random=Math.random) {
  const spots=breakSpots(layout);
  const reserved=new Set();
  function chooseSpot() {
    const free=spots.filter(s=>!reserved.has(s));
    // Fill the opposite side of a game before opening another table.
    const partner=free.find(s=>['chess','foosball'].includes(s.kind) &&
      spots.some(q=>q.kind===s.kind && reserved.has(q)));
    return partner || free[Math.floor(random()*free.length)];
  }
  return function tick(o,dt,t) {
    const p=o.g.position;
    const idle=canRest(o.b);
    let trip=o.trip;
    if (!trip) {
      if (!idle) o.t=8+o.phase;
      if (!idle || o.t>0) return;
      const spot=chooseSpot();
      if (!spot) { o.t=3+random()*5; return; }
      reserved.add(spot);
      trip=o.trip={spot,path:route(o.home,spot,layout),index:1,step:1};
    }
    const {spot,path}=trip;
    if (trip.step>=0 && (!idle || (!trip.step && o.t<=0))) {
      trip.step=-1;
      trip.index--;
    }
    if (!trip.step) {
      p.y=.14+(spot.lift || 0)+.018*Math.sin(t*2+o.phase);
      o.g.rotation.y=spot.yaw;
      return;
    }
    const [x,z]=path[trip.index];
    const dx=x-p.x, dz=z-p.z, distance=Math.hypot(dx,dz);
    const stride=dt*(trip.step<0 ? 4.8 : 2.8);
    o.mode=trip.step<0 ? 'returning' : 'walking';
    p.y=.14;
    if (distance>stride) {
      p.x+=dx*stride/distance;
      p.z+=dz*stride/distance;
      const turn=Math.atan2(dx,dz)-o.g.rotation.y;
      o.g.rotation.y+=Math.atan2(Math.sin(turn),Math.cos(turn))*Math.min(1,dt*12);
      return;
    }
    p.x=x; p.z=z;
    if (trip.index===0) {
      reserved.delete(spot);
      o.trip=null;
      o.mode='desk';
      o.g.rotation.y=0;
      o.t=15+random()*25;
    } else if (trip.index===path.length-1) {
      trip.step=0;
      o.mode=spot.kind;
      o.g.rotation.y=spot.yaw;
      o.t=spot.kind==='coffee' ? 10+random()*8 : 24+random()*16;
    } else trip.index+=trip.step;
  };
}
