import assert from 'node:assert/strict';
import {readFile,access} from 'node:fs/promises';
import {Script} from 'node:vm';
import {createHash} from 'node:crypto';

const gameURL=new URL('../index.html',import.meta.url);
const html=await readFile(gameURL,'utf8');
const scripts=[...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)].map(m=>m[1]);
assert.equal(scripts.length,2,'Exactly two intact inline scripts are required.');
assert.ok(scripts[0].startsWith('globalThis.STILLWATER_ASSETS='));
new Script(scripts[0]);new Script(scripts[1]);
assert.equal((html.match(/<script[^>]+src=/gi)||[]).length,0,'No external runtime scripts.');
assert.equal((html.match(/<link[^>]+stylesheet/gi)||[]).length,0,'No external stylesheets.');
assert.equal((html.match(/<script[^>]+importmap/gi)||[]).length,0,'No CDN imports.');
assert.ok(html.includes('Copyright © 2010-2026 three.js authors'));
assert.ok(html.includes('THE SOFTWARE IS PROVIDED'));
assert.ok(html.includes('href="../../index.html"'),'Return to the collection from the menu.');
const assets=JSON.parse(scripts[0].slice('globalThis.STILLWATER_ASSETS='.length,-1));
const expected={
  "carpet-color.jpg": "99e1d4911663c94f0418c0b0d2894134a3115da6755fb3ccc437850fe6cddda6",
  "carpet-normal.jpg": "18a5eaabe82b6e140ee45a7d51cbc43d9a4f36b51e470c5eee26d98d839c68b2",
  "carpet-rough.jpg": "ade9cb7aa477d0ebd8a6cf517ad6c352f928958206a4ae66e79f637676c06440",
  "plaster-color.jpg": "f1e72ad9821da67a6048a037dc60eda06eb39bf76b7011754c7604ae240f6451",
  "plaster-normal.jpg": "b0511b33485ad17501a66a3244adb8916ce91aca97175b0531673f6245f4acef",
  "plaster-rough.jpg": "27fb14e8701a76686e0ef40c89e20748ddc92922cbec730798e6c829f37c86b9",
  "props.glb": "8e9b2e7413f44caaa2c4b6b4cdb85012c1fec25d5d572e8ef64c74a650792592",
  "stair-color.jpg": "7a99ee733e831b94f665629d271ad4ce978231ac91ec1ea6963d98a91aa67cd6",
  "stair-normal.jpg": "a322208dbd280900077b2e0327436e6df8a66149473e4b02941b266150277061",
  "stair-rough.jpg": "8d0b113ccd4efec166510f87474f35353a9a3f5346b35890c590dc6be67b7b4f",
  "wood-color.jpg": "95cb168d8ad3fb3b731d7fe8f7fdf9d0e78fbf6edbce67879cc6994c0153f3ed",
  "wood-normal.jpg": "bd3843c5dce13b6722d7a46da3ebb93b77240de3c8924b873077e696a17638d2",
  "wood-rough.jpg": "3f5c0262cb4118ca37b693ffe22d902a379e583783c135342800c01238353cf6"
};
assert.deepEqual(Object.keys(assets).sort(),Object.keys(expected).sort());
for(const [name,hash]of Object.entries(expected)){
  const uri=assets[name];
  assert.ok(uri.startsWith(name.endsWith('.glb')?'data:model/gltf-binary;base64,':'data:image/jpeg;base64,'));
  const bytes=Buffer.from(uri.split(',')[1],'base64');
  assert.equal(createHash('sha256').update(bytes).digest('hex'),hash,`${name}: embedded asset changed`);
}
const catalogURL=new URL('../../../index.html',import.meta.url);
const catalog=await readFile(catalogURL,'utf8');
const cards=[...catalog.matchAll(/<a class="card" href="([^"]+)"/g)].map(m=>m[1]);
assert.equal(cards.filter(href=>href==='games/familiar/index.html').length,1,'Familiar has exactly one catalog entry.');
for(const href of cards)await access(new URL(href+(href.endsWith('/')?'index.html':''),catalogURL));
const readme=await readFile(new URL('../../../README.md',import.meta.url),'utf8');
assert.ok(readme.includes('### [Familiar](games/familiar/index.html)'));
console.log(`Familiar verified: JavaScript syntax, ${Object.keys(assets).length} intact embedded assets, licenses, and ${cards.length} game links. No external runtime files or packages.`);
