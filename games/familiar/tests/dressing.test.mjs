import test from 'node:test';
import assert from 'node:assert/strict';
import {describeRoom,canStand,CELL,UPPER} from '../tools/runtime.mjs';

test('play structures recur within three rooms on both floors, near and far from spawn',()=>{
  for(const seed of [42,113,712349])for(const base of [0,UPPER])for(const origin of [-100000,-51,0,77,100000])for(let step=0;step<20;step++)for(const axis of ['x','z']){
    const rooms=Array.from({length:3},(_,i)=>describeRoom(axis==='x'?origin+step+i:origin,axis==='z'?origin+step+i:origin,seed));
    assert.ok(rooms.some(r=>(r.playAreas||[]).some(p=>p.base===base)),`${seed}: floor ${base}, ${axis} at ${origin+step}`);
  }
});
test('all room types remain furnished on both floors with varied reproducible objects',()=>{
  const types=new Set(),variants=new Set();
  for(let x=-8;x<8;x++)for(let z=-8;z<8;z++){
    const room=describeRoom(x,z,42);
    for(const base of [0,UPPER])assert.ok((room.dressing||[]).filter(p=>p.base===base).length>=5,'At least five furnished spots per floor.');
    for(const prop of room.dressing||[]){types.add(prop.type);variants.add(`${prop.type}:${prop.variant%3}`);}
    assert.deepEqual(room,describeRoom(x,z,42));
  }
  assert.equal(types.size,10);assert.ok(variants.size>=28);
});
test('dressing leaves central routes and room transitions clear on both floors',()=>{
  for(let x=-4;x<4;x++)for(let z=-4;z<4;z++)for(const base of [0,UPPER])for(const offset of [-8,-6,-2,0,2,6,8]){
    const room=describeRoom(x,z,42);
    // Stair-room balcony rails deliberately cross the upstairs north/south route.
    if(room.stairs&&base===UPPER&&Math.abs(offset)<5)continue;
    if(!(room.stairs&&offset>0&&offset<5))assert.equal(canStand(x*CELL+offset,z*CELL,42,.27,base),true,`${x},${z} east/west ${base} ${offset}`);
    assert.equal(canStand(x*CELL,z*CELL+offset,42,.27,base),true,`${x},${z} north/south ${base} ${offset}`);
  }
});
