import assert from 'node:assert/strict';
import {readFile,access} from 'node:fs/promises';
import {Script} from 'node:vm';
import {createHash} from 'node:crypto';

const gameURL=new URL('../index.html',import.meta.url),html=await readFile(gameURL,'utf8');
const scripts=Object.fromEntries([...html.matchAll(/<script id="([^"]+)">([\s\S]*?)<\/script>/g)].map(m=>[m[1],m[2]]));
assert.deepEqual(Object.keys(scripts),['stillwater-assets','stillwater-engine','stillwater-runtime']);
for(const [id,code]of Object.entries(scripts))new Script(code,{filename:id});
assert.equal((html.match(/<script[^>]+src=/gi)||[]).length,0,'no external runtime scripts');
assert.equal((html.match(/<link[^>]+stylesheet/gi)||[]).length,0,'no external styles');
assert.equal((html.match(/<script[^>]+importmap/gi)||[]).length,0,'no external imports');
assert.ok(html.includes('Copyright © 2010-2026 three.js authors'));
assert.ok(html.includes('THE SOFTWARE IS PROVIDED'));
assert.ok(html.includes('href="../../index.html"'));
assert.ok(!/https?:\/\/|fetch\(/.test(scripts['stillwater-runtime']),'game code uses inline assets only');
const assets=JSON.parse(scripts['stillwater-assets'].slice('globalThis.STILLWATER_TEXTURES='.length,-1));
const expected={
  "tile_ivory_base": "2a33f65f6816f91ad4ae9d1cf9f48abdf098253a64888a4dba8b8cbda0c889b1",
  "tile_green_base": "089a1c91030edcd0848619a78d2a6162ec9d66cb99f5b5ef27862380755eb7ed",
  "tile_normal": "c0c097a9578b2620ee292e90f30a2a4205245bcd625a58f7344682974acdf2c8",
  "tile_roughness": "09b15f7edc8fdb53303164035a2374bd13f05e7deb74ed2bc70f35755590f783",
  "limestone_base": "ff8bd7bafd4131afe1ddbc078a397113e7a17bbd0a871ea40f9b50d6558fc2f7",
  "limestone_normal": "2eacffa7716314c8bd37ca98df69c527948ae1b1f150bcbf5de518a9e1ebcf96",
  "limestone_roughness": "29d8014bd521acf5fe67cef2327caf7b6f90da976f0098ca6aed83122bad4941",
  "plaster_base": "eae6b7ee15dc5e390bd5a7acf2752220bc41cd9e1292cc92ef58a8dd5ac1ce97",
  "plaster_normal": "abebbb12000468e283eade3d8a7b67c5b10e768d0bcbdc26ecaa25ff616825d5",
  "plaster_roughness": "8c3a9bd8ec6682fda8660cd337527f51c55f11cf68838b90815949ce96a24dec"
};
assert.deepEqual(Object.keys(assets).sort(),Object.keys(expected).sort());
for(const [key,hash]of Object.entries(expected)){
  assert.ok(assets[key].startsWith('data:image/jpeg;base64,'));
  const bytes=Buffer.from(assets[key].split(',')[1],'base64');
  assert.equal(createHash('sha256').update(bytes).digest('hex'),hash,key+' asset integrity');
  assert.equal(bytes.readUInt16BE(0),0xffd8,key+' JPEG signature');
}
const body=html.slice(0,html.indexOf('<script id="stillwater-assets">'));
const ids=[...body.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(ids).size,ids.length,'unique interface IDs');
for(const match of scripts['stillwater-runtime'].matchAll(/\$\('([^']+)'\)/g))assert.ok(ids.includes(match[1]),'missing UI element '+match[1]);
for(const id of ['quality','brightness','volume','sensitivity','fov','bob'])assert.ok(ids.includes(id));
const catalogURL=new URL('../../../index.html',import.meta.url),catalog=await readFile(catalogURL,'utf8');
const cards=[...catalog.matchAll(/<a class="card" href="([^"]+)"/g)].map(m=>m[1]);
assert.equal(cards.filter(c=>c==='games/stillwater/index.html').length,1);
for(const href of cards)await access(new URL(href+(href.endsWith('/')?'index.html':''),catalogURL));
const readme=await readFile(new URL('../../../README.md',import.meta.url),'utf8');
assert.ok(readme.includes('### [Stillwater](games/stillwater/index.html)'));
console.log(`Stillwater verified: ${Object.keys(assets).length} intact embedded maps, JavaScript syntax, ${ids.length} UI elements, license, offline runtime, and ${cards.length} catalog links.`);
