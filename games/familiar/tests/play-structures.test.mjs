import test from 'node:test';
import assert from 'node:assert/strict';
import {THREE} from '../tools/runtime.mjs';
import {createPlayStructure} from '../tools/runtime.mjs';

const m={};
for(const key of ['dark','metal','trim'])m[key]=new THREE.MeshStandardMaterial();
m.colors=Array.from({length:6},()=>new THREE.MeshStandardMaterial());

test('all play structures fit their collision volumes with smooth, finite geometry',()=>{
  const silhouettes=new Set();
  for(let variant=0;variant<4;variant++){
    const group=createPlayStructure(variant,m),bounds=new THREE.Box3().setFromObject(group);
    assert.ok(bounds.min.y>=-.001);
    assert.ok(bounds.max.y<=2.8);
    assert.ok(bounds.min.x>=-1.95&&bounds.max.x<=1.95);
    assert.ok(bounds.min.z>=-1.75&&bounds.max.z<=1.75);
    let triangles=0,curves=0;
    group.traverse(o=>{if(!o.isMesh)return;
      const g=o.geometry;
      assert.ok(Array.from(g.attributes.position.array).every(Number.isFinite));
      assert.ok(Array.from(g.attributes.normal.array).every(Number.isFinite));
      triangles+=(g.index?g.index.count:g.attributes.position.count)/3;
      if(g.type==='TubeGeometry')curves++;
    });
    assert.ok(curves>=2,'The structure has actual curved tubes or rails.');
    assert.ok(triangles<22000,`variant ${variant}: ${triangles} triangles`);
    silhouettes.add(`${bounds.max.y.toFixed(2)}/${triangles}`);
    group.traverse(o=>o.geometry?.dispose());
  }
  assert.equal(silhouettes.size,4);
});

test('rebuilding a play structure does not share disposable geometries',()=>{
  const a=createPlayStructure(0,m),b=createPlayStructure(0,m),owned=new Set();
  a.traverse(o=>{if(o.geometry)owned.add(o.geometry);});
  b.traverse(o=>{if(o.geometry)assert.ok(!owned.has(o.geometry));});
  for(const g of [a,b])g.traverse(o=>o.geometry?.dispose());
});
