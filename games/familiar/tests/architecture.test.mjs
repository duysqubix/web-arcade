import test from 'node:test';
import assert from 'node:assert/strict';
import {THREE} from '../tools/runtime.mjs';
import {assets} from '../tools/runtime.mjs';
import {GLTFLoader} from '../tools/runtime.mjs';
import {createRoom,World,setProps} from '../tools/runtime.mjs';
import {UPPER,movePlayer,canStand,surfaceAt,describeRoom,CELL} from '../tools/runtime.mjs';
const m={};
for(const k of ['carpet','plaster','stair','wood','ceiling','trim','brass','glow','dark','sofa','redGlow','paper','ceramic','leaves','metal'])m[k]=new THREE.MeshStandardMaterial();
m.colors=Array.from({length:6},()=>new THREE.MeshStandardMaterial());m.art=Array.from({length:3},()=>new THREE.MeshStandardMaterial());
m.fabric=Array.from({length:4},()=>new THREE.MeshStandardMaterial());

test('ground-floor props and partitions do not create invisible upstairs barriers',()=>{
  assert.equal(canStand(-4.7,-5.1,42,.27,0),false);
  assert.equal(canStand(-4.7,-5.1,42,.27,UPPER),true);
  let checked=0;
  for(let x=-5;x<=5;x++)for(let z=-5;z<=5;z++){
    const room=describeRoom(x,z,42);
    for(const o of room.obstacles.filter(o=>!o.base&&o.h<=UPPER&&o.type!=='rail')){
      // Upper floors now have their own furnishings. Check points with no actual
      // upper-floor object, so a lower object cannot create a ghost barrier.
      if(room.obstacles.some(p=>p.base===UPPER&&Math.abs(p.x-o.x)<p.w/2+.28&&Math.abs(p.z-o.z)<p.d/2+.28))continue;
      assert.equal(canStand(x*CELL+o.x,z*CELL+o.z,42,.27,UPPER),true,`${room.kind} ${o.type}`);
      checked++;
    }
  }
  assert.ok(checked>100);
});

test('authored GLB geometry loads and batches into complete stair-room geometry',async()=>{
  const bytes=Buffer.from(assets['props.glb'].split(',')[1],'base64');
  // Geometry validation in Node: omit image decoding, which requires a browser.
  const jsonLength=bytes.readUInt32LE(12),json=JSON.parse(bytes.subarray(20,20+jsonLength));
  for(const mat of json.materials){delete mat.normalTexture;delete mat.occlusionTexture;delete mat.emissiveTexture;if(mat.pbrMetallicRoughness){delete mat.pbrMetallicRoughness.baseColorTexture;delete mat.pbrMetallicRoughness.metallicRoughnessTexture;}}
  const source=Buffer.from(JSON.stringify(json)),padded=Buffer.alloc(Math.ceil(source.length/4)*4,32);source.copy(padded);
  const header=Buffer.alloc(20);header.writeUInt32LE(0x46546c67,0);header.writeUInt32LE(2,4);header.writeUInt32LE(20+padded.length+bytes.length-20-jsonLength,8);header.writeUInt32LE(padded.length,12);header.writeUInt32LE(0x4e4f534a,16);
  const geometryFile=Buffer.concat([header,padded,bytes.subarray(20+jsonLength)]);
  const gltf=await new GLTFLoader().parseAsync(geometryFile.buffer.slice(geometryFile.byteOffset,geometryFile.byteOffset+geometryFile.byteLength),'');
  assert.ok(gltf.scene.getObjectByName('Baluster'));assert.ok(gltf.scene.getObjectByName('Door'));assert.ok(gltf.scene.getObjectByName('Vent'));
  setProps(gltf.scene);
  const g=createRoom(0,0,42,m);let trimVertices=0;
  g.traverse(o=>{if(o.isMesh&&o.material===m.trim)trimVertices+=o.geometry.attributes.position.count;});
  assert.ok(trimVertices>1000,'The trim batch includes the authored spindles.');
  g.traverse(o=>o.geometry?.dispose());
});

test('staircase carries the player continuously onto the upper landing and back',()=>{
  let p={x:3.25,z:4.7,height:0};
  p=movePlayer(p,0,-9.5,123);
  assert.ok(p.z<-4.2);assert.equal(p.height,UPPER);
  p=movePlayer(p,0,9.5,123);
  assert.ok(p.z>4.2);assert.equal(p.height,0);
});
test('a staircase cannot be entered from underneath at the top',()=>{
  const p=movePlayer({x:3.25,z:-5,height:0},0,2,123);
  assert.ok(p.z<=-4);assert.equal(p.height,0);
});
test('balcony rails block a fall while leaving the ground corridor open',()=>{
  assert.equal(canStand(0,4,42),true);
  assert.equal(canStand(0,4,42,.27,UPPER),false);
  const p=movePlayer({x:0,z:5,height:UPPER},0,-3,42);
  assert.ok(p.z>4);assert.equal(p.height,UPPER);
});
test('all architecture variants generate finite indexed geometry with lighting below ceilings',()=>{
  const kinds=new Set();
  for(let x=-3;x<=3;x++)for(let z=-3;z<=3;z++){
    const g=createRoom(x,z,99,m);kinds.add(g.userData.room.kind);
    g.traverse(o=>{if(o.isMesh){const p=o.geometry.attributes.position;assert.ok(p.count>0);assert.ok(Array.from(p.array).every(Number.isFinite));o.geometry.computeBoundingSphere();assert.ok(Number.isFinite(o.geometry.boundingSphere.radius));}});
    assert.ok(g.userData.lamps.length>=6);
    for(const lamp of g.userData.lamps)assert.ok(lamp.y%UPPER < UPPER-.14);
    g.traverse(o=>o.geometry?.dispose());
  }
  assert.equal(kinds.size,6);
});
test('walking far from the start disposes departed rooms and keeps a bounded working set',()=>{
  const scene=new THREE.Scene(),world=new World(scene,m,1);world.update(0,0,true);
  const old=[...world.chunks.values()];let disposed=0;
  old.forEach(g=>g.traverse(o=>{if(o.geometry)o.geometry.addEventListener('dispose',()=>disposed++);}));
  world.update(1000,-1000,true);
  assert.equal(world.chunks.size,25);assert.equal(scene.children.length,25);assert.ok(disposed>100);
  assert.ok(old.every(g=>!scene.children.includes(g)));
  world.reset(2);assert.equal(scene.children.length,0);assert.equal(world.chunks.size,0);
});

test('streaming spreads distant room construction across frames without losing nearby content',()=>{
  const scene=new THREE.Scene(),world=new World(scene,m,42);world.update(0,0,true);
  world.update(CELL,0);
  assert.ok(world.chunks.has('1,0'),'The room containing the player is present.');
  assert.ok(world.chunks.size<25,'A row of distant rooms is not all rebuilt in one frame.');
  for(let frame=0;frame<5;frame++)world.update(CELL,0);
  assert.equal(world.chunks.size,25);
  assert.ok([...world.chunks.values()].every(g=>g.userData.room.dressing.length>=14));
  world.update(-CELL,0);
  for(let frame=0;frame<12;frame++)world.update(-CELL,0);
  assert.equal(world.chunks.size,25);
  assert.ok([...world.chunks.keys()].every(key=>Number(key.split(',')[0])<=1));
  world.reset(1);assert.equal(scene.children.length,0);
});
