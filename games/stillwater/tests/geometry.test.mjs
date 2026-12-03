import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../tools/runtime.mjs';
const {THREE,makeRoom,World}=api;
const keys=['tile','sage','stone','plaster','pool','metal','brass','dark','wood','towel','bottle','leaves','rust','glow','window','sign','water'];
const materials=Object.fromEntries(keys.map(k=>[k,new THREE.MeshStandardMaterial()]));

test('rendered doorway apertures are open at eye height, and walls beside them are solid',()=>{
  const room=makeRoom({kind:'vault',variant:0},materials);room.updateMatrixWorld(true);
  const ray=new THREE.Raycaster();
  for(const x of [0,2.5]){
    ray.set(new THREE.Vector3(x,1.6,-10),new THREE.Vector3(0,0,-1));
    assert.equal(ray.intersectObject(room).filter(h=>h.distance<4).length,0,'a visible wall must not cap a walkable door');
  }
  ray.set(new THREE.Vector3(5,1.6,-10),new THREE.Vector3(0,0,-1));
  assert.ok(ray.intersectObject(room).some(h=>h.distance<4));
});

test('sign labels retain normalized UVs after placement high on walls',()=>{
  const room=makeRoom({kind:'vault',variant:0},materials),uv=room.getObjectByName('sign').geometry.attributes.uv;
  assert.ok(uv.array.every(v=>v>=-.001&&v<=1.001));
});

test('dado tiles and labels are mounted in front of the structural plaster',()=>{
  const room=makeRoom({kind:'vault',variant:0},materials);room.updateMatrixWorld(true);
  const ray=new THREE.Raycaster();
  for(const [x,y,expected]of [[5,.6,'sage'],[0,7.15,'sign']]){
    ray.set(new THREE.Vector3(x,y,-10),new THREE.Vector3(0,0,-1));
    assert.equal(ray.intersectObject(room)[0].object.name,expected);
  }
});

test('all room variants produce finite smooth geometry with water only over their basins',()=>{
  for(const kind of ['vault','court','gallery','crossing','changing','colonnade']) for(let variant=0;variant<3;variant++){
    const r={kind,variant},g=makeRoom(r,materials);let triangles=0;
    g.traverse(o=>{if(!o.isMesh)return;const p=o.geometry.attributes.position,n=o.geometry.attributes.normal;
      for(const a of [p.array,n.array])assert.ok(a.every(Number.isFinite),`${kind}: finite vertices and normals`);
      triangles+=(o.geometry.index?.count??p.count)/3;
    });
    assert.ok(triangles<90000,`${kind}: bounded geometry (${triangles})`);
    assert.equal(g.children.filter(o=>o.userData.isWater).length,api.poolsFor(r).length);
    assert.ok(g.children.length<25,'batched material draw calls');
  }
});

test('streaming and reset keep rooms and shared templates bounded, then release geometry',()=>{
  const scene=new THREE.Scene(),world=new World(scene,materials,62);
  for(let n=0;n<20;n++)world.update(n*31,-n*53,true);
  assert.equal(world.rooms.size,25); assert.equal(scene.children.length,25); assert.ok(world.templates.size<=18);
  let disposed=0;
  for(const g of world.templates.values())g.traverse(o=>o.geometry?.addEventListener('dispose',()=>disposed++));
  const templateCount=world.templates.size;world.reset(99);world.update(-8,8.5,true);
  assert.equal(disposed,0,'reset retains reusable geometry');assert.ok(world.templates.size>=templateCount);
  world.dispose(); assert.equal(scene.children.length,0);assert.equal(world.templates.size,0);assert.ok(disposed>0);
});
