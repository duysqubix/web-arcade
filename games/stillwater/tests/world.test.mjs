import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../tools/runtime.mjs';
const {CELL, roomAt, poolsFor, propsFor, floorAt, canWalk, movePlayer, visibleCells} = api;

test('the same seed reconstructs distant rooms, including negative coordinates', () => {
  for (const [x,z] of [[0,0],[13,-92],[-9841,4453],[80000,-120000]]) {
    assert.equal(JSON.stringify(roomAt(x,z,412)), JSON.stringify(roomAt(x,z,412)));
    assert.ok(Number.isFinite(floorAt(x*CELL+8,z*CELL+8,412)));
  }
  const a = Array.from({length:40},(_,i)=>roomAt(i+1,-23,412).kind).join();
  const b = Array.from({length:40},(_,i)=>roomAt(i+1,-23,831).kind).join();
  assert.notEqual(a,b);
});

test('all six room families and their furnishing variants continue far from the start', () => {
  const kinds = new Set(), variants = new Set();
  for (let x=90000; x<90100; x++) for (let z=-300; z<-285; z++) {
    const r=roomAt(x,z,1971); kinds.add(r.kind); variants.add(r.variant);
    assert.ok(propsFor(r).length>=8, `${r.kind} must stay furnished`);
    for (const p of poolsFor(r)) assert.ok(p.w>0 && p.d>0);
  }
  assert.equal(kinds.size,6); assert.equal(variants.size,3);
});

test('every doorway stays traversable from both sides, including cell boundaries', () => {
  for (let cx=-5;cx<5;cx++) for(let cz=-5;cz<5;cz++) {
    for(const [dx,dz] of [[1,0],[0,1],[-1,0],[0,-1]]) {
      let p={x:cx*CELL+dx*(CELL/2-2),z:cz*CELL+dz*(CELL/2-2)};
      for(let n=0;n<80;n++) p=movePlayer(p,dx*.05,dz*.05,132);
      assert.ok(Math.abs(p.x-(cx*CELL+dx*(CELL/2+2)))<.001);
      assert.ok(Math.abs(p.z-(cz*CELL+dz*(CELL/2+2)))<.001);
    }
  }
});

test('walls and solid furnishings stop movement without trapping the spawn', () => {
  assert.ok(canWalk(-8,8.5,12));
  const p=movePlayer({x:8,z:10},0,6,12);
  assert.ok(p.z<12-.25,'cannot tunnel through walls with a long frame');
  assert.equal(canWalk(8,12,12),false);
});

test('shallow pools have descending steps and a bounded floor depth', () => {
  assert.equal(floorAt(0,10,42),0);
  assert.ok(floorAt(0,7.9,42)<0);
  assert.ok(floorAt(0,7.9,42)>floorAt(0,0,42));
  assert.ok(floorAt(0,0,42)>=-.6);
});

test('the visible streaming window has a fixed bound at arbitrary travel distances', () => {
  for(const [x,z] of [[0,0],[999999,-444444],[-2400,3000]]) {
    const cells=visibleCells(x,z,2);
    assert.equal(cells.length,25);
    assert.equal(new Set(cells.map(c=>`${c.x},${c.z}`)).size,25);
  }
});
