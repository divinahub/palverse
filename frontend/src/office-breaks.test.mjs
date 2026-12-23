import test from 'node:test';
import assert from 'node:assert/strict';
import {breakSpots,canRest,createBreaks} from './office-breaks.mjs';
import {robotLayout} from './robot-office.mjs';

const robot=([x,z])=>({
  b:{status:'online',work:{state:'idle'}}, home:{x,z},
  g:{position:{x,z},rotation:{}}, phase:0, t:0, mode:'desk'
});
function advance(tick,o,frames) {
  for(let n=0;n<frames;n++) {
    o.t-=.05;
    tick(o,.05,n*.05);
  }
}

test('only confirmed idle robots without active tasks take breaks',()=>{
  for(const state of ['working','waiting','queued','failed','offline','unknown','not_connected',undefined])
    assert.equal(canRest({work:{state}}),false);
  assert.equal(canRest({work:{state:'idle',active_count:1}}),false);
  assert.equal(canRest({status:'inactive',work:{state:'idle'}}),false);
});

test('spots are reserved until return and reused after a break',()=>{
  const layout=robotLayout(9), tick=createBreaks(layout,()=>0);
  const team=layout.seats.map(robot);
  team.forEach(o=>advance(tick,o,1));
  assert.equal(new Set(team.filter(o=>o.trip).map(o=>o.trip.spot)).size,7);
  assert.equal(team[7].trip,undefined);
  advance(tick,team[0],600);
  assert.equal(team[0].mode,'desk');
  advance(tick,team[7],110);
  assert.equal(team[7].trip.spot.kind,'coffee');
});

for(const count of [5,24]) {
  const layout=robotLayout(count);
  breakSpots(layout).forEach((spot,i)=>{
    test(count+' staff: '+spot.kind+' '+i+' arrival, interruption and return',()=>{
      for(const seat of [layout.owner,...layout.seats]) {
        for(const waitForArrival of [false,true]) {
          const tick=createBreaks(layout,()=> (i+.5)/7);
          const o=robot(seat);
          advance(tick,o,15);
          const p=o.g.position;
          if(waitForArrival) {
            for(let n=0;n<600 && o.mode==='walking';n++) advance(tick,o,1);
            assert.equal(o.mode,spot.kind);
            assert.deepEqual([p.x,p.z,o.g.rotation.y],[spot.x,spot.z,spot.yaw]);
          }
          o.b.work.state='working';
          const {x,z}=p;
          advance(tick,o,1);
          assert.ok(Math.hypot(p.x-x,p.z-z)<=.241);
          advance(tick,o,400);
          assert.deepEqual([p.x,p.z],seat);
          assert.equal(o.mode,'desk');
        }
      }
    });
  });
}
