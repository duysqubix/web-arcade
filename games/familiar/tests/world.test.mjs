import test from 'node:test';
import assert from 'node:assert/strict';
import { describeRoom, doorway, canStand, movePlayer, visibleCells, CELL } from '../tools/runtime.mjs';

test('a place is reproducible regardless of generation order', () => {
  const a = describeRoom(9, -13, 42);
  describeRoom(2, 5, 19);
  assert.deepEqual(a, describeRoom(9, -13, 42));
  assert.notDeepEqual(a, describeRoom(9, -13, 43));
});
test('every neighbor agrees on its doorway, including negative cells', () => {
  for(let x=-8;x<8;x++) for(let z=-8;z<8;z++) {
    assert.deepEqual(doorway(x,z,'east',71), doorway(x+1,z,'west',71));
    assert.deepEqual(doorway(x,z,'north',71), doorway(x,z-1,'south',71));
  }
});
test('spawn and all cardinal doorways remain walkable', () => {
  for(let s=0;s<12;s++) for(let x=-4;x<4;x++) for(let z=-4;z<4;z++) {
    const room = describeRoom(x,z,s);
    assert.equal(canStand(x*CELL,z*CELL,s),true);
    for(const side of ['north','east','south','west']) {
      const d=doorway(x,z,side,s);
      const px=x*CELL + (side==='east'?CELL/2:side==='west'?-CELL/2:d.offset);
      const pz=z*CELL + (side==='south'?CELL/2:side==='north'?-CELL/2:d.offset);
      assert.equal(canStand(px,pz,s),true,`${s} ${x},${z} ${side}`);
    }
    assert.ok(room.kind);
  }
});
test('collision prevents tunneling through solid walls with a large step', () => {
  const result=movePlayer({x:0,z:4},CELL,0,42);
  assert.ok(result.x<CELL/2);
  assert.equal(canStand(result.x,result.z,42),true);
});
test('straight central corridors permit long walks across chunks', () => {
  const result=movePlayer({x:0,z:0},0,-CELL*100,42);
  assert.ok(result.z < -CELL*99);
});
test('streaming remains bounded far from origin', () => {
  assert.equal(visibleCells(0,0,2).length,25);
  assert.equal(visibleCells(999999,-999999,2).length,25);
  assert.ok(visibleCells(-CELL,0,1).some(c=>c.x===-1&&c.z===0));
});
