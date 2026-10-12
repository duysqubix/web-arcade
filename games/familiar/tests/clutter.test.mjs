import test from 'node:test';
import assert from 'node:assert/strict';
import {THREE} from '../tools/runtime.mjs';
import { createClutter } from '../tools/runtime.mjs';

const footprints = {
  sofa: [2.8, 1.25, 1.1],
  chair: [1.05, 1.05, 1.25],
  console: [1.55, 0.65, 1.65],
  bookshelf: [1.6, 0.55, 2.3],
  plant: [0.85, 0.85, 1.9],
  toybox: [1.1, 0.85, 0.85],
  cart: [0.95, 0.75, 1.4],
  bench: [1.8, 0.7, 0.75],
  table: [1.3, 1.1, 1.45],
  scatter: [1.05, 0.75, 0.25],
};

const materials = Object.fromEntries(
  ['wood', 'trim', 'brass', 'dark', 'sofa', 'stair', 'plaster', 'glow', 'paper', 'ceramic', 'leaves', 'metal']
    .map(name => [name, new THREE.MeshStandardMaterial({ name })]),
);
materials.colors = Array.from({ length: 6 }, (_, i) => new THREE.MeshStandardMaterial({ name: `color-${i}` }));
materials.fabric = Array.from({ length: 4 }, (_, i) => new THREE.MeshStandardMaterial({ name: `fabric-${i}` }));
materials.art = Array.from({ length: 3 }, (_, i) => new THREE.MeshStandardMaterial({ name: `art-${i}` }));
const suppliedMaterials = new Set(Object.values(materials).flat());

function inspect(model) {
  const geometries = [];
  let triangles = 0;
  model.traverse(part => {
    if (!part.isMesh) return;
    assert.ok(part.name, 'structural parts have inspectable names');
    assert.ok(suppliedMaterials.has(part.material), `${part.name} must reuse supplied materials`);
    const geometry = part.geometry;
    geometries.push(geometry);
    for (const name of ['position', 'normal', 'uv']) {
      const attribute = geometry.getAttribute(name);
      assert.ok(attribute, `${part.name} has ${name}`);
      assert.equal(attribute.count, geometry.getAttribute('position').count);
      assert.ok(attribute.array.every(Number.isFinite), `${part.name} has finite ${name}`);
    }
    triangles += (geometry.index?.count ?? geometry.getAttribute('position').count) / 3;
  });
  return { geometries, triangles, bounds: new THREE.Box3().setFromObject(model) };
}

for (const [type, [width, depth, height]] of Object.entries(footprints)) {
  test(`${type}: all three detailed variants fit placement bounds and the triangle budget`, () => {
    const sizes = [];
    for (let variant = 0; variant < 3; variant++) {
      const model = createClutter(type, variant, materials);
      assert.ok(model.isGroup);
      assert.deepEqual(model.position.toArray(), [0, 0, 0]);
      const { geometries, triangles, bounds } = inspect(model);
      assert.ok(geometries.length >= 8, `${type}/${variant} has individual shaped parts`);
      assert.equal(new Set(geometries).size, geometries.length, 'meshes do not share disposable geometry');
      assert.ok(triangles > 200, `${type}/${variant} has modeled detail`);
      assert.ok(triangles < 12000, `${type}/${variant}: ${triangles} triangles`);
      assert.ok(bounds.min.x >= -width / 2 - 0.02, `${type}/${variant} min X ${bounds.min.x}`);
      assert.ok(bounds.max.x <= width / 2 + 0.02, `${type}/${variant} max X ${bounds.max.x}`);
      assert.ok(bounds.min.z >= -depth / 2 - 0.02, `${type}/${variant} min Z ${bounds.min.z}`);
      assert.ok(bounds.max.z <= depth / 2 + 0.02, `${type}/${variant} max Z ${bounds.max.z}`);
      assert.ok(bounds.min.y >= -0.002, `${type}/${variant} begins above the floor: ${bounds.min.y}`);
      assert.ok(bounds.min.y < 0.04, `${type}/${variant} rests on the floor`);
      assert.ok(bounds.max.y <= height + 0.02, `${type}/${variant} height ${bounds.max.y}`);
      sizes.push(bounds.getSize(new THREE.Vector3()).toArray());
    }
    for (let first = 0; first < 3; first++) {
      for (let second = first + 1; second < 3; second++) {
        assert.ok(sizes[first].some((size, axis) => Math.abs(size - sizes[second][axis]) > 0.035),
          `${type} variants ${first} and ${second} have different silhouettes`);
      }
    }
  });
}

test('instances own their geometry, and variants deterministically repeat modulo three', () => {
  for (const type of Object.keys(footprints)) {
    const first = createClutter(type, 2, materials);
    const repeated = createClutter(type, 302, materials);
    const negative = createClutter(type, -1, materials);
    const firstParts = inspect(first);
    for (const next of [repeated, negative]) {
      const nextParts = inspect(next);
      assert.equal(nextParts.triangles, firstParts.triangles);
      assert.deepEqual(nextParts.bounds, firstParts.bounds);
      assert.equal(nextParts.geometries.length, firstParts.geometries.length);
      for (let i = 0; i < firstParts.geometries.length; i++) {
        assert.notEqual(nextParts.geometries[i], firstParts.geometries[i]);
        assert.deepEqual(nextParts.geometries[i].attributes.position.array,
          firstParts.geometries[i].attributes.position.array);
      }
    }
  }
});

test('unknown prop types fail explicitly', () => {
  assert.throws(() => createClutter('unknown', 0, materials), /Unknown clutter type/);
});
