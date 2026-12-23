import test from 'node:test';
import assert from 'node:assert/strict';
import {PerspectiveCamera,Vector3} from 'three';
import {ROOM_HALF,robotLayout,robotOverview,officeOwnerFor} from './robot-office.mjs';
for (const total of [1,5,6,10,11,15,16,20,21,25,26,50]) {
  test('robot office seats '+total+' including owner',()=>{
    const layout=robotLayout(total-1);
    const seats=[layout.owner,...layout.seats];
    assert.equal(seats.length,Math.max(10,5*Math.ceil(total/5)));
    assert.deepEqual(layout.owner,[-2,-5.8]);
    assert.ok(layout.owner[1]-2 > -8);
    assert.equal(Math.min(...layout.seats.map(([,z])=>z)),-2.5);
    for (const [i,[x,z]] of seats.entries()) {
      assert.ok(z+2<layout.front);
      for(const [a,b] of seats.slice(i+1)) assert.ok(Math.abs(x-a)>=5.2 || Math.abs(z-b)>=4);
    }
    for (const aspect of [.5,1.5,2]) {
      const fov=aspect<1 ? 50 : 26;
      const [eye,target]=robotOverview(layout,aspect,fov);
      assert.ok(eye[0]<-ROOM_HALF && eye[1]>3 && eye[2]>layout.front);
      const camera=new PerspectiveCamera(fov,aspect,.1,900);
      camera.position.set(...eye);
      camera.lookAt(...target);
      camera.updateMatrixWorld();
      for(const x of [-ROOM_HALF,ROOM_HALF]) {
        for(const z of [-8,layout.front]) {
          for(const y of [0,9]) {
            if(x<0 && z===layout.front && y) continue;
            const point=new Vector3(x,y,z).project(camera);
            assert.ok(Math.abs(point.x)<1 && Math.abs(point.y)<1 && Math.abs(point.z)<1);
          }
        }
      }
    }
  });
}

test('owner seat follows the workspace designation regardless of display name or order', () => {
  const staff = {id:'staff'};
  const boss = {id:'custom', default:true};
  const legacy = {id:'leader', office_owner:true};
  assert.equal(officeOwnerFor([staff,boss,legacy]),legacy);
  assert.equal(officeOwnerFor([staff,boss]),boss);
  assert.equal(officeOwnerFor([staff,{id:'brain'}]).id,'brain');
  assert.equal(officeOwnerFor([staff]),staff);
  assert.equal(officeOwnerFor([]),undefined);
});
