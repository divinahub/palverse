import test from 'node:test';
import assert from 'node:assert/strict';
import {robotLayout,robotOverview,officeOwnerFor} from './robot-office.mjs';
for (const total of [1,5,6,10,11,15,16,20,21,25,26,50]) {
  test('robot office seats '+total+' including owner',()=>{
    const layout=robotLayout(total-1);
    const seats=[layout.owner,...layout.seats];
    assert.equal(seats.length,5*Math.ceil(total/5));
    assert.deepEqual(layout.owner,[0,-5.8]);
    for (const [i,[x,z]] of seats.entries()) {
      assert.ok(z+2<layout.front);
      for(const [a,b] of seats.slice(i+1)) assert.ok(Math.abs(x-a)>=4.2 || Math.abs(z-b)>=3.1);
    }
    for (const aspect of [.5,1.5,2]) {
      const [[,y,z]]=robotOverview(layout,aspect,40);
      assert.ok(y>3 && z>layout.front);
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
